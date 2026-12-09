import fonts from './markup/fonts.json'

const htmlFiles = import.meta.glob('./markup/*.html', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

const cssFiles = import.meta.glob('./markup/*.css', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

function readRaw(table: Record<string, string>, fileName: string): string {
  const match = Object.entries(table).find(([key]) => key.endsWith('/' + fileName))
  return match ? match[1] : ''
}

export function themeMarkup(markupId: string): { html: string; css: string } {
  return {
    html: readRaw(htmlFiles, markupId + '.html'),
    css: readRaw(cssFiles, markupId + '.css'),
  }
}

export function themeFonts(markupId: string): string[] {
  const hrefs = (fonts as Record<string, string[]>)[markupId] || []
  return Array.from(new Set(hrefs))
}
