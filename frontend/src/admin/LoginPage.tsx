import { useEffect, useState } from 'react'
import { csrfToken, getJson } from './api'

// 服务端登录失败时 redirect 回 /login?error=missing|invalid，这里据此在表单上方展示错误。
const loginError = new URLSearchParams(window.location.search).get('error')
const loginErrorMessage =
  loginError === 'missing'
    ? '请输入用户名和密码'
    : loginError === 'invalid'
      ? '用户名或密码错误'
      : ''

// 登录页：原生表单 POST 到 /login（字段 username / password / remember_me）。
// 成功与失败都由服务端跳转或重渲染，这里不自行调用登录 API。
export function LoginPage() {
  const [submitting, setSubmitting] = useState(false)
  const [version, setVersion] = useState('')
  useEffect(() => {
    // 版本号取自 /health（后端单源 pyproject），避免前端硬编码漂移。
    getJson<{ version?: string }>('/health')
      .then((data) => setVersion(data.version || ''))
      .catch(() => undefined)
  }, [])
  return (
    <div className="adm-login">
      <section className="adm-login-brand">
        <div className="adm-login-brand-head">
          <div className="adm-login-logo" aria-hidden="true">
            <svg viewBox="0 0 32 32" role="img" focusable="false">
              <path
                fill="currentColor"
                d="M7 8.5A3.5 3.5 0 0 1 10.5 5h11A3.5 3.5 0 0 1 25 8.5v15A3.5 3.5 0 0 1 21.5 27h-11A3.5 3.5 0 0 1 7 23.5v-15Zm3.5-1A1.5 1.5 0 0 0 9 9v10.8l4.1-4.55a1.6 1.6 0 0 1 2.32-.06l2.74 2.73 1.45-1.73a1.6 1.6 0 0 1 2.39-.06L23 17.15V9a1.5 1.5 0 0 0-1.5-1.5h-11ZM9 23.5c0 .83.67 1.5 1.5 1.5h11c.83 0 1.5-.67 1.5-1.5v-3.2l-2.08-2.2-1.43 1.72a1.6 1.6 0 0 1-2.35.1l-2.82-2.8L9 22.9v.6ZM20.7 10.8a2.2 2.2 0 1 1-4.4 0 2.2 2.2 0 0 1 4.4 0Z"
              />
            </svg>
          </div>
          <div>
            <div className="adm-login-name">
              电子相册 {version && <span className="adm-version-pill">v{version}</span>}
            </div>
            <p className="adm-login-subname">Digital Photo Frame</p>
          </div>
        </div>
        <h1 className="adm-login-title">
          把生活里最重要的画面，
          <span className="adm-login-accent">留在视线中央。</span>
        </h1>
        <p className="adm-login-copy">智能整理，美好回忆，永久珍藏。打造属于你和家人的专属回忆空间。</p>
      </section>

      <section className="adm-login-card">
        <span className="adm-login-badge">安全登录</span>
        <h2>欢迎回来</h2>
        <p className="adm-login-intro">登录你的账号，继续保存美好回忆。</p>
        {loginErrorMessage && (
          <p className="adm-login-error" role="alert">{loginErrorMessage}</p>
        )}
        <form id="loginForm" method="post" action="/login" onSubmit={() => setSubmitting(true)}>
          <input type="hidden" name="csrf_token" value={csrfToken} />
          <label className="adm-field" htmlFor="username">
            用户名
            <input id="username" type="text" name="username" required autoComplete="username" placeholder="请输入用户名" />
          </label>
          <label className="adm-field" htmlFor="password">
            密码
            <input id="password" type="password" name="password" required autoComplete="current-password" placeholder="请输入密码" />
          </label>
          <label className="adm-check adm-remember" htmlFor="remember_me">
            <input id="remember_me" type="checkbox" name="remember_me" value="on" />
            <span>保持登录 30 天</span>
          </label>
          <button type="submit" className="adm-btn primary adm-btn-block" disabled={submitting}>
            {submitting && <span className="adm-spin" aria-hidden="true" />}
            {submitting ? '登录中...' : '进入相框'}
          </button>
        </form>
        <p className="adm-login-note">
          <strong>提示：</strong>默认管理员账号会在首次启动时自动创建，请查看文档了解更多信息。
        </p>
      </section>
    </div>
  )
}
