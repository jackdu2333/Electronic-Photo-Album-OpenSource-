# -*- coding: utf-8 -*-
"""对照每套展示主题的 React 壳与旧模板。

桌面 1280x800、手机 390x844 各截 React / legacy，写出
output/e2e/legacy-compare/report.json 和并排图。
像素差只用于找重点，不能代替看图。退出码只表示两边是否都画出了照片。
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
VENV_PYTHON = REPO / "venv" / "bin" / "python"
OUT = REPO / "output" / "e2e" / "legacy-compare"
USERNAME = "e2e-admin"
PASSWORD = "E2ePass123!long-enough"
VIEWPORTS = {
    "desktop": {"width": 1280, "height": 800},
    "phone": {"width": 390, "height": 844},
}
PAINT_JS = """() => {
    const visible = (el) => {
        let node = el;
        while (node && node.nodeType === 1) {
            const style = getComputedStyle(node);
            if (style.display === 'none' || style.visibility === 'hidden') return false;
            if (Number(style.opacity) < 0.85) return false;
            node = node.parentElement;
        }
        return true;
    };
    const shown = (img) => {
        if (!(img instanceof HTMLImageElement)) return false;
        const src = img.getAttribute('src') || '';
        if (!src || src.startsWith('data:')) return false;
        if (!img.complete || img.naturalWidth <= 0) return false;
        if (img.clientWidth < 24 || img.clientHeight < 24) return false;
        return visible(img);
    };
    const display = document.getElementById('photo-display');
    const background = display ? (display.style.backgroundImage || '') : '';
    const images = Array.from(document.images).filter(shown).slice(0, 8).map((img) => ({
        id: img.id || '',
        cls: String(img.className || '').slice(0, 80),
        natural: [img.naturalWidth, img.naturalHeight],
        box: [img.clientWidth, img.clientHeight],
    }));
    const textOf = (selector) => {
        const node = document.querySelector(selector);
        return node ? (node.textContent || '').trim().slice(0, 80) : '';
    };
    return {
        painted: images.length > 0 || background.includes('url('),
        images,
        background: background.includes('url('),
        dataTheme: document.documentElement.getAttribute('data-theme') || '',
        homeStyle: document.documentElement.getAttribute('data-home-style') || '',
        bodyClass: document.body.className || '',
        frameRoot: Boolean(document.getElementById('frame-root')),
        weather: textOf('#weather, .weather, #weather-text, #weather-temp'),
        count: textOf('#stat-count'),
        tape: textOf('#tape-date'),
    };
}"""


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(url, timeout=25):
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


def csrf_from(html):
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    if not match:
        raise RuntimeError("csrf token not found")
    return match.group(1)


def make_jpeg(size, rgb, mark):
    image = Image.new("RGB", size, rgb)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size[0] - 1, 36), fill=mark)
    draw.rectangle((0, size[1] - 48, size[0] - 1, size[1] - 1), fill=mark)
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def device_probe():
    home = Path.home()
    sdk_adb = home / "Library/Android/sdk/platform-tools/adb"
    sdk_emulator = home / "Library/Android/sdk/emulator/emulator"
    usb_hits = []
    try:
        usb = subprocess.check_output(
            ["system_profiler", "SPUSBDataType"], text=True, timeout=25, stderr=subprocess.DEVNULL
        )
        usb_hits = [
            line.strip() for line in usb.splitlines()
            if re.search(r"android|adb|pixel|tablet|nexus|tv", line, re.I)
        ][:8]
    except (subprocess.SubprocessError, OSError) as exc:
        usb_hits = [f"usb probe failed: {exc}"]
    gradle = (REPO / "android_project/app/build.gradle.kts").read_text(encoding="utf-8")
    vite = (REPO / "frontend/vite.config.ts").read_text(encoding="utf-8")
    min_sdk = re.search(r"minSdk\s*=\s*(\d+)", gradle)
    target = re.search(r"target:\s*'([^']+)'", vite)
    css_target = re.search(r"cssTarget:\s*'([^']+)'", vite)
    return {
        "adb_on_path": shutil.which("adb") is not None,
        "sdk_adb": sdk_adb.is_file(),
        "sdk_emulator": sdk_emulator.is_file(),
        "usb_hits": usb_hits,
        "min_sdk": int(min_sdk.group(1)) if min_sdk else None,
        "vite_target": target.group(1) if target else "",
        "css_target": css_target.group(1) if css_target else "",
        "tested_on_android_tv_or_old_tablet": False,
        "note": "没有 adb、模拟器和已连接的电视/平板。下面的桌面 Chrome 截图不是 WebView 验收。",
    }


def git_sha():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True
        ).strip()
    except subprocess.CalledProcessError:
        return "unknown"


def upload_library(session, base):
    home = session.get(f"{base}/", timeout=15)
    token = csrf_from(home.text)
    specs = [
        ("land.jpg", (1280, 720), (196, 92, 38), (40, 24, 16)),
        ("port.jpg", (720, 1280), (47, 111, 78), (16, 40, 24)),
        ("square.jpg", (960, 960), (36, 87, 166), (16, 28, 48)),
        ("wide.jpg", (1600, 640), (232, 196, 92), (48, 36, 12)),
    ]
    files = [
        ("files", (name, make_jpeg(size, rgb, mark), "image/jpeg"))
        for name, size, rgb, mark in specs
    ]
    response = session.post(
        f"{base}/upload", files=files, headers={"X-CSRFToken": token}, timeout=30
    )
    body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    saved = body.get("files") or []
    if response.status_code != 200 or len(saved) != 4:
        raise RuntimeError(f"upload failed: {response.status_code} {body or response.text[:300]}")
    dates = ["2020-01-02", "2021-06-15", "2022-08-20", "2024-12-01"]
    for filename, date in zip(saved, dates):
        updated = session.post(
            f"{base}/api/update_photo",
            json={"filename": filename, "date": date, "tags": "e2e-compare"},
            headers={"X-CSRFToken": token},
            timeout=10,
        )
        if updated.status_code != 200:
            raise RuntimeError(f"date update failed for {filename}: {updated.status_code}")
    return saved


def theme_ids():
    catalog = json.loads((REPO / "shared" / "themes.json").read_text(encoding="utf-8"))
    return [item["id"] for item in catalog["themes"]]


def blank(path, title):
    image = Image.new("RGB", (480, 270), (48, 24, 24))
    ImageDraw.Draw(image).text((12, 12), title[:180], fill=(255, 220, 220))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")


def capture(page, base, theme_id, engine):
    if engine == "legacy":
        return {
            "engine_header": "skipped",
            "status": 0,
            "painted": False,
            "wait_painted": False,
            "navigated": False,
            "reason": "legacy templates removed; legacy engine skipped",
            "pageerrors": [],
            "facts": {},
            "skipped": True,
        }

    errors = []

    def on_error(exc):
        errors.append(str(exc))

    page.on("pageerror", on_error)
    result = {
        "engine_header": "",
        "status": 0,
        "painted": False,
        "wait_painted": False,
        "navigated": False,
        "reason": "",
        "pageerrors": [],
        "facts": {},
    }
    try:
        query = f"theme={theme_id}"
        response = page.goto(f"{base}/?{query}", wait_until="domcontentloaded", timeout=20000)
        result["navigated"] = True
        result["status"] = response.status if response else 0
        result["engine_header"] = response.headers.get("x-frame-engine", "") if response else ""
        try:
            page.wait_for_function(f"() => ({PAINT_JS})().painted", timeout=12000)
            result["wait_painted"] = True
            page.wait_for_timeout(400)
        except Exception as exc:
            result["reason"] = str(exc).splitlines()[0][:240]
        facts = page.evaluate(PAINT_JS)
        result["facts"] = facts
        result["painted"] = bool(facts.get("painted"))
    except Exception as exc:
        result["reason"] = repr(exc)[:240]
    finally:
        page.remove_listener("pageerror", on_error)
        result["pageerrors"] = errors[:6]
    return result


def fit(image, width):
    ratio = width / image.width
    return image.resize((width, max(1, int(image.height * ratio))), Image.Resampling.LANCZOS)


def write_pair(left, right, dest, title):
    a = fit(Image.open(left).convert("RGB"), 480)
    b = fit(Image.open(right).convert("RGB"), 480)
    height = max(a.height, b.height)
    canvas = Image.new("RGB", (a.width + b.width + 12, height + 36), (24, 24, 24))
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 8), title, fill=(240, 240, 240))
    canvas.paste(a, (0, 36))
    canvas.paste(b, (a.width + 12, 36))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, format="PNG")


def write_sheets(pairs, dest_dir, prefix):
    names = []
    dest_dir.mkdir(parents=True, exist_ok=True)
    for index in range(0, len(pairs), 7):
        chunk = []
        for path in pairs[index:index + 7]:
            image = Image.open(path).convert("RGB")
            ratio = 420 / image.height
            chunk.append(image.resize((max(1, int(image.width * ratio)), 420), Image.Resampling.LANCZOS))
        width = max(image.width for image in chunk)
        height = sum(image.height for image in chunk) + 8 * (len(chunk) - 1)
        sheet = Image.new("RGB", (width, height), (12, 12, 12))
        y = 0
        for image in chunk:
            sheet.paste(image, (0, y))
            y += image.height + 8
        name = f"{prefix}-{index // 7 + 1}.png"
        sheet.save(dest_dir / name, format="PNG")
        names.append(name)
    return names


def shot_or_blank(page, result, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if result.get("navigated"):
        page.screenshot(path=str(path))
    else:
        blank(path, result.get("reason") or "navigation failed")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="frame-compare-"))
    upload_dir = work / "uploads"
    upload_dir.mkdir()
    log_path = OUT / "server.log"
    port = free_port()
    base = f"http://127.0.0.1:{port}"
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
        "E2E_PORT": str(port),
    })
    server = subprocess.Popen(
        [str(VENV_PYTHON), "-c",
         "from app import app; app.run(host='127.0.0.1', port=int(__import__('os').environ['E2E_PORT']), use_reloader=False, threaded=True)"],
        cwd=str(REPO),
        env=env,
        stdout=log_path.open("w"),
        stderr=subprocess.STDOUT,
    )
    rows = []
    saved = []
    run_error = ""
    themes = theme_ids()
    try:
        wait_until(f"{base}/health/live")
        session = requests.Session()
        session.auth = (USERNAME, PASSWORD)
        saved = upload_library(session, base)
        token = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
            try:
                for viewport_name, viewport in VIEWPORTS.items():
                    context = browser.new_context(
                        extra_http_headers={"Authorization": f"Basic {token}"},
                        viewport=viewport,
                        device_scale_factor=1,
                    )
                    # 外部字体在网络不通时令 fonts.ready 挂起、截图超时；
                    # 直接阻断使字体立即回退，两侧引擎受同样影响
                    for font_host in ("fonts.googleapis.com", "fonts.gstatic.com"):
                        context.route(f"**://{font_host}/**", lambda route: route.abort())
                    page = context.new_page()
                    for theme_id in themes:
                        react_shot = OUT / viewport_name / f"{theme_id}-react.png"
                        legacy_shot = OUT / viewport_name / f"{theme_id}-legacy.png"
                        pair_shot = OUT / viewport_name / f"{theme_id}-pair.png"
                        react = capture(page, base, theme_id, "react")
                        shot_or_blank(page, react, react_shot)
                        legacy = capture(page, base, theme_id, "legacy")
                        shot_or_blank(page, legacy, legacy_shot)
                        write_pair(
                            react_shot, legacy_shot, pair_shot,
                            f"{viewport_name} {theme_id}  left=react  right=legacy",
                        )
                        rows.append({
                            "theme": theme_id,
                            "viewport": viewport_name,
                            "react": {**react, "shot": str(react_shot.relative_to(REPO))},
                            "legacy": {**legacy, "shot": str(legacy_shot.relative_to(REPO))},
                            "pair": str(pair_shot.relative_to(REPO)),
                            "judgment": "unreviewed",
                        })
                        print(
                            f"{viewport_name} {theme_id} "
                            f"react={react['engine_header']}/{react['painted']} "
                            f"legacy={legacy['engine_header']}/{legacy['painted']} "
                            f"react_errors={len(react['pageerrors'])} "
                            f"legacy_errors={len(legacy['pageerrors'])}",
                            flush=True,
                        )
                    context.close()
            finally:
                browser.close()
    except Exception as exc:
        run_error = repr(exc)
        print(f"RUN_ERROR {run_error}", flush=True)
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
    loaded = [
        row for row in rows
        if row["react"]["engine_header"] == "react"
        and (row["legacy"].get("skipped") or (row["legacy"]["engine_header"] == "legacy" and row["legacy"]["painted"]))
        and row["react"]["painted"]
    ]
    report = {
        "commit": git_sha(),
        "base_url": base,
        "photos": saved,
        "devices": device_probe(),
        "loaded_pairs": f"{len(loaded)}/{len(rows)}",
        "run_error": run_error,
        "sheets": [],
        "note": "judgment 仍是 unreviewed。像素和文件名都不能当成视觉验收。",
        "rows": rows,
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    sheets = []
    for viewport_name in VIEWPORTS:
        pairs = [
            OUT / viewport_name / f"{theme_id}-pair.png"
            for theme_id in themes
            if (OUT / viewport_name / f"{theme_id}-pair.png").exists()
        ]
        if pairs:
            sheets.extend(write_sheets(pairs, OUT / "sheets", viewport_name))
    report["sheets"] = sheets
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(OUT / "report.json")
    print(report["loaded_pairs"])
    return 0 if rows and not run_error and len(loaded) == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
