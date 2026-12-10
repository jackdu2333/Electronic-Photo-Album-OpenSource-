import fonts from './markup/fonts.json'

// 主题 CSS 按需加载：24 套主题样式各自成独立 chunk，只取当前主题那一份。
// 命中后缓存结果，同一会话内切主题不重复下载。
const cssLoaders = import.meta.glob('./markup/*.css', {
  query: '?raw',
  import: 'default',
}) as Record<string, () => Promise<string>>

const cssCache = new Map<string, string>()

function loaderFor(markupId: string): (() => Promise<string>) | null {
  const match = Object.entries(cssLoaders).find(([key]) => key.endsWith('/' + markupId + '.css'))
  return match ? match[1] : null
}

// React 视图自带构图，这里只下发主题 CSS（chrome.ts 注入）；旧 markup HTML 已退役。
export async function loadThemeCss(markupId: string): Promise<string> {
  const cached = cssCache.get(markupId)
  if (cached !== undefined) return cached
  const loader = loaderFor(markupId)
  const css = loader ? await loader() : ''
  cssCache.set(markupId, css)
  return css
}

export function themeFonts(markupId: string): string[] {
  const hrefs = (fonts as Record<string, string[]>)[markupId] || []
  return Array.from(new Set(hrefs))
}
