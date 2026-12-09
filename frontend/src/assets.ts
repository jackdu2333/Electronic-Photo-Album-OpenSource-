import fonts from './markup/fonts.json'

const cssFiles = import.meta.glob('./markup/*.css', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

function readRaw(table: Record<string, string>, fileName: string): string {
  const match = Object.entries(table).find(([key]) => key.endsWith('/' + fileName))
  return match ? match[1] : ''
}

// React 视图自带构图，这里只下发主题 CSS（chrome.ts 注入）；旧 markup HTML 已退役。
export function themeMarkup(markupId: string): { css: string } {
  return {
    css: readRaw(cssFiles, markupId + '.css'),
  }
}

export function themeFonts(markupId: string): string[] {
  const hrefs = (fonts as Record<string, string[]>)[markupId] || []
  return Array.from(new Set(hrefs))
}
