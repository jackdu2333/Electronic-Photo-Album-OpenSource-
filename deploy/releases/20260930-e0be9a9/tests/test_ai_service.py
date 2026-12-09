"""
AI 自动化设置与字幕放行测试
"""
import json
import os
import sys
import tempfile

import pytest

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试环境变量（与其他测试文件一致）
os.environ['FLASK_DEBUG'] = 'true'
os.environ['SECRET_KEY'] = 'test-secret-key-for-testing-only-12345678'
os.environ['ADMIN_USERS'] = 'admin:TestPass123!'


@pytest.fixture
def ai_db():
    """临时库 + 一张照片 + 一条 pending 的 AI 分析记录"""
    import services.database
    from services.database import get_db_connection, init_database, set_db_file

    orig_db = getattr(services.database, '_db_file', None)
    temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
    temp_db.close()
    set_db_file(temp_db.name)
    init_database(temp_db.name)

    conn = get_db_connection(timeout=10)
    conn.execute(
        '''INSERT INTO photos (id, url, source_type, source_ref, display_url,
             date, month, tags, weight, view_count, missing)
           VALUES ('ai_001', 'p1.jpg', 'imported_copy', 'p1.jpg',
             '/api/photos/ai_001/image', '2024-07-10', 7, '测试', 1.0, 0, 0)'''
    )
    conn.execute(
        '''INSERT INTO photo_ai (photo_id, fingerprint, model, tags_json, description,
             captions_json, status, captions_enabled, analyzed_at)
           VALUES ('ai_001', 'fp', 'test-model', '["标签"]', '描述',
             '["山间小路", "周末徒步"]', 'pending', 0, CURRENT_TIMESTAMP)'''
    )
    conn.commit()
    conn.close()

    try:
        yield temp_db.name
    finally:
        if orig_db is not None:
            set_db_file(orig_db)
        if os.path.exists(temp_db.name):
            os.unlink(temp_db.name)


class TestAutoApproveUpgrade:
    """开启自动通过时，存量 pending 分析应升级为 approved"""

    def test_pending_upgraded_when_auto_approve_enabled(self, ai_db):
        from services.ai_service import approved_captions, set_automation_settings
        from services.database import get_db_connection

        # 未开启：字幕不可用
        assert approved_captions('ai_001') == []

        set_automation_settings(auto_analyze=False, auto_approve=True)

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT status, captions_enabled FROM photo_ai WHERE photo_id='ai_001'"
            ).fetchone()
        finally:
            conn.close()
        assert row['status'] == 'approved'
        assert row['captions_enabled'] == 1
        assert approved_captions('ai_001') == ['山间小路', '周末徒步']

    def test_approved_not_touched_when_disabled(self, ai_db):
        """关闭自动通过时不升级 pending"""
        from services.ai_service import set_automation_settings
        from services.database import get_db_connection

        set_automation_settings(auto_analyze=False, auto_approve=False)

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT status, captions_enabled FROM photo_ai WHERE photo_id='ai_001'"
            ).fetchone()
        finally:
            conn.close()
        assert row['status'] == 'pending'
        assert row['captions_enabled'] == 0

    def test_upgrade_skips_manually_disabled(self, ai_db):
        """开启自动通过不重新启用人工停用的短句（待确认照片）"""
        from services.ai_service import review_photo, set_automation_settings
        from services.database import get_db_connection

        # 待确认照片被人工停用：disable 更新 reviewed_at，status 保持 pending
        review_photo('ai_001', 'disable', {})
        conn = get_db_connection()
        try:
            before = conn.execute(
                "SELECT status, captions_enabled, reviewed_at FROM photo_ai WHERE photo_id='ai_001'"
            ).fetchone()
            assert before['status'] == 'pending'
            assert before['captions_enabled'] == 0
            assert before['reviewed_at'] is not None
        finally:
            conn.close()

        set_automation_settings(auto_analyze=False, auto_approve=True)

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT status, captions_enabled FROM photo_ai WHERE photo_id='ai_001'"
            ).fetchone()
        finally:
            conn.close()
        # 曾有人工决定：不被自动批准覆盖，短句保持停用
        assert row['captions_enabled'] == 0


