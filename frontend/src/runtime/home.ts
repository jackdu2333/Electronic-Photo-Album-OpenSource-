import {
  bundle,
  csrfHeaders,
  every,
  fetchJson,
  listen,
  pad,
  photoUrl,
  type ChatMessage,
  type Disposer,
  type PhotoRecord,
} from './shared'
function mix(base: number[], target: number[], weight: number): number[] {
  return base.map((channel, index) => Math.round(channel * (1 - weight) + target[index] * weight))
}

function rgbTuple(color: number[]): string {
  return color.map((channel) => Math.max(0, Math.min(255, Math.round(channel)))).join(', ')
}

export function applyAmbient(image: HTMLImageElement) {
  const style = document.documentElement.getAttribute('data-home-style')
  if (!style || !['style-2', 'style-4', 'style-6'].includes(style) || !image.naturalWidth) return
  try {
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d', { willReadFrequently: true })
    if (!context) return
    canvas.width = 40
    canvas.height = 40
    context.drawImage(image, 0, 0, 40, 40)
    const data = context.getImageData(0, 0, 40, 40).data
    let weight = 0
    let red = 0
    let green = 0
    let blue = 0
    let bright = [82, 119, 186]
    let dark = [26, 34, 46]
    let brightScore = -1
    let darkScore = 1000
    for (let index = 0; index < data.length; index += 4) {
      const alpha = data[index + 3] / 255
      if (alpha < 0.35) continue
      const rgb = [data[index], data[index + 1], data[index + 2]]
      const luma = rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114
      const saturation = Math.max(...rgb) - Math.min(...rgb)
      const sample = alpha * (0.8 + saturation / 255)
      red += rgb[0] * sample
      green += rgb[1] * sample
      blue += rgb[2] * sample
      weight += sample
      if (luma > brightScore) {
        brightScore = luma
        bright = rgb
      }
      if (luma < darkScore) {
        darkScore = luma
        dark = rgb
      }
    }
    if (!weight) return
    const average = [red / weight, green / weight, blue / weight]
    const root = document.documentElement
    root.style.setProperty('--style2-panel-color-a', rgbTuple(mix(average, [255, 255, 255], 0.12)))
    root.style.setProperty('--style2-panel-color-b', rgbTuple(mix(bright, [120, 164, 220], 0.22)))
    root.style.setProperty('--style2-panel-color-c', rgbTuple(mix(dark, [12, 18, 28], 0.36)))
    root.style.setProperty('--style2-ambient-rgb', rgbTuple(mix(average, [255, 234, 228], 0.24)))
    root.style.setProperty('--style4-card-color-a', rgbTuple(mix(average, [255, 214, 165], 0.16)))
    root.style.setProperty('--style4-card-color-b', rgbTuple(mix(bright, [255, 238, 192], 0.18)))
    root.style.setProperty('--style4-card-color-c', rgbTuple(mix(dark, [70, 110, 140], 0.28)))
    root.style.setProperty('--style6-surface-a', rgbTuple(mix(average, [245, 241, 236], 0.72)))
    root.style.setProperty('--style6-surface-b', rgbTuple(mix(average, [231, 234, 237], 0.58)))
    root.style.setProperty('--style6-surface-c', rgbTuple(mix(bright, [201, 209, 218], 0.44)))
  } catch {
    /* 取色失败时保留主题默认色 */
  }
}

function babyAge(dateValue: string | null | undefined): string {
  const birthday = window.BABY_CONFIG?.birthday
  if (!dateValue || !birthday) return ''
  const birth = birthday.split('-').map((part) => Number(part))
  const photo = dateValue.split('-').map((part) => Number(part))
  if (birth.length < 3 || photo.length < 3 || birth.concat(photo).some((part) => Number.isNaN(part))) return ''
  let years = photo[0] - birth[0]
  let months = photo[1] - birth[1]
  if (photo[2] - birth[2] < 0) months -= 1
  if (months < 0) {
    years -= 1
    months += 12
  }
  if (years < 0) return ''
  const name = window.BABY_CONFIG?.name || '宝宝'
  if (years === 0 && months === 0) return name + ' 满月了'
  return name + (years > 0 ? ' ' + years + ' 岁' : '') + (months > 0 ? ' ' + months + ' 个月' : '') + '了'
}

