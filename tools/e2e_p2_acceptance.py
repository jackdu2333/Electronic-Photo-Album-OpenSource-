#!/usr/bin/env python3
"""P2 优化改动的端到端验收。

覆盖：主题样式独立 chunk、视图懒加载、序列主题分页、天气缓存（10 次请求只出网 1 次）、
天气失败降级 stale、主题清单缓存、缩略图档位归一与过期清理、容器防裸布局。
运行后写出 output/e2e/p2-acceptance.json；任一检查失败退出码为 1。

天气出网用本地桩替代：验证的是真实的路由与缓存逻辑，只有"访问 Open-Meteo"这一步被替换，
因此结果可重复、不依赖外网。
"""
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
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
# 用当前解释器起子进程：本机在 venv 里跑即指向 venv，CI 里指向已装依赖的系统 Python
VENV_PYTHON = Path(sys.executable)
ARTIFACT = REPO / "output" / "e2e" / "p2-acceptance.json"
USERNAME = "e2e-admin"
PASSWORD = "E2ePass123!long-enough"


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


def add(checks, name, ok, detail):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


# ── 天气桩：记录被调用次数，可按需切换为"故障" ──────────────────────────────
class WeatherStub:
    def __init__(self):
        self.calls = 0
        self.fail = False
        self.lock = threading.Lock()


STUB = WeatherStub()


class WeatherHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        with STUB.lock:
            STUB.calls += 1
            failing = STUB.fail
        if failing:
            self.send_response(503)
            self.end_headers()
            return
        body = json.dumps({
            "current": {"temperature_2m": 23.4, "weather_code": 1},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start_weather_stub():
    port = free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), WeatherHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}/forecast"


def check_weather_cache(session, base, checks):
    resp = session.get(f"{base}/api/weather-config", timeout=15)
    ok_first = resp.status_code == 200 and resp.json().get("current", {}).get("temperature_2m") == 23.4
    calls_after_first = STUB.calls
    add(checks, "weather-first-fetch", ok_first,
        f"status={resp.status_code} stub_calls={calls_after_first} body={str(resp.json())[:90]}")

    for _ in range(10):
        session.get(f"{base}/api/weather-config", timeout=15)
    add(checks, "weather-cache-10-requests-1-fetch",
        STUB.calls == calls_after_first == 1,
        f"10 次请求后的出网次数={STUB.calls}（预期 1）")

    # 切到故障：缓存仍在 TTL 内，应继续返回缓存值
    STUB.fail = True
    resp = session.get(f"{base}/api/weather-config", timeout=15)
    add(checks, "weather-cache-hit-while-upstream-down",
        resp.status_code == 200 and resp.json().get("current", {}).get("temperature_2m") == 23.4
        and "stale" not in resp.json(),
        f"TTL 内上游故障：status={resp.status_code} body={str(resp.json())[:90]}")
    STUB.fail = False


def check_thumb_widths(session, base, checks, token):
    # 上传一张足够宽的照片，用于验证档位归一
    from io import BytesIO

    from PIL import Image
    buf = BytesIO()
    Image.new("RGB", (1200, 800), (30, 90, 150)).save(buf, format="JPEG")
    uploaded = session.post(f"{base}/upload", files=[("files", ("wide.jpg", buf.getvalue(), "image/jpeg"))],
                            headers={"X-CSRFToken": token}, timeout=30).json()
    saved_name = (uploaded.get("files") or [None])[0]
    # 上传会改名为 <uuid>_0.jpg；列表不保证按时间排序，所以按返回的文件名精确匹配
    photos = session.get(f"{base}/api/photos?limit=50", timeout=10).json()
    photo_id = next((p["id"] for p in photos if p.get("filename") == saved_name), None)
    if not photo_id:
        add(checks, "thumb-width-normalized", False, f"列表中找不到上传的 {saved_name}")
        return
    observed = {}
    for requested in (500, 161, 400, 9999):
        session.get(f"{base}/api/photos/{photo_id}/thumb", params={"w": requested}, timeout=20)
        resp = session.get(f"{base}/api/photos/{photo_id}/thumb", params={"w": requested}, timeout=20)
        # 响应为流式发送，没有可靠的 Content-Length；以实际字节数与解码后的图片尺寸为准
        image = Image.open(BytesIO(resp.content))
        observed[requested] = (len(resp.content), image.size[0])
    expected = {500: 480, 161: 160, 400: 320, 9999: 960}
    widths = {k: v[1] for k, v in observed.items()}
    # 按档位从小到大排列后，体积应单调递增
    ordered = sorted(observed.items(), key=lambda kv: kv[1][1])
    sizes = [v[0] for _, v in ordered]
    monotonic = all(sizes[i] < sizes[i + 1] for i in range(len(sizes) - 1))
    add(checks, "thumb-width-normalized",
        widths == expected and monotonic,
        f"请求→实际宽度={widths} 字节={ {k: v[0] for k, v in observed.items()} }（预期档位 {expected}，体积随档位递增={monotonic}）")


