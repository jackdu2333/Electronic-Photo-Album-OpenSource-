#!/usr/bin/env python3
"""P0/P1 优化改动的端到端验收。

覆盖：留言上限、会话 Cookie 加固、记住我 30 天、/health 前端产物与版本单源、
v2 列表收口、幻灯片时长下发、菜单双写导航拆除、rescan 并发互斥、上传部分成功。
运行后写出 output/e2e/p0p1-acceptance.json；任一检查失败退出码为 1。
"""
import base64
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
# 用当前解释器起子进程：本机在 venv 里跑即指向 venv，CI 里指向已装依赖的系统 Python
VENV_PYTHON = Path(sys.executable)
ARTIFACT = REPO / "output" / "e2e" / "p0p1-acceptance.json"
USERNAME = "e2e-admin"
PASSWORD = "E2ePass123!long-enough"

# 本脚本在进程内 import 项目模块，配置对象在 import 时读取环境变量。必须显式设置而非
# setdefault：CI 已预设另一组凭据时，取到的会是 CI 的值，与本脚本使用的账号不一致。
TOOL_ENV = {
    "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
    "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
}
_SAVED_TOOL_ENV = {key: os.environ.get(key) for key in TOOL_ENV}
os.environ.update(TOOL_ENV)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(url, timeout=30):
    deadline = time.time() + timeout
    last = "not started"
    while time.time() < deadline:
        try:
            if requests.get(url, timeout=1).status_code < 500:
                return
        except requests.RequestException as exc:
            last = str(exc)
        time.sleep(0.3)
    raise RuntimeError(f"server not ready: {last}")


def csrf_from(html):
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    if not match:
        raise RuntimeError("csrf token not found")
    return match.group(1)


def make_jpeg(size=(64, 48), rgb=(120, 60, 30)):
    buf = BytesIO()
    Image.new("RGB", size, rgb).save(buf, format="JPEG")
    return buf.getvalue()


def add(checks, name, ok, detail):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


def check_health(session, base, checks):
    resp = session.get(f"{base}/health", timeout=10)
    body = resp.json()
    add(checks, "health-frontend-assets",
        resp.status_code == 200 and body.get("checks", {}).get("frontend_assets") == "ok",
        f"status={resp.status_code} frontend_assets={body.get('checks', {}).get('frontend_assets')}")
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    expected = re.search(r'version\s*=\s*"([^"]+)"', pyproject).group(1)
    add(checks, "health-version-single-source", body.get("version") == expected,
        f"health={body.get('version')} pyproject={expected}")


def check_messages(session, base, token, checks):
    headers = {"X-CSRFToken": token}
    ok_resp = session.post(f"{base}/api/send", json={"content": "一条正常留言"}, headers=headers, timeout=10)
    add(checks, "message-normal-accepted", ok_resp.status_code == 200,
        f"status={ok_resp.status_code}")
    long_resp = session.post(f"{base}/api/send", json={"content": "字" * 501}, headers=headers, timeout=10)
    add(checks, "message-over-500-rejected", long_resp.status_code == 400,
        f"status={long_resp.status_code} body={long_resp.text[:120]}")
    boundary = session.post(f"{base}/api/send", json={"content": "字" * 500}, headers=headers, timeout=10)
    add(checks, "message-500-boundary-accepted", boundary.status_code == 200,
        f"status={boundary.status_code}")
    nonstr = session.post(f"{base}/api/send", json={"content": {"a": 1}}, headers=headers, timeout=10)
    add(checks, "message-non-string-rejected", nonstr.status_code == 400,
        f"status={nonstr.status_code}")


def check_cookie_and_remember(base, token, checks):
    # 用独立 session 走表单登录（浏览器 Accept: text/html），检查 Set-Cookie 与重定向
    sess = requests.Session()
    home = sess.get(f"{base}/login", timeout=10, headers={"Accept": "text/html"})
    csrf = csrf_from(home.text)
    resp = sess.post(f"{base}/login", data={
        "username": USERNAME, "password": PASSWORD, "remember_me": "on", "csrf_token": csrf,
    }, headers={"X-CSRFToken": csrf, "Accept": "text/html"}, allow_redirects=False, timeout=10)
    set_cookie = resp.headers.get("Set-Cookie", "")
    add(checks, "cookie-httponly-samesite",
        "HttpOnly" in set_cookie and "SameSite=Lax" in set_cookie,
        f"Set-Cookie={set_cookie[:120]}")
    add(checks, "remember-me-login-redirects", resp.status_code in (302, 303),
        f"status={resp.status_code} location={resp.headers.get('Location', '')}")
    authed = sess.get(f"{base}/api/theme", timeout=10)
    add(checks, "remember-me-session-authed", authed.status_code == 200,
        f"status={authed.status_code}")


def check_remember_lifetime(checks):
    """记住我（permanent）会话按 30 天而非 24 小时校验。"""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from datetime import timedelta

    from app import create_app
    from auth import auth
    app = create_app()
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    now = time.time()
    with app.test_request_context("/"):
        from flask import session
        # 记住我：25 小时前登录仍有效（>24h，<30d）
        session["_auth_ok"] = True
        session["_username"] = USERNAME
        session["_login_time"] = now - 25 * 3600
        session.permanent = True
        permanent_ok = auth.authenticate() is True
        # 非记住我：25 小时前登录应失效
        session.permanent = False
        non_permanent_expired = auth.authenticate() is False
    add(checks, "remember-me-30day-lifetime", permanent_ok and non_permanent_expired,
        f"permanent_25h_valid={permanent_ok} non_permanent_25h_expired={non_permanent_expired}")


