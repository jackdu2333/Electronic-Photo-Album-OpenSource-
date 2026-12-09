import type { ThemeEntry } from '../catalog'
import { startGallery, startPanorama, startPolaroid, startWaterfall } from './curation'
import { startHome } from './home'
import { startRecommend } from './recommend'
import { startSequence } from './sequence'
import type { Disposer } from './shared'

export interface RuntimeProfile {
  username: string
  babyName: string
  babyBirthday: string
}

export function startTheme(theme: ThemeEntry, profile: RuntimeProfile): Disposer {
  if (theme.mode === 'home') return startHome(profile)
  if (theme.mode === 'recommend') return startRecommend(theme.id)
  if (theme.mode === 'sequence') return startSequence(theme.id)
  if (theme.mode === 'waterfall') return startWaterfall()
  if (theme.mode === 'panorama') return startPanorama()
  if (theme.mode === 'polaroid') return startPolaroid()
  if (theme.mode === 'gallery') return startGallery()
  return () => {}
}
