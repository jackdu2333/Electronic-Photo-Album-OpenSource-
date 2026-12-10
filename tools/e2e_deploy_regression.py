#!/usr/bin/env python3
"""部署验收：AI 分析返回不撤销/不覆盖模型等待期间的人工决定。

确定性复现部署评审 P1-A/P1-B（docs/reviews/DEPLOYMENT_REVIEW_2026-09-30.md）：
- 可阻塞模型替身制造并发窗口（模型已接收请求、尚未返回）
- 窗口内经真实 HTTP 路径执行人工操作
- 断言人工操作成功（前置）且模型返回后人工决定仍有效（/content 与 /captions）

证据写入 output/e2e/deploy-regression/。
"""

import hashlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
# 用当前解释器起子进程：本机在 venv 里跑即指向 venv，CI 里指向已装依赖的系统 Python
PYTHON = Path(sys.executable)
OUT = REPO / 'output' / 'e2e' / 'deploy-regression'
USER = 'e2e-admin'
PASSWORD = 'E2ePass123!long-enough'
LOCK_WINDOW = 'analyzing'


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class ModelHandler(BaseHTTPRequestHandler):
    """可阻塞替身：HOLD 置位时 chat/completions 挂起，模拟模型长时间不返回。"""
    HOLD = threading.Event()
    calls = []

    def log_message(self, *args):
        return

    def send_json(self, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.endswith('/models'):
            self.send_json({'data': [{'id': 'deepseek-flash', 'name': 'DeepSeek Flash',
                                      'input_modalities': ['text', 'image']}]})
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.path.endswith('/chat/completions'):
            self.send_error(404)
            return
        length = int(self.headers.get('Content-Length', '0'))
        data = json.loads(self.rfile.read(length))
        is_analysis = isinstance(data['messages'][-1]['content'], list)
        self.calls.append({'purpose': 'analysis' if is_analysis else 'playlist'})
        # 并发窗口：测试释放前模型「尚未返回」
        if is_analysis and not ModelHandler.HOLD.wait(timeout=30):
            self.send_error(504)
            return
        output = {'tags': ['模型标签一', '模型标签二', '模型标签三', '模型标签四'],
                  'description': '模型生成的场景描述',
                  'captions': ['模型短句一', '模型短句二', '模型短句三', '模型短句四']}
        self.send_json({'choices': [{'message': {'content': json.dumps(output, ensure_ascii=False)}}],
                        'usage': {'prompt_tokens': 100, 'completion_tokens': 50}})


def wait_ready(url):
    for _ in range(80):
        try:
            if requests.get(url + '/health/live', timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(.25)
    raise RuntimeError('Flask server did not start')


def jpeg_bytes(color):
    image = Image.new('RGB', (120, 90), color)
    out = io.BytesIO()
    image.save(out, 'JPEG')
    return out.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='photo-deploy-e2e-'))
    uploads = work / 'photos'
    uploads.mkdir()
    model_port, app_port = free_port(), free_port()
    model = ThreadingHTTPServer(('127.0.0.1', model_port), ModelHandler)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    launch = (
        'import os; from services.ai_service import PROVIDERS; '
        'base="http://127.0.0.1:"+os.environ["E2E_MODEL_PORT"]; '
        'PROVIDERS["deepseek"]["base"]=base+"/deepseek"; '
        'from app import app; app.run(host="127.0.0.1", port=int(os.environ["E2E_APP_PORT"]), '
        'threaded=True, use_reloader=False)'
    )
    env = os.environ.copy()
    env.update({
        'SECRET_KEY': 'e2e-deploy-only-secret-key-at-least-32-chars',
        'ADMIN_USERS': USER + ':' + PASSWORD,
        'UPLOAD_FOLDER': str(uploads),
        'DATABASE_FILE': str(work / 'photos.db'),
        'AI_CREDENTIALS_FILE': str(work / 'ai_credentials.json'),
        'METADATA_FILE': str(work / 'metadata.json'),
        'MESSAGES_FILE': str(work / 'messages.json'),
        'PHOTO_SCAN_ON_STARTUP': 'false',
        'AI_AUTO_ANALYZE_INTERVAL': '0',  # 关闭后台执行，分析完全由用例驱动
        'WEATHER_ENABLED': 'false',
        'FLASK_DEBUG': 'false',
        'E2E_MODEL_PORT': str(model_port),
        'E2E_APP_PORT': str(app_port),
    })
    logfile = OUT / 'server.log'
    server = subprocess.Popen([str(PYTHON), '-c', launch], cwd=REPO, env=env,
                              stdout=logfile.open('w'), stderr=subprocess.STDOUT)
    url = 'http://127.0.0.1:' + str(app_port)
    report = {
        'ok': False, 'checks': [], 'model_calls': 0,
        'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
        'source_sha256': {
            str(path.relative_to(REPO)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [REPO / 'services' / 'ai_service.py', REPO / 'routes' / 'ai.py',
                         REPO / 'routes' / 'photos_v3.py']
        },
    }

    def check(name, condition):
        report['checks'].append({'name': name, 'ok': bool(condition)})
        if not condition:
            raise AssertionError(name)

    try:
        wait_ready(url)
        session = requests.Session()
        session.auth = (USER, PASSWORD)
        csrf = re.search(r'name="csrf-token" content="([^"]+)"',
                         session.get(url + '/admin/ai', timeout=10).text).group(1)
        headers = {'X-CSRFToken': csrf}

        # 模型配置 + 上传两张照片
        config = session.post(url + '/api/ai/config', json={'provider': 'deepseek', 'api_key': 'e2e-key'},
                              headers=headers, timeout=10)
        check('model-configured', config.status_code == 200)
        uploads_ok = []
        for index, color in enumerate([(190, 60, 55), (50, 110, 130)]):
            response = session.post(url + '/upload',
                                    files={'files': (f'memory{index}.jpg', jpeg_bytes(color), 'image/jpeg')},
                                    headers=headers, timeout=20)
            uploads_ok.append(response.status_code == 200)
        check('photos-uploaded', all(uploads_ok))
        photos = session.get(url + '/api/ai/photos', timeout=10).json()['items']
        photo_a, photo_b = photos[0]['id'], photos[1]['id']

        def wait_status(photo_id, expected, timeout=15):
            deadline = time.time() + timeout
            while time.time() < deadline:
                item = session.get(url + f'/api/ai/photos/{photo_id}', timeout=5).json()
                if item.get('status') == expected:
                    return item
                time.sleep(0.15)
            return item

        def spawn_analyze(photo_id, payload):
            def _call():
                results['analyze'] = session.post(url + f'/api/ai/photos/{photo_id}/analyze',
                                                  json=payload, headers=headers, timeout=60)
            results = {}
            thread = threading.Thread(target=_call, daemon=True)
            thread.start()
            return thread, results

        # ── 场景 A（P1-A）：自动批准关闭，模型等待期间人工确认 ──
        check('automation-off',
              session.post(url + '/api/ai/automation',
                           json={'auto_analyze': False, 'auto_approve': False},
                           headers=headers, timeout=10).status_code == 200)

        ModelHandler.HOLD.clear()
        thread_a, results_a = spawn_analyze(photo_a, {})
        wait_status(photo_a, 'analyzing')

        manual = session.post(url + f'/api/photos/{photo_a}/content', json={
            'date': '2024-09-10', 'tags': '人工标签', 'note_title': '人工便签',
            'note_body': '窗口期人工保存', 'content_tags': ['手动'],
            'description': '人工填写的场景描述',
            'captions': ['人工短句一', '人工短句二'], 'captions_enabled': True,
        }, headers=headers, timeout=10)
        check('manual-confirm-before-model-response', manual.status_code == 200)
        confirmed = session.get(url + f'/api/photos/{photo_a}/content', timeout=10).json()
        check('manual-confirm-precondition',
              confirmed['content']['status'] == 'approved' and confirmed['content']['captions_enabled'] is True)

        ModelHandler.HOLD.set()
        thread_a.join(timeout=45)
        check('analysis-a-completed', results_a.get('analyze') is not None
              and results_a['analyze'].status_code == 200)

        after_a = session.get(url + f'/api/photos/{photo_a}/content', timeout=10).json()
        check('manual-publication-state-preserved',
              after_a['content']['status'] == 'approved'
              and after_a['content']['captions_enabled'] is True
              and after_a['content']['description'] == '人工填写的场景描述')
        captions_a = session.get(url + f'/api/photos/{photo_a}/captions', timeout=10).json()['captions']
        check('manual-captions-preserved', captions_a == ['人工短句一', '人工短句二'])

        # ── 场景 B（P1-B）：自动批准开启，强制重分析期间人工停用 ──
        check('automation-on',
              session.post(url + '/api/ai/automation',
                           json={'auto_analyze': False, 'auto_approve': True},
                           headers=headers, timeout=10).status_code == 200)

        ModelHandler.HOLD.clear()
        thread_b, results_b = spawn_analyze(photo_b, {'force': True})
        wait_status(photo_b, 'analyzing')

        disable = session.post(url + f'/api/ai/photos/{photo_b}/review',
                               json={'action': 'disable'}, headers=headers, timeout=10)
        check('manual-disable-before-model-response', disable.status_code == 200)
        disabled = session.get(url + f'/api/photos/{photo_b}/content', timeout=10).json()
        check('manual-disable-precondition', disabled['content']['captions_enabled'] is False)

        ModelHandler.HOLD.set()
        thread_b.join(timeout=45)
        check('analysis-b-completed', results_b.get('analyze') is not None
              and results_b['analyze'].status_code == 200)

        after_b = session.get(url + f'/api/photos/{photo_b}/content', timeout=10).json()
        check('manual-disable-preserved', after_b['content']['captions_enabled'] is False)
        captions_b = session.get(url + f'/api/photos/{photo_b}/captions', timeout=10).json()['captions']
        check('disabled-captions-not-served', captions_b == [])

        check('model-called-once-per-analysis', len(ModelHandler.calls) == 2)
        report['model_calls'] = len(ModelHandler.calls)
        report['ok'] = all(item['ok'] for item in report['checks'])
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        report['server_log_tail'] = logfile.read_text(errors='replace')[-2000:] if logfile.exists() else ''

    (OUT / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    failed = [item['name'] for item in report['checks'] if not item['ok']]
    print(f"deploy-regression: {sum(1 for i in report['checks'] if i['ok'])}/{len(report['checks'])}"
          + (f" | FAILED: {failed}" if failed else ' | PASS')
          + (f" | error: {report.get('error')}" if report.get('error') else ''))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    import sys
    sys.exit(main())
