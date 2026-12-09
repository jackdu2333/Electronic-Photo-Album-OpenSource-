#!/usr/bin/env python3
"""端到端回归验收：2026-09-29 评审 Block 项修复。

覆盖四类行为，运行后写出 output/e2e/fix-regression.json，失败退出码为 1：
1. style13 筛选竞态：旧请求在飞时切筛选，最终卡片必须属于新筛选（旧响应作废）。
2. style15/style21 键盘路径：Enter/Space 可打开编辑、切换照片；卡片具备 button 语义。
3. 虚构数据：无备注显示「暂无备注」而非编造文案；无拍摄日期显示 ---- 而非回填今天。
4. style21 天气关闭态：不显示 --°C 占位。
"""
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
VENV_PYTHON = REPO / "venv" / "bin" / "python"
ARTIFACT = REPO / "output" / "e2e" / "fix-regression.json"
USERNAME = "e2e-admin"
PASSWORD = "E2ePass123!long-enough"

# 编造便签的标志性片段，修复后不得再出现在页面里
FABRICATED_MEMO_SNIPPET = "镜头把日常抬升为展品"


def make_jpeg() -> bytes:
    script = (
        "import io,sys; from PIL import Image; buf=io.BytesIO(); "
        "Image.new('RGB',(32,24),(40,90,180)).save(buf, format='JPEG'); "
        "sys.stdout.buffer.write(buf.getvalue())"
    )
    return subprocess.check_output([str(VENV_PYTHON), "-c", script])


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(url: str, timeout: float = 25) -> None:
    deadline = time.time() + timeout
    last_error = "not started"
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=1)
            if response.status_code < 500:
                return
            last_error = f"status {response.status_code}"
        except requests.RequestException as exc:
            last_error = str(exc)
        time.sleep(0.3)
    raise RuntimeError(f"server did not become ready: {last_error}")


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    if not match:
        raise RuntimeError("csrf token not found")
    return match.group(1)


def add(checks, name, ok, detail):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


def prepare_photos(session, base) -> bool:
    """两张无日期照片：blue 带真实备注，red 无备注。"""
    home = session.get(f"{base}/", timeout=15)
    token = csrf_from(home.text)
    jpeg = make_jpeg()
    response = session.post(
        f"{base}/upload",
        files=[
            ("files", ("blue.jpg", jpeg, "image/jpeg")),
            ("files", ("red.jpg", jpeg, "image/jpeg")),
        ],
        headers={"X-CSRFToken": token},
        timeout=20,
    )
    saved = (response.json() or {}).get("files") or []
    if len(saved) != 2:
        print(f"[setup] upload failed: {response.status_code} {response.text[:200]}")
        return False
    blue, red = saved
    for filename, tags, note in ((blue, "e2e-blue", "蓝色真实备注"), (red, "e2e-red", "")):
        updated = session.post(
            f"{base}/api/update_photo",
            json={
                "filename": filename,
                "date": "",
                "tags": tags,
                "note_title": "",
                "note_body": note,
            },
            headers={"X-CSRFToken": token},
            timeout=10,
        )
        if updated.status_code != 200:
            print(f"[setup] update_photo {filename} failed: {updated.text[:200]}")
            return False
    return True


# 页面内 fetch 注入：tag=e2e-red 的画廊请求延迟 1200ms，制造「旧请求在飞」窗口。
# 注入在 React 之前执行，且只影响浏览器上下文，不阻塞测试线程。
FETCH_DELAY_SCRIPT = """
const originalFetch = window.fetch;
window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    const url = typeof args[0] === 'string' ? args[0] : (args[0] && args[0].url) || '';
    if (url.includes('/api/gallery') && url.includes('tag=e2e-red')) {
        await new Promise((resolve) => setTimeout(resolve, 1200));
    }
    return response;
};
"""


