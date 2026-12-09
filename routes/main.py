"""
主页面路由模块
首页、登录页等基础页面
"""
import time
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    make_response,
    redirect,
    render_template,
    render_template_string,
    request,
    session,
    url_for,
)

from auth import auth
from config import config
from services.theme_catalog import HOME_FORCED, frame_asset_urls, theme_by_id

main_bp = Blueprint('main', __name__, url_prefix='/')


def _prefers_json_response() -> bool:
    """兼容旧前端/客户端：当请求明显偏向 JSON 时返回 JSON。"""
    requested_with = request.headers.get('X-Requested-With', '')
    if requested_with.lower() == 'xmlhttprequest':
        return True

    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    if best == 'application/json':
        return request.accept_mimetypes[best] >= request.accept_mimetypes['text/html']
    return False


@main_bp.route('/')
def index():
    """
    首页渲染。

    认证由 auth.py 的 before_request 统一处理。
    展示主题仅支持 React 引擎。前端资源缺失时返回 503。
    """
    requested = request.args.get('theme') or session.get('theme', 'default')
    theme = theme_by_id(requested)
    if theme is None:
        theme = theme_by_id('default') or {
            'id': 'default',
            'name': '经典默认',
            'template': 'frame_app.html',
            'engine': 'react',
        }
    else:
        session['theme'] = theme['id']

    assets = frame_asset_urls()
    if not assets:
        resp = make_response("React frontend assets not found. Please build frontend first.", 503)
        resp.headers['Content-Type'] = 'text/plain; charset=utf-8'
        return resp

    username = session.get('_username', 'User')

    forced_home_style = theme.get('home_style') if theme['id'] in HOME_FORCED else None
    if theme['id'] == 'default':
        forced_home_style = None

    body_attrs = dict(theme.get('body_attrs') or {})
    if theme['id'] == 'style16':
        body_attrs.setdefault('data-photo-fit', 'contain')

    styles, scripts = assets
    resp = make_response(render_template(
        'frame_app.html',
        theme=theme,
        username=username,
        baby_name=config.BABY_NAME,
        baby_birthday=config.BABY_BIRTHDAY,
        styles=styles,
        scripts=scripts,
        body_attrs=body_attrs,
        forced_home_style=forced_home_style or '',
        slide_duration_ms=config.slide_duration_ms,
    ))
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Frame-Engine'] = 'react'
    return resp


def _admin_shell_response():
    """渲染 React 管理壳（static/frame/admin.html），构建产物缺失时返回 503 纯文本。"""
    shell_path = Path(current_app.root_path) / 'static' / 'frame' / 'admin.html'
    if not shell_path.is_file():
        resp = make_response("Admin shell not found. Please build frontend first.", 503)
        resp.headers['Content-Type'] = 'text/plain; charset=utf-8'
        return resp
    # 用 render_template_string 让壳里的 {{ csrf_token() }} 由服务端注入
    return make_response(render_template_string(shell_path.read_text(encoding='utf-8')))


@main_bp.route('/login', methods=['GET', 'POST'])
def login_page():
    """
    登录页面

    GET: 显示登录表单
    POST: 处理登录请求
    """
    # 如果已经登录，直接跳转到首页
    if session.get('_auth_ok'):
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember_me = request.form.get('remember_me') in {'on', 'true', '1', 'yes'}

        if not username or not password:
            if _prefers_json_response():
                return make_response({'success': False, 'error': '请输入用户名和密码'}, 400)
            return redirect('/login?error=missing')

        # 验证用户凭证
        if auth.check_credentials(username, password):
            # 登录成功，设置 session
            session['_auth_ok'] = True
            session['_username'] = username
            session['_login_time'] = time.time()
            session.permanent = remember_me

            if _prefers_json_response():
                return make_response({'success': True, 'username': username, 'remember_me': remember_me}, 200)

            return redirect(url_for('main.index'))
        else:
            # 登录失败
            if _prefers_json_response():
                return make_response({'success': False, 'error': '用户名或密码错误'}, 401)
            return redirect('/login?error=invalid')

    # GET 请求，显示登录表单
    return _admin_shell_response()


@main_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    """登出"""
    session.clear()
    resp = redirect(url_for('main.login_page'))
    resp.delete_cookie(current_app.config.get('SESSION_COOKIE_NAME', 'session'))
    return resp


@main_bp.route('/admin')
def admin_page():
    """管理后台首页（需要认证，由 auth.py 统一处理）"""
    return _admin_shell_response()


@main_bp.route('/admin/manage')
def manage_page():
    """相册管理页面（需要认证，由 auth.py 统一处理）"""
    return _admin_shell_response()


@main_bp.route('/admin/ai')
def ai_page():
    """AI 整理与今日片单管理。"""
    return _admin_shell_response()


@main_bp.route('/ai')
def ai_page_legacy_redirect():
    """旧 AI 管理地址重定向（页面已迁移到 React 管理壳）。"""
    from flask import redirect
    return redirect('/admin/ai', code=301)