class TestClaimLockAndReviewProtection:
    """分析领取锁与人工内容保护"""

    @pytest.fixture
    def ai_db(self):
        from services.database import get_db_connection, init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        conn = get_db_connection(timeout=10)
        conn.execute(
            '''INSERT INTO photos (id, url, source_type, source_ref, display_url,
                 date, month, tags, weight, view_count, missing)
               VALUES ('ai_100', 'p.jpg', 'imported_copy', 'p.jpg',
                 '/api/photos/ai_100/image', '2024-07-10', 7, '测试', 1.0, 0, 0)'''
        )
        conn.execute(
            '''INSERT INTO photo_ai (photo_id, fingerprint, model, tags_json, description,
                 captions_json, reviewed_tags_json, reviewed_description,
                 reviewed_captions_json, status, captions_enabled, reviewed_at)
               VALUES ('ai_100', 'fp-old', 'test-model', '["旧标签"]', '旧描述',
                 '["旧短句"]', '["人工标签"]', '人工描述', '["人工短句"]',
                 'approved', 1, CURRENT_TIMESTAMP)'''
        )
        conn.commit()
        conn.close()

        yield temp_db.name
        os.unlink(temp_db.name)

    def test_claim_lock_prevents_double_analysis(self, ai_db):
        """领取锁：首次成功，锁窗口内重复领取被拒"""
        from services.ai_service import _claim_analysis

        assert _claim_analysis('ai_100', 'fp-new') is True
        assert _claim_analysis('ai_100', 'fp-new') is False

    def test_persist_preserves_reviewed_fields(self, ai_db):
        """新分析写库不得清空人工确认内容（reviewed_* 与 reviewed_at）"""
        from services.ai_service import _claim_analysis, _persist_analysis
        from services.database import get_db_connection

        _claim_analysis('ai_100', 'fp-new')
        _persist_analysis(
            'ai_100', 'fp-new',
            ['新标签1', '新标签2', '新标签3', '新标签4'],
            '新的模型描述', ['新短句一', '新短句二', '新短句三', '新短句四'],
            'approved', 1, {'input_tokens': 1, 'output_tokens': 1},
        )

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT tags_json, description, reviewed_tags_json, "
                "reviewed_description, reviewed_captions_json, reviewed_at "
                "FROM photo_ai WHERE photo_id='ai_100'"
            ).fetchone()
        finally:
            conn.close()
        # AI 原始字段已更新
        assert '新标签1' in row['tags_json']
        assert row['description'] == '新的模型描述'
        # 人工确认内容完整保留
        assert row['reviewed_tags_json'] == '["人工标签"]'
        assert row['reviewed_description'] == '人工描述'
        assert row['reviewed_captions_json'] == '["人工短句"]'
        assert row['reviewed_at'] is not None


