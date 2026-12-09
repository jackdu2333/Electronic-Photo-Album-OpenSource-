"""
认证模块 - 增强的用户认证系统

支持功能：
- 密码哈希加密（werkzeug）
- 登录失败限制（有界字典，防止内存无限增长）
- Session 超时管理
- 密码强度验证
"""

import hmac
import threading
import time
from typing import Dict, Optional

from flask import current_app, make_response, request, session
from flask_basicauth import BasicAuth
from werkzeug.security import check_password_hash, generate_password_hash

# ==================== 密码哈希工具 ====================

def hash_password(password: str) -> str:
    """
    对密码进行哈希加密

    Args:
        password: 明文密码

    Returns:
        加密后的密码哈希
    """
    return generate_password_hash(password, method='pbkdf2:sha256:600000')


def verify_password(password: str, password_hash: str) -> bool:
    """
    验证密码

    Args:
        password: 明文密码
        password_hash: 存储的密码哈希

    Returns:
        验证是否通过
    """
    return check_password_hash(password_hash, password)


# ==================== 密码策略 ====================

def is_password_strong(password: str) -> tuple[bool, str]:
    """
    检查密码强度

    要求：
    - 至少 8 个字符
    - 包含大小写字母
    - 包含数字或特殊字符

    Args:
        password: 待检查密码

    Returns:
        (是否合格，提示信息)
    """
    if len(password) < 8:
        return False, "密码长度至少 8 位"

    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in password)

    if not (has_upper and has_lower):
        return False, "密码需包含大小写字母"

    if not (has_digit or has_special):
        return False, "密码需包含数字或特殊字符"

    return True, "密码强度合格"


# ==================== 增强认证类 ====================

