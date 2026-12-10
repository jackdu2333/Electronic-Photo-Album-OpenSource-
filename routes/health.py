"""
健康检查路由模块
提供 Kubernetes 兼容的健康检查端点
"""
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from flask import Blueprint, current_app, jsonify

from services.database import get_db_connection
from services.photo_service import PhotoService

logger = logging.getLogger(__name__)

health_bp = Blueprint('health', __name__)


@health_bp.route('/health')
def health_check():
    """
    健康检查端点 - 用于监控和负载均衡

    检查项目：
    - 数据库连接（实际执行查询）
    - 存储空间（目录存在 + 磁盘剩余）
    - 照片索引（内存中照片数量）
    """
    from services.theme_catalog import app_version
    health = {
        'status': 'healthy',
        'version': app_version(),
        'timestamp': datetime.now().isoformat(),
        'checks': {}
    }

    # ── 1. 数据库连接 ──────────────────────────────────────────
    try:
        conn = get_db_connection(timeout=5)
        try:
            c = conn.cursor()
            c.execute('SELECT COUNT(*) FROM photos')
            count = c.fetchone()[0]
            health['checks']['database'] = f'ok ({count} photos)'
        finally:
            conn.close()
    except Exception as e:
        health['status'] = 'unhealthy'
        health['checks']['database'] = f'error: {str(e)}'
        logger.error(f'Health check DB error: {e}')

    # ── 2. 存储目录 + 磁盘剩余空间 ─────────────────────────────
    try:
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/photos')
        if not os.path.exists(upload_folder):
            health['status'] = 'unhealthy'
            health['checks']['storage'] = f'error: {upload_folder} not found'
        else:
            files = [f for f in os.listdir(upload_folder)
                     if os.path.isfile(os.path.join(upload_folder, f))]
            disk = shutil.disk_usage(upload_folder)
            free_gb = disk.free / (1024 ** 3)
            storage_status = f'ok ({len(files)} files, {free_gb:.1f} GB free)'
            # 磁盘剩余不足 500 MB 时降级为 warning
            if free_gb < 0.5:
                health['status'] = 'degraded'
                storage_status = f'warning: low disk ({free_gb:.2f} GB free)'
            health['checks']['storage'] = storage_status
    except Exception as e:
        health['checks']['storage'] = f'error: {str(e)}'
        logger.error(f'Health check storage error: {e}')

    # ── 3. 内存照片索引 ─────────────────────────────────────────
    try:
        index_count = PhotoService.get_count()
        health['checks']['photo_index'] = f'ok ({index_count} photos)'
    except Exception as e:
        health['checks']['photo_index'] = f'error: {str(e)}'
        logger.error(f'Health check index error: {e}')

    # ── 4. React 前端构建产物 ───────────────────────────────────
    # 展示页只由 React 引擎渲染，产物缺失会让首页 503。部署后必须确认此项 ok。
    try:
        from services.theme_catalog import frame_asset_urls
        if frame_asset_urls():
            health['checks']['frontend_assets'] = 'ok'
        else:
            health['status'] = 'unhealthy'
            health['checks']['frontend_assets'] = 'error: React build missing (static/frame)'
    except Exception as e:
        health['status'] = 'unhealthy'
        health['checks']['frontend_assets'] = f'error: {str(e)}'
        logger.error(f'Health check frontend assets error: {e}')

    # ── 5. 运行观测信息 ─────────────────────────────────────────
    # 以下为观测项，取不到只记录、不影响整体健康判定。
    try:
        cache_dir = Path(current_app.root_path) / 'cache' / 'thumbs'
        if cache_dir.is_dir():
            files = [p for p in cache_dir.iterdir() if p.is_file()]
            total = sum(p.stat().st_size for p in files)
            health['checks']['thumb_cache'] = f'{len(files)} files, {total / 1048576:.1f} MB'
        else:
            health['checks']['thumb_cache'] = 'empty'
    except Exception as e:
        health['checks']['thumb_cache'] = f'error: {str(e)}'

    try:
        from services.ai_service import auto_analysis_queue_depth
        queue = auto_analysis_queue_depth()
        health['checks']['ai_queue'] = (
            f"pending={queue['pending']}, analyzing={queue['analyzing']}, "
            f"exhausted={queue['exhausted']}"
        )
    except Exception as e:
        health['checks']['ai_queue'] = f'error: {str(e)}'

    status_code = 503 if health['status'] == 'unhealthy' else 200
    return jsonify(health), status_code


@health_bp.route('/health/live')
def liveness_check():
    """
    存活检查 - Kubernetes 用

    只要应用进程活着就返回 200
    """
    return jsonify({'status': 'alive'}), 200


@health_bp.route('/health/ready')
def readiness_check():
    """
    就绪检查 - Kubernetes 用

    检查数据库是否可用
    """
    try:
        conn = get_db_connection(timeout=5)
        try:
            c = conn.cursor()
            c.execute('SELECT 1')
        finally:
            conn.close()
        return jsonify({'status': 'ready'}), 200
    except Exception as e:
        return jsonify({'status': 'not ready', 'error': str(e)}), 503
