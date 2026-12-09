import raw from '../../shared/themes.json'

export interface ThemeEntry {
  id: string
  name: string
  template: string
  display_order: number
  group: string
  engine: string
  mode: string
  markup: string
  home_style?: string
  clock?: string
}

interface ThemeCatalog {
  alias: Record<string, string>
  themes: ThemeEntry[]
}

const catalog = raw as ThemeCatalog

export const themeAlias = catalog.alias
export const themes = catalog.themes

export function resolveTheme(themeId: string): ThemeEntry {
  const resolved = themeAlias[themeId] || themeId
  return themes.find((theme) => theme.id === resolved)
    || themes.find((theme) => theme.id === 'default')
    || themes[0]
}