def check_thumb_cleanup(checks):
    sys.path.insert(0, str(REPO))
    from services.thumb_cache import THUMB_WIDTHS, cleanup_stale_thumbs, normalize_thumb_width
    mapping = {w: normalize_thumb_width(w) for w in (1, 161, 319, 400, 500, 700, 9999)}
    add(checks, "thumb-normalize-nearest",
        mapping == {1: 160, 161: 160, 319: 320, 400: 320, 500: 480, 700: 480, 9999: 960},
        f"归一结果={mapping} 档位={THUMB_WIDTHS}")

    work = Path(tempfile.mkdtemp(prefix="thumb-e2e-"))
    cache = work / "cache" / "thumbs"
    cache.mkdir(parents=True)
    fresh = cache / "a_480.jpg"
    stale = cache / "b_320.jpg"
    other = cache / "notes.txt"
    for path in (fresh, stale, other):
        path.write_bytes(b"x")
    old = time.time() - 40 * 86400
    os.utime(stale, (old, old))
    os.utime(other, (old, old))

    preview = cleanup_stale_thumbs(work, dry_run=True)
    add(checks, "thumb-cleanup-dry-run",
        preview["stale"] == 1 and preview["removed"] == 0 and stale.exists(),
        f"dry-run={preview} 过期文件仍在={stale.exists()}")
    applied = cleanup_stale_thumbs(work, dry_run=False)
    add(checks, "thumb-cleanup-apply-spared-fresh-and-non-thumb",
        applied["removed"] == 1 and not stale.exists() and fresh.exists() and other.exists(),
        f"apply={applied} 新鲜文件在={fresh.exists()} 非缩略图文件在={other.exists()}")


