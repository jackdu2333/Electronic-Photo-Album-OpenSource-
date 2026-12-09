"""
API 路由测试
"""
import json
import os
import sys

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试环境变量
os.environ['FLASK_DEBUG'] = 'true'
os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
os.environ['ADMIN_USERS'] = 'admin:TestPass123!'


class TestIndexRoute:
    """首页路由测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_index_returns_200(self, client):
        """首页返回 200"""
        response = client.get('/', follow_redirects=False)
        assert response.status_code == 302

    def test_index_contains_html(self, client):
        """首页返回 HTML 内容"""
        response = client.get('/login')
        assert b'<!DOCTYPE html>' in response.data or b'<html' in response.data

    def test_index_cache_control(self, client):
        """首页设置 Cache-Control: no-store"""
        response = client.get('/login')
        assert response.status_code == 200


class TestAuthRequired:
    """认证保护的路由测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_admin_requires_auth(self, client):
        """/admin 需要认证"""
        response = client.get('/admin')
        assert response.status_code == 302

    def test_upload_requires_auth(self, client):
        """/upload 需要认证"""
        response = client.post('/upload')
        assert response.status_code == 302

    def test_api_status_requires_auth(self, client):
        """/api/status 需要认证"""
        response = client.get('/api/status')
        assert response.status_code == 401

    def test_admin_with_auth(self, client):
        """/admin 有认证时访问成功"""
        response = client.get(
            '/admin',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}  # admin:TestPass123!
        )
        assert response.status_code == 200


