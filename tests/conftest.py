"""
Pytest 测试夹具和共享配置
"""
import os
import sys

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 测试环境必须在「收集阶段」就绪，不能等夹具：
# - config 是 import 时固化的单例，测试模块在收集时就会 import 它，SECRET_KEY 缺失会直接报收集错误；
# - app 模块在 import 时会创建应用实例并扫描 config 指向的数据库，
#   PHOTO_FRAME_TESTING 让它跳过，测试一律经 create_app(覆盖项) 用临时库建实例。
os.environ['PHOTO_FRAME_TESTING'] = '1'
os.environ.setdefault('FLASK_DEBUG', 'true')
os.environ.setdefault('SECRET_KEY', 'test-secret-key-for-testing-only-12345678')
os.environ.setdefault('ADMIN_USERS', 'admin:TestPass123!')


@pytest.fixture(scope='session')
def test_env():
    """固定测试环境变量，结束后恢复原值"""
    original_env = {
        'FLASK_DEBUG': os.environ.get('FLASK_DEBUG'),
        'SECRET_KEY': os.environ.get('SECRET_KEY'),
        'ADMIN_USERS': os.environ.get('ADMIN_USERS'),
    }

    os.environ['FLASK_DEBUG'] = 'true'
    os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
    os.environ['ADMIN_USERS'] = 'admin:TestPass123!'

    yield

    for key, value in original_env.items():
        if value is not None:
            os.environ[key] = value
        elif key in os.environ:
            del os.environ[key]


@pytest.fixture
def app_instance(test_env, tmp_path):
    """创建 Flask 应用实例，数据路径全部指向本用例的临时目录。

    create_app 会把覆盖项写回 config 单例，而服务层（数据库、上传目录）只认该单例，
    所以必须经工厂参数传入——事后改 app.config 对服务层不生效。
    结束时恢复单例，避免泄漏到后续用例。
    """
    from app import create_app
    from config import config as app_config

    saved = {
        key: getattr(app_config, key)
        for key in (
            'UPLOAD_FOLDER', 'DATABASE_FILE', 'METADATA_FILE', 'DESKTOP_PHOTO_FOLDERS',
            'STARTUP_SCAN', 'AI_AUTO_ANALYZE_INTERVAL',
        )
    }
    application = create_app({
        'UPLOAD_FOLDER': str(tmp_path / 'uploads'),
        'DATABASE_FILE': str(tmp_path / 'photos.db'),
        'METADATA_FILE': str(tmp_path / 'photo_metadata.json'),
        'DESKTOP_PHOTO_FOLDERS': [],
        'STARTUP_SCAN': False,
        'AI_AUTO_ANALYZE_INTERVAL': 0,
    })
    application.config['TESTING'] = True

    yield application

    for key, value in saved.items():
        setattr(app_config, key, value)


@pytest.fixture
def client(app_instance):
    """创建 Flask 测试客户端"""
    with app_instance.test_client() as c:
        yield c


@pytest.fixture
def auth_headers():
    """Basic Auth 请求头"""
    import base64
    credentials = 'admin:TestPass123!'
    encoded = base64.b64encode(credentials.encode()).decode()
    return {'Authorization': f'Basic {encoded}'}
