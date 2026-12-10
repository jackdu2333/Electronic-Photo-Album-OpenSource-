"""
Digital Photo Frame - 主应用入口

模块化架构版本 2.0
从单体结构重构为模块化结构，保持向后兼容
"""
import logging
import os
import threading
import time
from datetime import timedelta
from logging.handlers import RotatingFileHandler

from flask import Flask
from markupsafe import escape
from werkzeug.exceptions import HTTPException

from auth import auth
from config import config
from extensions import init_extensions
from routes import register_blueprints

# 导入服务层用于初始化
from services.database import init_database, set_db_file
from services.image import ImageValidator
from services.metadata import set_metadata_file
from services.photo_service import PhotoService
from services.recommendation import set_recommendation_config


def setup_logging(app: Flask):
    """配置日志系统"""
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    LOG_DIR = os.path.join(BASE_DIR, 'logs')

    # 只在目录不存在时创建；权限用 0775（属主与同组可写）。Docker 里日志目录是挂载卷，
    # 已存在时不得改动宿主机目录的权限。
    if not os.path.exists(LOG_DIR):
        os.makedirs(LOG_DIR, mode=0o775, exist_ok=True)

    try:
        handler = RotatingFileHandler(
            os.path.join(LOG_DIR, 'app.log'),
            maxBytes=config.LOG_MAX_SIZE_MB * 1024 * 1024,
            backupCount=config.LOG_BACKUP_COUNT
        )
        handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        ))
        handler.setLevel(logging.INFO)
        app.logger.addHandler(handler)
    except Exception as e:
        app.logger.warning(f"Could not initialize file logger: {e}")
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.INFO)
        app.logger.addHandler(stream_handler)

    app.logger.setLevel(logging.INFO)
    app.logger.info('Digital Photo Frame starting up (v2.0 modular)...')


