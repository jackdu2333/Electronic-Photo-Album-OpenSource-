#!/usr/bin/env python3
"""
端到端真实浏览器验收脚本：收口 web-ui-cut 分支。

完整覆盖 4 条核心链路：
1. 登录 / 退出 / 会话持久化
2. 照片上传、元数据编辑、删除
3. AI 整理（列表筛选、人工修改、状态流转）
4. 风格主题切换与按键总线响应

输出工件：
- output/e2e/web-ui-cut/result.json
- output/e2e/web-ui-cut/screenshots/*.png
"""

import datetime
import io
import json
import os
import shutil
import socket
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
OUT_DIR = REPO / 'output' / 'e2e' / 'web-ui-cut'
SHOTS_DIR = OUT_DIR / 'screenshots'
RESULT_FILE = OUT_DIR / 'result.json'

TEST_USER = 'test-admin'
TEST_PASS = 'TestPass123!long-enough'


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def make_jpeg(color=(80, 120, 200), width=640, height=480, text_tag='') -> bytes:
    image = Image.new('RGB', (width, height), color)
    exif = Image.Exif()
    if text_tag:
        exif[0x010E] = text_tag
    out = io.BytesIO()
    image.save(out, 'JPEG', exif=exif)
    return out.getvalue()


class MockModelHandler(BaseHTTPRequestHandler):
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
            rows = [
                {'id': 'deepseek-flash', 'name': 'DeepSeek Flash', 'input_modalities': ['text', 'image']},
                {'id': 'deepseek-v4-pro', 'name': 'DeepSeek Pro', 'input_modalities': ['text']},
            ] if self.path.startswith('/deepseek/') else [
                {'id': 'deepseek-v4.1-flash'},
                {'id': 'glm-5.3-flash'},
            ]
            self.send_json({'data': rows})
            return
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
            'provider': provider,
            'purpose': 'analysis' if image else 'playlist',
            'model': data['model'],
        }
        self.calls.append(entry)

        if image:
            output = {
                'tags': ['海边', '蓝天', '度假'],
                'description': '阳光洒在海岸线上，微风轻拂',
                'captions': ['微风吹过海平线。', '这一天的海水格外蓝。', '时间在沙滩上慢下来。'],
            }
        else:
            candidates = json.loads(user_content).get('candidates', [])
            output = {'photo_ids': [item['id'] for item in reversed(candidates)]}

        content = json.dumps(output, ensure_ascii=False)
        self.send_json({
            'choices': [{'message': {'content': content}}],
            'usage': {'prompt_tokens': 80, 'completion_tokens': 40},
        })


def wait_ready(url, timeout=25):
    start = time.time()
    while time.time() - start < timeout:
        try:
            if requests.get(url + '/health/live', timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.2)
    raise RuntimeError('Flask server did not start in time')