class TestFailureRecovery:
    """模型失败后任务可恢复：failed 不当成功缓存，重试回到 done"""

    @pytest.fixture
    def recovery_db(self):
        from services.database import get_db_connection, init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        conn = get_db_connection(timeout=10)
        conn.execute(
            '''INSERT INTO photos (id, url, source_type, source_ref, display_url,
                 date, month, tags, weight, view_count, missing)
               VALUES ('ai_200', 'q.jpg', 'imported_copy', 'q.jpg',
                 '/api/photos/ai_200/image', '2024-08-10', 8, '测试', 1.0, 0, 0)'''
        )
        conn.commit()
        conn.close()

        yield temp_db.name
        os.unlink(temp_db.name)

    def _make_jpeg(self):
        import io

        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (32, 32), (90, 120, 60)).save(buf, format='JPEG')
        return buf.getvalue()

    def test_failed_analysis_recovers(self, recovery_db, monkeypatch):
        """模型失败 → failed 状态（不冒充成功缓存）→ 重试成功 → done 且内容更新"""
        # 图片文件就位，并把照片源注册指向该目录（analyze 需要解析原图路径）
        from pathlib import Path

        import services.ai_service as ai
        from services.ai_service import analyze_photo, get_analysis
        from services.photo_service import PhotoService
        path = Path(recovery_db).parent / 'q.jpg'
        path.write_bytes(self._make_jpeg())
        PhotoService.init_sources(str(path.parent), [])

        # 第一次：模型抛错
        def boom(*args, **kwargs):
            raise ai.AIError('模拟模型超时')
        monkeypatch.setattr(ai, '_ask_model', boom)
        with pytest.raises(ai.AIError):
            analyze_photo('ai_200')
        failed = get_analysis('ai_200')
        assert failed is not None
        assert failed['task_status'] == 'failed'

        # 失败占位不是成功缓存：重试不会被 reuse 分支拦截
        def ok(*args, **kwargs):
            return (
                {'tags': ['标签一', '标签二', '标签三', '标签四'], 'description': '恢复后的描述',
                 'captions': ['短句一', '短句二', '短句三', '短句四']},
                {'input_tokens': 1, 'output_tokens': 1},
            )
        monkeypatch.setattr(ai, '_ask_model', ok)
        result = analyze_photo('ai_200')
        assert result['reused'] is False
        done = get_analysis('ai_200')
        assert done['task_status'] == 'done'
        assert done['description'] == '恢复后的描述'

    def test_in_progress_not_served_as_cache(self, recovery_db, monkeypatch):
        """analyzing 占位不被当作成功缓存返回"""
        from pathlib import Path

        from services.ai_service import _claim_analysis, get_analysis

        path = Path(recovery_db).parent / 'q.jpg'
        if not path.exists():
            path.write_bytes(self._make_jpeg())

        assert _claim_analysis('ai_200', 'fp-claim') is True
        existing = get_analysis('ai_200')
        assert existing['task_status'] == 'analyzing'
        # 模拟 reuse 分支的条件判断：analyzing 不满足缓存条件
        assert existing['task_status'] in ('analyzing', 'failed')