function showToast(message: string) {
  let host = document.getElementById('toast-container')
  if (!host) {
    host = document.createElement('div')
    host.id = 'toast-container'
    document.body.appendChild(host)
  }
  const toast = document.createElement('div')
  toast.className = 'toast toast-error'
  toast.textContent = message
  host.appendChild(toast)
  window.setTimeout(() => toast.remove(), 3200)
}

function startSlideshow(): Disposer {
  const container = document.getElementById('slideshow-container')
  const status = document.getElementById('slideshow-status')
  const statusMessage = document.getElementById('slideshow-status-message')
  const retry = document.getElementById('slideshow-retry') as HTMLButtonElement | null
  if (!container) return () => {}
  let history: PhotoRecord[] = []
  let current: PhotoRecord | null = null
  let preloaded: PhotoRecord | null = null
  let locked = false
  let forced = false
  let shownUrl = ''
  const setState = (state: string, message = '') => {
    if (!status || !statusMessage) return
    status.hidden = state === 'ready'
    status.dataset.state = state
    if (retry) retry.hidden = state !== 'error'
    if (state === 'loading') statusMessage.textContent = '正在加载照片…'
    if (state === 'empty') statusMessage.textContent = message || '相册里还没有照片'
    if (state === 'error') statusMessage.textContent = message || '照片加载失败，请重试。'
  }
  const showImage = (photo: PhotoRecord) => {
    shownUrl = photo.url || ''
    const url = photoUrl(photo)
    const group = document.createElement('div')
    group.className = 'slide-group'
    const background = document.createElement('img')
    background.className = 'slide-bg'
    const foreground = document.createElement('img')
    foreground.className = 'slide'
    foreground.alt = typeof photo.tags === 'string' ? photo.tags : '照片'
    foreground.onload = () => {
      const portrait = foreground.naturalHeight > foreground.naturalWidth
      foreground.classList.toggle('is-portrait', portrait)
      foreground.classList.toggle('is-landscape', !portrait)
      group.classList.toggle('is-portrait', portrait)
      group.classList.toggle('is-landscape', !portrait)
      applyAmbient(foreground)
    }
    foreground.src = url
    background.src = url
    if (photo.date) {
      const date = document.createElement('div')
      date.className = 'slide-date'
      date.textContent = '拍摄于: ' + photo.date
      const age = babyAge(photo.date)
      const name = window.BABY_CONFIG?.name || '宝宝'
      if (age && String(photo.tags || '').includes(name)) {
        date.appendChild(document.createElement('br'))
        const span = document.createElement('span')
        span.textContent = age
        date.appendChild(span)
      }
      group.appendChild(date)
    }
    if (photo.is_salvaged) {
      foreground.classList.add('salvage-filter')
      const salvage = document.createElement('div')
      salvage.className = 'salvage-text'
      salvage.textContent = '记忆偶然被打捞'
      group.appendChild(salvage)
    }
    group.append(background, foreground)
    container.appendChild(group)
    window.requestAnimationFrame(() => group.classList.add('active'))
    const groups = container.querySelectorAll('.slide-group')
    if (groups.length > 2) groups[0].remove()
    window.setTimeout(() => {
      locked = false
    }, groups.length >= 2 ? 2500 : 0)
    setState('ready')
    window.setTimeout(() => {
      void fetchJson<PhotoRecord>('/api/get_photo').then((next) => {
        preloaded = next
      }).catch(() => undefined)
    }, 1500)
  }
  const nextImage = () => {
    const ready = preloaded
    preloaded = null
    if (ready?.url) {
      if (current) history.push(current)
      if (history.length > 50) history.shift()
      current = ready
      showImage(ready)
      return
    }
    void fetchJson<PhotoRecord>('/api/get_photo').then((photo) => {
      if (current) history.push(current)
      if (history.length > 50) history.shift()
      current = photo
      showImage(photo)
    }).catch((error: { status?: number }) => {
      locked = false
      setState(error.status === 404 ? 'empty' : 'error', error.status === 404 ? '相册里还没有照片' : '照片加载失败，请检查网络后重试。')
    })
  }
  const prevImage = () => {
    const photo = history.pop()
    if (!photo) {
      nextImage()
      return
    }
    current = photo
    showImage(photo)
  }
  const navigate = (direction: 'next' | 'prev') => {
    if (locked) return
    locked = true
    if (direction === 'prev') prevImage()
    else {
      setState('loading')
      nextImage()
    }
  }
  window.nextImage = () => navigate('next')
  window.prevImage = () => navigate('prev')
  document.getElementById('next-btn')?.addEventListener('click', () => navigate('next'))
  document.getElementById('prev-btn')?.addEventListener('click', () => navigate('prev'))
  retry?.addEventListener('click', () => navigate('next'))
  const watchForce = () => {
    void fetchJson<{ force_url?: string }>('/api/status').then((data) => {
      if (data.force_url) {
        if (shownUrl !== data.force_url) {
          forced = true
          navigate('next')
        }
        return
      }
      if (forced) {
        forced = false
        navigate('next')
      }
    }).catch(() => undefined)
  }
  navigate('next')
  const stopKeys = listen(document, 'keydown', (event) => {
    const target = event.target as HTMLElement | null
    if (target && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(target.tagName))) return
    if (event.key === 'ArrowLeft') navigate('prev')
    if (event.key === 'ArrowRight' || event.key === 'Enter') navigate('next')
  })
  return bundle([
    every(5 * 60 * 1000, () => {
      if (!forced) navigate('next')
    }),
    every(10000, watchForce),
    stopKeys,
  ])
}

