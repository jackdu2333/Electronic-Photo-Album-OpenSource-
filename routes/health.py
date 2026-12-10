"""
健康检查路由模块
提供 Kubernetes 兼容的健康检查端点
"""
import logging
import os
import shutil
import threading
import time
from datetime import datetime

from flask import Blueprint, current_app, jsonify

from services.database import get_db_connection
from services.photo_service import PhotoService
from services.thumb_cache import thumb_cache_dir

logger = logging.getLogger(__name__)

health_bp = Blueprint('health', __name__)

# 目录统计的缓存时长：/health 免鉴权，照片与缩略图上万后逐次全量遍历会带来可观磁盘 I/O。
# 探活只需趋势，不需要精确到每次请求。
_DIR_STATS_TTL_SECONDS = 30
_dir_stats_lock = threading.Lock()
# 每个（目录类型, 目录路径）独立缓存与计时，key 缺失即未缓存
_dir_stats_cache: dict = {}


def _safe_error(exc: Exception) -> str:
    """对外只给异常类型，不带消息正文（可能含宿主机路径），详情进日志。"""
    return f'error: {type(exc).__name__}'


def _cached_dir_stats(name: str, compute) -> dict:
    """目录统计的 30 秒缓存封装；compute 抛错时不缓存，下次请求重试。"""
    with _dir_stats_lock:
        entry = _dir_stats_cache.get(name)
        if entry and time.time() - entry["at"] < _DIR_STATS_TTL_SECONDS:
            return entry["value"]
    value = compute()
    with _dir_stats_lock:
        _dir_stats_cache[name] = {"at": time.time(), "value": value}
    return value


def _upload_dir_stats() -> dict:
    """上传目录的文件数与剩余空间，30 秒内复用上次结果。"""
    upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/photos')

    def compute():
        if not os.path.exists(upload_folder):
            raise FileNotFoundError(upload_folder)
        files = [f for f in os.listdir(upload_folder)
                 if os.path.isfile(os.path.join(upload_folder, f))]
        disk = shutil.disk_usage(upload_folder)
        return {"count": len(files), "free_bytes": disk.free}

    # key 带上目录路径：同一进程内切换数据目录（如测试的不同 tmp_path）时不串缓存
    return _cached_dir_stats(('upload', os.path.abspath(upload_folder)), compute)


def _thumb_dir_stats() -> dict:
    """缩略图缓存的文件数与体积，30 秒内复用上次结果（目录不存在视为空）。"""
    cache_dir = thumb_cache_dir(current_app.root_path)

    def compute():
        if not cache_dir.is_dir():
            raise FileNotFoundError(cache_dir)
        thumbs = [p for p in cache_dir.iterdir() if p.is_file()]
        return {"count": len(thumbs), "bytes": sum(p.stat().st_size for p in thumbs)}

    return _cached_dir_stats(('thumbs', str(cache_dir)), compute)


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
        health['checks']['database'] = _safe_error(e)
        logger.error(f'Health check DB error: {e}')

    # ── 2. 存储目录 + 磁盘剩余空间 ─────────────────────────────
    try:
        stats = _upload_dir_stats()
        free_gb = stats["free_bytes"] / (1024 ** 3)
        storage_status = f'ok ({stats["count"]} files, {free_gb:.1f} GB free)'
        # 磁盘剩余不足 500 MB 时降级为 warning
        if free_gb < 0.5:
            health['status'] = 'degraded'
            storage_status = f'warning: low disk ({free_gb:.2f} GB free)'
        health['checks']['storage'] = storage_status
    except FileNotFoundError:
        health['status'] = 'unhealthy'
        health['checks']['storage'] = 'error: upload folder not found'
    except Exception as e:
        health['checks']['storage'] = _safe_error(e)
        logger.error(f'Health check storage error: {e}')

    # ── 3. 内存照片索引 ─────────────────────────────────────────
    try:
        index_count = PhotoService.get_count()
        health['checks']['photo_index'] = f'ok ({index_count} photos)'
    except Exception as e:
        health['checks']['photo_index'] = _safe_error(e)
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
        health['checks']['frontend_assets'] = _safe_error(e)
        logger.error(f'Health check frontend assets error: {e}')

    # ── 5. 运行观测信息 ─────────────────────────────────────────
    # 以下为观测项，取不到只记录、不影响整体健康判定。
    try:
        stats = _thumb_dir_stats()
        health['checks']['thumb_cache'] = f'{stats["count"]} files, {stats["bytes"] / 1048576:.1f} MB'
    except FileNotFoundError:
        health['checks']['thumb_cache'] = 'empty'
    except Exception as e:
        health['checks']['thumb_cache'] = _safe_error(e)

    try:
        from services.ai_service import auto_analysis_queue_depth
        queue = auto_analysis_queue_depth()
        health['checks']['ai_queue'] = (
            f"pending={queue['pending']}, analyzing={queue['analyzing']}, "
            f"exhausted={queue['exhausted']}"
        )
    except Exception as e:
        health['checks']['ai_queue'] = _safe_error(e)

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
        logger.error(f'Readiness check error: {e}')
        return jsonify({'status': 'not ready', 'error': type(e).__name__}), 503