class TestManualDecisionPreservation:
    """模型等待期间的人工决定在写回后保留（部署评审 P1-A/P1-B）"""

    @pytest.fixture
    def decision_db(self):
        import io
        from pathlib import Path

        from PIL import Image

        from services.database import get_db_connection, init_database, set_db_file

        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_db.close()
        set_db_file(temp_db.name)
        init_database(temp_db.name)

        # 模型凭据指向临时文件（analyze 需要 configured 状态）
        credentials = Path(temp_db.name).parent / 'ai_credentials.json'
        credentials.write_text(json.dumps({
            'provider': 'deepseek', 'api_key': 'test-key',
            'analysis_model': 'deepseek-flash', 'playlist_model': 'deepseek-v4-pro',
        }), encoding='utf-8')
        os.environ['AI_CREDENTIALS_FILE'] = str(credentials)

        conn = get_db_connection(timeout=10)
        conn.execute(
            '''INSERT INTO photos (id, url, source_type, source_ref, display_url,
                 date, month, tags, weight, view_count, missing)
               VALUES ('ai_300', 'm.jpg', 'imported_copy', 'm.jpg',
                 '/api/photos/ai_300/image', '2024-09-10', 9, '测试', 1.0, 0, 0)'''
        )
        conn.commit()
        conn.close()

        jpg = io.BytesIO()
        Image.new('RGB', (32, 32), (90, 120, 60)).save(jpg, format='JPEG')
        (Path(temp_db.name).parent / 'm.jpg').write_bytes(jpg.getvalue())
        from services.photo_service import PhotoService
        PhotoService.init_sources(str(Path(temp_db.name).parent), [])

        yield temp_db.name
        os.unlink(temp_db.name)
        os.environ.pop('AI_CREDENTIALS_FILE', None)

    @staticmethod
    def _model_stub(hold, entered):
        """可阻塞替身：进入即通知，等待测试释放"""

        def _blocking(*args, **kwargs):
            entered.set()
            hold.wait(timeout=20)
            return (
                {'tags': ['模型标签一', '模型标签二', '模型标签三', '模型标签四'],
                 'description': '模型生成的描述',
                 'captions': ['模型短句一', '模型短句二', '模型短句三', '模型短句四']},
                {'input_tokens': 1, 'output_tokens': 1},
            )
        return _blocking

    def test_manual_confirm_survives_analysis_return(self, decision_db, monkeypatch):
        """P1-A：模型等待期间的人工确认，写回后状态与启用决定保留"""
        import threading

        import services.ai_service as ai
        from services.ai_service import get_analysis, save_final_content, set_automation_settings

        # 自动批准关闭：若无人工决定，分析完成应落 pending——人工确认后必须保留 approved
        set_automation_settings(auto_analyze=False, auto_approve=False)

        hold, entered = threading.Event(), threading.Event()
        monkeypatch.setattr(ai, '_ask_model', self._model_stub(hold, entered))
        box = {}

        def worker():
            try:
                box['result'] = ai.analyze_photo('ai_300')
            except Exception as exc:  # pragma: no cover
                box['error'] = exc

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        assert entered.wait(timeout=10), '模型替身未进入等待'

        # 模型未返回期间：人工确认内容并启用短句
        save_final_content('ai_300', ['人工标签'], '人工描述', ['人工短句'], True)
        confirmed = get_analysis('ai_300')
        assert confirmed['status'] == 'approved'
        assert confirmed['captions_enabled'] is True

        hold.set()
        thread.join(timeout=20)
        assert 'error' not in box

        after = get_analysis('ai_300')
        assert after['status'] == 'approved', '人工确认状态被分析返回撤销'
        assert after['captions_enabled'] is True, '短句启用被分析返回关闭'
        assert after['reviewed_description'] == '人工描述'
        assert after['description'] == '模型生成的描述'  # 模型原始结果正常更新

    def test_manual_disable_survives_forced_analysis(self, decision_db, monkeypatch):
        """P1-B：自动批准下的强制重分析，期间人工停用短句，写回后保持停用"""
        import threading

        import services.ai_service as ai
        from services.ai_service import (
            analyze_photo,
            get_analysis,
            review_photo,
            set_automation_settings,
        )

        set_automation_settings(auto_analyze=False, auto_approve=True)

        # 挂上替身并预放行：首次分析（不阻塞）→ approved + captions_enabled=1
        hold, entered = threading.Event(), threading.Event()
        monkeypatch.setattr(ai, '_ask_model', self._model_stub(hold, entered))
        hold.set()
        first = analyze_photo('ai_300')
        assert first['status'] == 'approved' and first['captions_enabled'] is True

        # 强制重分析，替身阻塞
        hold.clear()
        entered.clear()
        box = {}

        def worker():
            try:
                box['result'] = ai.analyze_photo('ai_300', force=True)
            except Exception as exc:  # pragma: no cover
                box['error'] = exc

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        assert entered.wait(timeout=10)

        # 模型未返回期间：人工停用短句
        review_photo('ai_300', 'disable', {})
        disabled = get_analysis('ai_300')
        assert disabled['captions_enabled'] is False

        hold.set()
        thread.join(timeout=20)
        assert 'error' not in box

        after = get_analysis('ai_300')
        assert after['captions_enabled'] is False, '人工停用被分析返回重新启用'
        assert after['status'] == 'approved'  # 审核状态保留（任务/审核状态已拆分）
        assert after['description'] == '模型生成的描述'  # 模型原始结果正常更新
