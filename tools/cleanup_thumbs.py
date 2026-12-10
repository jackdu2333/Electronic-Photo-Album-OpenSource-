#!/usr/bin/env python3
"""清理过期的缩略图缓存。

默认只出清单（dry-run），确认无误后加 --apply 才真正删除。

用法:
    python tools/cleanup_thumbs.py            # 只统计，不删除
    python tools/cleanup_thumbs.py --apply    # 执行删除
    python tools/cleanup_thumbs.py --days 14  # 自定义保留天数
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.thumb_cache import (  # noqa: E402
    THUMB_MAX_AGE_DAYS,
    cleanup_stale_thumbs,
    collect_stale_thumbs,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="清理超过 N 天未访问的缩略图缓存")
    parser.add_argument("--days", type=int, default=THUMB_MAX_AGE_DAYS, help=f"保留天数（默认 {THUMB_MAX_AGE_DAYS}）")
    parser.add_argument("--apply", action="store_true", help="真正删除；不加则只出清单")
    args = parser.parse_args()

    mode = "APPLY（将删除）" if args.apply else "DRY-RUN（只出清单，不删除）"
    print(f"缩略图缓存清理 · {mode} · 保留最近 {args.days} 天内访问过的文件")
    print(f"目录: {ROOT / 'cache' / 'thumbs'}")

    if not args.apply:
        stale = collect_stale_thumbs(ROOT, args.days)
        print(f"过期文件 {len(stale)} 个")
        for path in stale[:50]:
            print(f"  {path.name}")
        if len(stale) > 50:
            print(f"  …… 另有 {len(stale) - 50} 个未列出")
        print("确认无误后加 --apply 执行删除")
        return 0

    result = cleanup_stale_thumbs(ROOT, args.days, dry_run=False)
    print(
        f"扫描 {result['scanned']} 个 · 过期 {result['stale']} 个 · "
        f"已删除 {result['removed']} 个 · 释放 {result['bytes_freed'] / 1024:.0f} KB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
