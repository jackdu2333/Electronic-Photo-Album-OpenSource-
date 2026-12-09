#!/usr/bin/env python3
"""小批量处理启用后新加入的未分析照片。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import config
from services.ai_service import process_auto_analysis
from services.database import init_database, set_db_file
from services.photo_service import PhotoService


def main() -> int:
    parser = argparse.ArgumentParser(description='自动分析新加入的照片')
    parser.add_argument('--limit', type=int, default=3, help='单次最多处理数量（1-10）')
    args = parser.parse_args()

    set_db_file(config.DATABASE_FILE)
    init_database()
    PhotoService.init_sources(
        upload_folder=config.UPLOAD_FOLDER,
        desktop_folders=config.DESKTOP_PHOTO_FOLDERS,
    )
    result = process_auto_analysis(limit=args.limit)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