def check_filter_race(context, base, checks):
    """style13：红色筛选请求慢 1200ms，在飞时切到蓝色；最终只允许蓝色卡片。"""
    page = context.new_page()
    page.add_init_script(FETCH_DELAY_SCRIPT)
    try:
        page.goto(f"{base}/?theme=style13", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector('[data-filter="e2e-red"]', timeout=10000)
        # 红色请求发出后立即切蓝色：蓝色点击落在红色 1200ms 延迟窗口内
        page.click('[data-filter="e2e-red"]')
        page.click('[data-filter="e2e-blue"]')
        page.wait_for_timeout(2500)
        tags = page.eval_on_selector_all(
            ".photo-card .card-tag", "nodes => nodes.map(n => n.textContent.trim())"
        )
        active = page.eval_on_selector(
            ".filter-btn.active", "node => node.dataset.filter"
        )
        ok = active == "e2e-blue" and tags == ["e2e-blue"]
        add(checks, "style13-filter-race", ok,
            f"active={active} card_tags={tags} (期望仅 e2e-blue；若出现 e2e-red 说明旧响应写回)")
    finally:
        page.close()


def check_style15_keyboard(context, base, checks):
    """style15：Enter 打开编辑弹窗；背面只显示真实备注。"""
    page = context.new_page()
    try:
        page.goto(f"{base}/?theme=style15", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector(".polaroid", timeout=10000)
        role = page.eval_on_selector(".polaroid", "node => node.getAttribute('role')")
        page.focus(".polaroid")
        page.keyboard.press("Enter")
        try:
            page.wait_for_selector("#editor-modal.active", timeout=3000)
            modal_open = True
        except Exception:
            modal_open = False
        add(checks, "style15-enter-opens-editor", role == "button" and modal_open,
            f"role={role} modal_open={modal_open}")
        page.click("#editor-close-btn")
        bodies = page.eval_on_selector_all(
            ".polaroid-back p", "nodes => nodes.map(n => n.textContent.trim())"
        )
        ok = ("暂无备注" in bodies
              and "蓝色真实备注" in bodies
              and not any(FABRICATED_MEMO_SNIPPET in body for body in bodies))
        add(checks, "style15-real-notes-only", ok, f"back_notes={bodies}")
    finally:
        page.close()


def check_style20_placeholder(context, base, checks):
    """style20：两张照片都无日期，时间码必须是 ---- 占位，不得回填今天。"""
    page = context.new_page()
    try:
        page.goto(f"{base}/?theme=style20", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector("#tape-date", timeout=10000)
        page.wait_for_timeout(800)
        text = page.eval_on_selector("#tape-date", "node => node.textContent.trim()")
        ok = text == "PLAY ▸ ----"
        add(checks, "style20-no-date-placeholder", ok,
            f"tape_date={text!r} (期望 'PLAY ▸ ----'，回填今天会显示 SEP 29 2026)")
    finally:
        page.close()


def check_style21(context, base, checks):
    """style21：天气关闭无 --°C；磁贴 Enter 切换照片。"""
    page = context.new_page()
    try:
        page.goto(f"{base}/?theme=style21", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector("#photo-tile img[src*='/api/photos/']", timeout=10000)
        temp = page.eval_on_selector("#weather-temp", "node => node.textContent.trim()")
        desc = page.eval_on_selector("#weather-desc", "node => node.textContent.trim()")
        ok = temp == "" and "--" not in (temp + desc) and desc == "天气已关闭"
        add(checks, "style21-weather-off-clean", ok, f"temp={temp!r} desc={desc!r}")

        role = page.eval_on_selector("#photo-tile", "node => node.getAttribute('role')")
        src_before = page.eval_on_selector("#photo-tile img", "node => node.getAttribute('src')")
        page.focus("#photo-tile")
        page.keyboard.press("Enter")
        changed = False
        try:
            page.wait_for_function(
                "(src) => document.querySelector('#photo-tile img').getAttribute('src') !== src",
                arg=src_before,
                timeout=3000,
            )
            changed = True
        except Exception:
            pass
        add(checks, "style21-enter-next-photo", role == "button" and changed,
            f"role={role} src_before={src_before} changed={changed}")
    finally:
        page.close()


def check_legacy_fallback(context, base, checks):
    """?engine=legacy 参数被忽略，依然渲染 React 壳。"""
    page = context.new_page()
    try:
        response = page.goto(f"{base}/?theme=style15&engine=legacy", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector("#frame-root", timeout=10000)
        engine = response.headers.get("x-frame-engine") if response else ""
        theme = page.eval_on_selector("#frame-root", "node => node.getAttribute('data-theme')")
        ok = engine == "react" and theme == "style15"
        add(checks, "legacy-style15-react-shell", ok, f"engine={engine} theme={theme}")
    finally:
        page.close()

    page = context.new_page()
    try:
        response = page.goto(f"{base}/?theme=style20&engine=legacy", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector("#frame-root", timeout=10000)
        engine = response.headers.get("x-frame-engine") if response else ""
        theme = page.eval_on_selector("#frame-root", "node => node.getAttribute('data-theme')")
        ok = engine == "react" and theme == "style20"
        add(checks, "legacy-style20-react-shell", ok, f"engine={engine} theme={theme}")
    finally:
        page.close()


def main() -> int:
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="frame-fixreg-"))
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {
        **__import__("os").environ,
        "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
        "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
        "UPLOAD_FOLDER": str(work / "uploads"),
        "DATABASE_FILE": str(work / "photos.db"),
        "METADATA_FILE": str(work / "photo_metadata.json"),
        "MESSAGES_FILE": str(work / "messages.json"),
        "DESKTOP_PHOTO_FOLDERS": "",
        "FLASK_DEBUG": "false",
        "E2E_PORT": str(port),
    }
    (work / "uploads").mkdir()
    log_path = ARTIFACT.parent / "fix-regression-server.log"
    server = subprocess.Popen(
        [str(VENV_PYTHON), "-c",
         "from app import app; app.run(host='127.0.0.1', port=int(__import__('os').environ['E2E_PORT']), use_reloader=False, threaded=True)"],
        cwd=str(REPO),
        env=env,
        stdout=log_path.open("w"),
        stderr=subprocess.STDOUT,
    )
    report = {"base_url": base, "checks": [], "ok": False}
    try:
        wait_until(f"{base}/health/live")
        session = requests.Session()
        session.auth = (USERNAME, PASSWORD)
        if not prepare_photos(session, base):
            report["checks"].append({"name": "setup", "ok": False, "detail": "photo preparation failed"})
        else:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome", headless=True)
                token = __import__("base64").b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
                context = browser.new_context(
                    extra_http_headers={"Authorization": f"Basic {token}"},
                    viewport={"width": 1280, "height": 800},
                )
                check_filter_race(context, base, report["checks"])
                check_style15_keyboard(context, base, report["checks"])
                check_style20_placeholder(context, base, report["checks"])
                check_style21(context, base, report["checks"])
                check_legacy_fallback(context, base, report["checks"])
                browser.close()
        report["ok"] = all(item["ok"] for item in report["checks"])
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(ARTIFACT)
    print("PASS" if report["ok"] else "FAIL")
    for item in report["checks"]:
        mark = "ok" if item["ok"] else "FAIL"
        print(f"[{mark}] {item['name']}: {item['detail']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
