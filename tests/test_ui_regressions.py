"""首批 UI 稳定性修复的回归约束。"""
import base64
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("FLASK_DEBUG", "true")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-testing-only-12345678")
os.environ.setdefault("ADMIN_USERS", "admin:TestPass123!")


def _auth_headers():
    token = base64.b64encode(b"admin:TestPass123!").decode()
    return {"Authorization": f"Basic {token}"}


def test_html_404_has_visible_error_banner():
    """非 API 的 404 必须呈现可见错误，而非静默落入首页。"""
    from app import create_app

    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    response = app.test_client().get("/missing-page", headers=_auth_headers())

    assert response.status_code == 404
    assert b'id="page-error-banner"' in response.data
    assert b"404 -" in response.data


def test_main_template_has_explicit_slideshow_state_container():
    """加载、空相册与请求失败必须共享一个可替换的状态容器（React 主屏）。"""
    home_view = (ROOT / "frontend" / "src" / "views" / "HomeView.tsx").read_text()
    home_css = (ROOT / "frontend" / "src" / "markup" / "home.css").read_text()

    assert 'id="slideshow-status"' in home_view
    assert 'id="slideshow-retry"' in home_view
    assert "#slideshow-retry[hidden]" in home_css


def test_slideshow_and_chat_share_safe_keyboard_rules():
    """输入区不会触发轮播：键盘切图统一经 FrameApp 的 interactive 守卫。"""
    source = (ROOT / "frontend" / "src" / "FrameApp.tsx").read_text()

    assert "const interactive = (node: EventTarget | null)" in source
    assert "node.isContentEditable" in source
    assert "['INPUT', 'TEXTAREA', 'SELECT'].includes(node.tagName)" in source
    assert "if (event.key === 'Enter' && interactive(event.target)) return" in source
    assert "window.nextImage()" in source
    assert "window.prevImage()" in source


def test_critical_theme_breakpoints_prevent_clipping_and_overlap():
    """Style 7 平板和 Style 10 手机必须启用各自的稳定布局规则。"""
    zen_css = (ROOT / "frontend" / "src" / "markup" / "style7.css").read_text()
    nordic_css = (ROOT / "frontend" / "src" / "markup" / "style10.css").read_text()

    assert "@media (max-width: 800px)" in zen_css
    assert "overflow-y: auto;" in nordic_css
    assert "height: min(52vh, 360px);" in nordic_css
    assert "min-height: 0;" in nordic_css


def test_remaining_theme_fixes_keep_content_visible_on_real_devices():
    """大屏字体、短屏主题与竖图展示不应依赖裁切或 hover。"""
    home_css = (ROOT / "frontend" / "src" / "markup" / "home.css").read_text()
    japanese_css = (ROOT / "frontend" / "src" / "markup" / "style9.css").read_text()
    vintage_css = (ROOT / "frontend" / "src" / "markup" / "style11.css").read_text()
    floating_css = (ROOT / "frontend" / "src" / "markup" / "style12.css").read_text()
    panoramic_css = (ROOT / "frontend" / "src" / "markup" / "style14.css").read_text()
    admin_shell = (ROOT / "static" / "frame" / "admin.html").read_text()

    assert "container-type: inline-size;" in home_css
    assert "@media (max-width: 768px)" in japanese_css and "overflow-y: auto;" in japanese_css
    assert "@media (max-width: 768px)" in vintage_css and "overflow-y: auto;" in vintage_css
    assert "object-fit: contain;" in floating_css
    assert "@media (hover: none)" in panoramic_css and ".photo-label" in panoramic_css
    # 旧 login.html 模板已删除，登录/管理页统一改为 React 管理壳
    assert 'id="admin-root"' in admin_shell
    assert 'name="csrf-token"' in admin_shell


def test_admin_interactions_and_toasts_stay_usable_on_small_screens():
    """管理壳提供挂载根节点与 CSRF meta，长提示也不会溢出视口。"""
    admin_shell = (ROOT / "static" / "frame" / "admin.html").read_text()
    style_source = (ROOT / "frontend" / "src" / "admin" / "admin.css").read_text()

    assert 'id="admin-root"' in admin_shell
    assert 'name="csrf-token"' in admin_shell
    assert "width: min(92vw, 420px);" in style_source
    assert "overflow-wrap: anywhere;" in style_source


def test_main_controls_and_chat_expose_feedback_for_keyboard_users():
    """图标控制有焦点可见性，留言发送与读取失败有明确反馈。"""
    home_css = (ROOT / "frontend" / "src" / "markup" / "home.css").read_text()
    script_source = (ROOT / "frontend" / "src" / "theme" / "useHomeModel.ts").read_text()

    assert "#controls button:focus-visible" in home_css
    assert "setSending(true)" in script_source
    assert "showToast('留言加载失败')" in script_source
