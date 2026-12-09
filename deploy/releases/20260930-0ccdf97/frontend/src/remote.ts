// 推荐单图：下一张记录画面，上一张只恢复；没有历史时不再请求新照片。
const HISTORY_LIMIT = 50

interface FrameSnap {
  mainSrc: string | null
  mainAlt: string | null
  bgSrc: string | null
  displayBg: string | null
  frameImgSrc: string | null
  frameImgAlt: string | null
  frameBgVar: string | null
}

export function installRemoteBridge(): () => void {
  if (typeof window.nextImage === 'function' || typeof window.prevImage === 'function') {
    return () => {}
  }

  const frameHistory: FrameSnap[] = []
  let focusStyle: HTMLStyleElement | null = null

  const captureFrame = (): FrameSnap => {
    const snap: FrameSnap = {
      mainSrc: null,
      mainAlt: null,
      bgSrc: null,
      displayBg: null,
      frameImgSrc: null,
      frameImgAlt: null,
      frameBgVar: null,
    }
    const main = document.getElementById('main-photo') as HTMLImageElement | null
    if (main) {
      snap.mainSrc = main.getAttribute('src')
      snap.mainAlt = main.alt
    }
    const background = document.getElementById('main-photo-bg')
    if (background) snap.bgSrc = background.getAttribute('src')
    const display = document.getElementById('photo-display') as HTMLElement | null
    if (display) snap.displayBg = display.style.backgroundImage
    const frame = document.querySelector('.photo-frame') as HTMLElement | null
    if (frame) {
      const image = frame.querySelector('img')
      if (image) {
        snap.frameImgSrc = image.getAttribute('src')
        snap.frameImgAlt = image.alt
      }
      snap.frameBgVar = frame.style.getPropertyValue('--photo-bg')
    }
    return snap
  }

  const restoreFrame = (snap: FrameSnap) => {
    const main = document.getElementById('main-photo') as HTMLImageElement | null
    if (main && snap.mainSrc) {
      main.setAttribute('src', snap.mainSrc)
      main.alt = snap.mainAlt || ''
    }
    const background = document.getElementById('main-photo-bg')
    if (background && snap.bgSrc) background.setAttribute('src', snap.bgSrc)
    const display = document.getElementById('photo-display') as HTMLElement | null
    if (display && snap.displayBg) display.style.backgroundImage = snap.displayBg
    const frame = document.querySelector('.photo-frame') as HTMLElement | null
    if (!frame) return
    const image = frame.querySelector('img')
    if (image && snap.frameImgSrc) {
      image.setAttribute('src', snap.frameImgSrc)
      image.alt = snap.frameImgAlt || ''
    }
    if (snap.frameBgVar) frame.style.setProperty('--photo-bg', snap.frameBgVar)
  }

  const nextSinglePhoto = () => {
    frameHistory.push(captureFrame())
    if (frameHistory.length > HISTORY_LIMIT) frameHistory.shift()
    if (typeof window.fetchMainPhoto === 'function') void window.fetchMainPhoto()
  }

  const prevSinglePhoto = () => {
    const snap = frameHistory.pop()
    if (snap) restoreFrame(snap)
  }

  const scrollPanoramic = (direction: number) => {
    const scroller = document.getElementById('scrollContainer')
    if (!scroller) return
    const distance = Math.max(420, scroller.clientWidth * 0.8)
    scroller.scrollBy({ left: direction * distance, behavior: 'smooth' })
  }

  const ensureFocusStyle = () => {
    if (focusStyle) return
    focusStyle = document.createElement('style')
    focusStyle.setAttribute('data-frame-script', '1')
    focusStyle.textContent = '.is-tv-focus{outline:3px solid #007AFF;outline-offset:3px;}'
    document.head.appendChild(focusStyle)
  }

  const moveFocus = (
    container: HTMLElement,
    selector: string,
    focusClass: string,
    step: number,
    loadMore: HTMLButtonElement | null,
  ) => {
    let cards = Array.from(container.querySelectorAll<HTMLElement>(selector))
    if (cards.length === 0) return
    const index = cards.findIndex((card) => card.classList.contains(focusClass))
    let next = index + step
    if (next < 0) return
    if (next >= cards.length) {
      if (!loadMore || loadMore.disabled) return
      loadMore.click()
      cards = Array.from(container.querySelectorAll<HTMLElement>(selector))
      if (cards.length <= index + 1) return
      next = index + 1
    }
    if (index >= 0) cards[index].classList.remove(focusClass)
    cards[next].classList.add(focusClass)
    cards[next].scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }

  const moveCardFocus = (step: number) => {
    const gallery = document.getElementById('gallery')
    if (gallery) {
      moveFocus(gallery, '.artwork', 'is-focus', step, null)
      return
    }
    const wall = document.getElementById('polaroid-wall')
    if (wall) {
      ensureFocusStyle()
      const more = document.getElementById('wall-load-more') as HTMLButtonElement | null
      moveFocus(wall, '.polaroid', 'is-tv-focus', step, more)
      return
    }
    const waterfall = document.getElementById('waterfall-container')
    if (waterfall) {
      ensureFocusStyle()
      const more = document.getElementById('load-more-btn') as HTMLButtonElement | null
      moveFocus(waterfall, '.photo-card', 'is-tv-focus', step, more)
    }
  }

  const nextImage = () => {
    if (typeof window.fetchMainPhoto === 'function') {
      nextSinglePhoto()
      return
    }
    if (document.getElementById('scrollContainer')) {
      scrollPanoramic(1)
      return
    }
    moveCardFocus(1)
  }

  const prevImage = () => {
    if (typeof window.fetchMainPhoto === 'function') {
      prevSinglePhoto()
      return
    }
    if (document.getElementById('scrollContainer')) {
      scrollPanoramic(-1)
      return
    }
    moveCardFocus(-1)
  }

  window.nextImage = nextImage
  window.prevImage = prevImage
  return () => {
    if (window.nextImage === nextImage) delete window.nextImage
    if (window.prevImage === prevImage) delete window.prevImage
    focusStyle?.remove()
  }
}

