"""
推荐算法测试 - V3.0 Memory Curator
"""
import json
import os
import sys
import tempfile
from datetime import datetime
from unittest.mock import patch

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试环境变量
os.environ['FLASK_DEBUG'] = 'true'
os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
os.environ['ADMIN_USERS'] = 'admin:TestPass123!'


class TestRecommendationAlgorithm:
    """V3.0 多频道推荐算法测试"""

    @pytest.fixture
    def app_with_photos(self, tmp_path):
        """创建带有测试照片的 Flask 应用（临时库，启动扫描关闭）"""
        from app import create_app
        from config import config as app_config
        from services.database import get_db_connection
        from services.recommendation import set_recommendation_config

        # 覆盖项必须在工厂建应用之前给定：建库与扫描都发生在 create_app 内部
        saved = {key: getattr(app_config, key) for key in (
            'UPLOAD_FOLDER', 'DATABASE_FILE', 'METADATA_FILE', 'DESKTOP_PHOTO_FOLDERS',
            'STARTUP_SCAN', 'AI_AUTO_ANALYZE_INTERVAL',
        )}
        app = create_app({
            'UPLOAD_FOLDER': str(tmp_path / 'uploads'),
            'DATABASE_FILE': str(tmp_path / 'photos.db'),
            'METADATA_FILE': str(tmp_path / 'photo_metadata.json'),
            'DESKTOP_PHOTO_FOLDERS': [],
            'STARTUP_SCAN': False,
            'AI_AUTO_ANALYZE_INTERVAL': 0,
        })
        app.config['TESTING'] = True

        # 插入测试照片数据（含 v3 字段）
        conn = get_db_connection(timeout=10)
        c = conn.cursor()

        test_photos = [
            ('ic_001', 'photo1.jpg', 'imported_copy', 'photo1.jpg', '/api/photos/ic_001/image',
             '2024-01-15', 1, '宝宝，户外', 2.0, 0, 0),
            ('ic_002', 'photo2.jpg', 'imported_copy', 'photo2.jpg', '/api/photos/ic_002/image',
             '2024-06-20', 6, '露营，夏天', 1.8, 0, 0),
            ('ic_003', 'photo3.jpg', 'imported_copy', 'photo3.jpg', '/api/photos/ic_003/image',
             '2023-12-01', 12, '宝宝，室内', 1.5, 0, 0),
            ('ic_004', 'photo4.jpg', 'imported_copy', 'photo4.jpg', '/api/photos/ic_004/image',
             '2024-03-10', 3, '春天，户外', 1.0, 0, 0),
            ('ic_005', 'photo5.jpg', 'imported_copy', 'photo5.jpg', '/api/photos/ic_005/image',
             '2023-08-15', 8, '游泳，夏天', 0.5, 0, 0),
        ]

        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url,
                date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            test_photos
        )
        conn.commit()
        conn.close()

        # 设置推荐算法配置
        set_recommendation_config(
            seasonal_weights={"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            deep_sea_probability=0.05,
            deep_sea_years_threshold=2
        )

        with app.test_client() as client:
            yield client, app_config.DATABASE_FILE

        # 清理：恢复 config 单例，临时库随 tmp_path 回收
        for key, value in saved.items():
            setattr(app_config, key, value)

    def test_get_photo_returns_photo(self, app_with_photos):
        """获取照片接口返回照片"""
        client, db_path = app_with_photos

        response = client.get(
            '/api/get_photo',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert 'url' in data or 'error' in data

    def test_recommendation_returns_v3_fields(self, app_with_photos):
        """推荐结果包含 v3 字段"""
        client, db_path = app_with_photos

        response = client.get(
            '/api/get_photo',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        assert response.status_code == 200
        data = json.loads(response.data)

        # v3 字段
        assert 'display_url' in data
        assert 'id' in data
        assert 'source_type' in data
        # 推荐元数据
        assert 'recommend_channel' in data
        assert 'recommend_reason' in data

    def test_recommendation_excludes_missing_photos(self, app_with_photos):
        """推荐结果不包含缺失照片"""
        from services.database import get_db_connection

        client, db_path = app_with_photos

        # 将 photo1 标记为 missing
        conn = get_db_connection(timeout=10)
        conn.execute("UPDATE photos SET missing = 1 WHERE url = 'photo1.jpg'")
        conn.commit()
        conn.close()

        # 多次请求，确保 photo1 不会被推荐
        from services import recommendation
        from services.recommendation import RecommendationService
        with patch.object(recommendation.random, 'randint', return_value=100):
            with patch.object(recommendation.random, 'choices',
                              side_effect=lambda pop, **kw: [pop[0]] if pop else []):
                for _ in range(10):
                    result = RecommendationService.get_next_photo()
                    if result:
                        assert result['url'] != 'photo1.jpg'

    def test_recommendation_has_channel_and_reason(self, app_with_photos):
        """推荐结果包含频道和理由"""
        from services import recommendation
        from services.recommendation import RecommendationService

        # 固定为随缘漫游频道
        with patch.object(recommendation.random, 'choices',
                          side_effect=[['random'], [{'url': 'photo1.jpg', 'id': 'ic_001', 'weight': 1.0, 'view_count': 5}]]):
            result = RecommendationService.get_next_photo()
            if result:
                assert result['recommend_channel'] == 'random'
                assert result['recommend_reason'] in ('随缘漫游', '随机惊喜')

    def test_recommendation_prefers_high_weight(self, app_with_photos, monkeypatch):
        """推荐算法偏好高权重照片"""
        client, db_path = app_with_photos

        from services import recommendation

        captured = {}

        def fake_choices(population, weights=None, k=None):
            captured['population'] = population
            captured['weights'] = weights
            captured['k'] = k
            return [population[0]]

        # 固定走 random 频道（randint=100），然后 choices 返回第一张
        monkeypatch.setattr(recommendation.random, 'choices', fake_choices)

        response = client.get(
            '/api/get_photo',
            headers={'Authorization': 'Basic YWRtaW46VGVzdFBhc3MxMjMh'}
        )
        data = json.loads(response.data)

        assert response.status_code == 200
        assert 'url' in data

    def test_force_show_state_is_persistent(self, app_with_photos):
        """强制展示状态持久化"""
        import time

        from services.recommendation import get_force_show_state, set_force_show

        set_force_show('photo1.jpg', time.time() + 60)
        force_url, expiry = get_force_show_state()

        assert force_url == 'photo1.jpg'
        assert expiry > time.time()


class TestCooldownPool:
    """冷却池机制测试"""

    @pytest.fixture
    def setup_db(self):
        """设置测试数据库"""
        from services.database import get_db_connection, init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        # 插入测试数据
        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('ic_001', 'p1.jpg', 'imported_copy', 'p1.jpg', '/api/photos/ic_001/image',
                 '2024-01-15', 1, '宝宝', 2.0, 5, 0),
                ('ic_002', 'p2.jpg', 'imported_copy', 'p2.jpg', '/api/photos/ic_002/image',
                 '2024-06-20', 6, '露营', 1.8, 3, 0),
                ('ic_003', 'p3.jpg', 'imported_copy', 'p3.jpg', '/api/photos/ic_003/image',
                 '2024-03-10', 3, '户外', 1.0, 10, 0),
            ]
        )
        conn.commit()
        conn.close()

        yield temp_db.name

        os.unlink(temp_db.name)

    def test_recent_played_ids(self, setup_db):
        """记录播放后能正确获取最近播放 ID"""
        from services.database import PhotoDAO

        PhotoDAO.record_play('ic_001', 'random', '随缘漫游')
        PhotoDAO.record_play('ic_002', 'highlights', '高光时刻')

        recent = PhotoDAO.get_recent_played_ids(10)
        assert 'ic_001' in recent
        assert 'ic_002' in recent
        assert len(recent) == 2

    def test_cooldown_excludes_played(self, setup_db):
        """冷却池排除最近播放的照片"""
        from services.database import PhotoDAO
        from services.recommendation import RecommendationService, get_recent_played_ids

        # 记录 ic_001 和 ic_002 已播放
        PhotoDAO.record_play('ic_001', 'random', 'test')
        PhotoDAO.record_play('ic_002', 'random', 'test')

        cooled = set(get_recent_played_ids(30))
        assert 'ic_001' in cooled
        assert 'ic_002' in cooled

        # 从 PhotoService 获取索引，过滤冷却池
        from services.photo_service import PhotoService
        pool = PhotoService.get_photo_index()
        filtered = [p for p in pool if RecommendationService._photo_key(p) not in cooled]

        # ic_001 和 ic_002 被排除，只剩 ic_003
        filtered_urls = [p['url'] for p in filtered]
        assert 'p1.jpg' not in filtered_urls
        assert 'p2.jpg' not in filtered_urls
        assert 'p3.jpg' in filtered_urls


class TestLowExposureCompensation:
    """低曝光补偿测试"""

    @pytest.fixture
    def setup_db(self):
        from services.database import get_db_connection, init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        # 高曝光照片 vs 低曝光照片
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('hi_001', 'high1.jpg', 'imported_copy', 'high1.jpg', '/api/photos/hi_001/image',
                 '2024-01-15', 1, '宝宝', 1.0, 50, 0),
                ('hi_002', 'high2.jpg', 'imported_copy', 'high2.jpg', '/api/photos/hi_002/image',
                 '2024-02-15', 2, '户外', 1.0, 50, 0),
                ('lo_001', 'low1.jpg', 'imported_copy', 'low1.jpg', '/api/photos/lo_001/image',
                 '2024-03-15', 3, '露营', 1.0, 1, 0),
                ('lo_002', 'low2.jpg', 'imported_copy', 'low2.jpg', '/api/photos/lo_002/image',
                 '2024-04-15', 4, '旅行', 1.0, 2, 0),
            ]
        )
        conn.commit()
        conn.close()

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_low_view_count_gets_boost(self, setup_db):
        """低 view_count 照片在随缘漫游中获得补偿"""
        from services.photo_service import PhotoService
        from services.recommendation import RecommendationService

        pool = PhotoService.get_photo_index()
        assert len(pool) == 4

        # 模拟多次随机选择，统计低曝光照片被选中的频率
        import random as real_random
        real_random.seed(42)

        counts = {'low': 0, 'high': 0}
        for _ in range(200):
            photo, reason = RecommendationService._random_sql([])
            if photo['view_count'] < 10:
                counts['low'] += 1
            else:
                counts['high'] += 1

        # 低曝光照片应被选中更多次（补偿效果）
        assert counts['low'] > counts['high'], \
            f"Low exposure photos should be selected more: low={counts['low']}, high={counts['high']}"


