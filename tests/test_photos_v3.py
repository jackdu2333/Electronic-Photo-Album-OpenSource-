"""
v3 照片接口测试：/api/photos、/api/gallery、/api/photos/<id>/thumb
"""
import base64
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试环境变量（与其他测试文件一致）
os.environ['FLASK_DEBUG'] = 'true'
os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
os.environ['ADMIN_USERS'] = 'admin:TestPass123!'
os.environ['ENABLE_BACKGROUND_INDEX_REBUILD'] = 'false'


def _make_jpeg_bytes() -> bytes:
    import io

    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (64, 48), (120, 40, 40)).save(buf, format='JPEG')
    return buf.getvalue()


class TestPhotosV3:
    """v3 照片接口核心路径"""

    @pytest.fixture
    def env(self):
        """临时上传目录 + 临时库 + 两张真实 JPEG 的 v3 记录 + 测试客户端"""
        from services.database import init_database, set_db_file
        from services.photo_service import PhotoService

        work = tempfile.mkdtemp(prefix='photos-v3-')
        upload_dir = os.path.join(work, 'uploads')
        os.makedirs(upload_dir)
        db_path = os.path.join(work, 'photos.db')

        # 隔离 create_app 启动扫描的数据路径。
        # config 是 import 时固化的单例（.env 值），环境变量对其无效，需直接改属性。
        from config import config as app_config
        saved_config = {key: getattr(app_config, key) for key in (
            'UPLOAD_FOLDER', 'DATABASE_FILE', 'METADATA_FILE', 'DESKTOP_PHOTO_FOLDERS',
            'STARTUP_SCAN', 'AI_AUTO_ANALYZE_INTERVAL',
        )}
        app_config.UPLOAD_FOLDER = upload_dir
        app_config.DATABASE_FILE = db_path
        app_config.METADATA_FILE = os.path.join(work, 'photo_metadata.json')
        app_config.STARTUP_SCAN = False
        app_config.AI_AUTO_ANALYZE_INTERVAL = 0
        os.environ['UPLOAD_FOLDER'] = upload_dir
        os.environ['DATABASE_FILE'] = db_path
        os.environ['METADATA_FILE'] = os.path.join(work, 'photo_metadata.json')
        os.environ['DESKTOP_PHOTO_FOLDERS'] = ''

        set_db_file(db_path)
        init_database(db_path)

        jpeg = _make_jpeg_bytes()
        records = []
        for name, date, month, tags in (
            ('one.jpg', '2024-07-10', 7, '露营'),
            ('two.jpg', '2024-01-05', 1, '室内'),
        ):
            with open(os.path.join(upload_dir, name), 'wb') as f:
                f.write(jpeg)
            records.append(PhotoService.add_imported_photo(name, date, month, tags, 1.0))

        # 全局 registry 可能被其他测试初始化过，显式指向本临时目录
        PhotoService.init_sources(upload_dir, [])

        from app import create_app
        app = create_app()
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        token = base64.b64encode(b'admin:TestPass123!').decode()
        headers = {'Authorization': f'Basic {token}'}

        with app.test_client() as client:
            yield client, headers, records, Path(app.root_path)

        # 清理临时目录与缩略图缓存，恢复 config 单例
        app_config.UPLOAD_FOLDER = saved_config['UPLOAD_FOLDER']
        app_config.DATABASE_FILE = saved_config['DATABASE_FILE']
        app_config.METADATA_FILE = saved_config['METADATA_FILE']
        app_config.STARTUP_SCAN = saved_config['STARTUP_SCAN']
        app_config.AI_AUTO_ANALYZE_INTERVAL = saved_config['AI_AUTO_ANALYZE_INTERVAL']
        shutil.rmtree(work, ignore_errors=True)
        thumbs = Path(app.root_path) / 'cache' / 'thumbs'
        if thumbs.is_dir():
            for record in records:
                for cached in thumbs.glob(f"{record['id']}_*.jpg"):
                    cached.unlink(missing_ok=True)

    def test_photos_requires_auth(self, env):
        """/api/photos 未认证返回 401"""
        client, _, _, _ = env
        assert client.get('/api/photos').status_code == 401

    def test_photos_list_shape(self, env):
        """/api/photos 返回 v3 统一字段"""
        client, headers, records, _ = env
        response = client.get('/api/photos', headers=headers)
        assert response.status_code == 200
        photos = response.get_json()
        assert len(photos) == 2
        first = photos[0]
        for key in ('id', 'display_url', 'source_type', 'date', 'tags'):
            assert key in first
        assert first['source_type'] == 'imported_copy'
        assert first['id'] in {r['id'] for r in records}

    def test_photos_pagination(self, env):
        """/api/photos 支持 limit/offset 分页"""
        client, headers, _, _ = env
        page = client.get('/api/photos?limit=1&offset=1', headers=headers)
        assert page.status_code == 200
        assert len(page.get_json()) == 1

        full = client.get('/api/photos?limit=0&offset=-5', headers=headers)
        assert len(full.get_json()) == 2  # 非法参数回退默认

    def test_photos_source_type_filter(self, env):
        """/api/photos 按 source_type 过滤"""
        client, headers, _, _ = env
        response = client.get('/api/photos?source_type=imported_copy', headers=headers)
        assert response.status_code == 200
        assert len(response.get_json()) == 2

        response = client.get('/api/photos?source_type=desktop_folder', headers=headers)
        assert response.get_json() == []

    def test_gallery_page_shape(self, env):
        """/api/gallery 返回 items/total 分页结构"""
        client, headers, records, _ = env
        response = client.get('/api/gallery?limit=24&offset=0', headers=headers)
        assert response.status_code == 200
        payload = response.get_json()
        assert payload['total'] == 2
        assert len(payload['items']) == 2
        assert payload['tags'] == []  # 未请求 stats 时统计为空

    def test_gallery_stats_and_tag_filter(self, env):
        """/api/gallery tag 过滤与 stats 统计"""
        client, headers, _, _ = env
        response = client.get('/api/gallery?tag=露营&stats=1', headers=headers)
        assert response.status_code == 200
        payload = response.get_json()
        assert payload['total'] == 1
        assert payload['items'][0]['tags'] == '露营'
        tag_keys = {tag['key'] for tag in payload.get('tags', [])}
        # all 由前端拼接，后端只下发真实标签统计
        assert tag_keys == {'露营', '室内'}

    def test_gallery_tag_pagination_offset(self, env):
        """/api/gallery 标签筛选下 offset 越界返回空页且 total 不变"""
        client, headers, _, _ = env
        response = client.get('/api/gallery?tag=露营&limit=24&offset=5', headers=headers)
        assert response.status_code == 200
        payload = response.get_json()
        assert payload['total'] == 1
        assert payload['items'] == []

    def test_gallery_tag_substring_not_matched(self, env):
        """/api/gallery 标签是完整匹配：子串标签不应命中（防 LIKE 通配泄漏）"""
        from services.database import get_db_connection, tag_like_pattern

        client, headers, records, _ = env
        # 给 two.jpg 增加一个含「露营」作为子串的标签「露营装备」
        photo_id = records[1]['id']
        conn = get_db_connection()
        conn.execute("UPDATE photos SET tags = ? WHERE id = ?", ('室内，露营装备', photo_id))
        conn.commit()
        conn.close()

        exact = client.get('/api/gallery?tag=露营', headers=headers).get_json()
        assert exact['total'] == 1
        assert exact['items'][0]['tags'] == '露营'

        wildcard = client.get('/api/gallery?tag=%', headers=headers).get_json()
        assert wildcard['total'] == 0  # % 被转义，不作为通配符
        assert tag_like_pattern('a_b').startswith('%，a\\_b，')

    def test_gallery_tag_legacy_separators(self, env):
        """/api/gallery 历史分隔符（半角逗号/空格/斜杠等）的标签可命中"""
        from services.database import get_db_connection

        client, headers, records, _ = env
        conn = get_db_connection()
        conn.executemany(
            "UPDATE photos SET tags = ? WHERE id = ?",
            [
                ('室内，露营装备', records[0]['id']),   # 子串标签不得命中「露营」
                ('旅行,篝火', records[1]['id']),          # 半角逗号
            ],
        )
        # 追加三种历史分隔风格的照片
        from services.photo_service import PhotoService
        extra = []
        for name, tags in (('sep1.jpg', '全家福 海边'), ('sep2.jpg', '生日/蛋糕'), ('sep3.jpg', '毕业；典礼')):
            path = os.path.join(os.environ['UPLOAD_FOLDER'], name)
            with open(path, 'wb') as f:
                f.write(_make_jpeg_bytes())
            extra.append(PhotoService.add_imported_photo(name, None, None, tags, 1.0))
        conn.commit()
        conn.close()

        def total_of(tag):
            return client.get(f'/api/gallery?tag={tag}', headers=headers).get_json()['total']

        assert total_of('露营') == 0        # 精确匹配，不命中「露营装备」
        assert total_of('篝火') == 1        # 半角逗号
        assert total_of('海边') == 1        # 空格
        assert total_of('蛋糕') == 1        # 斜杠
        assert total_of('典礼') == 1        # 全角分号
        assert total_of('不存在的标签') == 0

    def test_removed_photo_survives_rescan(self, env):
        """移除照片持久化：重新扫描不让已移除照片复活"""
        client, headers, records, _ = env
        photo_id = records[0]['id']

        resp = client.delete(f'/api/photos/{photo_id}', headers=headers)
        assert resp.status_code == 200
        assert client.get(f'/api/photos/{photo_id}', headers=headers).status_code == 404

        rescan = client.post('/api/photo-sources/rescan', headers=headers)
        assert rescan.status_code == 200
        assert client.get(f'/api/photos/{photo_id}', headers=headers).status_code == 404
        # 列表中也不出现
        listing = client.get('/api/photos', headers=headers).get_json()
        assert all(p['id'] != photo_id for p in listing)

    def test_gallery_untagged_filter(self, env):
        """/api/gallery 的 __untagged__ 筛选命中无标签照片（含纯分隔符标签）"""
        from services.database import get_db_connection

        client, headers, records, _ = env
        conn = get_db_connection()
        conn.execute("UPDATE photos SET tags = '' WHERE id = ?", (records[0]['id'],))
        conn.execute("UPDATE photos SET tags = ' ， ' WHERE id = ?", (records[1]['id'],))
        conn.commit()
        conn.close()

        payload = client.get('/api/gallery?tag=__untagged__', headers=headers).get_json()
        assert payload['total'] == 2
        assert len(payload['items']) == 2

    def test_json_notes_migration(self, env):
        """JSON 独有便签一次性并入 SQLite：幂等、跳过不存在照片、清空不复活"""
        import json as json_lib

        from config import config as app_config
        from services.database import AppStateDAO
        from services.metadata import migrate_json_notes_to_db

        client, headers, records, _ = env
        # fixture 的 create_app 启动时已执行过迁移；重置标记以模拟旧版本升级首启
        AppStateDAO.delete('json_notes_migrated')

        # 造 JSON 元数据：两张库内照片 + 一张库外幽灵条目
        payload = {
            'one.jpg': {'note_title': '旧标题', 'note_body': '旧正文'},
            'two.jpg': {'note_body': '旧便签正文'},
            'ghost.jpg': {'note_title': '不应出现'},
        }
        with open(app_config.METADATA_FILE, 'w', encoding='utf-8') as f:
            json_lib.dump(payload, f, ensure_ascii=False)

        stats = migrate_json_notes_to_db()
        assert stats == {'scanned': 2, 'merged': 2}

        photos = {
            p['display_url'].rsplit('/', 2)[-2]: p
            for p in client.get('/api/photos', headers=headers).get_json()
        }
        one = photos[records[0]['id']]
        two = photos[records[1]['id']]
        assert one['note_title'] == '旧标题'
        assert one['note_body'] == '旧正文'
        assert two['note_body'] == '旧便签正文'

        # 一次性标记：再次调用直接跳过（不重灌，幂等）
        assert migrate_json_notes_to_db() == {'scanned': 0, 'merged': 0, 'skipped': True}

        # 清空 DB 备注后接口返回空——JSON 旧值不再复活（含再次启动迁移的场景）
        cleared_resp = client.post('/api/update_photo', json={
            'filename': records[0]['url'], 'date': '', 'tags': '露营',
            'note_title': '', 'note_body': '',
        }, headers=headers)
        assert cleared_resp.status_code == 200
        assert migrate_json_notes_to_db()['skipped'] is True  # 重启后的迁移因标记跳过
        again = client.get('/api/photos', headers=headers).get_json()
        cleared = next(p for p in again if p['display_url'].endswith(records[0]['id'] + '/image'))
        assert cleared['note_title'] == ''
        assert cleared['note_body'] == ''

    def test_gallery_param_clamping(self, env):
        """/api/gallery 非法 limit/offset 被钳制"""
        client, headers, _, _ = env
        response = client.get('/api/gallery?limit=999&offset=-3', headers=headers)
        assert response.status_code == 200
        payload = response.get_json()
        assert payload['total'] == 2
        assert len(payload['items']) == 2  # offset 归零后返回全部

    def test_thumb_returns_jpeg(self, env):
        """/api/photos/<id>/thumb 生成并返回 JPEG 缩略图"""
        client, headers, records, root = env
        photo_id = records[0]['id']
        response = client.get(f'/api/photos/{photo_id}/thumb', headers=headers)
        assert response.status_code == 200
        assert response.mimetype == 'image/jpeg'
        assert (root / 'cache' / 'thumbs' / f'{photo_id}_480.jpg').is_file()

    def test_thumb_width_clamped(self, env):
        """/api/photos/<id>/thumb 宽度参数被钳制到 [160, 960]"""
        client, headers, records, root = env
        photo_id = records[1]['id']
        response = client.get(f'/api/photos/{photo_id}/thumb?w=9999', headers=headers)
        assert response.status_code == 200
        assert (root / 'cache' / 'thumbs' / f'{photo_id}_960.jpg').is_file()

    def test_thumb_unknown_photo_404(self, env):
        """未知照片 id 返回 404"""
        client, headers, _, _ = env
        response = client.get('/api/photos/no_such_id/thumb', headers=headers)
        assert response.status_code == 404
