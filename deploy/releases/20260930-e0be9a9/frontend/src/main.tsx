import { createRoot } from 'react-dom/client'
import { FrameApp } from './FrameApp'

const rootElement = document.getElementById('frame-root')
if (!rootElement) {
  throw new Error('missing #frame-root')
}

createRoot(rootElement).render(
  <FrameApp
    themeId={rootElement.dataset.theme || 'default'}
    username={rootElement.dataset.username || ''}
    babyName={rootElement.dataset.babyName || ''}
    babyBirthday={rootElement.dataset.babyBirthday || ''}
    homeStyle={rootElement.dataset.homeStyle || ''}
  />,
)