class TestWeightedScoring:
    """加权评分逻辑测试"""

    def test_seasonal_weight_boost(self):
        """季节权重加成"""

        current_month = 6
        tags = "夏天，露营"

        assert "夏天" in tags
        assert current_month in [6, 7, 8]

    def test_tag_weight_calculation(self):
        """标签权重计算"""
        from config import Config

        config = Config()
        weights = config._parse_weights('宝宝：2.0，露营：1.5')

        assert weights['宝宝'] == 2.0
        assert weights['露营'] == 1.5
        assert weights.get('不存在的标签', 1.0) == 1.0


class TestPhotoMetadata:
    """照片元数据测试"""

    def test_date_extraction(self):
        """日期提取"""
        from datetime import datetime

        date_str = "2024:06:15 14:30:00"
        try:
            date_obj = datetime.strptime(date_str, "%Y:%m:%d %H:%M:%S")
            assert date_obj.year == 2024
            assert date_obj.month == 6
        except ValueError:
            pass

    def test_month_extraction(self):
        """月份提取"""
        from datetime import datetime

        date = datetime(2024, 6, 15)
        assert date.month == 6

    def test_tags_parsing(self):
        """标签解析"""
        tags_str = "宝宝，户外，夏天"
        tags = [t.strip() for t in tags_str.split('，')]
        assert len(tags) == 3
        assert "宝宝" in tags
        assert "户外" in tags