def create_app(config_obj=None):
    """
    应用工厂函数

    Args:
        config_obj: 覆盖项，支持 config.py 的属性名（UPLOAD_FOLDER / DATABASE_FILE /
            STARTUP_SCAN / AI_AUTO_ANALYZE_INTERVAL 等）。不传则沿用全局 config。

    Returns:
        Flask 应用实例
    """
    app = Flask(__name__)

    # 服务层通过模块级全局变量取路径（set_db_file 等），只认 config 单例的属性，
    # 所以覆盖必须写回同一个对象，而不只是 app.config。
    overrides = dict(config_obj or {})
    if overrides:
        for key, value in overrides.items():
            setattr(config, key, value)

    # --- 基础配置 ---
    app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
    app.config['MAX_CONTENT_LENGTH'] = config.max_content_length
    app.secret_key = config.SECRET_KEY

    # CSRF Protection Configuration
    app.config['WTF_CSRF_ENABLED'] = True
    app.config['WTF_CSRF_SECRET_KEY'] = config.SECRET_KEY
    app.config['WTF_CSRF_TIME_LIMIT'] = 3600
    app.config['WTF_CSRF_SSL_STRICT'] = not config.DEBUG
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
    # 会话 Cookie 显式加固：HttpOnly 防 XSS 窃取，SameSite=Lax 防 CSRF。
    # SECURE 由 SESSION_COOKIE_SECURE 控制，默认关闭：纯内网 HTTP 下开启会导致无法登录。
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = config.SESSION_COOKIE_SECURE

    # --- 日志配置 ---
    setup_logging(app)

    # --- 初始化认证 ---
    auth.init_app(app)
    auth.set_users(config.ADMIN_USERS, hash_passwords=True)

    # --- 初始化扩展 ---
    # 先注册认证，再注册 CSRF，这样未认证写请求优先返回 401/302，而不是先触发 CSRF 400
    init_extensions(app)

    # --- 确保上传目录存在 ---
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # --- 配置服务层全局变量 ---
    # 数据库
    set_db_file(config.DATABASE_FILE)

    # 元数据
    set_metadata_file(config.METADATA_FILE)

    # 推荐算法配置
    set_recommendation_config(
        seasonal_weights={
            "current": config.SEASONAL_WEIGHT_CURRENT,
            "adjacent": config.SEASONAL_WEIGHT_ADJACENT,
            "other": config.SEASONAL_WEIGHT_OTHER,
            "none": config.SEASONAL_WEIGHT_NONE
        },
        deep_sea_probability=config.DEEP_SEA_PROBABILITY,
        deep_sea_years_threshold=config.DEEP_SEA_YEARS_THRESHOLD
    )

    # --- 注册蓝图 ---
    register_blueprints(app)

    # --- 启动时初始化 ---
    with app.app_context():
        # 初始化数据库
        init_database()

        # v3.0: 初始化照片源并构建索引
        PhotoService.init_sources(
            upload_folder=app.config['UPLOAD_FOLDER'],
            desktop_folders=config.DESKTOP_PHOTO_FOLDERS,
        )
        # 全量扫描可通过 PHOTO_SCAN_ON_STARTUP=false 关闭（多 worker 部署改为
        # 入口显式执行 tools/initial_scan.py，避免每个 worker 重复扫描）
        if config.STARTUP_SCAN:
            scan_started = time.monotonic()
            scan_stats = PhotoService.rescan(tag_weights=config.TAG_WEIGHTS)
            app.logger.info(
                f"Startup scan finished in {time.monotonic() - scan_started:.2f}s: {scan_stats}"
            )
        else:
            app.logger.info("Startup scan skipped (PHOTO_SCAN_ON_STARTUP=false)")

        # JSON 便签一次性并入 SQLite（幂等，只填空位）；此后运行时不再读 JSON
        from services.metadata import migrate_json_notes_to_db
        merge_started = time.monotonic()
        merge_stats = migrate_json_notes_to_db()
        if merge_stats['merged']:
            app.logger.info(
                f"JSON note migration merged {merge_stats['merged']} photos "
                f"(scanned {merge_stats['scanned']}) in {time.monotonic() - merge_started:.2f}s"
            )

        # AI 自动分析后台执行器：周期处理新照片。是否真正分析仍由 /admin/ai 的
        # 自动化开关决定；多 worker 重复调用由 analyze_photo 的领取锁兜底。
        if config.AI_AUTO_ANALYZE_INTERVAL > 0:
            def _ai_auto_worker(app_obj, interval):
                from services.ai_service import process_auto_analysis
                while True:
                    time.sleep(interval)
                    try:
                        with app_obj.app_context():
                            stats = process_auto_analysis(limit=3)
                            if stats.get('processed'):
                                app_obj.logger.info(f"AI auto analysis: {stats}")
                    except Exception as exc:
                        app_obj.logger.warning(f"AI auto analysis failed: {type(exc).__name__}: {exc}")

            threading.Thread(
                target=_ai_auto_worker, args=(app, config.AI_AUTO_ANALYZE_INTERVAL),
                daemon=True, name='ai-auto-analyzer',
            ).start()
            app.logger.info(f"AI auto analyzer started (interval={config.AI_AUTO_ANALYZE_INTERVAL}s)")

        app.logger.info(
            f"Startup complete. Photos: {PhotoService.get_count()}."
        )

    # --- 错误处理器 ---

    @app.errorhandler(404)
    def not_found(error):
        from flask import jsonify, request
        if request.path.startswith('/api/'):
            return jsonify({'error': '资源不存在', 'path': request.path}), 404
        return '<div id="page-error-banner">404 - 资源不存在</div>', 404

    @app.errorhandler(500)
    def internal_error(error):
        from flask import jsonify, request
        app.logger.error(f'Internal server error: {error}')
        if request.path.startswith('/api/'):
            return jsonify({'error': '服务器内部错误'}), 500
        return '<div id="page-error-banner">500 - 服务器内部错误</div>', 500

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        from flask import jsonify, request
        if request.path.startswith('/api/'):
            return jsonify({'error': error.description}), error.code

        # description 可能来自请求（如 414 的文案），拼进 HTML 前必须转义
        return f'<div id="page-error-banner">{error.code} - {escape(error.description)}</div>', error.code

    @app.errorhandler(Exception)
    def handle_exception(error):
        from flask import jsonify, request
        app.logger.error(f'Unhandled exception: {error}')
        if request.path.startswith('/api/'):
            return jsonify({'error': '服务器内部错误'}), 500
        return '<div id="page-error-banner">服务器内部错误，请稍后重试</div>', 500

    return app


# 为向后兼容（尤其是测试）提供的工具函数
def allowed_file(filename):
    """检查文件扩展名是否允许"""
    return ImageValidator.is_allowed(filename)


def validate_image_mime(file_stream):
    """验证图片的 MIME 类型"""
    return ImageValidator.validate_mime(file_stream)


# 创建应用实例。
# 测试环境跳过：模块级实例会在 import 时对 config 指向的库做全量扫描并启动后台线程，
# 而 conftest 要等到夹具阶段才能给出隔离路径，届时真实库已被读写。
# 测试一律经 create_app(覆盖项) 显式建实例；生产入口（gunicorn app:app、桌面端）不受影响。
if os.environ.get('PHOTO_FRAME_TESTING') != '1':
    app = create_app()

if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    port = int(os.environ.get('PORT', os.environ.get('FLASK_RUN_PORT', '5000')))
    # 绑定地址可配：默认 0.0.0.0 兼容 Docker/云平台部署；
    # 桌面客户端（desktop/main.js）会显式传 FLASK_HOST=127.0.0.1 避免局域网暴露
    host = os.environ.get('FLASK_HOST', '0.0.0.0')
    app.logger.info(f"Starting in {'DEBUG' if debug_mode else 'PRODUCTION'} mode on {host}:{port}")
    app.run(host=host, port=port, debug=debug_mode)
