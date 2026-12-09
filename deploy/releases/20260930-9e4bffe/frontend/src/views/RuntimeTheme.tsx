import { useEffect, useRef } from 'react'
import { themeMarkup } from '../assets'
import type { ThemeEntry } from '../catalog'
import { startTheme } from '../runtime/start'
import type { FrameProfile } from '../theme/chrome'

export function RuntimeTheme({ theme, profile }: { theme: ThemeEntry; profile: FrameProfile }) {
  const host = useRef<HTMLDivElement>(null)
  const html = themeMarkup(theme.markup || theme.id).html
  useEffect(() => {
    const node = host.current
    if (!node) return
    node.innerHTML = html
    const stop = startTheme(theme, profile)
    return () => {
      stop()
      node.innerHTML = ''
    }
  }, [html, profile, theme])
  return <div ref={host} style={{ display: 'contents' }} />
}
