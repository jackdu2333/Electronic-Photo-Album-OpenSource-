import { useLayoutEffect } from 'react'
import { themeFonts, themeMarkup } from '../assets'
import type { ThemeEntry } from '../catalog'
import type { PhotoRecord } from '../runtime/shared'

export interface FrameProfile {
  username: string
  babyName: string
  babyBirthday: string
  homeStyle: string
}

let pendingPhoto: PhotoRecord | null = null

export function publishPhotoMeta(photo: PhotoRecord | null) {
  pendingPhoto = photo
  if (photo) window.__applyUnifiedPhotoMeta?.(photo)
}

export function useThemeChrome(theme: ThemeEntry, profile: FrameProfile) {
  const markupId = theme.markup || theme.id
  const css = themeMarkup(markupId).css
  useLayoutEffect(() => {
    const mount = document.getElementById('frame-root')
    if (mount) {
      mount.hidden = false
      mount.style.display = 'contents'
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
}