function startChat(username: string): Disposer {
  const list = document.getElementById('chat-messages')
  const box = document.getElementById('chat-container')
  const input = document.getElementById('chat-input') as HTMLInputElement | null
  const send = document.getElementById('chat-send-btn') as HTMLButtonElement | null
  if (!list || !box || !input) return () => {}
  const render = (messages: ChatMessage[]) => {
    const nearBottom = box.scrollTop + box.clientHeight >= box.scrollHeight - 50
    list.innerHTML = ''
    messages.forEach((message) => {
      const row = document.createElement('div')
      row.className = 'message-row ' + (message.sender === username ? 'my-message' : 'their-message')
      if (message.sender !== username) {
        const name = document.createElement('div')
        name.className = 'sender-name'
        name.textContent = message.sender || ''
        row.appendChild(name)
      }
      const bubble = document.createElement('div')
      bubble.className = 'message-bubble'
      bubble.textContent = message.content || ''
      row.appendChild(bubble)
      list.appendChild(row)
    })
    if (nearBottom || messages.length <= 3) box.scrollTop = box.scrollHeight
  }
  const load = () => {
    void fetchJson<ChatMessage[]>('/api/messages?limit=50').then(render).catch(() => showToast('留言加载失败'))
  }
  const submit = () => {
    const content = input.value.trim()
    if (!content || send?.disabled) return
    if (send) {
      send.disabled = true
      send.textContent = '发送中…'
    }
    void fetch('/api/send', {
      method: 'POST',
      credentials: 'same-origin',
      headers: csrfHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ content }),
    }).then((response) => {
      if (!response.ok) throw new Error('send failed')
      input.value = ''
      load()
    }).catch(() => showToast('发送失败')).finally(() => {
      if (send) {
        send.disabled = false
        send.textContent = '➤'
      }
    })
  }
  send?.addEventListener('click', submit)
  const stopInput = listen(input, 'keydown', (event) => {
    if (event.key !== 'Enter') return
    event.preventDefault()
    event.stopPropagation()
    submit()
  })
  load()
  return bundle([every(30000, load), stopInput, () => send?.removeEventListener('click', submit)])
}

