"""
缩略图缓存治理

- 档位归一：请求宽度收敛到固定档位，缓存键空间不再随任意 w 参数膨胀。
- 过期清理：超过 N 天未被访问的缓存文件可批量清除（默认 dry-run，只出清单）。
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

# 允许的缩略图宽度档位（像素）。160 供管理端小图，480 为默认，960 为大屏上限。
THUMB_WIDTHS = (160, 320, 480, 960)
THUMB_MAX_AGE_DAYS = 30
_CACHE_SUBDIR = ("cache", "thumbs")


def normalize_thumb_width(width: int) -> int:
    """把任意宽度归一到最接近的档位。

    取"最近"而非"向上"：w=500 落 480 档而不是跳到体积约 4 倍的 960 档。
    低于最小档取最小档，高于最大档取最大档。
    """
    return min(THUMB_WIDTHS, key=lambda step: abs(step - width))


def thumb_cache_dir(root_path: str | os.PathLike[str]) -> Path:
    return Path(root_path).joinpath(*_CACHE_SUBDIR)


def _is_thumb_file(path: Path) -> bool:
    # 只认「<id>_<width>.jpg」命名，避免误删目录里其他文件
    if not path.is_file() or path.suffix != ".jpg":
        return False
    stem = path.stem
    _, _, width = stem.rpartition("_")
    return width.isdigit()


def _last_used(path: Path) -> float:
    """最后访问时间。atime 不可信（noatime 挂载）时回退到修改时间。"""
    try:
        stat = path.stat()
    except OSError:
        return 0.0
    return max(stat.st_atime, stat.st_mtime)


def collect_stale_thumbs(root_path: str | os.PathLike[str], max_age_days: int = THUMB_MAX_AGE_DAYS) -> list[Path]:
    """返回超过 max_age_days 未访问的缩略图缓存文件清单（不删除）。"""
    cache_dir = thumb_cache_dir(root_path)
    if not cache_dir.is_dir():
        return []
    cutoff = time.time() - max_age_days * 86400
    return sorted(p for p in cache_dir.iterdir() if _is_thumb_file(p) and _last_used(p) < cutoff)


def cleanup_stale_thumbs(root_path: str | os.PathLike[str], max_age_days: int = THUMB_MAX_AGE_DAYS, dry_run: bool = True) -> dict:
    """清理过期缩略图缓存。

    dry_run=True 只统计不删除；返回 {'scanned', 'stale', 'removed', 'bytes_freed'}。
    """
    cache_dir = thumb_cache_dir(root_path)
    scanned = sum(1 for p in cache_dir.iterdir() if _is_thumb_file(p)) if cache_dir.is_dir() else 0
    stale = collect_stale_thumbs(root_path, max_age_days)
    removed = 0
    freed = 0
    if not dry_run:
        for path in stale:
            try:
                freed += path.stat().st_size
                path.unlink()
                removed += 1
            except OSError as exc:
                logger.warning("thumb cleanup skipped %s: %s", path, exc)
    return {"scanned": scanned, "stale": len(stale), "removed": removed, "bytes_freed": freed}


def touch_thumb(path: Path) -> None:
    """缓存命中时只刷新访问时间，让"最近用过"在 noatime 文件系统上可追踪。

    保留修改时间不动：路由用「缓存 mtime < 源文件 mtime」判断是否需要重新生成。
    """
    try:
        stat = path.stat()
        os.utime(path, (time.time(), stat.st_mtime))
    except OSError:
        pass