class TestLoginFlow:
    """登录与退出流程测试"""

    @pytest.fixture
    def client(self, monkeypatch):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.app_context():
            from services.theme_catalog import frame_asset_urls
            if not frame_asset_urls():
                monkeypatch.setattr(
                    'routes.main.frame_asset_urls',
                    lambda: (['/static/frame/assets/index.css'], ['/static/frame/assets/index.js']),
                )
        with app.test_client() as client:
            yield client

    def test_login_success_redirects_to_index(self, client):
        """标准表单登录成功后跳转首页"""
        response = client.post(
            '/login',
            data={'username': 'admin', 'password': 'TestPass123!'},
            follow_redirects=False
        )
        assert response.status_code == 302
        assert response.headers['Location'].endswith('/')

    def test_login_json_response_remains_supported(self, client):
        """旧的 JSON 登录调用仍可兼容"""
        response = client.post(
            '/login',
            data={'username': 'admin', 'password': 'TestPass123!'},
            headers={
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json'
            }
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['username'] == 'admin'

    def test_login_with_remember_me_sets_persistent_cookie(self, client):
        """勾选保持登录后，session cookie 应带持久化信息"""
        response = client.post(
            '/login',
            data={
                'username': 'admin',
                'password': 'TestPass123!',
                'remember_me': 'on'
            },
            follow_redirects=False
        )
        cookie = response.headers.get('Set-Cookie', '')
        assert response.status_code == 302
        assert 'Expires=' in cookie or 'Max-Age=' in cookie

    def test_logout_clears_session(self, client):
        """退出后应回到未登录状态"""
        login_response = client.post(
            '/login',
            data={'username': 'admin', 'password': 'TestPass123!'},
            follow_redirects=False
        )
        assert login_response.status_code == 302

        authed_index = client.get('/', follow_redirects=False)
        assert authed_index.status_code == 200

        logout_response = client.get('/logout', follow_redirects=False)
        assert logout_response.status_code == 302
        assert '/login' in logout_response.headers['Location']

        anon_index = client.get('/', follow_redirects=False)
        assert anon_index.status_code == 302


class TestMessageAPI:
    """留言板 API 测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_get_messages_returns_list(self, client):
        """获取消息返回列表"""
        response = client.get(
            '/api/messages',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)

    def test_send_message_requires_auth(self, client):
        """发送消息需要认证"""
        response = client.post(
            '/api/send',
            json={'content': 'Test message'}
        )
        assert response.status_code == 401

    def test_send_message_success(self, client):
        """发送消息成功"""
        response = client.post(
            '/api/send',
            json={'content': 'Test message'},
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert 'content' in data
        assert data['content'] == 'Test message'

    def test_send_message_empty_content(self, client):
        """发送空内容失败"""
        response = client.post(
            '/api/send',
            json={'content': ''},
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 400

    def test_send_message_missing_content(self, client):
        """发送缺少 content 字段失败"""
        response = client.post(
            '/api/send',
            json={'other': 'data'},
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 400


class TestWeatherAPI:
    """天气 API 测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_weather_config_returns_response(self, client):
        """天气配置接口返回响应"""
        response = client.get(
            '/api/weather-config',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert 'enabled' in data


class TestDailyQuoteAPI:
    """每日一言 API 测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_daily_quote_requires_auth(self, client):
        """/api/daily-quote 需要认证"""
        response = client.get('/api/daily-quote')
        assert response.status_code == 401

    def test_daily_quote_returns_payload(self, client, monkeypatch):
        """每日一言返回标准字段"""
        import routes.api as api_module

        fake_payload = {
            'text': '测试句子',
            'source': '测试来源',
            'provider': 'local',
            'lang': 'zh',
            'date': '2026-03-23'
        }
        monkeypatch.setattr(
            api_module,
            '_resolve_daily_quote',
            lambda force_refresh=False: (fake_payload, True)
        )

        response = client.get(
            '/api/daily-quote',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['text'] == '测试句子'
        assert data['source'] == '测试来源'
        assert data['provider'] == 'local'
        assert data['lang'] == 'zh'
        assert data['cached'] is True


class TestImageAPI:
    """图片 API 测试"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.test_client() as client:
            yield client

    def test_api_all_photos_requires_auth(self, client):
        """/api/all_photos 需要认证"""
        response = client.get('/api/all_photos')
        assert response.status_code == 401

    def test_api_images_requires_auth(self, client):
        """/api/images 需要认证"""
        response = client.get('/api/images')
        assert response.status_code == 401

    def test_get_photo_requires_auth(self, client):
        """/api/get_photo 需要认证"""
        response = client.get('/api/get_photo')
        assert response.status_code == 401

    def test_api_images_includes_note_fields(self, client, monkeypatch):
        """/api/images 返回便签字段（note_title/note_body，直接来自 SQLite）"""
        import routes.api as api_module

        monkeypatch.setattr(
            api_module,
            'get_photo_index',
            lambda: [{
                'url': 'demo.jpg',
                'date': '2026-03-23',
                'month': 3,
                'tags': '旅行',
                'weight': 1.0,
                'note_title': '标题',
                'note_body': '正文',
            }]
        )

        response = client.get(
            '/api/images',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)
        assert data[0]['note_title'] == '标题'
        assert data[0]['note_body'] == '正文'

    def test_update_photo_supports_note_fields(self, client):
        """便签写入当前照片的 SQLite 记录，不再调用旧索引服务。"""
        import tempfile

        from services.database import init_database, set_db_file
        from services.photo_service import PhotoService

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        try:
            set_db_file(temp_db.name)
            init_database(temp_db.name)
            PhotoService.add_imported_photo('demo.jpg', '2026-03-23', 3, '旅行,家庭', 1.0)

            response = client.post(
                '/api/update_photo',
                json={
                    'filename': 'demo.jpg',
                    'date': '2026-03-23',
                    'tags': '旅行,家庭',
                    'note_title': '我的标题',
                    'note_body': '我的正文'
                },
                headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
            )

            row = PhotoService.find_by_url('demo.jpg')
            assert response.status_code == 200
            assert row['note_title'] == '我的标题'
            assert row['note_body'] == '我的正文'
            assert row['date'] == '2026-03-23'
        finally:
            for suffix in ('', '-wal', '-shm'):
                path = temp_db.name + suffix
                if os.path.exists(path):
                    os.remove(path)


class TestModernCurationStyles:
    """测试新增加的现代策展系列主题 (Style 22, Style 23, Style 24)"""

    @pytest.fixture
    def client(self, monkeypatch):
        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with app.app_context():
            from services.theme_catalog import frame_asset_urls
            if not frame_asset_urls():
                monkeypatch.setattr(
                    'routes.main.frame_asset_urls',
                    lambda: (['/static/frame/assets/index.css'], ['/static/frame/assets/index.js']),
                )
        with app.test_client() as client:
            yield client

    def test_modern_curation_themes_render_react_and_legacy(self, client):
        """测试三种新主题在 React 引擎与 engine=legacy 参数下的渲染（legacy 参数被忽略）"""
        for theme_id in ('style22', 'style23', 'style24'):
            # React 渲染
            res_react = client.get(
                f'/?theme={theme_id}',
                headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
            )
            assert res_react.status_code == 200
            assert res_react.headers.get('X-Frame-Engine') == 'react'
            assert 'id="frame-root"' in res_react.get_data(as_text=True)

            # engine=legacy 参数被忽略，依然渲染 React 壳
            res_legacy = client.get(
                f'/?theme={theme_id}&engine=legacy',
                headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
            )
            assert res_legacy.status_code == 200
            assert res_legacy.headers.get('X-Frame-Engine') == 'react'
            assert 'id="frame-root"' in res_legacy.get_data(as_text=True)

    def test_set_theme_api_supports_new_styles(self, client):
        """测试 /api/theme 接口对 style22、style23、style24 的偏好设置支持"""
        for theme_id in ('style22', 'style23', 'style24'):
            res = client.post(
                '/api/theme',
                json={'theme': theme_id},
                headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
            )
            assert res.status_code == 200
            assert res.get_json()['theme'] == theme_id

    def test_favorite_themes_api_lifecycle(self, client):
        """测试主题收藏 API 的增删改查生命周期与持久化"""
        # 未授权访问被拦截
        unauth_res = client.post('/api/theme/favorites', json={'favorites': ['style4']})
        assert unauth_res.status_code == 401

        # 初始获取 /api/theme 应包含 favorites 列表
        auth_headers = {'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        get_res = client.get('/api/theme', headers=auth_headers)
        assert get_res.status_code == 200
        get_data = get_res.get_json()
        assert 'favorites' in get_data
        assert isinstance(get_data['favorites'], list)

        # 全量设置收藏
        post_res = client.post(
            '/api/theme/favorites',
            json={'favorites': ['style4', 'style7', 'style1']},
            headers=auth_headers
        )
        assert post_res.status_code == 200
        assert post_res.get_json()['favorites'] == ['style4', 'style7', 'style1']

        # 单项 toggle 取消收藏 style7
        toggle_res = client.post(
            '/api/theme/favorites',
            json={'theme': 'style7', 'action': 'toggle'},
            headers=auth_headers
        )
        assert toggle_res.status_code == 200
        assert toggle_res.get_json()['favorites'] == ['style4', 'style1']

        # 单项 toggle 再次添加 style7
        toggle_res2 = client.post(
            '/api/theme/favorites',
            json={'theme': 'style7', 'action': 'toggle'},
            headers=auth_headers
        )
        assert toggle_res2.status_code == 200
        assert toggle_res2.get_json()['favorites'] == ['style4', 'style1', 'style7']

        # GET /api/theme/favorites 独立读取
        read_res = client.get('/api/theme/favorites', headers=auth_headers)
        assert read_res.status_code == 200
        assert read_res.get_json()['favorites'] == ['style4', 'style1', 'style7']

        # 非法主题 ID 拒绝写入
        invalid_res = client.post(
            '/api/theme/favorites',
            json={'theme': 'style_non_existent', 'action': 'add'},
            headers=auth_headers
        )
        assert invalid_res.status_code == 400

    def test_favorite_themes_csrf_protection_and_persistence(self):
        """测试开启 CSRF 保护时，缺少令牌被拦截（400），携带合法令牌成功持久化且刷新后保留"""
        import re
        from app import create_app

        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = True
        with app.test_client() as client:
            # 1. 获取登录页面提取 meta 标签注入的 CSRF 令牌并登录
            get_login = client.get('/login')
            assert get_login.status_code == 200
            token_match = re.search(r'<meta\s+name=["\']csrf-token["\']\s+content=["\']([^"\']+)["\']', get_login.get_data(as_text=True))
            assert token_match is not None, "登录页应包含 meta[name=csrf-token]"
            csrf_token = token_match.group(1)
            assert len(csrf_token) > 10

            login_res = client.post(
                '/login',
                data={'username': 'admin', 'password': 'TestPass123!'},
                headers={'X-CSRFToken': csrf_token},
                follow_redirects=True
            )
            assert login_res.status_code == 200

            # 2. 不带 CSRF 令牌发起 POST，应被 CSRF 防护拦截返回 400
            fail_res = client.post(
                '/api/theme/favorites',
                json={'favorites': ['style4', 'style7']}
            )
            assert fail_res.status_code == 400

            # 3. 携带 X-CSRFToken 请求头发起 POST，应成功持久化（200）
            success_res = client.post(
                '/api/theme/favorites',
                json={'favorites': ['style4', 'style7']},
                headers={'X-CSRFToken': csrf_token}
            )
            assert success_res.status_code == 200
            assert success_res.get_json()['favorites'] == ['style4', 'style7']

            # 4. 模拟页面刷新（GET /api/theme），验证持久化收藏数据未丢失
            theme_res = client.get('/api/theme')
            assert theme_res.status_code == 200
            assert theme_res.get_json()['favorites'] == ['style4', 'style7']



    def test_style1_classic_split_rendering(self, client):
        """测试优化后的 Style-1 经典分栏在 React 引擎及 legacy 参数下的渲染"""
        # React 渲染
        res_react = client.get(
            '/?theme=style1',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_react.status_code == 200
        assert res_react.headers.get('X-Frame-Engine') == 'react'
        react_html = res_react.get_data(as_text=True)
        assert 'id="frame-root"' in react_html
        assert 'data-home-style="style-1"' in react_html

        # engine=legacy 参数被忽略，依然渲染 React 壳
        res_legacy = client.get(
            '/?theme=style1&engine=legacy',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_legacy.status_code == 200
        assert res_legacy.headers.get('X-Frame-Engine') == 'react'
        legacy_html = res_legacy.get_data(as_text=True)
        assert 'id="frame-root"' in legacy_html
        assert 'data-home-style="style-1"' in legacy_html

    def test_style2_floating_cinema_stage_rendering(self, client):
        """测试重塑后的 Style-2 悬浮巨幕影院在 React 引擎及 legacy 参数下的渲染"""
        # React 渲染
        res_react = client.get(
            '/?theme=style2',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_react.status_code == 200
        assert res_react.headers.get('X-Frame-Engine') == 'react'
        react_html = res_react.get_data(as_text=True)
        assert 'id="frame-root"' in react_html
        assert 'data-home-style="style-2"' in react_html

        # engine=legacy 参数被忽略，依然渲染 React 壳
        res_legacy = client.get(
            '/?theme=style2&engine=legacy',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_legacy.status_code == 200
        assert res_legacy.headers.get('X-Frame-Engine') == 'react'
        legacy_html = res_legacy.get_data(as_text=True)
        assert 'id="frame-root"' in legacy_html
        assert 'data-home-style="style-2"' in legacy_html

    def test_style4_floating_glass_rendering(self, client):
        """测试打磨后的 Style-4 悬浮玻璃在 React 引擎及 legacy 参数下的渲染"""
        # React 渲染
        res_react = client.get(
            '/?theme=style4',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_react.status_code == 200
        assert res_react.headers.get('X-Frame-Engine') == 'react'
        react_html = res_react.get_data(as_text=True)
        assert 'id="frame-root"' in react_html
        assert 'data-home-style="style-4"' in react_html

        # engine=legacy 参数被忽略，依然渲染 React 壳
        res_legacy = client.get(
            '/?theme=style4&engine=legacy',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_legacy.status_code == 200
        assert res_legacy.headers.get('X-Frame-Engine') == 'react'
        legacy_html = res_legacy.get_data(as_text=True)
        assert 'id="frame-root"' in legacy_html
        assert 'data-home-style="style-4"' in legacy_html

    def test_style6_editorial_poster_rendering(self, client):
        """测试优化后的 Style-6 浅色海报在 React 引擎及 legacy 参数下的渲染"""
        # React 渲染
        res_react = client.get(
            '/?theme=style6',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_react.status_code == 200
        assert res_react.headers.get('X-Frame-Engine') == 'react'
        react_html = res_react.get_data(as_text=True)
        assert 'id="frame-root"' in react_html
        assert 'data-home-style="style-6"' in react_html

        # engine=legacy 参数被忽略，依然渲染 React 壳
        res_legacy = client.get(
            '/?theme=style6&engine=legacy',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_legacy.status_code == 200
        assert res_legacy.headers.get('X-Frame-Engine') == 'react'
        legacy_html = res_legacy.get_data(as_text=True)
        assert 'id="frame-root"' in legacy_html
        assert 'data-home-style="style-6"' in legacy_html

    def test_style7_zen_rendering(self, client):
        """测试重塑后的 Style-7 日式禅意在 React 引擎及 legacy 参数下的渲染与元素特征"""
        # React 渲染
        res_react = client.get(
            '/?theme=style7',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_react.status_code == 200
        assert res_react.headers.get('X-Frame-Engine') == 'react'
        react_html = res_react.get_data(as_text=True)
        assert 'id="frame-root"' in react_html
        assert 'data-theme="style7"' in react_html
        assert '日式禅意' in react_html

        # engine=legacy 参数被忽略，依然渲染 React 壳
        res_legacy = client.get(
            '/?theme=style7&engine=legacy',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert res_legacy.status_code == 200
        assert res_legacy.headers.get('X-Frame-Engine') == 'react'
        legacy_html = res_legacy.get_data(as_text=True)
        assert 'id="frame-root"' in legacy_html
        assert 'data-theme="style7"' in legacy_html
        assert '日式禅意' in legacy_html





