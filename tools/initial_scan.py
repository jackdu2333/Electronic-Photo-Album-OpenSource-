#!/usr/bin/env python3
"""一次性照片库全量扫描（容器/多 worker 部署的显式入口）。

在 PHOTO_SCAN_ON_STARTUP=false 时，由部署入口在启动 Gunicorn 之前执行一次：

    python tools/initial_scan.py

单进程部署（开发、桌面端）不需要它——应用启动时默认自行扫描。

注意：app 模块在导入时就会执行 create_app() 并按 PHOTO_SCAN_ON_STARTUP
完成扫描，本脚本导入它即可，不要再调用 create_app()（会二次扫描）。
"""
import os
import sys
from pathlib import Path

# 强制打开启动扫描（本脚本的意义所在），必须在导入 app 之前设置
os.environ['PHOTO_SCAN_ON_STARTUP'] = 'true'

# 测试模式下 app 模块不创建模块级实例（见 app.py 末尾），导入后不会扫描。
# 本脚本的意义就是扫描，所以先摘掉该标记再导入——注意必须只走「导入」这一条路：
# 若既摘掉标记又显式调用 create_app()，模块级实例会先扫一遍，形成双次扫描。
os.environ.pop('PHOTO_FRAME_TESTING', None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 导入即完成建库与全量扫描（app.py 模块级 create_app()）
import app  # noqa: F401,E402

if __name__ == '__main__':
    print('Initial scan complete.')
    sys.exit(0)