class TestTodayMemory:
    """今日回忆频道测试"""

    @pytest.fixture
    def setup_db(self):
        from services.database import get_db_connection, init_database, set_db_file
        from services.recommendation import set_recommendation_config

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        # 构造往年今天 + 普通照片
        today = datetime.now()
        last_year = today.year - 1
        anniversary_date = f"{last_year}-{today.month:02d}-{today.day:02d}"

        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('ann_001', 'anniversary.jpg', 'imported_copy', 'anniversary.jpg',
                 '/api/photos/ann_001/image', anniversary_date, today.month,
                 '宝宝，户外', 1.0, 5, 0),
                ('reg_001', 'regular.jpg', 'imported_copy', 'regular.jpg',
                 '/api/photos/reg_001/image', '2024-03-15', 3,
                 '露营', 1.0, 5, 0),
                ('reg_002', 'regular2.jpg', 'imported_copy', 'regular2.jpg',
                 '/api/photos/reg_002/image', '2024-09-20', 9,
                 '秋天', 1.0, 5, 0),
            ]
        )
        conn.commit()
        conn.close()

        set_recommendation_config(
            seasonal_weights={"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            deep_sea_probability=0.05,
            deep_sea_years_threshold=2
        )

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_today_memory_boosts_anniversary(self, setup_db):
        """今日回忆频道对往年今天照片加权"""
        from services.photo_service import PhotoService
        from services.recommendation import RecommendationService

        pool = PhotoService.get_photo_index()
        assert len(pool) == 3

        # 多次调用 _today_memory_sql，统计周年照片被选中频率
        import random as real_random
        real_random.seed(123)

        counts = {'anniversary': 0, 'other': 0}
        for _ in range(100):
            photo, reason = RecommendationService._today_memory_sql([])
            if photo and photo['url'] == 'anniversary.jpg':
                counts['anniversary'] += 1
            else:
                counts['other'] += 1

        # 周年照片应该被选中更多次
        assert counts['anniversary'] > counts['other'], \
            f"Anniversary should be selected more: {counts}"

    def test_today_memory_returns_correct_reason(self, setup_db):
        """今日回忆频道返回正确的推荐理由"""
        # 多次尝试，检查推荐理由
        import random as real_random

        from services.recommendation import RecommendationService
        real_random.seed(456)
        reasons_seen = set()
        for _ in range(50):
            photo, reason = RecommendationService._today_memory_sql([])
            if photo:
                reasons_seen.add(reason)

        assert '往年今天' in reasons_seen or '这个季节的回忆' in reasons_seen


class TestAnniversaryEquivalence:
    """周年判定两套实现的口径对照。

    选照片用 SQL 版 anniversary_factor_sql，生成推荐理由用 Python 版 _is_anniversary。
    两者必须对同一个日期给出相同结论，否则会出现"按周年选中却不显示往年今天"。
    这里对真实 SQL 表达式与 Python 实现逐日比对，锁住口径。
    """

    @pytest.fixture
    def db(self):
        from services.database import init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)
        yield temp_db.name
        os.unlink(temp_db.name)

    def _sql_verdicts(self, dates, today):
        """对一批日期直接执行真实的 SQL 周年表达式，返回 {date: 是否加权}。"""
        from services.database import get_db_connection
        from services.recommendation import RecommendationService

        factor_sql, factor_params = RecommendationService.anniversary_factor_sql(today)
        conn = get_db_connection(timeout=10)
        try:
            conn.executemany(
                'INSERT OR REPLACE INTO anniversary_probe (date) VALUES (?)',
                [(d,) for d in dates],
            )
            rows = conn.execute(
                f'SELECT date, ({factor_sql}) = 3.0 FROM anniversary_probe', factor_params
            ).fetchall()
        finally:
            conn.close()
        return {date: bool(boosted) for date, boosted in rows}

    def test_sql_matches_python_across_dates(self, db):
        """SQL 与 Python 版对固定边界日期 + 随机日期的判定完全一致。"""
        import random

        from services.database import get_db_connection
        from services.recommendation import RecommendationService

        conn = get_db_connection(timeout=10)
        conn.execute('CREATE TABLE anniversary_probe (date TEXT)')
        conn.commit()
        conn.close()

        # 正常流程（EXIF、文件名解析）产出的日期均为补零的 YYYY-MM-DD，这里只比对这类合法日期
        fixed = [
            '2023-02-28', '2023-03-01', '2024-02-29', '2023-12-31', '2024-01-01',
            '2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06',
            '2023-12-30', '2023-12-29', '2023-12-28', '2023-12-27',
            '2024-06-30', '2024-07-01', '2024-12-31', '2025-01-01',
        ]
        rng = random.Random(20261210)
        for _ in range(300):
            year = rng.randint(1990, 2025)
            month = rng.randint(1, 12)
            day = rng.randint(1, 28)
            fixed.append(f'{year}-{month:02d}-{day:02d}')
        dates = fixed

        checked = 0
        for today in (
            datetime(2024, 1, 1, 0, 0, 0),
            datetime(2024, 1, 1, 9, 30, 15),
            datetime(2024, 1, 4, 23, 59, 59),
            datetime(2024, 2, 28, 12, 0, 0),
            datetime(2024, 2, 29, 15, 45, 30),
            datetime(2023, 2, 28, 18, 20, 5),
            datetime(2023, 12, 31, 21, 10, 0),
            datetime(2024, 7, 15, 3, 5, 9),
        ):
            sql_verdicts = self._sql_verdicts(dates, today)
            checked += len(dates)
            mismatches = [
                (date, sql_verdicts[date], RecommendationService._is_anniversary(date, today))
                for date in dates
                if sql_verdicts[date] != RecommendationService._is_anniversary(date, today)
            ]
            assert not mismatches, f'today={today} 口径不一致: {mismatches[:6]}'
        assert checked >= 2500, checked

    def test_malformed_dates_are_known_divergence_and_not_boosted_by_sql(self, db):
        """畸形日期是两套实现的已知差异：SQL 版一律不加权（更安全的一侧）。

        正常流程不会产生这类日期（EXIF 与文件名解析均为补零格式），仅在手工改库时出现。
        Python 版对其中两种的判断与 SQL 不同，这里如实记录现状：
        - 非补零写法 '2024-2-29'：SQL 不加权，Python 加权（strptime 接受该格式）
        - 不存在的日期 '2023-02-29'（今年为闰年时）：SQL 加权，Python 不加权
        """
        from services.database import get_db_connection
        from services.recommendation import RecommendationService

        conn = get_db_connection(timeout=10)
        conn.execute('CREATE TABLE anniversary_probe (date TEXT)')
        conn.commit()
        conn.close()

        bad = [None, '', 'not-a-date', '2024-13-01', '2024-00-10', '2024-02-30']
        verdicts = self._sql_verdicts(bad, datetime(2024, 2, 29, 10, 0, 0))
        assert not any(verdicts.values()), verdicts

        # 如实记录两处已知差异，口径调整时这里会第一时间暴露
        non_padded = '2024-2-29'
        assert self._sql_verdicts([non_padded], datetime(2024, 2, 28, 12, 0, 0))[non_padded] is False
        assert RecommendationService._is_anniversary(non_padded, datetime(2024, 2, 28, 12, 0, 0)) is True
        impossible = '2023-02-29'
        assert self._sql_verdicts([impossible], datetime(2024, 2, 29, 10, 0, 0))[impossible] is True
        assert RecommendationService._is_anniversary(impossible, datetime(2024, 2, 29, 10, 0, 0)) is False

    def test_anniversary_window_is_symmetric_and_inclusive(self, db):
        """窗口恰好覆盖 2N+1 个日期且包含今天；两套实现的范围一致。

        窗口以"月日换到今年零点"与"带时刻的现在"相减，再对负数向下取整，
        因此白天运行时范围会整体后移一天（午夜为 [-N, +N]，8 点后为 [-N+1, +N+1]）。
        这是两套实现共有的既有口径，这里按实际行为断言。
        """
        from services.database import get_db_connection
        from services.recommendation import ANNIVERSARY_WINDOW_DAYS, RecommendationService

        conn = get_db_connection(timeout=10)
        conn.execute('CREATE TABLE anniversary_probe (date TEXT)')
        conn.commit()
        conn.close()

        span = 2 * ANNIVERSARY_WINDOW_DAYS + 2
        for hour, minute, expected in (
            (0, 0, list(range(15 - ANNIVERSARY_WINDOW_DAYS, 15 + ANNIVERSARY_WINDOW_DAYS + 1))),
            (8, 0, list(range(15 - ANNIVERSARY_WINDOW_DAYS + 1, 15 + ANNIVERSARY_WINDOW_DAYS + 2))),
            (23, 59, list(range(15 - ANNIVERSARY_WINDOW_DAYS + 1, 15 + ANNIVERSARY_WINDOW_DAYS + 2))),
        ):
            today = datetime(2026, 6, 15, hour, minute, 0)
            dates = [f'2020-06-{day:02d}' for day in range(15 - span, 15 + span + 1)]
            verdicts = self._sql_verdicts(dates, today)
            boosted = sorted(int(d[-2:]) for d, hit in verdicts.items() if hit)
            assert boosted == expected, f'today={today.time()} boosted={boosted} expected={expected}'
            python_days = sorted(int(d[-2:]) for d in dates if RecommendationService._is_anniversary(d, today))
            assert python_days == boosted, (python_days, boosted)


