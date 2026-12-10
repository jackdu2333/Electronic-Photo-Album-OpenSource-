"""
Pytest 测试夹具和共享配置
"""
import os
import sys

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope='session')
def test_env():
    """设置测试环境变量"""
    # 保存原始环境变量
    original_env = {
        'FLASK_DEBUG': os.environ.get('FLASK_DEBUG'),
        'SECRET_KEY': os.environ.get('SECRET_KEY'),
        'ADMIN_USERS': os.environ.get('ADMIN_USERS'),
    }

    # 设置测试环境
    os.environ['FLASK_DEBUG'] = 'true'
    os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
    os.environ['ADMIN_USERS'] = 'admin:TestPass123!'

    yield

    # 恢复原始环境变量
    for key, value in original_env.items():
        if value is not None:
            os.environ[key] = value
        elif key in os.environ:
            del os.environ[key]


@pytest.fixture
def app_instance(test_env, tmp_path):
    """创建 Flask 应用实例。

    经应用工厂显式创建，不依赖模块级 import 副作用，也不需要 reload；
    上传目录与数据库落在每个用例独立的临时目录。
    """
    from app import create_app

    application = create_app()
    application.config['TESTING'] = True
    application.config['UPLOAD_FOLDER'] = str(tmp_path / 'uploads')
    application.config['DATABASE_FILE'] = str(tmp_path / 'photos.db')

    os.makedirs(application.config['UPLOAD_FOLDER'], exist_ok=True)

    yield application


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
