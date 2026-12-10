import { lazy, Suspense, useEffect } from 'react'
import { resolveTheme } from './catalog'
import { installRemoteBridge } from './remote'
import { markFrameReady, useThemeChrome } from './theme/chrome'

// 五类视图按 mode 懒加载：任一主题只需付出"React + 当前视图"的首屏代价
const CurationView = lazy(() => import('./views/CurationViews').then((m) => ({ default: m.CurationView })))
const HomeView = lazy(() => import('./views/HomeView').then((m) => ({ default: m.HomeView })))
const ModernCurationView = lazy(() => import('./views/ModernCurationViews').then((m) => ({ default: m.ModernCurationView })))
const RecommendView = lazy(() => import('./views/RecommendViews').then((m) => ({ default: m.RecommendView })))
const SequenceView = lazy(() => import('./views/SequenceViews').then((m) => ({ default: m.SequenceView })))

interface FrameAppProps {
  themeId: string
  username: string
  babyName: string
  babyBirthday: string
  homeStyle: string
}

// 展示主题都由 React 状态驱动各自的构图。
export function FrameApp(props: FrameAppProps) {
  const theme = resolveTheme(props.themeId)
  const profile = {
    username: props.username,
    babyName: props.babyName,
    babyBirthday: props.babyBirthday,
    homeStyle: props.homeStyle,
  }
  const cssReady = useThemeChrome(theme, profile)
  useEffect(() => {
    return installRemoteBridge()
  }, [theme.id])
  // 样式注入后的提交阶段才显示容器：chrome.ts 在注入样式时会先撤下就绪标记，
  // 这里依赖 cssReady 重新打上，保证"主题样式已注入 + 视图已渲染"同时成立。
  // 视图 chunk 在飞时 Suspense 返回 null，此 effect 不会在其挂载前运行。
  useEffect(() => {
    if (cssReady) markFrameReady()
  }, [cssReady, theme.id, theme.mode])
  // 全局键盘路径：外接键盘 / 无原生桥的 WebView 用方向键切图。
  // Android 物理遥控走 MainActivity 原生桥调用 window.nextImage，不经此路径。
  useEffect(() => {
    const interactive = (node: EventTarget | null) => {
      if (!(node instanceof HTMLElement)) return false
      if (node.isContentEditable) return true
      return ['INPUT', 'TEXTAREA', 'SELECT'].includes(node.tagName)
        || node.tagName === 'BUTTON'
        || node.closest('button, a, [role="button"]') !== null
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'ArrowLeft' && typeof window.prevImage === 'function') {
        event.preventDefault()
        window.prevImage()
      } else if ((event.key === 'ArrowRight' || event.key === 'Enter') && typeof window.nextImage === 'function') {
        // 焦点在卡片/按钮上时 Enter 交给元素自身（如拍立得打开编辑），不重复切图
        if (event.key === 'Enter' && interactive(event.target)) return
        event.preventDefault()
        window.nextImage()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  let view = null
  if (theme.mode === 'sequence') view = <SequenceView key={theme.id} themeId={theme.id} />
  else if (theme.mode === 'recommend') view = <RecommendView key={theme.id} themeId={theme.id} />
  else if (theme.mode === 'home') view = <HomeView key={theme.id} profile={profile} />
  else if (theme.mode === 'waterfall' || theme.mode === 'panorama' || theme.mode === 'polaroid' || theme.mode === 'gallery') {
    view = <CurationView key={theme.id} mode={theme.mode} />
  } else if (theme.mode === 'editorial' || theme.mode === 'gallery_wall' || theme.mode === 'memory_board') {
    view = <ModernCurationView key={theme.id} mode={theme.mode} />
  }
  // 视图 chunk 在飞时返回 null：#frame-root 仍未打 data-ready，容器不渲染，无裸布局
  return view ? <Suspense fallback={null}>{view}</Suspense> : null
}
