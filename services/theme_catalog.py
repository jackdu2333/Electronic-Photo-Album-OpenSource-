"""
展示主题清单与前端构建资产管理服务
兼容 Python 3.11，行宽不超过 100
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flask import current_app

PUBLIC_KEYS = ("id", "name", "template", "display_order", "group", "desc")
HOME_FORCED = {"style1", "style2", "style3", "style4", "style6"}

_APP_VERSION: str | None = None


def app_version() -> str:
    """应用版本单源：优先已安装包的元数据，源码运行时回退解析 pyproject.toml。

    /health 与登录页版本号都从这里取，避免多处硬编码漂移。结果缓存。
    """
    global _APP_VERSION
    if _APP_VERSION is not None:
        return _APP_VERSION
    try:
        from importlib.metadata import PackageNotFoundError, version
        try:
            _APP_VERSION = version("digital-photo-frame")
            return _APP_VERSION
        except PackageNotFoundError:
            pass
    except ImportError:
        pass
    try:
        import tomllib
        root = Path(__file__).resolve().parents[1]
        with open(root / "pyproject.toml", "rb") as f:
            _APP_VERSION = tomllib.load(f)["project"]["version"]
    except Exception:
        _APP_VERSION = "0.0.0"
    return _APP_VERSION


# 清单缓存：以「路径 + 修改时间」为键。themes.json 改动后下一次调用自动失效，
# 既省掉每次请求的读盘解析，又不需要重启进程。
_catalog_cache: dict[str, Any] = {"key": None, "catalog": None}


def load_catalog() -> dict[str, Any]:
    """读取并返回 shared/themes.json 清单（带 mtime 缓存）。

    返回的是共享对象，调用方只读不写。
    """
    catalog_path = Path(current_app.root_path) / "shared" / "themes.json"
    key = (str(catalog_path), catalog_path.stat().st_mtime_ns)
    if _catalog_cache["key"] == key and _catalog_cache["catalog"] is not None:
        return _catalog_cache["catalog"]
    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)
    _catalog_cache["key"] = key
    _catalog_cache["catalog"] = catalog
    return catalog


def theme_by_id(theme_id: str | None) -> dict[str, Any] | None:
    """先按 alias 解析，再按 themes[].id 查找主题；找不到返回 None。"""
    if not theme_id:
        return None
    catalog = load_catalog()
    aliases = catalog.get("alias", {})
    resolved_id = aliases.get(theme_id, theme_id)
    for item in catalog.get("themes", []):
        if item.get("id") == resolved_id:
            return item
    return None


def valid_theme_ids() -> list[str]:
    """返回所有有效主题 ID 列表。"""
    catalog = load_catalog()
    return [item["id"] for item in catalog.get("themes", []) if "id" in item]


def public_themes() -> list[dict[str, Any]]:
    """只返回对外暴露的字段，保持 /api/theme 兼容。"""
    catalog = load_catalog()
    return [
        {key: item.get(key) for key in PUBLIC_KEYS}
        for item in catalog.get("themes", [])
    ]


def public_groups() -> list[dict[str, Any]]:
    """主题分组定义（标题与描述），与前端菜单共用同一数据源。"""
    catalog = load_catalog()
    groups = catalog.get("groups", [])
    return [dict(group) for group in groups if isinstance(group, dict)]


def _normalize_asset_url(subpath: str) -> str:
    """规范化静态资源 URL 前缀为 /static/frame/。"""
    clean = subpath.lstrip("/")
    if clean.startswith("static/frame/"):
        return f"/{clean}"
    return f"/static/frame/{clean}"


def frame_asset_urls() -> tuple[list[str], list[str]] | None:
    """
    读取 static/frame/manifest.json 或 static/frame/.vite/manifest.json。
    入口优先取 manifest["index.html"]，否则取 isEntry 的项。
    返回 CSS 和 JS 的 URL 列表元组 (styles, scripts)，找不到时返回 None。
    """
    root = Path(current_app.root_path) / "static" / "frame"
    manifest = None
    for relative in ("manifest.json", ".vite/manifest.json"):
        path = root / relative
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                break
            except Exception:
                continue

    if not isinstance(manifest, dict):
        return None

    entry = manifest.get("index.html")
    if not isinstance(entry, dict):
        entry = next(
            (
                item for item in manifest.values()
                if isinstance(item, dict) and item.get("isEntry")
            ),
            None,
        )

    if not isinstance(entry, dict) or "file" not in entry:
        return None

    styles = [_normalize_asset_url(name) for name in entry.get("css", [])]
    scripts = [_normalize_asset_url(str(entry["file"]))]
    return styles, scripts