class EnhancedAuth(BasicAuth):
    """增强的认证类，支持密码哈希和安全特性"""

    # _login_attempts 最大跟踪用户名数量，防止攻击者使用海量随机用户名导致 OOM
    _MAX_TRACKED_USERS = 500

    def __init__(self, app=None, users: Optional[Dict[str, str]] = None):
        """
        初始化认证系统

        Args:
            app: Flask 应用
            users: 用户字典 {username: password_hash}
        """
        self._users = users or {}
        self._login_attempts: Dict[str, list] = {}  # 登录失败记录
        self._login_lock = threading.Lock()          # 登录尝试记录的线程锁
        self._lockout_time = 300  # 锁定时间（秒）
        self._max_attempts = 5    # 最大失败次数
        self._exclude_paths = ['/health', '/health/live', '/health/ready', '/login', '/static']
        super().__init__(app)

    def _is_excluded_path(self, path: str) -> bool:
        """判断路径是否在认证白名单中，支持 /static 这类前缀路径"""
        return any(path == p or path.startswith(p + '/') for p in self._exclude_paths)

    # ──────────────────────────────────────────────────────────
    # 内部：登录失败追踪（统一实现，原来有两套重复方法）
    # ──────────────────────────────────────────────────────────

    def _is_locked_out(self, username: str) -> bool:
        """检查账户是否被锁定，并顺带清理过期记录"""
        with self._login_lock:
            if username not in self._login_attempts:
                return False

            cutoff = time.time() - self._lockout_time
            # 裁剪过期记录
            self._login_attempts[username] = [
                t for t in self._login_attempts[username] if t > cutoff
            ]
            if not self._login_attempts[username]:
                del self._login_attempts[username]
                return False

            return len(self._login_attempts[username]) >= self._max_attempts

    def _record_failure(self, username: str):
        """记录登录失败，同时防止字典无限增长"""
        with self._login_lock:
            # 若跟踪用户数已达上限，清理整个字典中的过期条目
            if len(self._login_attempts) >= self._MAX_TRACKED_USERS:
                cutoff = time.time() - self._lockout_time
                self._login_attempts = {
                    u: [t for t in ts if t > cutoff]
                    for u, ts in self._login_attempts.items()
                    if any(t > cutoff for t in ts)
                }
            if username not in self._login_attempts:
                self._login_attempts[username] = []
            self._login_attempts[username].append(time.time())

    def _record_success(self, username: str):
        """记录登录成功，清除失败记录"""
        with self._login_lock:
            self._login_attempts.pop(username, None)

    # ──────────────────────────────────────────────────────────
    # 对外：认证接口
    # ──────────────────────────────────────────────────────────

    def check_auth(self, username: str, password: str) -> bool:
        """
        检查认证（覆盖父类方法，支持密码哈希）

        Args:
            username: 用户名
            password: 密码

        Returns:
            认证是否通过
        """
        from flask import request
        if self._is_excluded_path(request.path):
            return True

        if self._is_locked_out(username):
            return False

        stored_hash = self._users.get(username)
        if stored_hash is None:
            self._record_failure(username)
            return False

        if verify_password(password, stored_hash):
            self._record_success(username)
            return True
        else:
            self._record_failure(username)
            return False

    def check_credentials(self, username: str, password: str) -> bool:
        """
        验证用户凭证（Session 登录路径，使用密码哈希）

        Args:
            username: 用户名
            password: 密码（明文）

        Returns:
            验证是否通过
        """
        if self._is_locked_out(username):
            return False

        if username not in self._users:
            return False

        password_hash = self._users[username]

        # 兼容旧格式（明文密码）
        if not password_hash.startswith('pbkdf2:'):
            if hmac.compare_digest(password_hash, password):
                # 升级为哈希存储
                self._users[username] = hash_password(password)
                self._record_success(username)
                return True
            self._record_failure(username)
            return False

        # 新格式，使用哈希验证
        if verify_password(password, password_hash):
            self._record_success(username)
            return True

        self._record_failure(username)
        return False

    def init_app(self, app):
        """初始化应用"""
        app.config['BASIC_AUTH_FORCE'] = True
        app.config['BASIC_AUTH_REALM'] = 'Photo Frame Admin'

        @app.before_request
        def require_basic_auth():
            from flask import request
            if self._is_excluded_path(request.path):
                return

            if not current_app.config['BASIC_AUTH_FORCE']:
                return
            if not self.authenticate():
                if request.path.startswith('/api/'):
                    return self.challenge()
                else:
                    from flask import redirect, url_for
                    return redirect(url_for('main.login_page'))

    @property
    def users(self) -> Dict[str, str]:
        """获取用户字典"""
        return self._users

    def set_users(self, users: Dict[str, str], hash_passwords: bool = True):
        """
        设置用户列表

        Args:
            users: 用户字典 {username: password} 或 {username: password_hash}
            hash_passwords: 是否对密码进行哈希加密
        """
        if hash_passwords:
            self._users = {
                username: (
                    password_hash if password_hash.startswith('pbkdf2:')
                    else hash_password(password)
                )
                for username, password in users.items()
                for password_hash in [password]
            }
        else:
            self._users = users

    def add_user(self, username: str, password: str):
        """添加用户（自动哈希密码）"""
        is_strong, msg = is_password_strong(password)
        if not is_strong:
            raise ValueError(f"密码强度不足：{msg}")
        self._users[username] = hash_password(password)

    def remove_user(self, username: str):
        """删除用户"""
        if username in self._users:
            del self._users[username]

    def challenge(self) -> tuple:
        """
        返回 401 挑战响应

        添加 Cache-Control: no-store 防止 Nginx 缓存
        """
        resp = make_response("Unauthorized", 401)
        resp.headers['WWW-Authenticate'] = 'Basic realm="Photo Frame Admin"'
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
        resp.headers['Pragma'] = 'no-cache'
        return resp

    def authenticate(self) -> bool:
        """
        认证流程

        支持：
        1. Session 认证（已登录用户）
        2. Basic Auth 头认证（首次登录）
        """
        # 1. Session 已认证
        if session.get('_auth_ok'):
            login_time = session.get('_login_time', 0)
            # 记住我（permanent）按 PERMANENT_SESSION_LIFETIME（30 天）；否则 24 小时。
            if session.permanent:
                max_age = current_app.config['PERMANENT_SESSION_LIFETIME'].total_seconds()
            else:
                max_age = 86400
            if time.time() - login_time < max_age:
                return True
            else:
                session.pop('_auth_ok', None)
                session.pop('_username', None)

        # 2. Basic Auth 头认证
        auth = request.authorization
        if auth and self.check_credentials(auth.username, auth.password):
            session['_auth_ok'] = True
            session['_username'] = auth.username
            session['_login_time'] = time.time()
            return True

        return False

    def get_current_user(self) -> Optional[str]:
        """获取当前登录用户名"""
        if session.get('_auth_ok'):
            return session.get('_username')

        auth = request.authorization
        if auth and auth.username in self._users:
            return auth.username

        return None

    def is_authenticated(self) -> bool:
        """检查是否已认证"""
        return self.authenticate()


# 全局认证实例，供蓝图和应用引用
auth = EnhancedAuth()