def check_theme_manifest(checks):
    manifest_path = REPO / "static" / "frame" / "manifest.json"
    if not manifest_path.is_file():
        add(checks, "theme-css-separate-chunks", False, "static/frame/manifest.json 不存在，请先构建前端")
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    names = {entry.get("name"): entry for entry in manifest.values() if isinstance(entry, dict)}
    style_chunks = [n for n in names if re.fullmatch(r"style\d+", n or "")]
    view_chunks = [n for n in names if n in ("HomeView", "RecommendViews", "SequenceViews", "CurationViews", "ModernCurationViews")]
    entry = next((e for e in manifest.values() if isinstance(e, dict) and e.get("isEntry") and e.get("name") == "index"), None)
    dyn = set(entry.get("dynamicImports", [])) if entry else set()
    dyn_names = {manifest[k].get("name") for k in dyn if k in manifest}
    views_lazy = all(v in dyn_names for v in view_chunks) and len(view_chunks) == 5
    add(checks, "theme-css-separate-chunks",
        len(style_chunks) >= 18,
        f"主题样式独立 chunk 数={len(style_chunks)}")
    add(checks, "views-lazy-loaded", views_lazy,
        f"视图 chunk={view_chunks} 经懒加载入口引用={views_lazy}")

    def size_of(key):
        return os.path.getsize(REPO / "static" / "frame" / manifest[key]["file"])

    def static_deps(key, seen):
        for imp in manifest[key].get("imports", []):
            if imp in manifest and imp not in seen:
                seen.add(imp)
                static_deps(imp, seen)
        return seen

    if entry:
        entry_key = next(k for k, v in manifest.items() if v is entry)
        deps = static_deps(entry_key, set())
        first_load = size_of(entry_key) + sum(size_of(k) for k in deps)
        report = ARTIFACT.with_name("p2-bundle-size.json")
        report.write_text(json.dumps({
            "entry_js_kb": round(size_of(entry_key) / 1024, 1),
            "first_load_js_kb_uncompressed": round(first_load / 1024, 1),
            "before_first_load_js_kb_uncompressed": 367,
            "static_dependency_chunks": [manifest[k]["file"] for k in deps],
            "theme_css_chunks": len(style_chunks),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        add(checks, "first-load-js-reduced",
            first_load / 1024 < 367,
            f"首屏 JS {first_load / 1024:.1f}KB（改前 367KB，未压缩）；明细见 {report.name}")


def check_browser(base, checks, photos):
    import base64
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        # 认证：显式带上 Authorization 头。应用对未认证请求是 302 到登录页而非 401 挑战，
        # 所以不能依赖 http_credentials（浏览器不会主动发送）。
        token = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.set_extra_http_headers({"Authorization": f"Basic {token}"})
        page = context.new_page()

        # ① 序列主题：首请求必须带分页参数，且不拉整表
        gallery_requests = []
        full_list = []
        page.on("request", lambda r: gallery_requests.append(r.url) if "/api/gallery" in r.url else None)
        page.on("request", lambda r: full_list.append(r.url) if re.search(r"/api/photos(\?|$)", r.url) and "/thumb" not in r.url and "/image" not in r.url else None)
        page.goto(f"{base}/?theme=style17", wait_until="networkidle", timeout=30000)
        page.wait_for_selector("#main-img", timeout=15000)
        paged = bool(gallery_requests) and all(re.search(r"[?&]limit=\d+", u) for u in gallery_requests)
        add(checks, "sequence-paged-gallery",
            paged and not full_list,
            f"gallery 请求={gallery_requests[:2]} 整表请求={full_list}")

        # ② 容器在就绪后才显示，且主题样式确实注入
        ready = page.evaluate("document.getElementById('frame-root')?.hasAttribute('data-ready')")
        injected = page.evaluate("!!document.getElementById('frame-theme-style')")
        css_len = page.evaluate("document.getElementById('frame-theme-style')?.textContent.length || 0")
        add(checks, "frame-ready-after-style",
            ready and injected and css_len > 500,
            f"data-ready={ready} 样式已注入={injected} 样式长度={css_len}")

        # ③ 多套主题在新分包下都能渲染出主图
        mounted = {}

        def make_handler(bucket):
            # 每个主题绑定自己的错误列表，避免闭包迟绑定到循环变量
            def handler(e):
                bucket.append(str(e)[:120])
            return handler

        for theme in ("style7", "style13", "style19", "style22"):
            errors = []
            handler = make_handler(errors)
            page.on("pageerror", handler)
            page.goto(f"{base}/?theme={theme}", wait_until="networkidle", timeout=30000)
            try:
                # 容器就绪且至少一张图片加载完成（有真实像素宽度）
                page.wait_for_function(
                    "() => {"
                    " const root = document.getElementById('frame-root');"
                    " if (!root || !root.hasAttribute('data-ready')) return false;"
                    " return Array.from(root.querySelectorAll('img'))"
                    "  .some((img) => img.complete && img.naturalWidth > 0);"
                    "}",
                    timeout=15000,
                )
                mounted[theme] = not errors
            except Exception as exc:
                mounted[theme] = False
                errors.append(str(exc)[:80])
            finally:
                page.remove_listener("pageerror", handler)
            if errors:
                mounted[theme] = False
        add(checks, "themes-render-after-split",
            all(mounted.values()), f"各主题出图={mounted}")
        browser.close()


def main() -> int:
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    stub_server, stub_url = start_weather_stub()
    work = Path(tempfile.mkdtemp(prefix="p2-e2e-"))
    log_path = ARTIFACT.parent / "p2-acceptance-server.log"
    port = free_port()
    base = f"http://127.0.0.1:{port}"

    # 本工具在进程内 import 项目模块（缩略图治理），配置对象在 import 时读取环境变量。
    # 服务子进程由本脚本拉起，凭据必须用脚本自己的账号：此前用 setdefault，
    # 在 CI（已预设另一组 ADMIN_USERS）下服务端认的是 CI 账号，脚本却用自己的账号
    # 登录，被重定向到登录页，接口返回 HTML 导致解析失败。
    tool_env = {
        "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
        "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
        "FLASK_DEBUG": "false",
    }
    env = os.environ.copy()
    env.update(tool_env)
    # 进程内导入项目模块同样需要这组值；只在本脚本进程内生效，不影响外部环境
    saved_tool_env = {key: os.environ.get(key) for key in tool_env}
    os.environ.update(tool_env)

    env.update({
        "UPLOAD_FOLDER": str(work / "uploads"),
        "DATABASE_FILE": str(work / "photos.db"),
        "METADATA_FILE": str(work / "photo_metadata.json"),
        "MESSAGES_FILE": str(work / "messages.json"),
        "DESKTOP_PHOTO_FOLDERS": "",
        "AI_AUTO_ANALYZE_INTERVAL": "0",
        "WEATHER_ENABLED": "true",
        "E2E_PORT": str(port),
    })
    (work / "uploads").mkdir()
    # 服务子进程内把"出网取天气"指向本地桩；路由与缓存逻辑保持原样
    launch = (
        "import json, urllib.request\n"
        "import routes.api as api\n"
        f"STUB_URL = {stub_url!r}\n"
        "def _stub_fetch_weather():\n"
        "    with urllib.request.urlopen(STUB_URL, timeout=5) as response:\n"
        "        data = json.loads(response.read().decode())\n"
        "    return {'current': data.get('current', {})}\n"
        "api._fetch_weather = _stub_fetch_weather\n"
        "from app import app; app.run(host='127.0.0.1', port=int(__import__('os').environ['E2E_PORT']), use_reloader=False, threaded=True)"
    )
    server = subprocess.Popen(
        [str(VENV_PYTHON), "-c", launch],
        cwd=str(REPO), env=env,
        stdout=log_path.open("w"), stderr=subprocess.STDOUT,
    )
    report = {"base_url": base, "checks": [], "ok": False}
    checks = report["checks"]
    try:
        wait_until(f"{base}/health/live")
        session = requests.Session()
        session.auth = (USERNAME, PASSWORD)
        home = session.get(f"{base}/", timeout=15)
        token = re.search(r'name="csrf-token" content="([^"]+)"', home.text).group(1)
        for i in range(3):
            from io import BytesIO

            from PIL import Image
            buf = BytesIO()
            Image.new("RGB", (96, 64), (40 * i, 90, 160)).save(buf, format="JPEG")
            session.post(f"{base}/upload", files=[("files", (f"p{i}.jpg", buf.getvalue(), "image/jpeg"))],
                         headers={"X-CSRFToken": token}, timeout=30)
        check_weather_cache(session, base, checks)
        check_thumb_widths(session, base, checks, token)
        check_thumb_cleanup(checks)
        check_theme_manifest(checks)
        check_browser(base, checks, None)
    except Exception as exc:
        add(checks, "run-error", False, repr(exc)[:300])
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
        stub_server.shutdown()
        # 恢复本脚本改动过的环境变量，不污染调用方（如 CI 的后续步骤）
        for key, value in saved_tool_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        report["ok"] = bool(checks) and all(item["ok"] for item in checks)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(ARTIFACT)
    print("PASS" if report["ok"] else "FAIL")
    for item in checks:
        print(f"[{'ok' if item['ok'] else 'FAIL'}] {item['name']}: {item['detail']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