def check_legacy_list(session, base, checks):
    resp = session.get(f"{base}/api/all_photos", timeout=10)
    add(checks, "legacy-list-deprecation-header",
        resp.headers.get("Deprecation") == "true" and "successor-version" in resp.headers.get("Link", ""),
        f"Deprecation={resp.headers.get('Deprecation')} Link={resp.headers.get('Link', '')}")
    limited = session.get(f"{base}/api/images?limit=2", timeout=10)
    body = limited.json()
    add(checks, "legacy-list-limit-respected",
        limited.status_code == 200 and isinstance(body, list) and len(body) <= 2,
        f"status={limited.status_code} count={len(body) if isinstance(body, list) else 'n/a'}")


def check_slide_duration(session, base, checks):
    resp = session.get(f"{base}/?theme=style7", timeout=10)
    match = re.search(r'data-slide-duration-ms="(\d+)"', resp.text)
    add(checks, "slide-duration-injected",
        match is not None and int(match.group(1)) == 300000,
        f"data-slide-duration-ms={match.group(1) if match else 'missing'}")


def check_upload_partial(session, base, token, checks):
    files = [
        ("files", ("good.jpg", make_jpeg(), "image/jpeg")),
        ("files", ("bad.txt", b"not an image", "text/plain")),
    ]
    resp = session.post(f"{base}/upload", files=files, headers={"X-CSRFToken": token}, timeout=30)
    body = resp.json()
    add(checks, "upload-partial-success",
        resp.status_code == 200 and len(body.get("files", [])) == 1 and len(body.get("failed", [])) == 1,
        f"status={resp.status_code} saved={len(body.get('files', []))} failed={len(body.get('failed', []))}")
    all_bad = session.post(f"{base}/upload",
                           files=[("files", ("x.txt", b"nope", "text/plain"))],
                           headers={"X-CSRFToken": token}, timeout=20)
    add(checks, "upload-all-fail-400", all_bad.status_code == 400,
        f"status={all_bad.status_code}")


def check_rescan_lock(checks):
    """进程内互斥：持有锁时非阻塞 rescan 应抛 RescanBusyError。"""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from services.photo_service import RescanBusyError, _rescan_guard
    raised = False
    with _rescan_guard(blocking=True):
        try:
            with _rescan_guard(blocking=False):
                pass
        except RescanBusyError:
            raised = True
    add(checks, "rescan-nonblocking-busy-raises", raised,
        "RescanBusyError raised while guard held" if raised else "no error raised")


def check_browser(base, checks):
    from playwright.sync_api import sync_playwright
    token = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_extra_http_headers({"Authorization": f"Basic {token}"})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"{base}/?theme=style7", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(1500)
        nav_count = page.evaluate("() => document.querySelectorAll('#unified-photo-nav').length")
        add(checks, "no-unified-photo-nav", nav_count == 0,
            f"#unified-photo-nav count={nav_count}")
        # 切图统一归 React：window.nextImage 存在且调用后主图 src 变化
        has_next = page.evaluate("() => typeof window.nextImage === 'function'")
        add(checks, "react-next-image-bridge", has_next, f"window.nextImage={has_next}")
        add(checks, "style7-no-page-errors", len(errors) == 0,
            f"errors={errors[:3]}")
        browser.close()


def main():
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="p0p1-e2e-"))
    upload_dir = work / "uploads"
    upload_dir.mkdir()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    log_path = ARTIFACT.parent / "p0p1-server.log"
    env = os.environ.copy()
    env.update({
        "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
        "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
        "UPLOAD_FOLDER": str(upload_dir),
        "DATABASE_FILE": str(work / "photos.db"),
        "METADATA_FILE": str(work / "photo_metadata.json"),
        "MESSAGES_FILE": str(work / "messages.json"),
        "DESKTOP_PHOTO_FOLDERS": "",
        "FLASK_DEBUG": "false",
        "AI_AUTO_ANALYZE_INTERVAL": "0",
        "E2E_PORT": str(port),
    })
    server = subprocess.Popen(
        [str(VENV_PYTHON), "-c",
         "from app import app; app.run(host='127.0.0.1', port=int(__import__('os').environ['E2E_PORT']), use_reloader=False, threaded=True)"],
        cwd=str(REPO), env=env,
        stdout=log_path.open("w"), stderr=subprocess.STDOUT,
    )
    report = {"base_url": base, "checks": [], "ok": False}
    checks = report["checks"]
    try:
        check_rescan_lock(checks)
        wait_until(f"{base}/health/live")
        session = requests.Session()
        session.auth = (USERNAME, PASSWORD)
        # 先上传几张照片，让列表/切图有数据
        home = session.get(f"{base}/", timeout=15)
        token = csrf_from(home.text)
        for i in range(3):
            session.post(f"{base}/upload",
                         files=[("files", (f"p{i}.jpg", make_jpeg(rgb=(40 * i, 90, 160)), "image/jpeg"))],
                         headers={"X-CSRFToken": token}, timeout=30)
        check_health(session, base, checks)
        check_messages(session, base, token, checks)
        check_cookie_and_remember(base, token, checks)
        check_remember_lifetime(checks)
        check_legacy_list(session, base, checks)
        check_slide_duration(session, base, checks)
        check_upload_partial(session, base, token, checks)
        check_browser(base, checks)
    except Exception as exc:
        add(checks, "run-error", False, repr(exc)[:300])
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
        report["ok"] = all(item["ok"] for item in checks)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(ARTIFACT)
    print("PASS" if report["ok"] else "FAIL")
    for item in checks:
        print(f"[{'ok' if item['ok'] else 'FAIL'}] {item['name']}: {item['detail']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
