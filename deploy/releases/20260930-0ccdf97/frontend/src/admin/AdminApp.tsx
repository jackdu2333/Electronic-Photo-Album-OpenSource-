import type { ComponentType } from 'react'
import { AdminHomePage } from './AdminHomePage'
import { AiPage } from './AiPage'
import { LoginPage } from './LoginPage'
import { ManagePage } from './ManagePage'

// 路由地址与 Flask 路由保持一致，页面间跳转全部走服务端地址（<a href>），不做客户端跳转。
const ROUTES: Array<[string, ComponentType]> = [
  ['/login', LoginPage],
  ['/admin/manage', ManagePage],
  ['/admin/ai', AiPage],
  ['/admin', AdminHomePage],
]

export function AdminApp() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  for (const [route, Page] of ROUTES) {
    if (path === route) return <Page />
  }
  return (
    <div className="adm-fallback">
      <p>当前地址没有对应的管理页面。</p>
      <a className="adm-link" href="/admin">前往管理后台</a>
    </div>
  )
}