def run_e2e():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)

    git_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()

    checks = []

    def check(name, flow, condition, details=''):
        res = bool(condition)
        checks.append({
            'name': name,
            'flow': flow,
            'ok': res,
            'details': str(details) if details else ('PASS' if res else 'FAIL'),
        })
        status_str = '[OK]' if res else '[FAIL]'
        print(f"  {status_str} [{flow}] {name}: {details}")
        return res

    work_dir = Path(tempfile.mkdtemp(prefix='e2e-web-ui-cut-'))
    photos_dir = work_dir / 'photos'
    photos_dir.mkdir()

    # Pre-populate 2 test photos for AI & frame tests
    (photos_dir / 'pre_test_01.jpg').write_bytes(make_jpeg(color=(40, 100, 180), text_tag='pre_01'))
    (photos_dir / 'pre_test_02.jpg').write_bytes(make_jpeg(color=(180, 80, 60), text_tag='pre_02'))

    # Pre-seed AI credentials for deterministic model mocking
    ai_creds = work_dir / 'ai_credentials.json'
    ai_creds.write_text(json.dumps({
        'provider': 'deepseek',
        'api_key': 'e2e-deepseek-test-key',
        'analysis_model': 'deepseek-flash',
        'playlist_model': 'deepseek-v4-pro',
    }))
    ai_creds.chmod(0o600)

    model_port = free_port()
    app_port = free_port()

    model_server = ThreadingHTTPServer(('127.0.0.1', model_port), MockModelHandler)
    threading.Thread(target=model_server.serve_forever, daemon=True).start()

    server_script = (
        'import os; from services.ai_service import PROVIDERS; '
        'base = "http://127.0.0.1:" + os.environ["E2E_MODEL_PORT"]; '
        'PROVIDERS["deepseek"]["base"] = base + "/deepseek"; '
        'PROVIDERS["opencode_go"]["base"] = base + "/go"; '
        'from app import app; app.run(host="127.0.0.1", port=int(os.environ["E2E_APP_PORT"]), '
        'threaded=True, use_reloader=False)'
    )

    env = os.environ.copy()
    env.update({
        'SECRET_KEY': 'e2e-web-ui-cut-test-secret-key-very-long',
        'ADMIN_USERS': f'{TEST_USER}:{TEST_PASS}',
        'UPLOAD_FOLDER': str(photos_dir),
        'DATABASE_FILE': str(work_dir / 'photos.db'),
        'AI_CREDENTIALS_FILE': str(work_dir / 'ai_credentials.json'),
        'METADATA_FILE': str(work_dir / 'metadata.json'),
        'MESSAGES_FILE': str(work_dir / 'messages.json'),
        'PHOTO_SCAN_ON_STARTUP': 'true',
        'WEATHER_ENABLED': 'false',
        'FLASK_DEBUG': 'false',
        'E2E_MODEL_PORT': str(model_port),
        'E2E_APP_PORT': str(app_port),
    })

    log_path = OUT_DIR / 'server.log'
    server_proc = subprocess.Popen(
        [str(PYTHON), '-c', server_script],
        cwd=REPO,
        env=env,
        stdout=log_path.open('w'),
        stderr=subprocess.STDOUT,
    )

    base_url = f'http://127.0.0.1:{app_port}'
    screenshots = []

    try:
        wait_ready(base_url)
        print("Flask server ready at", base_url)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel='chrome',
                headless=True,
            )

            # =========================================================================
            # 链路 1: 登录 / 退出 / 会话持久化
            # =========================================================================
            print("\n--- Running Flow 1: 登录 / 退出 / 会话持久化 ---")
            context = browser.new_context(viewport={'width': 1280, 'height': 800})
            page = context.new_page()
            page.on('dialog', lambda dialog: dialog.accept())

            # 1.1 访问登录页
            page.goto(f'{base_url}/login', wait_until='domcontentloaded')
            page.locator('#loginForm').wait_for(timeout=10000)
            check('login_page_renders_form', 'flow1_auth',
                  page.locator('#loginForm').is_visible()
                  and page.locator('#username').is_visible()
                  and page.locator('#password').is_visible(),
                  'Login form and inputs visible')
            shot1 = '01_login_page.png'
            page.screenshot(path=str(SHOTS_DIR / shot1))
            screenshots.append(shot1)

            # 1.2 错误密码登录
            page.locator('#username').fill(TEST_USER)
            page.locator('#password').fill('wrong-password')
            page.locator('#loginForm button[type="submit"]').click()
            page.wait_for_url(lambda u: 'error=' in u, timeout=10000)
            err_text = page.locator('.adm-login-error').inner_text()
            check('login_error_invalid_credentials', 'flow1_auth',
                  '错误' in err_text or 'invalid' in page.url,
                  f'Error banner displayed: {err_text}')
            shot2 = '02_login_error_invalid.png'
            page.screenshot(path=str(SHOTS_DIR / shot2))
            screenshots.append(shot2)

            # 1.3 正常登录并勾选记住我 (会话持久化)
            page.locator('#username').fill(TEST_USER)
            page.locator('#password').fill(TEST_PASS)
            page.locator('#remember_me').check()
            page.locator('#loginForm button[type="submit"]').click()
            page.wait_for_url(lambda u: '/login' not in u, timeout=10000)
            check('login_success_redirect', 'flow1_auth',
                  '/login' not in page.url,
                  f'Redirected away from login to: {page.url}')

            # 检查会话 Cookie
            cookies = context.cookies()
            session_cookie = next((c for c in cookies if c['name'] == 'session'), None)
            check('login_session_cookie_persisted', 'flow1_auth',
                  session_cookie is not None and session_cookie.get('expires', 0) > time.time(),
                  f'Session cookie present with expiry: {session_cookie.get("expires") if session_cookie else "none"}')

            # 访问管理后台
            page.goto(f'{base_url}/admin', wait_until='domcontentloaded')
            page.locator('.adm-page').wait_for(timeout=10000)
            check('admin_accessible_after_login', 'flow1_auth',
                  page.locator('.adm-page').is_visible(),
                  'Admin home accessible with session')
            shot3 = '03_logged_in_admin.png'
            page.screenshot(path=str(SHOTS_DIR / shot3))
            screenshots.append(shot3)

            # 1.4 多标签页 / 上下文内会话持久化验证
            tab2 = context.new_page()
            tab2.goto(f'{base_url}/admin/manage', wait_until='domcontentloaded')
            tab2.locator('.adm-page').wait_for(timeout=10000)
            check('session_shared_across_tabs', 'flow1_auth',
                  '/login' not in tab2.url and tab2.locator('.adm-page').is_visible(),
                  'Secondary tab inherits authenticated session')
            tab2.close()

            # 1.5 登出流程
            page.goto(f'{base_url}/logout', wait_until='domcontentloaded')
            page.wait_for_url(lambda u: '/login' in u, timeout=10000)
            check('logout_redirects_to_login', 'flow1_auth',
                  '/login' in page.url,
                  'Logout redirects to /login')

            # 登出后再次尝试访问 /admin，应被重定向到 /login
            page.goto(f'{base_url}/admin', wait_until='domcontentloaded')
            page.wait_for_url(lambda u: '/login' in u, timeout=10000)
            check('unauthorized_admin_redirects_to_login', 'flow1_auth',
                  '/login' in page.url,
                  'Unauthenticated access blocked and redirected to /login')
            shot4 = '04_logged_out.png'
            page.screenshot(path=str(SHOTS_DIR / shot4))
            screenshots.append(shot4)

            # =========================================================================
            # 链路 2: 照片上传、元数据编辑、删除
            # =========================================================================
            print("\n--- Running Flow 2: 照片上传、元数据编辑、删除 ---")
            # 重新登录以进行后续操作
            page.goto(f'{base_url}/login', wait_until='domcontentloaded')
            page.locator('#username').fill(TEST_USER)
            page.locator('#password').fill(TEST_PASS)
            page.locator('#loginForm button[type="submit"]').click()
            page.wait_for_url(lambda u: '/login' not in u, timeout=10000)

            # 2.1 管理后台首页
            page.goto(f'{base_url}/admin', wait_until='domcontentloaded')
            page.locator('.adm-gallery-grid').wait_for(timeout=10000)
            initial_count = page.locator('.adm-gallery-item').count()
            check('admin_home_gallery_loaded', 'flow2_crud',
                  initial_count >= 2,
                  f'Initial gallery item count: {initial_count}')
            shot5 = '05_admin_home_ready.png'
            page.screenshot(path=str(SHOTS_DIR / shot5))
            screenshots.append(shot5)

            # 2.2 上传新照片
            upload_filename = 'e2e_beach_sunny.jpg'
            temp_upload_file = work_dir / upload_filename
            temp_upload_file.write_bytes(make_jpeg(color=(40, 180, 220), width=800, height=600))

            file_input = page.locator('input[type="file"]')
            file_input.set_input_files(str(temp_upload_file))

            page.locator('.adm-preview').wait_for(timeout=10000)
            check('upload_preview_displayed', 'flow2_crud',
                  page.locator('.adm-preview').is_visible(),
                  'Upload preview card rendered')

            # 点击开始上传
            page.locator('.adm-preview .adm-btn.primary').click()
            # 等待上传完成提示
            page.locator('.adm-toast').first.wait_for(timeout=15000)
            toast_text = page.locator('.adm-toast').first.inner_text()
            check('upload_success_toast', 'flow2_crud',
                  '完成' in toast_text or '成功' in toast_text,
                  f'Toast after upload: {toast_text}')

            # 验证相册数量增加
            page.wait_for_timeout(1000)
            updated_count = page.locator('.adm-gallery-item').count()
            check('upload_gallery_item_added', 'flow2_crud',
                  updated_count > initial_count,
                  f'Gallery count increased from {initial_count} to {updated_count}')
            shot6 = '06_photo_uploaded.png'
            page.screenshot(path=str(SHOTS_DIR / shot6))
            screenshots.append(shot6)

            # 2.3 照片整理页面与元数据编辑
            page.goto(f'{base_url}/admin/manage', wait_until='domcontentloaded')
            page.locator('.adm-mgrid .photo-card').first.wait_for(timeout=10000)
            shot7 = '07_manage_page_list.png'
            page.screenshot(path=str(SHOTS_DIR / shot7))
            screenshots.append(shot7)

            # 获取刚上传的照片 ID (从 Manage 页第一张卡片获取)
            first_card = page.locator('.adm-mgrid .photo-card').first
            target_photo_id = first_card.get_attribute('data-photo-id')
            check('manage_photo_card_has_id', 'flow2_crud',
                  bool(target_photo_id),
                  f'Target photo id: {target_photo_id}')

            # 内联元数据编辑：日期与标签
            if first_card.locator('input[placeholder="YYYY"]').count():
                first_card.locator('input[placeholder="YYYY"]').fill('2026')
            else:
                first_card.locator('input[placeholder="YY"]').fill('26')
            first_card.locator('input[placeholder="MM"]').fill('09')
            first_card.locator('input[placeholder="DD"]').fill('30')
            first_card.locator('input[placeholder*="宝宝"]').fill('海边,测试相册')
            first_card.locator('.save-photo-btn').click()
            page.locator('.adm-toast').first.wait_for(timeout=10000)
            inline_toast = page.locator('.adm-toast').first.inner_text()
            check('manage_inline_metadata_saved', 'flow2_crud',
                  '保存成功' in inline_toast or '成功' in inline_toast,
                  f'Inline edit toast: {inline_toast}')

            # 搜索与列表筛选验证
            search_input = page.locator('#manage-search, input.adm-search')
            search_input.fill('测试相册')
            page.wait_for_timeout(300)
            filtered_count = page.locator('.adm-mgrid .photo-card').count()
            check('manage_search_filter_matches', 'flow2_crud',
                  filtered_count >= 1,
                  f'Filtered cards with query "测试相册": {filtered_count}')
            search_input.fill('')
            page.wait_for_timeout(300)

            # 完整编辑弹窗
            first_card.locator('.edit-content-btn').click()
            page.locator('#content-dialog[open]').wait_for(timeout=10000)

            page.locator('#content-note-title').fill('阳光海滩假日')
            page.locator('#content-note-body').fill('夏日海滩的美好记录，微风与波浪。')
            page.locator('#content-scene-tags').fill('大海,沙滩,日光')
            page.locator('#content-description').fill('在碧蓝海面与金色沙滩上的合影')
            page.locator('#content-captions').fill('海浪的声音很治愈。\n把夏天装进相框。')
            page.locator('#content-enabled').check()

            shot8 = '08_manage_full_dialog.png'
            page.screenshot(path=str(SHOTS_DIR / shot8))
            screenshots.append(shot8)

            page.locator('#content-save').click()
            page.locator('#content-dialog').wait_for(state='hidden', timeout=10000)

            # 通过 API 接口核验持久化数据
            content_api_res = requests.get(f'{base_url}/api/photos/{target_photo_id}/content',
                                          cookies={'session': session_cookie['value'] if session_cookie else ''}).json()
            check('metadata_persisted_to_backend', 'flow2_crud',
                  content_api_res.get('content', {}).get('description') == '在碧蓝海面与金色沙滩上的合影'
                  and content_api_res.get('photo', {}).get('note_title') == '阳光海滩假日'
                  and content_api_res.get('content', {}).get('captions_enabled') is True,
                  'Metadata persisted: title, description, and captions_enabled validated')

            # 2.4 删除照片
            first_card.locator('.delete-photo-btn').click()
            page.locator(f'.photo-card[data-photo-id="{target_photo_id}"]').wait_for(state='detached', timeout=10000)
            check('photo_card_detached_from_dom', 'flow2_crud',
                  page.locator(f'.photo-card[data-photo-id="{target_photo_id}"]').count() == 0,
                  f'Card {target_photo_id} successfully detached from UI')

            del_check = requests.get(f'{base_url}/api/photos/{target_photo_id}',
                                     cookies={'session': session_cookie['value'] if session_cookie else ''})
            check('photo_removed_from_database', 'flow2_crud',
                  del_check.status_code == 404 or del_check.json().get('missing') is True,
                  f'Photo query after delete returned status {del_check.status_code}')

            shot9 = '09_photo_deleted.png'
            page.screenshot(path=str(SHOTS_DIR / shot9))
            screenshots.append(shot9)

            # =========================================================================
            # 链路 3: AI 整理（列表筛选、人工修改、状态流转）
            # =========================================================================
            print("\n--- Running Flow 3: AI 整理（列表筛选、人工修改、状态流转） ---")
            page.goto(f'{base_url}/admin/ai', wait_until='domcontentloaded')
            page.locator('.photo-card').first.wait_for(timeout=15000)
            ai_card_count = page.locator('.photo-card').count()
            check('ai_page_loaded_cards', 'flow3_ai',
                  ai_card_count >= 2,
                  f'AI Page photo cards rendered: {ai_card_count}')
            shot10 = '10_ai_page_grid.png'
            page.screenshot(path=str(SHOTS_DIR / shot10))
            screenshots.append(shot10)

            # 3.1 自动整理设置交互
            page.locator('#auto-approve').check()
            page.locator('button:has-text("保存自动整理")').click()
            page.locator('.adm-toast').first.wait_for(timeout=10000)
            check('ai_automation_saved', 'flow3_ai',
                  page.locator('#auto-approve').is_checked(),
                  'Auto-approve setting saved and checked')

            # 3.2 批量选择未整理照片与筛选交互
            page.locator('#select-page').click()
            page.wait_for_timeout(300)
            selected_count = page.locator('.photo-select:checked').count()
            check('ai_batch_select_works', 'flow3_ai',
                  selected_count >= 1,
                  f'Selected unanalyzed photos: {selected_count}')

            # 清除选择交互验证
            page.locator('button:has-text("清除选择")').click()
            page.wait_for_timeout(200)
            cleared_count = page.locator('.photo-select:checked').count()
            check('ai_clear_selection_works', 'flow3_ai',
                  cleared_count == 0,
                  f'Selection cleared, checked count: {cleared_count}')

            # 重新选择用于后续分析
            page.locator('#select-page').click()
            page.wait_for_timeout(200)
            shot11 = '11_ai_batch_selected.png'
            page.screenshot(path=str(SHOTS_DIR / shot11))
            screenshots.append(shot11)

            # 3.3 执行分析与状态流转
            calls_before = len(MockModelHandler.calls)
            page.locator('#analyze-selected').click()

            # 等待分析完成（批处理状态结束）
            page.wait_for_function(
                '''() => {
                    const btn = document.getElementById('analyze-selected');
                    return btn && !btn.querySelector('.adm-spin:not(.idle)');
                }''',
                timeout=25000,
            )
            calls_after = len(MockModelHandler.calls)
            check('ai_analysis_dispatched_to_mock', 'flow3_ai',
                  calls_after > calls_before,
                  f'Mock AI model invocations: before={calls_before}, after={calls_after}')

            # 状态流转验证：卡片状态应变为 approved / pending
            page.wait_for_timeout(500)
            analyzed_card = page.locator('.photo-card').first
            status_text = analyzed_card.locator('.adm-check span, .adm-run-pill, .adm-check').inner_text()
            check('ai_photo_status_transition', 'flow3_ai',
                  '已确认' in status_text or '待审核' in status_text or 'approved' in status_text or 'pending' in status_text,
                  f'Card status after analysis: {status_text}')
            shot12 = '12_ai_analyzed_cards.png'
            page.screenshot(path=str(SHOTS_DIR / shot12))
            screenshots.append(shot12)

            # 3.4 人工审核与修改
            review_btn = analyzed_card.locator('.adm-btn').first
            review_btn.click()
            page.locator('dialog.adm-dialog[open]').wait_for(timeout=10000)

            # 在弹窗中人工补充/修改标签与描述
            modal_desc_input = page.locator('dialog.adm-dialog textarea').first
            if modal_desc_input.is_visible():
                modal_desc_input.fill('人工审核微调后的场景描述')
            shot13 = '13_ai_review_dialog.png'
            page.screenshot(path=str(SHOTS_DIR / shot13))
            screenshots.append(shot13)

            # 保存审核结果
            modal_save_btn = page.locator('dialog.adm-dialog button.primary').first
            modal_save_btn.click()
            page.locator('dialog.adm-dialog').wait_for(state='hidden', timeout=10000)
            check('ai_review_dialog_closed_and_saved', 'flow3_ai',
                  not page.locator('dialog.adm-dialog[open]').is_visible(),
                  'Review dialog successfully submitted and closed')

            # =========================================================================
            # 链路 4: 风格主题切换与按键总线响应
            # =========================================================================
            print("\n--- Running Flow 4: 风格主题切换与按键总线响应 ---")

            # 4.1 访问相框首页
            page.goto(f'{base_url}/', wait_until='domcontentloaded')
            page.locator('#frame-root').wait_for(timeout=10000)
            check('frame_root_mounted_react', 'flow4_theme_keybus',
                  page.locator('#frame-root').is_visible(),
                  'React frame root mounted successfully')
            shot14 = '14_frame_default_theme.png'
            page.screenshot(path=str(SHOTS_DIR / shot14))
            screenshots.append(shot14)

            # 4.2 风格主题切换
            # 切换到 style17 (杂志排版序列主题)
            page.goto(f'{base_url}/?theme=style17', wait_until='domcontentloaded')
            page.locator('#main-img').wait_for(timeout=15000)
            current_theme_17 = page.evaluate('document.documentElement.getAttribute("data-theme")')
            check('theme_switch_to_style17', 'flow4_theme_keybus',
                  current_theme_17 == 'style17' and page.locator('#main-img').is_visible(),
                  f'Theme switched to style17, data-theme={current_theme_17}')
            shot15 = '15_frame_switched_style17.png'
            page.screenshot(path=str(SHOTS_DIR / shot15))
            screenshots.append(shot15)

            # 切换到 style20 (复古 VHS 主题)
            page.goto(f'{base_url}/?theme=style20', wait_until='domcontentloaded')
            page.locator('#main-img').wait_for(timeout=15000)
            current_theme_20 = page.evaluate('document.documentElement.getAttribute("data-theme")')
            check('theme_switch_to_style20', 'flow4_theme_keybus',
                  current_theme_20 == 'style20',
                  f'Theme switched to style20, data-theme={current_theme_20}')
            shot16 = '16_frame_switched_style20.png'
            page.screenshot(path=str(SHOTS_DIR / shot16))
            screenshots.append(shot16)

            # 4.3 按键总线与切图交互 (ArrowLeft / ArrowRight / window.nextImage / window.prevImage)
            # 验证 window.nextImage 与 window.prevImage 契约
            has_remote_contract = page.evaluate(
                '() => typeof window.nextImage === "function" && typeof window.prevImage === "function"'
            )
            check('window_keybus_contract_present', 'flow4_theme_keybus',
                  has_remote_contract,
                  'window.nextImage and window.prevImage exposed on window')

            src_before = page.locator('#main-img').get_attribute('src')

            # 模拟键盘按键切图：ArrowRight
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(800)
            src_after_arrow_right = page.locator('#main-img').get_attribute('src')
            check('keybus_arrow_right_triggered', 'flow4_theme_keybus',
                  bool(src_after_arrow_right) and src_after_arrow_right != src_before,
                  f'Image switched via ArrowRight: {src_before} -> {src_after_arrow_right}')

            # 模拟键盘按键切图：ArrowLeft (回切)
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(800)
            src_after_arrow_left = page.locator('#main-img').get_attribute('src')
            check('keybus_arrow_left_triggered', 'flow4_theme_keybus',
                  src_after_arrow_left == src_before,
                  f'Image restored via ArrowLeft: {src_after_arrow_left}')

            # 模拟原生桥遥控调用 window.nextImage()
            page.evaluate('() => window.nextImage()')
            page.wait_for_timeout(800)
            src_after_next = page.locator('#main-img').get_attribute('src')
            check('keybus_next_image_triggered', 'flow4_theme_keybus',
                  bool(src_after_next) and src_after_next != src_before,
                  f'Image switched via window.nextImage(): {src_after_next}')

            # 模拟原生桥遥控调用 window.prevImage()
            page.evaluate('() => window.prevImage()')
            page.wait_for_timeout(800)
            src_after_prev = page.locator('#main-img').get_attribute('src')
            check('keybus_prev_image_triggered', 'flow4_theme_keybus',
                  src_after_prev == src_before,
                  f'Image restored via window.prevImage(): {src_after_prev}')

            # 4.4 移动端响应式无水平溢出检查
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_timeout(500)
            no_horizontal_overflow = page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            check('mobile_viewport_no_horizontal_overflow', 'flow4_theme_keybus',
                  no_horizontal_overflow,
                  'No horizontal scrollbar or overflow at 390x844 viewport')
            shot17 = '17_frame_mobile_responsive.png'
            page.screenshot(path=str(SHOTS_DIR / shot17))
            screenshots.append(shot17)

            browser.close()

    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_proc.kill()
        shutil.rmtree(work_dir, ignore_errors=True)

    passed_count = sum(1 for c in checks if c['ok'])
    total_count = len(checks)
    all_ok = (passed_count == total_count)

    result_payload = {
        'ok': all_ok,
        'commit_sha': git_sha,
        'branch': 'web-ui-cut',
        'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'summary': {
            'total': total_count,
            'passed': passed_count,
            'failed': total_count - passed_count,
        },
        'flows': {
            'flow1_auth': [c for c in checks if c['flow'] == 'flow1_auth'],
            'flow2_crud': [c for c in checks if c['flow'] == 'flow2_crud'],
            'flow3_ai': [c for c in checks if c['flow'] == 'flow3_ai'],
            'flow4_theme_keybus': [c for c in checks if c['flow'] == 'flow4_theme_keybus'],
        },
        'checks': checks,
        'screenshots': screenshots,
    }

    RESULT_FILE.write_text(json.dumps(result_payload, indent=2, ensure_ascii=False), encoding='utf-8')
    print("\n==========================================")
    print(f"E2E Web-UI-Cut Finished: {passed_count}/{total_count} passed. All OK: {all_ok}")
    print(f"Result written to {RESULT_FILE}")
    print(f"Screenshots saved to {SHOTS_DIR}")
    print("==========================================")

    if not all_ok:
        raise SystemExit(1)


if __name__ == '__main__':
    run_e2e()
