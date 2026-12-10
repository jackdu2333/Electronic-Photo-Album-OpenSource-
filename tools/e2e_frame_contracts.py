#!/usr/bin/env python3
"""端到端验收：上传 v3 记录、主题保存、遥控切图，以及推荐查询不读全表。

运行后写出 output/e2e/frame-contracts.json。失败时进程退出码为 1。
"""
import hashlib
import json
import os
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
# 用当前解释器起子进程：本机在 venv 里跑即指向 venv，CI 里指向已装依赖的系统 Python
VENV_PYTHON = Path(sys.executable)
ARTIFACT = REPO / "output" / "e2e" / "frame-contracts.json"
USERNAME = "e2e-admin"
PASSWORD = "E2ePass123!long-enough"

def photo_id_for(filename: str) -> str:
    source_type = "imported_copy"
    raw = f"{source_type}::{filename}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"{source_type}_{digest}"


def make_jpeg() -> bytes:
    # 用项目虚拟环境里的 Pillow 生成真实 JPEG，避免手写字节被魔数校验拒绝。
    script = (
        "import io,sys; from PIL import Image; buf=io.BytesIO(); "
        "Image.new('RGB',(32,24),(180,40,40)).save(buf, format='JPEG'); "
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


def main() -> int:
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="frame-e2e-"))
    upload_dir = work / "uploads"
    upload_dir.mkdir()
    db_path = work / "photos.db"
    log_path = ARTIFACT.parent / "frame-contracts-server.log"
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    # 本工具在进程内也会 import 项目模块（推荐引擎），配置对象在 import 时读取环境变量。
    # 必须显式设置而非 setdefault：CI 已预设另一组凭据时，进程内取到的会是 CI 的值，
    # 与本脚本拉起的服务子进程不一致。
    tool_env = {
        "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
        "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
        "FLASK_DEBUG": "false",
    }
    saved_tool_env = {key: os.environ.get(key) for key in tool_env}
    os.environ.update(tool_env)
    env.update(tool_env)
    env.update({
        "SECRET_KEY": "e2e-only-secret-key-32chars-minimum",
        "ADMIN_USERS": f"{USERNAME}:{PASSWORD}",
        "UPLOAD_FOLDER": str(upload_dir),
        "DATABASE_FILE": str(db_path),
        "METADATA_FILE": str(work / "photo_metadata.json"),
        "MESSAGES_FILE": str(work / "messages.json"),
        "DESKTOP_PHOTO_FOLDERS": "",
        "FLASK_DEBUG": "false",
    })
    server = subprocess.Popen(
        [str(VENV_PYTHON), "-c",
         "from app import app; app.run(host='127.0.0.1', port=int(__import__('os').environ['E2E_PORT']), use_reloader=False, threaded=True)"],
        cwd=str(REPO),
        env={**env, "E2E_PORT": str(port)},
        stdout=log_path.open("w"),
        stderr=subprocess.STDOUT,
    )
    report = {"base_url": base, "checks": [], "ok": False}
    try:
        report["checks"].extend(check_recommendation())
        wait_until(f"{base}/health/live")
        session = requests.Session()
        session.auth = (USERNAME, PASSWORD)
        report["checks"].extend(check_upload(session, base, work / "photo_metadata.json"))
        report["checks"].extend(check_theme(session, base))
        report["checks"].extend(check_remote(base))
        report["checks"].extend(check_theme_mounts(base))
        report["ok"] = all(item["ok"] for item in report["checks"])
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        report["checks"].append({
            "name": "single-scanner",
            "ok": "Background photo index rebuilder started" not in log_text,
            "detail": "legacy background rebuilder absent" if "Background photo index rebuilder started" not in log_text else "legacy rebuilder still started",
        })
        # 异常中断时 checks 可能为空：all([]) 为 True，会把崩溃的运行误判为通过
        report["ok"] = bool(report["checks"]) and all(item["ok"] for item in report["checks"])
        # 恢复本脚本改动过的环境变量，不污染调用方（如 CI 的后续步骤）
        for key, value in saved_tool_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(ARTIFACT)
    print("PASS" if report["ok"] else "FAIL")
    for item in report["checks"]:
        mark = "ok" if item["ok"] else "FAIL"
        print(f"[{mark}] {item['name']}: {item['detail']}")
    return 0 if report["ok"] else 1


