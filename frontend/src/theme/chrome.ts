import { useEffect, useLayoutEffect, useState } from 'react'
import { loadThemeCss, themeFonts } from '../assets'
import type { ThemeEntry } from '../catalog'
import type { PhotoRecord } from '../runtime/shared'

export interface FrameProfile {
  username: string
  babyName: string
  babyBirthday: string
  homeStyle: string
}

let pendingPhoto: PhotoRecord | null = null
// 已就绪的主题样式：切回用过的主题时同步命中，不出现二次空白
const cssReady = new Map<string, string>()

export function publishPhotoMeta(photo: PhotoRecord | null) {
  pendingPhoto = photo
  if (photo) window.__applyUnifiedPhotoMeta?.(photo)
}

// 视图挂载后才显示容器：保证"主题样式已注入 + 视图已渲染"两个条件同时满足
export function markFrameReady() {
  document.getElementById('frame-root')?.setAttribute('data-ready', '1')
}

export function useThemeChrome(theme: ThemeEntry, profile: FrameProfile) {
  const markupId = theme.markup || theme.id
  // 主题 CSS 独立 chunk，异步取；取到之前 #frame-root 保持隐藏（母版内联样式），
  // 避免视图先于样式渲染出现裸布局。
  const [css, setCss] = useState(() => cssReady.get(markupId) || '')
  useEffect(() => {
    let alive = true
    if (!css) {
      void loadThemeCss(markupId).then((text) => {
        cssReady.set(markupId, text)
        if (alive) setCss(text)
      }).catch(() => {
        // 单个主题样式缺失不阻断展示：以空样式继续，视图自身的内联构图仍可显示
        if (alive) setCss(' ')
      })
    }
    return () => {
      alive = false
    }
  }, [css, markupId])
  useLayoutEffect(() => {
    if (!css) return
    const mount = document.getElementById('frame-root')
    if (mount) {
      // 切主题时先撤下就绪标记隐藏旧内容，待新视图挂载后由 markFrameReady 重新显示。
      // 显示方式交给母版样式表（[data-ready] 规则），不写内联 display：
      // 内联样式优先级更高，会让"未就绪即隐藏"的规则失效。
      mount.hidden = false
      mount.removeAttribute('data-ready')
    }
    document.documentElement.lang = 'zh-CN'
    document.documentElement.setAttribute('data-theme', theme.id)
    if (theme.mode === 'home') {
      const saved = localStorage.getItem('photoFrameHomeStyle') || 'style-2'
      const normalized = saved === 'style-5' ? 'style-4' : saved
      const initial = profile.homeStyle || theme.home_style || normalized || 'style-2'
      document.documentElement.setAttribute('data-home-style', initial)
      if (profile.homeStyle) localStorage.setItem('photoFrameHomeStyle', profile.homeStyle)
      else if (theme.home_style) localStorage.setItem('photoFrameHomeStyle', theme.home_style)
      else if (saved === 'style-5') localStorage.setItem('photoFrameHomeStyle', 'style-4')
    } else {
      document.documentElement.removeAttribute('data-home-style')
    }
    const style = document.createElement('style')
    style.id = 'frame-theme-style'
    style.textContent = css
    document.head.appendChild(style)
    const links = themeFonts(markupId).map((href) => {
      const link = document.createElement('link')
      link.rel = 'stylesheet'
      link.href = href
      link.setAttribute('data-frame-font', '1')
      document.head.appendChild(link)
      return link
    })
    const onResize = () => {
      document.documentElement.style.setProperty('--vh', window.innerHeight * 0.01 + 'px')
    }
    onResize()
    window.addEventListener('resize', onResize)
    const script = document.createElement('script')
    script.src = '/static/unified-style-menu.js'
    script.async = false
    script.setAttribute('data-frame-script', '1')
    script.onload = () => {
      if (pendingPhoto) window.__applyUnifiedPhotoMeta?.(pendingPhoto)
    }
    document.body.appendChild(script)
    return () => {
      style.remove()
      links.forEach((link) => link.remove())
      script.remove()
      window.removeEventListener('resize', onResize)
    }
  }, [css, markupId, profile.homeStyle, theme.id, theme.mode])
  // 样式是否已注入。视图侧据此决定何时显示容器（样式就绪 + 视图挂载）。
  return css !== ''
}