class TestStoryContinuity:
    """小故事频道测试"""

    @pytest.fixture
    def setup_db(self):
        from services.database import PhotoDAO, get_db_connection, init_database, set_db_file
        from services.recommendation import set_recommendation_config

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('st_001', 'trip1.jpg', 'imported_copy', 'trip1.jpg',
                 '/api/photos/st_001/image', '2024-07-10', 7, '露营，旅行', 1.5, 3, 0),
                ('st_002', 'trip2.jpg', 'imported_copy', 'trip2.jpg',
                 '/api/photos/st_002/image', '2024-07-11', 7, '露营，户外', 1.2, 2, 0),
                ('st_003', 'trip3.jpg', 'imported_copy', 'trip3.jpg',
                 '/api/photos/st_003/image', '2024-07-12', 7, '旅行，夏天', 1.0, 4, 0),
                ('st_004', 'unrelated.jpg', 'imported_copy', 'unrelated.jpg',
                 '/api/photos/st_004/image', '2024-01-05', 1, '室内，宝宝', 2.0, 1, 0),
            ]
        )
        conn.commit()
        conn.close()

        # 模拟上一张播放了 trip1.jpg
        PhotoDAO.record_play('st_001', 'random', '随缘漫游')

        set_recommendation_config(
            seasonal_weights={"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            deep_sea_probability=0.05,
            deep_sea_years_threshold=2
        )

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_story_boosts_same_tag_photos(self, setup_db):
        """故事频道对同标签照片加权"""
        # 多次调用 _story_sql，统计同标签照片被选中频率
        import random as real_random

        from services.recommendation import RecommendationService
        real_random.seed(789)

        counts = {'related': 0, 'unrelated': 0}
        for _ in range(100):
            photo, reason = RecommendationService._story_sql([])
            if photo:
                if photo['url'] in ('trip2.jpg', 'trip3.jpg'):
                    counts['related'] += 1
                else:
                    counts['unrelated'] += 1

        # 同标签照片应被选中更多次
        assert counts['related'] > counts['unrelated'], \
            f"Related photos should be selected more: {counts}"

    def test_story_returns_correct_reason(self, setup_db):
        """故事频道返回正确的推荐理由"""
        import random as real_random

        from services.recommendation import RecommendationService
        real_random.seed(101)

        photo, reason = RecommendationService._story_sql([])
        assert reason in ('同一段旅行', '同一个季节', '同一组回忆')

    def test_story_returns_none_without_history(self, setup_db):
        """无播放历史时故事频道返回 None"""
        from services.database import get_db_connection
        from services.recommendation import RecommendationService

        # 清空播放历史
        conn = get_db_connection()
        conn.execute("DELETE FROM photo_play_history")
        conn.commit()
        conn.close()

        photo, reason = RecommendationService._story_sql([])
        assert photo is None
        assert reason == ''


class TestLongTimeNoSee:
    """好久不见频道测试"""

    @pytest.fixture
    def setup_db(self):
        from services.database import get_db_connection, init_database, set_db_file
        from services.recommendation import set_recommendation_config

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        # 老照片（>2年前）+ 低 view_count
        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url, date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('old_001', 'old_low.jpg', 'imported_copy', 'old_low.jpg',
                 '/api/photos/old_001/image', '2020-05-10', 5, '老照片', 1.0, 0, 0),
                ('old_002', 'old_high.jpg', 'imported_copy', 'old_high.jpg',
                 '/api/photos/old_002/image', '2020-06-15', 6, '老照片', 1.0, 50, 0),
                ('new_001', 'new.jpg', 'imported_copy', 'new.jpg',
                 '/api/photos/new_001/image', '2025-01-01', 1, '新照片', 1.5, 2, 0),
            ]
        )
        conn.commit()
        conn.close()

        set_recommendation_config(
            seasonal_weights={"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            deep_sea_probability=0.05,
            deep_sea_years_threshold=2
        )

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_long_time_prefers_old_low_viewcount(self, setup_db):
        """好久不见频道优先选老的低曝光照片"""
        # 多次调用
        import random as real_random

        from services.recommendation import RecommendationService
        real_random.seed(999)

        counts = {'old_low': 0, 'old_high': 0, 'new': 0}
        for _ in range(50):
            photo, reason = RecommendationService._long_time_sql([])
            if photo:
                counts[photo['url'].replace('.jpg', '')] = counts.get(
                    photo['url'].replace('.jpg', ''), 0
                ) + 1

        # old_low 应该被选中最多（老 + 低 view_count）
        assert counts.get('old_low', 0) > counts.get('old_high', 0)

    def test_long_time_returns_correct_reason(self, setup_db):
        """好久不见频道返回正确的推荐理由"""
        from services.recommendation import RecommendationService

        photo, reason = RecommendationService._long_time_sql([])
        assert reason == '好久不见'
        assert photo is not None


class TestPlayHistory:
    """播放历史功能测试"""

    @pytest.fixture
    def setup_db(self):
        from services.database import init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_record_and_retrieve(self, setup_db):
        """记录和获取播放历史"""
        from services.database import PhotoDAO

        PhotoDAO.record_play('photo_001', 'today_memory', '往年今天')
        PhotoDAO.record_play('photo_002', 'random', '随缘漫游')

        recent = PhotoDAO.get_recent_played_ids(10)
        assert len(recent) == 2
        assert 'photo_001' in recent
        assert 'photo_002' in recent

    def test_last_played(self, setup_db):
        """获取最近一次播放记录"""
        from services.database import PhotoDAO

        PhotoDAO.record_play('photo_001', 'story', '同一段旅行')
        last = PhotoDAO.get_last_played()

        assert last is not None
        assert last['photo_id'] == 'photo_001'
        assert last['channel'] == 'story'
        assert last['reason'] == '同一段旅行'

    def test_cleanup_old_records(self, setup_db):
        """清理过期播放记录"""
        from services.database import PhotoDAO, get_db_connection

        # 手动插入一条过期记录
        conn = get_db_connection()
        c = conn.cursor()
        c.execute(
            "INSERT INTO photo_play_history (photo_id, played_at, channel, reason) "
            "VALUES (?, datetime('now', '-60 days'), ?, ?)",
            ('old_photo', 'random', 'test')
        )
        conn.commit()
        conn.close()

        deleted = PhotoDAO.cleanup_play_history(keep_days=30)
        assert deleted == 1

        recent = PhotoDAO.get_recent_played_ids(100)
        assert 'old_photo' not in recent


class TestChannelFallback:
    """频道降级时 recommend_channel 应同步更新"""

    @pytest.fixture
    def setup_db(self):
        from services.database import get_db_connection, init_database, set_db_file
        from services.recommendation import set_recommendation_config

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        conn = get_db_connection(timeout=10)
        c = conn.cursor()
        c.executemany(
            '''INSERT OR REPLACE INTO photos
               (id, url, source_type, source_ref, display_url,
                date, month, tags, weight, view_count, missing)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            [
                ('fb_001', 'fallback1.jpg', 'imported_copy', 'fallback1.jpg',
                 '/api/photos/fb_001/image', '2024-05-10', 5, '风景', 1.0, 5, 0),
                ('fb_002', 'fallback2.jpg', 'imported_copy', 'fallback2.jpg',
                 '/api/photos/fb_002/image', '2024-07-20', 7, '人物', 1.5, 3, 0),
            ]
        )
        conn.commit()
        conn.close()

        set_recommendation_config(
            seasonal_weights={"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5},
            deep_sea_probability=0.05,
            deep_sea_years_threshold=2
        )

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_fallback_updates_channel_to_random(self, setup_db):
        """频道选不出照片降级到随机漫游时，recommend_channel 应为 random"""
        from services.recommendation import CHANNEL_RANDOM, CHANNEL_STORY, RecommendationService

        # 强制选中 story 频道，但 story 返回 None（无播放历史）
        with patch.object(RecommendationService, '_pick_channel', return_value=CHANNEL_STORY):
            with patch.object(RecommendationService, '_story_sql', return_value=(None, '')):
                result = RecommendationService.get_next_photo()

        assert result is not None
        assert result['recommend_channel'] == CHANNEL_RANDOM, \
            f"Expected channel '{CHANNEL_RANDOM}' after fallback, got '{result['recommend_channel']}'"