def add(checks, name, ok, detail):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


def check_recommendation():
    """播放推荐走索引查询：不读全表，频道结果和 view_count 可重复验证。"""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    import shutil
    from datetime import datetime

    from services.database import PhotoDAO, get_db_connection, init_database, set_db_file
    from services.photo_service import PhotoService
    from services.recommendation import (
        CHANNEL_LONG_TIME_NO_SEE,
        CHANNEL_STORY,
        CHANNEL_TODAY_MEMORY,
        RecommendationService,
        clear_force_show,
        get_force_show_state,
        set_force_show,
        set_recommendation_config,
    )

    checks = []
    work = tempfile.mkdtemp(prefix="frame-recommend-")
    db_path = os.path.join(work, "recommend.db")
    original_pick = RecommendationService._pick_channel

    def run(name, fn):
        try:
            detail = fn() or "ok"
            add(checks, name, True, detail)
        except Exception as exc:
            add(checks, name, False, repr(exc))

    def reset(rows):
        clear_force_show()
        conn = get_db_connection()
        conn.execute("DELETE FROM photos")
        conn.execute("DELETE FROM photo_play_history")
        conn.execute("DELETE FROM app_state")
        conn.executemany(
            """INSERT INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, 'imported_copy', ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        conn.commit()
        conn.close()

    def factor(today, date_str):
        sql, params = RecommendationService.anniversary_factor_sql(today)
        conn = get_db_connection()
        try:
            row = conn.execute(
                f"SELECT {sql} AS factor FROM (SELECT ? AS date)",
                [*params, date_str],
            ).fetchone()
            return float(row["factor"])
        finally:
            conn.close()

    try:
        set_db_file(db_path)
        init_database(db_path)
        set_recommendation_config(
            {"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            0.05,
            2,
        )
        def refuse_full_index():
            raise AssertionError("get_photo_index should not be used")

        PhotoService.get_photo_index = staticmethod(refuse_full_index)
        today = datetime.now()
        anniversary = f"{today.year - 1}-{today.month:02d}-{today.day:02d}"
        today_text = today.strftime("%Y-%m-%d")

        def check_missing():
            reset([
                ("good", "good.jpg", "good.jpg", "/g", anniversary, today.month, "宝宝", 1, 0, 0),
                ("bad", "bad.jpg", "bad.jpg", "/b", "2020-01-01", 1, "缺失", 9, 0, 1),
            ])
            photo = RecommendationService.get_next_photo()
            if not photo or photo["url"] != "good.jpg":
                raise AssertionError(photo)
            return photo["recommend_channel"]

        def check_force():
            reset([
                ("good", "good.jpg", "good.jpg", "/g", anniversary, today.month, "宝宝", 1, 0, 0),
                ("bad", "bad.jpg", "bad.jpg", "/b", "2020-01-01", 1, "缺失", 9, 0, 1),
            ])
            set_force_show("bad.jpg", datetime.now().timestamp() + 60)
            skipped = RecommendationService.get_next_photo()
            if not skipped or skipped["url"] != "good.jpg" or get_force_show_state()[0]:
                raise AssertionError(("skip", skipped, get_force_show_state()))
            set_force_show("good.jpg", datetime.now().timestamp() + 60)
            before = PhotoDAO.get_by_url("good.jpg")["view_count"]
            forced = RecommendationService.get_next_photo()
            after = PhotoDAO.get_by_url("good.jpg")["view_count"]
            if not forced or forced["recommend_channel"] != "forced" or forced["url"] != "good.jpg" or after != before:
                raise AssertionError((forced, before, after))
            return "forced-without-view-increment"

        def check_long_time():
            reset([
                ("old", "old_low.jpg", "old_low.jpg", "/o", "2018-01-01", 1, "老", 1, 0, 0),
                ("old2", "old_high.jpg", "old_high.jpg", "/h", "2018-02-01", 2, "老", 1, 50, 0),
                ("new", "new.jpg", "new.jpg", "/n", today_text, today.month, "新", 1, 0, 0),
            ])
            RecommendationService._pick_channel = staticmethod(lambda: CHANNEL_LONG_TIME_NO_SEE)
            photo = RecommendationService.get_next_photo()
            view_count = PhotoDAO.get_by_url("old_low.jpg")["view_count"]
            if not photo or photo["url"] != "old_low.jpg" or photo["recommend_reason"] != "好久不见" or view_count != 1:
                raise AssertionError((photo, view_count))
            return f"view_count={view_count}"

        def check_cooldown():
            reset([
                ("old", "old_low.jpg", "old_low.jpg", "/o", "2018-01-01", 1, "老", 1, 0, 0),
                ("new", "new.jpg", "new.jpg", "/n", today_text, today.month, "新", 1, 0, 0),
            ])
            PhotoDAO.record_play("old", "random", "cooldown")
            RecommendationService._pick_channel = staticmethod(lambda: CHANNEL_LONG_TIME_NO_SEE)
            photo = RecommendationService.get_next_photo()
            if not photo or photo["url"] != "new.jpg" or photo["recommend_reason"] != "很久没看到这张了":
                raise AssertionError(photo)
            if PhotoDAO.get_by_url("old_low.jpg")["view_count"] != 0:
                raise AssertionError("cooled photo view_count changed")
            return photo["url"]

        def check_today():
            reset([
                ("ann", "ann.jpg", "ann.jpg", "/a", anniversary, today.month, "宝宝", 1, 0, 0),
                ("plain", "plain.jpg", "plain.jpg", "/p", None, None, "", 99, 0, 0),
            ])
            RecommendationService._pick_channel = staticmethod(lambda: CHANNEL_TODAY_MEMORY)
            photo = RecommendationService.get_next_photo()
            if not photo or photo["url"] != "ann.jpg" or photo["recommend_reason"] != "往年今天":
                raise AssertionError(photo)
            return photo["recommend_reason"]

        def check_story():
            reset([
                ("st1", "trip1.jpg", "trip1.jpg", "/1", "2024-07-10", 7, "露营，旅行", 1.5, 3, 0),
                ("st2", "trip2.jpg", "trip2.jpg", "/2", "2024-08-01", 8, "露营", 1.2, 2, 0),
                ("un", "unrelated.jpg", "unrelated.jpg", "/u", "2024-01-05", 1, "室内", 2, 1, 0),
            ])
            PhotoDAO.record_play("st1", "random", "story")
            RecommendationService._pick_channel = staticmethod(lambda: CHANNEL_STORY)
            photo = RecommendationService.get_next_photo()
            if not photo or photo["url"] != "trip2.jpg" or photo["recommend_reason"] != "同一段旅行":
                raise AssertionError(photo)
            return photo["url"]

        def check_tag_escape():
            reset([
                ("a", "a_b.jpg", "a_b.jpg", "/a", "2024-07-10", 7, "a_b", 1, 0, 0),
                ("b", "axb.jpg", "axb.jpg", "/b", "2024-08-01", 8, "axb", 1, 0, 0),
            ])
            PhotoDAO.record_play("a", "random", "escape")
            RecommendationService._pick_channel = staticmethod(lambda: CHANNEL_STORY)
            photo = RecommendationService.get_next_photo()
            if photo and photo["recommend_channel"] == "story":
                raise AssertionError(photo)
            return "underscore-not-wildcard"

        def check_anniversary_sql():
            cases = [
                (datetime(2026, 3, 1), "2020-02-29"),
                (datetime(2026, 3, 1, 10, 0), "2020-03-01"),
                (datetime(2026, 1, 1, 0, 1), "2020-12-30"),
                (datetime(2024, 2, 29, 23, 59), "2020-02-29"),
                (datetime(2026, 9, 29), "2020-09-26"),
                (datetime(2026, 9, 29, 10, 0), "2020-09-26"),
                (datetime(2026, 9, 29, 10, 0), "2020-10-03"),
                (datetime(2026, 9, 29, 10, 0), "2020-09-25"),
            ]
            for day, date_str in cases:
                got = factor(day, date_str)
                want = 3.0 if RecommendationService._is_anniversary(date_str, day) else 1.0
                if got != want:
                    raise AssertionError((date_str, day.isoformat(), got, want))
            return "matches-python-day-count"

        def check_index():
            plan = PhotoDAO.explain_long_unseen("2020-01-01")
            if "idx_photos_date_viewcount" not in plan:
                raise AssertionError(plan)
            return "idx_photos_date_viewcount"

        def check_weight_point():
            reset([
                ("a", "a.jpg", "a.jpg", "/a", "2024-01-01", 1, "", 1, 0, 0),
                ("b", "b.jpg", "b.jpg", "/b", "2024-01-02", 1, "", 100, 0, 0),
            ])
            low = PhotoDAO.sample_weighted(
                "1 = 1", [], "MAX(COALESCE(weight, 1.0), 0.01)", [], None, 0.0
            )
            high = PhotoDAO.sample_weighted(
                "1 = 1", [], "MAX(COALESCE(weight, 1.0), 0.01)", [], None, 0.5
            )
            if not low or low["url"] != "a.jpg" or not high or high["url"] != "b.jpg":
                raise AssertionError((low, high))
            return "point-0=a.jpg point-0.5=b.jpg"

        run("recommendation-no-full-index", check_missing)
        run("recommendation-force-show", check_force)
        run("recommendation-long-time", check_long_time)
        run("recommendation-cooldown", check_cooldown)
        run("recommendation-today", check_today)
        run("recommendation-story", check_story)
        run("recommendation-tag-escape", check_tag_escape)
        run("recommendation-anniversary-sql", check_anniversary_sql)
        run("recommendation-date-index", check_index)
        run("recommendation-weighted-sample", check_weight_point)
    except Exception as exc:
        add(checks, "recommendation-setup", False, repr(exc))
    finally:
        RecommendationService._pick_channel = original_pick
        shutil.rmtree(work, ignore_errors=True)
    return checks


def check_upload(session, base, metadata_path):
    checks = []
    home = session.get(f"{base}/", timeout=15)
    token = csrf_from(home.text)
    jpeg = make_jpeg()
    files = [
        ("files", ("one.jpg", jpeg, "image/jpeg")),
        ("files", ("two.jpg", jpeg, "image/jpeg")),
    ]
    response = session.post(
        f"{base}/upload",
        files=files,
        headers={"X-CSRFToken": token},
        timeout=20,
    )
    body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    saved = body.get("files") or []
    add(checks, "upload-http", response.status_code == 200 and len(saved) == 2,
        f"status={response.status_code} files={saved} body={body or response.text[:300]}")
    if len(saved) != 2:
        return checks
    for filename in saved:
        photo_id = photo_id_for(filename)
        detail = session.get(f"{base}/api/photos/{photo_id}", timeout=10)
        payload = detail.json() if detail.headers.get("content-type", "").startswith("application/json") else {}
        image = session.get(f"{base}/api/photos/{photo_id}/image", timeout=10)
        ok = (
            detail.status_code == 200
            and payload.get("id") == photo_id
            and payload.get("source_type") == "imported_copy"
            and payload.get("display_url") == f"/api/photos/{photo_id}/image"
            and image.status_code == 200
            and image.headers.get("content-type", "").startswith("image/")
        )
        add(checks, f"upload-v3-{filename}", ok,
            f"detail={detail.status_code} payload={payload} image={image.status_code} type={image.headers.get('content-type')}")
    filename = saved[0]
    updated = session.post(
        f"{base}/api/update_photo",
        json={
            "filename": filename,
            "date": "2020-01-02",
            "tags": "e2e",
            "note_title": "e2e标题",
            "note_body": "e2e正文",
        },
        headers={"X-CSRFToken": token},
        timeout=10,
    )
    images = session.get(f"{base}/api/images", timeout=10)
    listed = images.json() if images.headers.get("content-type", "").startswith("application/json") else []
    match = next((item for item in listed if item.get("url") == filename), {})
    add(checks, "note-sqlite",
        updated.status_code == 200 and match.get("note_title") == "e2e标题" and match.get("note_body") == "e2e正文" and not metadata_path.exists(),
        f"update={updated.status_code} note={match.get('note_title')}/{match.get('note_body')} json_exists={metadata_path.exists()} body={updated.text[:240]}")
    removed = session.delete(f"{base}/api/images/{filename}", headers={"X-CSRFToken": token}, timeout=10)
    gone = session.get(f"{base}/api/photos/{photo_id_for(filename)}", timeout=10)
    add(checks, "delete-index", removed.status_code == 200 and gone.status_code == 404,
        f"delete={removed.status_code} after={gone.status_code}")
    return checks


def check_theme(session, base):
    checks = []
    home = session.get(f"{base}/", timeout=15)
    token = csrf_from(home.text)
    headers = {"X-CSRFToken": token}
    for theme, expect in (("style20", "style20"), ("style21", "style21"), ("style5", "style4")):
        response = session.post(f"{base}/api/theme", json={"theme": theme}, headers=headers, timeout=10)
        payload = response.json()
        add(checks, f"theme-{theme}",
            response.status_code == 200 and payload.get("theme") == expect,
            f"status={response.status_code} body={payload}")
    rejected = session.post(f"{base}/api/theme", json={"theme": "style99"}, headers=headers, timeout=10)
    add(checks, "theme-invalid", rejected.status_code == 400, f"status={rejected.status_code} body={rejected.text[:240]}")
    shell = session.get(f"{base}/?theme=style17", timeout=15)
    add(
        checks,
        "react-shell",
        shell.status_code == 200
        and 'id="frame-root"' in shell.text
        and "/static/frame/" in shell.text
        and shell.headers.get("X-Frame-Engine") == "react",
        f"status={shell.status_code} engine={shell.headers.get('X-Frame-Engine')} body={shell.text[:240]}",
    )
    legacy = session.get(f"{base}/?theme=style7&engine=legacy", timeout=15)
    add(
        checks,
        "legacy-fallback",
        legacy.status_code == 200
        and 'id="frame-root"' in legacy.text
        and "/static/frame/" in legacy.text
        and legacy.headers.get("X-Frame-Engine") == "react",
        f"status={legacy.status_code} engine={legacy.headers.get('X-Frame-Engine')} body={legacy.text[:180]}",
    )
    return checks


def open_theme(page, base, theme):
    response = page.goto(
        f"{base}/?theme={theme}",
        wait_until="domcontentloaded",
        timeout=20000,
    )
    if response is None:
        return ""
    return response.headers.get("x-frame-engine", "")



def check_theme_mounts(base):
    """20 套展示主题都要在浏览器里挂上自己的构图，且没有未捕获异常。"""
    checks = []
    markers = {
        "default": "#slideshow-container",
        "style1": "#slideshow-container",
        "style2": "#slideshow-container",
        "style3": "#slideshow-container",
        "style4": "#slideshow-container",
        "style6": "#slideshow-container",
        "style7": "#main-photo",
        "style8": "#main-photo",
        "style9": "#main-photo",
        "style10": "#photo-display",
        "style11": "#main-photo",
        "style12": ".photo-frame",
        "style13": "#waterfall-container",
        "style14": "#scrollContainer",
        "style15": "#polaroid-wall",
        "style16": "#gallery",
        "style17": "#main-img",
        "style18": "#main-img",
        "style19": "#main-img",
        "style20": "#main-img",
        "style21": "#main-img",
    }
    shot_dir = ARTIFACT.parent / "themes"
    shot_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        token = __import__("base64").b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        context = browser.new_context(
            extra_http_headers={"Authorization": f"Basic {token}"},
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        for theme_id, selector in markers.items():
            errors.clear()
            response = page.goto(
                f"{base}/?theme={theme_id}",
                wait_until="domcontentloaded",
                timeout=20000,
            )
            engine = response.headers.get("x-frame-engine", "") if response else ""
            mounted = True
            reason = ""
            try:
                page.wait_for_selector(selector, timeout=8000)
                page.wait_for_function(
                    """(theme) => {
                        const shown = (img) => {
                            if (!(img instanceof HTMLImageElement)) return false;
                            const src = img.getAttribute('src') || '';
                            if (!src || src.startsWith('data:')) return false;
                            if (!img.complete || img.naturalWidth <= 0) return false;
                            return Number(getComputedStyle(img).opacity) > 0.9;
                        };
                        const display = document.getElementById('photo-display');
                        const background = display ? (display.style.backgroundImage || '') : '';
                        const main = document.querySelector('#main-img, #main-photo, .photo-frame img, .slide');
                        const card = document.querySelector('.photo-card img, .polaroid img, .artwork img, .photo-strip img');
                        const painted = shown(main) || shown(card) || background.includes('url(');
                        if (!painted) return false;
                        if (theme === 'style21') {
                            const count = document.getElementById('stat-count');
                            return Boolean(count && count.textContent && count.textContent !== '0');
                        }
                        if (theme === 'style20') {
                            // 未知拍摄日期按设计显示 ---- 占位（不回填今天），只验证时间码已渲染
                            const tape = document.getElementById('tape-date');
                            const text = tape ? tape.textContent || '' : '';
                            return text.includes('PLAY');
                        }
                        return true;
                    }""",
                    arg=theme_id,
                    timeout=8000,
                )
            except Exception as exc:
                mounted = False
                reason = str(exc)
            theme_attr = page.evaluate(
                "() => document.documentElement.getAttribute('data-theme') || ''"
            )
            shot = shot_dir / f"{theme_id}.png"
            page.screenshot(path=str(shot))
            ok = engine == "react" and mounted and theme_attr == theme_id and not errors
            add(
                checks,
                f"mount-{theme_id}",
                ok,
                f"engine={engine} theme={theme_attr} selector={selector} "
                f"mounted={mounted} errors={errors} reason={reason} shot={shot.name}",
            )
        browser.close()
    return checks


def check_remote(base):
    checks = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        token = __import__("base64").b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        context = browser.new_context(
            extra_http_headers={"Authorization": f"Basic {token}"},
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()
        checks.extend(check_single_photo(page, base, "style7"))
        checks.extend(check_single_photo(page, base, "style10"))
        checks.extend(check_single_photo(page, base, "style12"))
        checks.extend(check_gallery(page, base, "style13", ".photo-card", "is-tv-focus"))
        checks.extend(check_scroll(page, base))
        checks.extend(check_gallery(page, base, "style15", ".polaroid", "is-tv-focus"))
        checks.extend(check_gallery(page, base, "style16", ".artwork", "is-focus"))
        checks.extend(check_native_remote(page, base, "style20"))
        browser.close()
    return checks


def check_single_photo(page, base, theme):
    checks = []
    engine = open_theme(page, base, theme)
    if engine != "react":
        add(checks, f"remote-{theme}", False, f"engine={engine}")
        return checks
    ready, reason = wait_remote(page)
    if not ready:
        add(checks, f"remote-{theme}", False, reason)
        return checks
    page.wait_for_timeout(800)
    before = page.evaluate(FRAME_SNAPSHOT)
    with page.expect_response(lambda response: "/api/get_photo" in response.url, timeout=10000):
        page.evaluate("() => window.nextImage()")
    page.wait_for_timeout(300)
    requests_during_prev = []
    page.on("request", lambda request: requests_during_prev.append(request.url) if "/api/get_photo" in request.url else None)
    page.evaluate("() => window.prevImage()")
    page.wait_for_timeout(400)
    restored = page.evaluate(FRAME_SNAPSHOT)
    uses_legacy_remote = "tv-remote.js" in page.content()
    ok = bool(before) and restored == before and not requests_during_prev and not uses_legacy_remote
    add(checks, f"remote-{theme}", ok,
        f"engine={engine} legacy_remote={uses_legacy_remote} before={before} restored={restored} prev_requests={requests_during_prev}")
    return checks


def check_gallery(page, base, theme, selector, focus_class):
    checks = []
    watched = []

    def remember(request):
        url = request.url
        if "/api/gallery" in url or "/api/images" in url or "/thumb" in url:
            watched.append(url)

    page.on("request", remember)
    engine = open_theme(page, base, theme)
    if engine != "react":
        add(checks, f"remote-{theme}", False, f"engine={engine}")
        return checks
    ready, reason = wait_remote(page)
    if not ready:
        add(checks, f"remote-{theme}", False, reason)
        return checks
    try:
        page.wait_for_selector(selector, timeout=10000)
    except Exception as exc:
        add(checks, f"remote-{theme}", False, f"url={page.url} selector={selector} err={exc}")
        return checks
    page.evaluate("() => window.nextImage()")
    focused = page.locator(f"{selector}.{focus_class}").count()
    add(checks, f"remote-{theme}", focused == 1,
        f"selector={selector} focus={focus_class} count={focused}")
    if theme in {"style13", "style15", "style16"}:
        image_selector = {
            "style13": ".photo-card img",
            "style15": ".polaroid img",
            "style16": ".artwork img",
        }[theme]
        srcs = page.eval_on_selector_all(
            image_selector,
            "elements => elements.map((element) => element.getAttribute('src') || '')",
        )
        full_list = any(url.split("?", 1)[0].rstrip("/").endswith("/api/images") for url in watched)
        paged = any("/api/gallery?" in url or url.rstrip("/").endswith("/api/gallery") for url in watched)
        thumbs = bool(srcs) and all("/thumb" in src for src in srcs)
        add(
            checks,
            f"{theme}-page",
            paged and thumbs and not full_list,
            f"paged={paged} thumbs={thumbs} full_list={full_list} srcs={srcs} watched={watched[:6]}",
        )
    return checks


def check_scroll(page, base):
    checks = []
    watched = []

    def remember(request):
        url = request.url
        if "/api/gallery" in url or "/api/images" in url:
            watched.append(url)

    page.on("request", remember)
    engine = open_theme(page, base, "style14")
    if engine != "react":
        add(checks, "remote-style14", False, f"engine={engine}")
        return checks
    ready, reason = wait_remote(page)
    if not ready:
        add(checks, "remote-style14", False, reason)
        return checks
    page.evaluate("""() => {
        const scroller = document.getElementById('scrollContainer');
        const strip = document.getElementById('photoStrip');
        const spacer = document.createElement('div');
        spacer.style.width = '2400px';
        spacer.style.height = '10px';
        strip.appendChild(spacer);
        window.nextImage();
    }""")
    page.wait_for_timeout(500)
    left = page.evaluate("() => document.getElementById('scrollContainer').scrollLeft")
    add(checks, "remote-style14", left > 0, f"scrollLeft={left}")
    full_list = any(url.split("?", 1)[0].rstrip("/").endswith("/api/images") for url in watched)
    paged = any("/api/gallery?" in url for url in watched)
    add(checks, "style14-page", paged and not full_list, f"paged={paged} full_list={full_list} watched={watched[:4]}")
    return checks


def check_native_remote(page, base, theme):
    checks = []
    engine = open_theme(page, base, theme)
    if engine != "react":
        add(checks, f"remote-{theme}-native", False, f"engine={engine}")
        return checks
    ready, reason = wait_remote(page)
    if not ready:
        add(checks, f"remote-{theme}-native", False, reason)
        return checks
    content = page.content()
    threw = page.evaluate("""() => {
        try { window.nextImage(); window.prevImage(); return ''; }
        catch (error) { return String(error); }
    }""")
    ok = "tv-remote.js" not in content and threw == ""
    add(checks, f"remote-{theme}-native", ok, f"uses_shared={('tv-remote.js' in content)} error={threw}")
    return checks


FRAME_SNAPSHOT = """() => {
    const img = document.getElementById('main-photo');
    const display = document.getElementById('photo-display');
    const frame = document.querySelector('.photo-frame img');
    if (img && img.getAttribute('src')) return img.getAttribute('src');
    if (display && display.style.backgroundImage) return display.style.backgroundImage;
    return frame ? frame.getAttribute('src') : '';
}"""


def wait_remote(page):
    try:
        page.wait_for_function(
            "() => typeof window.nextImage === 'function' && typeof window.prevImage === 'function'",
            timeout=10000,
        )
        return True, ""
    except Exception as exc:
        html = page.content()
        return False, (
            f"url={page.url} title={page.title()} "
            f"remote={'tv-remote.js' in html} err={exc}"
        )


if __name__ == "__main__":
    sys.exit(main())
