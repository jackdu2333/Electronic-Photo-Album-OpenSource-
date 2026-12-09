import { useEffect } from 'react'
import { resolveTheme } from './catalog'
import { installRemoteBridge } from './remote'
import { useThemeChrome } from './theme/chrome'
import { CurationView } from './views/CurationViews'
import { HomeView } from './views/HomeView'
import { ModernCurationView } from './views/ModernCurationViews'
import { RecommendView } from './views/RecommendViews'
import { SequenceView } from './views/SequenceViews'

interface FrameAppProps {
  themeId: string
  username: string
  babyName: string
  babyBirthday: string
  homeStyle: string
}

// 展示主题都由 React 状态驱动各自的构图。旧模板只在 ?engine=legacy 时使用。
export function FrameApp(props: FrameAppProps) {
  const theme = resolveTheme(props.themeId)
  const profile = {
    username: props.username,
    babyName: props.babyName,
    babyBirthday: props.babyBirthday,
    homeStyle: props.homeStyle,
  }
  useThemeChrome(theme, profile)
  useEffect(() => {
    return installRemoteBridge()
  }, [theme.id])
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
  if (theme.mode === 'sequence') return <SequenceView key={theme.id} themeId={theme.id} />
  if (theme.mode === 'recommend') return <RecommendView key={theme.id} themeId={theme.id} />
  if (theme.mode === 'home') return <HomeView key={theme.id} profile={profile} />
  if (theme.mode === 'waterfall' || theme.mode === 'panorama' || theme.mode === 'polaroid' || theme.mode === 'gallery') {
    return <CurationView key={theme.id} mode={theme.mode} />
  }
  if (theme.mode === 'editorial' || theme.mode === 'gallery_wall' || theme.mode === 'memory_board') {
    return <ModernCurationView key={theme.id} mode={theme.mode} />
  }
  return null
}