function startChrome(): Disposer {
  const paint = () => {
    const now = new Date()
    const hour = now.getHours()
    const hello = hour >= 5 && hour < 11 ? '早上好' : hour >= 11 && hour < 13 ? '中午好' : hour >= 13 && hour < 18 ? '下午好' : hour >= 18 && hour < 23 ? '晚上好' : '夜深了'
    const rawName = window.__FRAME_USER__ || '访客'
    const name = rawName.includes('@') ? rawName.split('@')[0] : rawName
    const greeting = document.getElementById('greeting')
    if (greeting) greeting.textContent = hello + '，' + name
    const time = document.getElementById('clock-time')
    if (time) time.textContent = pad(hour) + ':' + pad(now.getMinutes())
    const date = document.getElementById('clock-date')
    if (!date) return
    const weeks = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
    const day = now.getFullYear() + '年' + pad(now.getMonth() + 1) + '月' + pad(now.getDate()) + '日'
    if (document.documentElement.getAttribute('data-home-style') === 'style-6') {
      date.innerHTML = '<span class="date-line">' + day + '</span><span class="date-line">' + weeks[now.getDay()] + '</span>'
    } else {
      date.textContent = day + ' ' + weeks[now.getDay()]
    }
  }
  const weather = async () => {
    const widget = document.getElementById('weather-widget')
    try {
      const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
      if (!data.enabled) {
        if (widget) widget.style.display = 'none'
        return
      }
      if (widget) widget.style.display = ''
      const code = Number(data.current?.weather_code ?? 0)
      const icons: Record<number, string> = { 0: '☀️', 1: '⛅', 2: '⛅', 3: '⛅' }
      const names: Record<number, string> = { 0: '晴', 1: '多云', 2: '多云', 3: '阴', 45: '雾', 48: '雾', 51: '小雨', 61: '小雨', 71: '小雪', 95: '雷雨' }
      const temp = document.getElementById('weather-temp')
      const icon = document.getElementById('weather-icon')
      const desc = document.getElementById('weather-desc')
      if (temp) temp.textContent = Math.round(Number(data.current?.temperature_2m)) + '°C'
      if (icon) icon.textContent = icons[code] || (code >= 51 ? '🌧️' : '☁️')
      if (desc) desc.textContent = names[code] || '未知'
    } catch {
      const desc = document.getElementById('weather-desc')
      if (desc) desc.textContent = '天气离线'
    }
  }
  paint()
  void weather()
  const hotspot = document.getElementById('home-style-hotspot')
  const switcher = document.getElementById('home-style-switcher')
  switcher?.querySelectorAll<HTMLElement>('.style-option').forEach((button) => {
    button.addEventListener('click', () => {
      const style = button.dataset.style || ''
      if (style.startsWith('theme-')) {
        window.location.href = '/?theme=' + encodeURIComponent(style.replace('theme-', ''))
        return
      }
      const next = style === 'style-5' ? 'style-4' : style
      document.documentElement.setAttribute('data-home-style', next)
      localStorage.setItem('photoFrameHomeStyle', next)
      paint()
    })
  })
  hotspot?.addEventListener('click', () => switcher?.classList.toggle('visible'))
  return bundle([every(1000, paint), every(30 * 60 * 1000, () => { void weather() })])
}

export function startHome(profile: { username: string; babyName: string; babyBirthday: string }): Disposer {
  window.__FRAME_USER__ = profile.username
  window.BABY_CONFIG = { name: profile.babyName, birthday: profile.babyBirthday }
  return bundle([startSlideshow(), startChat(profile.username), startChrome()])
}
