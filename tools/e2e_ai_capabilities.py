#!/usr/bin/env python3
"""用确定性本地模型替身验收 Flask 与浏览器完整 AI 流程。

证据写入 output/e2e/ai-capabilities/，不使用付费 API Key。
"""

import base64
import hashlib
import io
import json
import os
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PIL import Image
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
PYTHON = REPO / 'venv' / 'bin' / 'python'
OUT = REPO / 'output' / 'e2e' / 'ai-capabilities'
USER = 'e2e-admin'
PASSWORD = 'E2ePass123!long-enough'


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class ModelHandler(BaseHTTPRequestHandler):
    calls = []
    invalid_playlist = False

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
            rows = [
                {'id': 'deepseek-flash', 'name': 'DeepSeek Flash', 'input_modalities': ['text', 'image']},
                {'id': 'deepseek-v4-pro', 'name': 'DeepSeek Pro', 'input_modalities': ['text']},
            ] if self.path.startswith('/deepseek/') else [
                {'id': 'deepseek-v4.1-flash'}, {'id': 'deepseek-v4-flash-vision-exp'},
                {'id': 'glm-5.3-flash'}, {'id': 'gpt-6-luna'},
            ]
            self.send_json({'data': rows})
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.path.endswith('/chat/completions'):
            self.send_error(404)
            return
        length = int(self.headers.get('Content-Length', '0'))
        data = json.loads(self.rfile.read(length))
        user_content = data['messages'][-1]['content']
        image = isinstance(user_content, list)
        provider = 'deepseek' if self.path.startswith('/deepseek/') else 'opencode_go'
        entry = {
            'provider': provider, 'purpose': 'analysis' if image else 'playlist',
            'model': data['model'],
            'json_mode': data.get('response_format') == {'type': 'json_object'},
            'thinking_disabled': data.get('thinking') == {'type': 'disabled'},
            'session_header': bool(self.headers.get('x-opencode-session')),
            'user_agent': self.headers.get('User-Agent', ''),
            'has_bearer': self.headers.get('Authorization', '').startswith('Bearer '),
        }
        if image:
            encoded = user_content[1]['image_url']['url'].split(',', 1)[1]
            photo = base64.b64decode(encoded)
            with Image.open(io.BytesIO(photo)) as opened:
                entry['image_size'] = opened.size
                entry['exif_empty'] = not bool(opened.getexif())
            entry['no_raw_path'] = '/Users/' not in user_content[0]['text']
            output = {'tags': ['家庭', '微笑'], 'description': '暖色背景中的日常瞬间',
                      'captions': ['光落在这一刻。', '日常也有柔软的光。', '把今天轻轻收好。']}
            if data['model'] == 'deepseek-v4.1-flash':
                output['tags'] = ['家庭', '微笑', '室内', '暖色', '日常', '陪伴', '留念']
                output['captions'] = [
                    '光落在这一刻。', '日常也有柔软的光。', '把今天轻轻收好。',
                    '此刻恰好。', '一帧温柔的时光。', '心事在光里慢慢安静。',
                ]
        else:
            prompt = json.loads(user_content)
            candidates = prompt['candidates']
            entry['candidate_count'] = len(candidates)
            entry['preset'] = prompt['preset']
            entry['goal'] = prompt['goal']
            output = {'photo_ids': ['unknown-id']} if self.invalid_playlist else {
                'photo_ids': [item['id'] for item in reversed(candidates)]
            }
        self.calls.append(entry)
        content = json.dumps(output, ensure_ascii=False)
        if image and data['model'] == 'deepseek-v4.1-flash':
            content = '分析完成，结果如下：\n```json\n' + content + '\n```'
        self.send_json({'choices': [{'message': {'content': content}}],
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
    exif = Image.Exif()
    exif[0x010E] = 'private-exif-marker'
    out = io.BytesIO()
    image.save(out, 'JPEG', exif=exif)
    return out.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='photo-ai-e2e-'))
    uploads = work / 'photos'
    uploads.mkdir()
    model_port, app_port = free_port(), free_port()
    model = ThreadingHTTPServer(('127.0.0.1', model_port), ModelHandler)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    launch = (
        'import os; from services.ai_service import PROVIDERS; '
        'base="http://127.0.0.1:"+os.environ["E2E_MODEL_PORT"]; '
        'PROVIDERS["deepseek"]["base"]=base+"/deepseek"; '
        'PROVIDERS["opencode_go"]["base"]=base+"/go"; '
        'from app import app; app.run(host="127.0.0.1", port=int(os.environ["E2E_APP_PORT"]), '
        'threaded=True, use_reloader=False)'
    )
    env = os.environ.copy()
    env.update({
        'SECRET_KEY': 'e2e-ai-only-secret-key-at-least-32-characters',
        'ADMIN_USERS': USER + ':' + PASSWORD,
        'UPLOAD_FOLDER': str(uploads),
        'DATABASE_FILE': str(work / 'photos.db'),
        'AI_CREDENTIALS_FILE': str(work / 'ai_credentials.json'),
        'METADATA_FILE': str(work / 'metadata.json'),
        'MESSAGES_FILE': str(work / 'messages.json'),
        'PHOTO_SCAN_ON_STARTUP': 'false',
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
        'ok': False, 'checks': [], 'model_calls': [], 'screenshots': [],
        'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
        'source_sha256': {
            str(path.relative_to(REPO)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [REPO / 'services' / 'ai_service.py', REPO / 'routes' / 'ai.py',
                         REPO / 'static' / 'unified-style-menu.js', REPO / 'frontend' / 'src' / 'admin' / 'AiPage.tsx']
        },
    }

    def check(name, condition):
        report['checks'].append({'name': name, 'ok': bool(condition)})
        if not condition:
            raise AssertionError(name)

    try:
        wait_ready(url)
        check('unauthenticated-config-denied', requests.get(url + '/api/ai/config', timeout=5).status_code == 401)
        session = requests.Session()
        session.auth = (USER, PASSWORD)
        html = session.get(url + '/admin/ai', timeout=10).text
        import re
        csrf = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
        headers = {'X-CSRFToken': csrf}
        blocked = session.post(url + '/api/ai/config', json={'provider': 'deepseek', 'api_key': 'probe'},
                               headers={**headers, 'X-Real-IP': '8.8.8.8'}, timeout=10)
        check('public-http-key-rejected', blocked.status_code == 403)

        def post(path, payload, expected=200):
            response = session.post(url + '/api/ai' + path, json=payload, headers=headers, timeout=40)
            if response.status_code != expected:
                raise AssertionError((path, response.status_code, response.text[:300]))
            return response.json()

        models = post('/models', {'provider': 'deepseek', 'api_key': 'e2e-deepseek-key'})['models']
        check('deepseek-vision-discovery', any(item['id'] == 'deepseek-flash' and item['image'] for item in models))
        post('/config', {'provider': 'deepseek', 'api_key': 'e2e-deepseek-key'})
        saved = (work / 'ai_credentials.json').read_text()
        check('secret-not-exposed-in-api', 'api_key' not in session.get(url + '/api/ai/config').text)
        check('secret-file-private', (work / 'ai_credentials.json').stat().st_mode & 0o777 == 0o600)
        check('secret-persisted', 'e2e-deepseek-key' in saved)

        for color in [(190, 60, 55), (50, 110, 130), (130, 160, 80)]:
            response = session.post(url + '/upload', files={'files': ('memory.jpg', jpeg_bytes(color), 'image/jpeg')},
                                    headers=headers, timeout=20)
            check('photo-upload', response.status_code == 200)
        photos = session.get(url + '/api/ai/photos', timeout=10).json()['items']
        check('photo-list', len(photos) == 3)
        first, second, manual = photos[0]['id'], photos[1]['id'], photos[2]['id']
        manual_response = session.post(url + '/api/photos/' + manual + '/content', json={
            'date': '2026-01-02', 'tags': '人工相册标签', 'note_title': '人工便签',
            'note_body': '由手动整理页维护', 'content_tags': ['手动', '场景'],
            'description': '人工填写的场景描述',
            'captions': ['手写短句一。', '手写短句二。'], 'captions_enabled': True,
        }, headers=headers, timeout=10)
        check('manual-content-save', manual_response.status_code == 200)
        manual_content = session.get(url + '/api/photos/' + manual + '/content', timeout=10).json()
        check('manual-content-roundtrip', manual_content['content']['source'] == 'manual'
              and manual_content['content']['captions'] == ['手写短句一。', '手写短句二。']
              and manual_content['photo']['note_title'] == '人工便签')
        check('manual-caption-visible', session.get(
            url + '/api/photos/' + manual + '/captions', timeout=10,
        ).json()['captions'] == ['手写短句一。', '手写短句二。'])
        result = post('/photos/' + first + '/analyze', {})
        check('analysis-pending', result['status'] == 'pending' and len(result['captions']) == 3)
        post('/photos/' + first + '/analyze', {})
        check('analysis-deduplicated', len([call for call in ModelHandler.calls if call['purpose'] == 'analysis']) == 1)
        check('unapproved-caption-hidden', session.get(url + '/api/photos/' + first + '/captions').json()['captions'] == [])
        original = session.get(url + '/api/photos/' + first).json()
        post('/photos/' + first + '/review', {'action': 'approve', 'tags': ['确认标签'],
              'description': '人工确认的画面', 'captions': ['留住这一刻。', '光影正好。'], 'captions_enabled': True})
        check('approved-caption-visible', session.get(url + '/api/photos/' + first + '/captions').json()['captions'] == ['留住这一刻。', '光影正好。'])
        check('human-fields-unchanged', session.get(url + '/api/photos/' + first).json()['tags'] == original['tags'])
        check('exif-and-path-stripped', ModelHandler.calls[0]['exif_empty'] and ModelHandler.calls[0]['no_raw_path'])

        go_models = post('/models', {'provider': 'opencode_go', 'api_key': 'e2e-go-key'})['models']
        check('go-vision-discovery', any(item['id'] == 'deepseek-v4-flash-vision-exp' and item['image'] for item in go_models))
        check('go-v4.1-vision-discovery', any(item['id'] == 'deepseek-v4.1-flash' and item['image'] for item in go_models))
        post('/config', {'provider': 'opencode_go', 'api_key': 'e2e-go-key',
              'analysis_model': 'deepseek-v4.1-flash', 'playlist_model': 'deepseek-v4.1-flash'})
        go_analysis = post('/photos/' + second + '/analyze', {})
        check('go-session-header', any(call['provider'] == 'opencode_go' and call['session_header'] and call['user_agent'].startswith('photo-frame-curator/') for call in ModelHandler.calls))
        check('go-json-response-mode', any(call['provider'] == 'opencode_go' and call['json_mode'] for call in ModelHandler.calls))
        check('thinking-disabled', ModelHandler.calls and all(call['thinking_disabled'] for call in ModelHandler.calls))
        check('go-v4.1-analysis-model', any(call['purpose'] == 'analysis' and call['model'] == 'deepseek-v4.1-flash' for call in ModelHandler.calls))
        check('go-v4.1-output-normalized', len(go_analysis['tags']) == 6 and len(go_analysis['captions']) == 5)
        post('/playlist/settings', {'enabled': True, 'preset': 'today'})
        playlist = post('/playlist/generate', {'preset': 'today'})
        check('valid-playlist', len(playlist['photo_ids']) == 3 and len(set(playlist['photo_ids'])) == 3)
        check('go-v4.1-playlist-model', any(call['purpose'] == 'playlist' and call['model'] == 'deepseek-v4.1-flash' for call in ModelHandler.calls))
        count = len(ModelHandler.calls)
        for _ in range(4):
            response = session.get(url + '/api/get_photo', timeout=30).json()
            check('playlist-playback', response['recommend_channel'] == 'ai_playlist' and response['id'] in playlist['photo_ids'])
        check('playlist-cache-no-extra-model-call', len(ModelHandler.calls) == count)
        ModelHandler.invalid_playlist = True
        post('/playlist/settings', {'enabled': True, 'preset': 'memory'})
        fallback = session.get(url + '/api/get_photo', timeout=30).json()
        check('invalid-playlist-rule-fallback', fallback['recommend_channel'] != 'ai_playlist')
        ModelHandler.invalid_playlist = False
        post('/playlist/settings', {'enabled': True, 'preset': 'story'})
        story = session.get(url + '/api/get_photo', timeout=30).json()
        check('story-auto-generated', story['recommend_channel'] == 'ai_playlist')
        post('/playlist/generate', {'preset': 'discovery'})
        check('all-four-curation-goals-sent', len({call.get('preset') for call in ModelHandler.calls if call['purpose'] == 'playlist'}) == 4)
        post('/playlist/settings', {'enabled': False, 'preset': 'today'})
        fallback = session.get(url + '/api/get_photo', timeout=30).json()
        check('disabled-rule-fallback', fallback['recommend_channel'] != 'ai_playlist')
        post('/photos/' + first + '/review', {'action': 'disable'})
        check('disabled-caption-hidden', session.get(url + '/api/photos/' + first + '/captions').json()['captions'] == [])
        post('/photos/' + first + '/review', {'action': 'approve', 'captions_enabled': True})
        with sqlite3.connect(work / 'photos.db') as conn:
            filename = conn.execute('SELECT url FROM photos WHERE id=?', (first,)).fetchone()[0]
            conn.execute('INSERT OR REPLACE INTO app_state (key, value) VALUES (?, ?)',
                         ('force_show', json.dumps({'img_url': filename, 'expiry_timestamp': time.time() + 90})))
        post('/playlist/settings', {'enabled': True, 'preset': 'today'})
        forced = session.get(url + '/api/get_photo', timeout=10).json()
        check('force-show-precedes-ai', forced['recommend_channel'] == 'forced' and forced['id'] == first)
        for index in range(22):
            response = session.post(
                url + '/upload',
                files={'files': (f'unprocessed-{index}.jpg', jpeg_bytes((80, 90, 100)), 'image/jpeg')},
                headers=headers,
                timeout=20,
            )
            check('batch-selection-photo-upload', response.status_code == 200)
        before_auto = session.get(url + '/api/ai/photos?limit=60', timeout=10).json()['items']
        old_unprocessed = next(photo['id'] for photo in before_auto if not photo['ai_status'])
        automation = post('/automation', {
            'auto_analyze': True, 'auto_approve': True, 'include_existing': False,
        })
        check('automation-enabled', automation['auto_analyze'] and automation['auto_approve']
              and not automation['include_existing'])
        for index in range(2):
            response = session.post(
                url + '/upload',
                files={'files': (f'new-auto-{index}.jpg', jpeg_bytes((150, 70, 80)), 'image/jpeg')},
                headers=headers,
                timeout=20,
            )
            check('auto-analysis-photo-upload', response.status_code == 200)
        after_auto_upload = session.get(url + '/api/ai/photos?limit=60', timeout=10).json()['items']
        new_ids = {photo['id'] for photo in after_auto_upload} - {photo['id'] for photo in before_auto}
        check('auto-analysis-new-photo-detection', len(new_ids) == 2)
        worker = (
            'import json,os; from services.ai_service import PROVIDERS; '
            'base="http://127.0.0.1:"+os.environ["E2E_MODEL_PORT"]; '
            'PROVIDERS["opencode_go"]["base"]=base+"/go"; '
            'from services.database import init_database,set_db_file; '
            'from services.photo_service import PhotoService; '
            'from services.ai_service import process_auto_analysis; '
            'set_db_file(os.environ["DATABASE_FILE"]); init_database(); '
            'PhotoService.init_sources(os.environ["UPLOAD_FOLDER"], []); '
            'print(json.dumps(process_auto_analysis(limit=int(os.environ.get("E2E_AUTO_LIMIT", "3")))))'
        )
        worker_result = json.loads(subprocess.check_output(
            [str(PYTHON), '-c', worker], cwd=REPO, env=env, text=True, timeout=90,
        ))
        check('auto-analysis-processed-new-only', worker_result['processed'] == 2)
        for photo_id in new_ids:
            analysis = session.get(url + '/api/ai/photos/' + photo_id, timeout=10).json()['analysis']
            check('auto-analysis-approved', analysis['status'] == 'approved' and analysis['captions_enabled'])
            check('auto-approved-caption-visible', bool(session.get(
                url + '/api/photos/' + photo_id + '/captions', timeout=10,
            ).json()['captions']))
        check('automation-excludes-existing-photos', session.get(
            url + '/api/ai/photos/' + old_unprocessed, timeout=10,
        ).json()['analysis'] is None)
        before_second_worker = len(ModelHandler.calls)
        second_worker = json.loads(subprocess.check_output(
            [str(PYTHON), '-c', worker], cwd=REPO, env=env, text=True, timeout=90,
        ))
        check('auto-analysis-idempotent', second_worker['processed'] == 0 and len(ModelHandler.calls) == before_second_worker)
        backfill_settings = post('/automation', {
            'auto_analyze': True, 'auto_approve': True, 'include_existing': True,
        })
        check('existing-backfill-queued', backfill_settings['include_existing']
              and backfill_settings['queued'] >= 20)
        backfill_env = {**env, 'E2E_AUTO_LIMIT': '1'}
        before_backfill_calls = len(ModelHandler.calls)
        backfill_worker = json.loads(subprocess.check_output(
            [str(PYTHON), '-c', worker], cwd=REPO, env=backfill_env, text=True, timeout=90,
        ))
        check('existing-backfill-processed', backfill_worker['processed'] == 1
              and len(ModelHandler.calls) == before_backfill_calls + 1)
        with sqlite3.connect(work / 'photos.db') as conn:
            conn.execute("""UPDATE photos SET date='9998-12-31'
                WHERE id NOT IN (SELECT photo_id FROM photo_ai)""")
            conn.execute("UPDATE photos SET date='9999-12-31' WHERE id=?", (first,))
        before_browser_calls = len(ModelHandler.calls)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            )
            context = browser.new_context(viewport={'width': 1365, 'height': 900})
            page = context.new_page()
            page.goto(url + '/login', wait_until='domcontentloaded')
            page.locator('#username').fill(USER)
            page.locator('#password').fill(PASSWORD)
            page.locator('#loginForm button[type="submit"]').click()
            page.wait_for_url(lambda value: '/login' not in value, timeout=15000)
            page.goto(url + '/admin/ai', wait_until='domcontentloaded')
            page.locator('.photo-card').first.wait_for(timeout=15000)
            check('admin-ui-photo-grid', page.locator('.photo-card').count() == 24)
            check('automation-controls-persisted', page.locator('#auto-analyze').is_checked()
                  and page.locator('#auto-approve').is_checked()
                  and page.locator('#include-existing').is_checked())
            page.locator('#select-page').click()
            check('batch-selects-20', page.locator('.photo-select:checked').count() == 20)
            check('batch-selects-only-unprocessed', page.evaluate('''async () => {
              const data = await fetch('/api/ai/photos?limit=60', { credentials: 'same-origin' }).then(r => r.json());
              const expected = data.items.filter(photo => !photo.ai_status).slice(0, 20).map(photo => photo.id);
              const selected = new Set([...document.querySelectorAll('.photo-select:checked')].map(item => item.value));
              return expected.length === 20 && expected.every(id => selected.has(id));
            }'''))
            check('batch-count-visible', page.locator('#analyze-selected').inner_text() == '分析所选（20/20）')
            page.evaluate('''() => {
              [...document.querySelectorAll('.photo-select')].find(item => !item.checked).click();
            }''')
            check('manual-selection-capped-at-20', page.locator('.photo-select:checked').count() == 20)
            page.evaluate("document.getElementById('notice').textContent = ''")
            page.screenshot(path=str(OUT / 'admin-desktop.png'), full_page=True)
            report['screenshots'].append('admin-desktop.png')
            page.goto(url + '/admin/manage', wait_until='domcontentloaded')
            editor = page.locator(f'.photo-card[data-photo-id="{first}"] .edit-content-btn')
            editor.wait_for(timeout=15000)
            editor.click()
            page.locator('#content-dialog[open]').wait_for(timeout=10000)
            check('manual-editor-has-ai-fields', page.locator('#content-description').input_value() != ''
                  and page.locator('#content-captions').input_value() != '')
            page.locator('#content-note-title').fill('统一编辑便签')
            page.locator('#content-description').fill('从手动整理页更新的场景描述')
            page.locator('#content-captions').fill('统一编辑后的短句一。\n统一编辑后的短句二。')
            page.locator('#content-enabled').check()
            page.screenshot(path=str(OUT / 'manage-content-editor.png'))
            report['screenshots'].append('manage-content-editor.png')
            page.locator('#content-save').click()
            page.locator('#content-dialog').wait_for(state='hidden', timeout=10000)
            reviewed = session.get(url + '/api/photos/' + first + '/content', timeout=10).json()
            check('manual-editor-updates-final-content', reviewed['content']['source'] == 'reviewed'
                  and reviewed['content']['description'] == '从手动整理页更新的场景描述'
                  and reviewed['photo']['note_title'] == '统一编辑便签')
            page.goto(url + '/?theme=style9', wait_until='domcontentloaded')
            page.locator('#main-photo').wait_for(timeout=15000)
            page.locator('#ai-photo-caption:visible').wait_for(timeout=15000)
            check('frame-available', page.locator('#main-photo').count() == 1)
            first_caption = page.locator('#ai-photo-caption').inner_text()
            page.wait_for_timeout(900)
            check('caption-stable-during-display', page.locator('#ai-photo-caption').inner_text() == first_caption)
            check('caption-over-photo', page.evaluate('''() => {
              const c = document.getElementById('ai-photo-caption').getBoundingClientRect();
              const p = document.getElementById('main-photo').getBoundingClientRect();
              return c.left >= p.left && c.right <= p.right && c.top >= p.top && c.bottom <= p.bottom;
            }'''))
            page.screenshot(path=str(OUT / 'frame-desktop.png'))
            report['screenshots'].append('frame-desktop.png')
            page.evaluate('window.fetchMainPhoto()')
            page.wait_for_timeout(450)
            check('caption-changes-on-repeat', page.locator('#ai-photo-caption').inner_text() != first_caption)
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_timeout(300)
            check('frame-mobile-no-horizontal-overflow', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            page.screenshot(path=str(OUT / 'frame-mobile.png'))
            report['screenshots'].append('frame-mobile.png')
            page.set_viewport_size({'width': 1365, 'height': 900})
            page.goto(url + '/?theme=default', wait_until='domcontentloaded')
            page.locator('#ai-photo-caption:visible').wait_for(timeout=15000)
            check('home-caption-visible', page.locator('#ai-photo-caption').is_visible())
            page.screenshot(path=str(OUT / 'home-desktop.png'))
            report['screenshots'].append('home-desktop.png')
            page.goto(url + '/?theme=style17', wait_until='domcontentloaded')
            page.locator('#main-img').wait_for(timeout=15000)
            page.locator('#ai-photo-caption:visible').wait_for(timeout=15000)
            check('sequence-caption-visible', page.locator('#ai-photo-caption').is_visible())
            page.screenshot(path=str(OUT / 'sequence-desktop.png'))
            report['screenshots'].append('sequence-desktop.png')
            legacy_resp = page.goto(url + '/?theme=style7&engine=legacy', wait_until='domcontentloaded')
            page.locator('#frame-root').wait_for(timeout=15000)
            check('style7-legacy-renders-react-shell',
                  page.locator('#frame-root').count() == 1
                  and (legacy_resp.headers.get('x-frame-engine') == 'react' if legacy_resp else True)
                  and page.locator('#frame-root').get_attribute('data-theme') == 'style7')
            page.screenshot(path=str(OUT / 'style7-legacy.png'))
            report['screenshots'].append('style7-legacy.png')
            mobile = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1)
            mobile_page = mobile.new_page()
            mobile_page.goto(url + '/login', wait_until='domcontentloaded')
            mobile_page.locator('#username').fill(USER)
            mobile_page.locator('#password').fill(PASSWORD)
            mobile_page.locator('#loginForm button[type="submit"]').click()
            mobile_page.wait_for_url(lambda value: '/login' not in value, timeout=15000)
            mobile_page.goto(url + '/admin/ai', wait_until='domcontentloaded')
            mobile_page.locator('.photo-card').first.wait_for(timeout=15000)
            check('admin-mobile-no-horizontal-overflow', mobile_page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            mobile_page.evaluate("document.getElementById('notice').textContent = ''")
            mobile_page.screenshot(path=str(OUT / 'admin-mobile.png'), full_page=True)
            report['screenshots'].append('admin-mobile.png')
            mobile_page.goto(url + '/admin/manage', wait_until='domcontentloaded')
            mobile_editor = mobile_page.locator(f'.photo-card[data-photo-id="{first}"] .edit-content-btn')
            mobile_editor.wait_for(timeout=15000)
            mobile_editor.click()
            mobile_page.locator('#content-dialog[open]').wait_for(timeout=10000)
            check('manual-editor-mobile-no-horizontal-overflow', mobile_page.evaluate(
                'document.documentElement.scrollWidth <= innerWidth'
            ))
            mobile_page.screenshot(path=str(OUT / 'manage-content-editor-mobile.png'))
            report['screenshots'].append('manage-content-editor-mobile.png')
            browser.close()
        check('browser-playback-no-model-calls', len(ModelHandler.calls) == before_browser_calls)
        report['model_calls'] = ModelHandler.calls
        report['ok'] = True
    except Exception as exc:
        report['error'] = repr(exc)
        report['model_calls'] = ModelHandler.calls
        raise
    finally:
        report['secret_excluded'] = 'e2e-go-key' not in json.dumps(report) and 'e2e-deepseek-key' not in json.dumps(report)
        (OUT / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
        model.shutdown()
    print(OUT / 'result.json')
    print('PASS' if report['ok'] else 'FAIL')


if __name__ == '__main__':
    main()
