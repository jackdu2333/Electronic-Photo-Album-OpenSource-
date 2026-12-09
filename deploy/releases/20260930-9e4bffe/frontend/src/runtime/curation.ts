import {
  bundle,
  csrfHeaders,
  fetchJson,
  listen,
  normalizeTags,
  photoUrl,
  type Disposer,
  type PhotoRecord,
} from './shared'

interface TagStat {
  key: string
  label: string
  count: number
}

function batchSize(steps: number[]): number {
  const width = window.innerWidth
  if (width >= 3200) return steps[0]
  if (width >= 2400) return steps[1]
  if (width >= 1600) return steps[2]
  return steps[3]
}

function tagModels(photo: PhotoRecord): TagStat[] {
  const tags = normalizeTags(photo.tags)
  if (tags.length === 0) return [{ key: '__untagged__', label: '未分类', count: 0 }]
  const seen = new Set<string>()
  const result: TagStat[] = []
  tags.forEach((tag) => {
    const key = tag.toLowerCase()
    if (!seen.has(key)) {
      seen.add(key)
      result.push({ key, label: tag, count: 0 })
    }
  })
  return result
}

interface GalleryPage {
  items: PhotoRecord[]
  total: number
  tags?: TagStat[]
}

export function startWaterfall(): Disposer {
  let total = 0
  let offset = 0
  let active = 'all'
  let loading = false
  const pageSize = 24
  const container = document.getElementById('waterfall-container')

  const domCount = () => container?.querySelectorAll('.photo-card').length || 0

  const updateStatus = () => {
    const count = document.getElementById('visible-count')
    const tip = document.getElementById('waterfall-tip')
    const button = document.getElementById('load-more-btn') as HTMLButtonElement | null
    const shown = domCount()
    if (count) count.textContent = shown + ' / ' + total
    if (tip) tip.textContent = offset < total ? '向下滚动可继续加载更多照片' : '这一组照片已经全部展开'
    if (button) {
      button.disabled = loading || offset >= total
      button.textContent = offset >= total ? '已展示全部' : '加载更多照片'
    }
  }

  const trimFarCards = () => {
    if (!container || domCount() <= 120) return
    const cards = Array.from(container.querySelectorAll<HTMLElement>('.photo-card'))
    cards.forEach((card) => {
      if (domCount() <= 80) return
      if (card.classList.contains('is-tv-focus')) return
      const top = card.getBoundingClientRect().top + window.scrollY
      if (top < window.scrollY - 1400) card.remove()
    })
  }

  const cardFor = (photo: PhotoRecord) => {
    const tags = tagModels(photo)
    const card = document.createElement('div')
    card.className = 'photo-card'
    card.dataset.tagKeys = tags.map((tag) => tag.key).join(',')
    const image = document.createElement('img')
    image.src = photo.thumb_url || photoUrl(photo)
    image.alt = photo.url || '照片'
    image.loading = 'lazy'
    image.decoding = 'async'
    const badge = document.createElement('div')
    badge.className = 'card-tag'
    badge.textContent = tags[0]?.label || '未分类'
    const meta = document.createElement('div')
    meta.className = 'card-meta'
    meta.textContent = photo.date || '未标注日期'
    card.append(image, badge, meta)
    return card
  }

  const loadPage = async (reset: boolean) => {
    if (!container || loading) return
    if (!reset && offset >= total && total > 0) return
    loading = true
    updateStatus()
    if (reset) {
      offset = 0
      total = 0
      container.innerHTML = ''
    }
    try {
      const query = '/api/gallery?limit=' + pageSize + '&offset=' + offset + '&tag=' + encodeURIComponent(active) + (offset === 0 ? '&stats=1' : '')
      const page = await fetchJson<GalleryPage>(query)
      total = page.total
      if (reset && page.tags) renderFilters(page.tags)
      if (reset && page.total === 0) {
        container.innerHTML = '<div class="curation-empty-state">暂无照片，请先上传并添加标签。</div>'
        return
      }
      const fragment = document.createDocumentFragment()
      page.items.forEach((photo) => fragment.appendChild(cardFor(photo)))
      container.appendChild(fragment)
      offset += page.items.length
      trimFarCards()
    } catch {
      if (reset && container) container.innerHTML = '<div class="curation-empty-state">照片加载失败</div>'
    } finally {
      loading = false
      updateStatus()
    }
  }

  const renderFilters = (stats: TagStat[]) => {
    const wrap = document.getElementById('filter-buttons')
    if (!wrap) return
    wrap.innerHTML = ''
    const allButton = document.createElement('button')
    allButton.className = 'filter-btn active'
    allButton.dataset.filter = 'all'
    allButton.textContent = '全部'
    wrap.appendChild(allButton)
    stats.forEach((tag) => {
      const button = document.createElement('button')
      button.className = 'filter-btn'
      button.dataset.filter = tag.key
      button.textContent = tag.label + ' (' + tag.count + ')'
      wrap.appendChild(button)
    })
    wrap.querySelectorAll<HTMLElement>('.filter-btn').forEach((button) => {
      button.addEventListener('click', () => {
        active = button.dataset.filter || 'all'
        wrap.querySelectorAll<HTMLElement>('.filter-btn').forEach((item) => {
          item.classList.toggle('active', item === button)
        })
        void loadPage(true)
      })
    })
  }

  void loadPage(true)
  const more = document.getElementById('load-more-btn')
  const onMore = () => { void loadPage(false) }
  more?.addEventListener('click', onMore)
  const anchor = document.getElementById('load-anchor')
  const observer = anchor ? new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) void loadPage(false)
    })
  }, { rootMargin: '320px 0px' }) : null
  if (anchor && observer) observer.observe(anchor)
  return bundle([
    () => more?.removeEventListener('click', onMore),
    () => observer?.disconnect(),
  ])
}

export function startPanorama(): Disposer {
  const strip = document.getElementById('photoStrip')
  const scroller = document.getElementById('scrollContainer')
  if (!strip || !scroller) return () => {}
  let rendered = 0
  let photos: Array<{ title: string; url: string }> = []
  const lazy = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return
      const image = entry.target as HTMLImageElement
      if (image.dataset.src) {
        image.src = image.dataset.src
        delete image.dataset.src
        lazy.unobserve(image)
      }
    })
  }, { root: scroller, rootMargin: '200px' })
  const size = () => batchSize([14, 12, 10, 8])
  const updateChip = () => {
    const chip = document.getElementById('batchChip')
    const hint = document.querySelector('.scroll-hint')
    if (chip) chip.textContent = '已展开 ' + rendered + ' / ' + photos.length
    if (hint) hint.textContent = rendered < photos.length ? '继续向右滑动，自动展开下一组照片' : '全部照片都已经展开，可以继续回看'
  }
  const append = (list: Array<{ title: string; url: string }>) => {
    list.forEach((photo, index) => {
      const item = document.createElement('div')
      item.className = 'panoramic-item'
      const image = document.createElement('img')
      image.dataset.src = photo.url
      image.alt = photo.title
      lazy.observe(image)
      const label = document.createElement('div')
      label.className = 'photo-label'
      label.textContent = photo.title
      item.append(image, label)
      strip.appendChild(item)
      item.style.opacity = '0'
      window.setTimeout(() => {
        item.style.transition = 'opacity 0.6s ease, transform 0.6s ease'
        item.style.opacity = '1'
      }, index * 80)
    })
  }
  const renderNext = (count: number) => {
    const take = Math.min(count, photos.length - rendered)
    if (take <= 0) {
      updateChip()
      return
    }
    append(photos.slice(rendered, rendered + take))
    rendered += take
    updateChip()
  }
  let pageOffset = 0
  let total = 0
  let loadingPage = false
  const loadPage = async () => {
    if (loadingPage || (total > 0 && pageOffset >= total)) {
      renderNext(size())
      return
    }
    loadingPage = true
    try {
      const page = await fetchJson<GalleryPage>('/api/gallery?limit=24&offset=' + pageOffset)
      total = page.total
      if (pageOffset === 0) {
        photos = []
        rendered = 0
        strip.innerHTML = ''
      }
      page.items.forEach((item, index) => {
        photos.push({
          title: item.date ? '拍摄于 ' + item.date : '作品 ' + (photos.length + index + 1),
          url: item.thumb_url || photoUrl(item),
        })
      })
      pageOffset += page.items.length
      renderNext(size() * 2)
    } catch {
      updateChip()
    } finally {
      loadingPage = false
    }
  }
  void loadPage()
  const onScroll = () => {
    if (scroller.scrollLeft + scroller.clientWidth > scroller.scrollWidth - 240) void loadPage()
  }
  scroller.addEventListener('scroll', onScroll)
  return () => {
    scroller.removeEventListener('scroll', onScroll)
    lazy.disconnect()
  }
}

function memoBody(photo: PhotoRecord): string {
  // 只展示真实备注；无备注时明确显示空状态，不编造文案
  return String(photo.note_body || '').trim() || '暂无备注'
}

export function startPolaroid(): Disposer {
  const wall = document.getElementById('polaroid-wall')
  const template = wall?.querySelector('.polaroid')
  if (!wall || !template) return () => {}
  const prototype = template.cloneNode(true) as HTMLElement
  wall.innerHTML = ''
  let photos: PhotoRecord[] = []
  let rendered = 0
  const cards = new WeakMap<HTMLElement, PhotoRecord>()
  const size = () => batchSize([24, 18, 15, 12])
  const paint = (card: HTMLElement, photo: PhotoRecord) => {
    const title = String(photo.note_title || photo.date || normalizeTags(photo.tags)[0] || '回忆瞬间').trim()
    const body = memoBody(photo)
    const titleNode = card.querySelector('.polaroid-back h3')
    const bodyNode = card.querySelector('.polaroid-back p')
    if (titleNode) titleNode.textContent = title
    if (bodyNode) bodyNode.textContent = body
    card.dataset.filename = photo.url || ''
  }
  const makeCard = (photo: PhotoRecord) => {
    const card = prototype.cloneNode(true) as HTMLElement
    const image = card.querySelector('img')
    if (image) {
      image.src = photo.thumb_url || photoUrl(photo)
      image.alt = photo.url || '照片'
    }
    paint(card, photo)
    cards.set(card, photo)
    card.tabIndex = 0
    card.addEventListener('click', () => openEditor(card))
    return card
  }
  const renderNext = (count: number) => {
    const take = Math.min(count, photos.length - rendered)
    if (take <= 0) return
    const fragment = document.createDocumentFragment()
    for (let index = 0; index < take; index += 1) fragment.appendChild(makeCard(photos[rendered + index]))
    wall.appendChild(fragment)
    rendered += take
    const countNode = document.getElementById('wall-count')
    const button = document.getElementById('wall-load-more') as HTMLButtonElement | null
    if (countNode) countNode.textContent = rendered + ' / ' + photos.length
    if (button) {
      button.disabled = rendered >= photos.length
      button.textContent = rendered >= photos.length ? '已展示全部拍立得' : '加载更多拍立得'
    }
  }
  const status = (message: string, isError = false) => {
    const node = document.getElementById('editor-status')
    if (!node) return
    node.textContent = message
    node.style.color = isError ? '#b71c1c' : 'rgba(93, 64, 55, 0.72)'
  }
  let active: HTMLElement | null = null
  let saving = false
  let hydrating = false
  let lastSaved = ''
  let autoSaveTimer: number | undefined
  const modal = document.getElementById('editor-modal')
  const form = document.getElementById('editor-form')
  const saveButton = document.getElementById('editor-save-btn')
  const field = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | null
  const editorFields = ['editor-note-title', 'editor-note-body', 'editor-date', 'editor-tags']
    .map((id) => field(id))
    .filter((node): node is HTMLInputElement | HTMLTextAreaElement => Boolean(node))
  const snapshot = () => JSON.stringify({
    date: field('editor-date')?.value || '',
    tags: field('editor-tags')?.value.trim() || '',
    note_title: field('editor-note-title')?.value.trim() || '',
    note_body: field('editor-note-body')?.value.trim() || '',
  })
  const openEditor = (card: HTMLElement) => {
    const photo = cards.get(card)
    if (!photo || !modal) return
    active = card
    hydrating = true
    const title = field('editor-note-title')
    const body = field('editor-note-body')
    const date = field('editor-date')
    const tags = field('editor-tags')
    const preview = document.getElementById('editor-photo') as HTMLImageElement | null
    if (title) title.value = photo.note_title || ''
    if (body) body.value = photo.note_body || ''
    if (date) date.value = photo.date || ''
    if (tags) tags.value = Array.isArray(photo.tags) ? photo.tags.join(',') : (photo.tags || '')
    if (preview) preview.src = photoUrl(photo)
    lastSaved = snapshot()
    status('')
    modal.hidden = false
    modal.classList.add('active')
    document.body.classList.add('modal-open')
    card.classList.add('is-editing')
    window.requestAnimationFrame(() => {
      hydrating = false
    })
  }
  const closeEditor = () => {
    if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
    autoSaveTimer = undefined
    active?.classList.remove('is-editing')
    active = null
    modal?.classList.remove('active')
    document.body.classList.remove('modal-open')
    window.setTimeout(() => {
      if (modal && !modal.classList.contains('active')) modal.hidden = true
    }, 200)
  }
  const save = async (options: { auto?: boolean; force?: boolean; closeAfterSave?: boolean } = {}) => {
    const card = active
    if (!card || saving) return
    const photo = cards.get(card)
    if (!photo?.url) return
    const current = snapshot()
    if (!options.force && current === lastSaved) return
    const payload = {
      filename: photo.url,
      date: field('editor-date')?.value || '',
      tags: field('editor-tags')?.value.trim() || '',
      note_title: field('editor-note-title')?.value.trim() || '',
      note_body: field('editor-note-body')?.value.trim() || '',
    }
    saving = true
    saveButton?.setAttribute('disabled', 'true')
    status(options.auto ? '正在自动保存...' : '保存中...')
    try {
      const response = await fetch('/api/update_photo', {
        method: 'POST',
        credentials: 'same-origin',
        headers: csrfHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      })
      if (!response.ok) {
        status('保存失败', true)
        return
      }
      photo.date = payload.date
      photo.tags = payload.tags
      photo.note_title = payload.note_title
      photo.note_body = payload.note_body
      paint(card, photo)
      lastSaved = current
      status(options.auto ? '已自动保存' : '已保存')
      if (options.closeAfterSave) window.setTimeout(closeEditor, 220)
    } finally {
      saving = false
      saveButton?.removeAttribute('disabled')
    }
  }
  const scheduleAutoSave = () => {
    if (!active || hydrating) return
    if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
    status('检测到修改，将自动保存...')
    autoSaveTimer = window.setTimeout(() => {
      void save({ auto: true })
    }, 900)
  }
  const onField = () => scheduleAutoSave()
  editorFields.forEach((node) => {
    node.addEventListener('input', onField)
    node.addEventListener('change', onField)
  })
  const onSubmit = (event: Event) => {
    event.preventDefault()
    if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
    autoSaveTimer = undefined
    void save({ force: true, closeAfterSave: true })
  }
  form?.addEventListener('submit', onSubmit)
  document.getElementById('editor-backdrop')?.addEventListener('click', closeEditor)
  document.getElementById('editor-close-btn')?.addEventListener('click', closeEditor)
  document.getElementById('editor-cancel-btn')?.addEventListener('click', closeEditor)
  let pageOffset = 0
  let total = 0
  let loadingPage = false
  const loadPage = async () => {
    if (loadingPage || (total > 0 && pageOffset >= total)) return
    loadingPage = true
    try {
      const page = await fetchJson<GalleryPage>('/api/gallery?limit=24&offset=' + pageOffset)
      total = page.total
      photos.push(...page.items.filter((item) => item && (item.url || item.thumb_url || item.display_url)))
      pageOffset += page.items.length
      renderNext(Math.max(size() + 6, Math.floor(size() * 1.6)))
    } finally {
      loadingPage = false
    }
  }
  document.getElementById('wall-load-more')?.addEventListener('click', () => {
    if (rendered < photos.length) renderNext(size())
    else void loadPage()
  })
  void loadPage()
  return bundle([
    listen(document, 'keydown', (event) => {
      if (event.key === 'Escape') closeEditor()
    }),
    () => {
      if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
      editorFields.forEach((node) => {
        node.removeEventListener('input', onField)
        node.removeEventListener('change', onField)
      })
      form?.removeEventListener('submit', onSubmit)
    },
  ])
}

export function startGallery(): Disposer {
  const gallery = document.getElementById('gallery')
  const template = document.getElementById('artworkTemplate') as HTMLTemplateElement | null
  const empty = document.getElementById('emptyState') as HTMLElement | null
  const more = document.getElementById('loadMoreBtn') as HTMLButtonElement | null
  const count = document.getElementById('photoCount')
  if (!gallery || !template?.content.firstElementChild || !more) return () => {}
  const prototype = template.content.firstElementChild
  let photos: PhotoRecord[] = []
  let rendered = 0
  const motion = window.matchMedia('(hover: hover)').matches && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const size = () => batchSize([8, 6, 5, 4])
  const makeCard = (photo: PhotoRecord, index: number) => {
    const card = prototype.cloneNode(true) as HTMLElement
    const image = card.querySelector('img')
    const title = String(photo.note_title || '').trim() || normalizeTags(photo.tags).slice(0, 3).join(' · ') || ('未分类影像 ' + String(index + 1).padStart(2, '0'))
    if (image) {
      image.alt = title
      image.src = photo.thumb_url || photoUrl(photo)
    }
    const titleNode = card.querySelector('.artwork-title')
    const artist = card.querySelector('.artwork-artist')
    const year = card.querySelector('.artwork-year')
    const desc = card.querySelector('.artwork-description')
    const tags = card.querySelector('.artwork-tags')
    if (titleNode) titleNode.textContent = title
    if (artist) artist.textContent = '私人收藏'
    if (year) year.textContent = photo.date ? String(photo.date).slice(0, 4) + '年拍摄' : '日期待补充'
    if (desc) desc.textContent = String(photo.note_body || '').trim()
    if (tags) {
      tags.innerHTML = ''
      const values = normalizeTags(photo.tags)
      const labels = values.length ? values.slice(0, 4) : ['未分类']
      labels.forEach((label) => {
        const span = document.createElement('span')
        span.className = values.length ? 'tag' : 'tag muted'
        span.textContent = label
        tags.appendChild(span)
      })
    }
    if (motion) {
      card.addEventListener('mousemove', (event) => {
        const rect = card.getBoundingClientRect()
        if (!rect.width || !rect.height) return
        const x = ((event.clientX - rect.left) / rect.width) * 100
        const y = ((event.clientY - rect.top) / rect.height) * 100
        card.style.setProperty('--mouse-x', x + '%')
        card.style.setProperty('--mouse-y', y + '%')
      })
    }
    return card
  }
  const renderNext = (countToTake: number) => {
    const take = Math.min(countToTake, photos.length - rendered)
    if (take <= 0) return
    const fragment = document.createDocumentFragment()
    for (let index = 0; index < take; index += 1) fragment.appendChild(makeCard(photos[rendered + index], rendered + index))
    gallery.appendChild(fragment)
    rendered += take
    if (count) count.textContent = rendered + ' / ' + photos.length
    more.disabled = rendered >= photos.length
    more.textContent = rendered >= photos.length ? '已显示全部作品' : '加载更多作品'
  }
  let pageOffset = 0
  let total = 0
  let loadingPage = false
  const loadPage = async () => {
    if (loadingPage || (total > 0 && pageOffset >= total)) return
    loadingPage = true
    try {
      const page = await fetchJson<GalleryPage>('/api/gallery?limit=24&offset=' + pageOffset)
      total = page.total
      const items = page.items.filter((item) => item && (item.url || item.thumb_url || item.display_url))
      pageOffset += page.items.length
      if (pageOffset === 0 && items.length === 0) {
        if (empty) empty.style.display = 'block'
        more.disabled = true
        more.textContent = '暂无作品'
        return
      }
      if (empty) empty.style.display = 'none'
      photos.push(...items)
      renderNext(size() * 2)
    } finally {
      loadingPage = false
    }
  }
  document.body.setAttribute('data-photo-fit', 'contain')
  const fit = document.getElementById('fitToggleBtn')
  const autoBtn = document.getElementById('autoToggleBtn')
  let autoExpand = true
  let focus = -1
  let focusTimer: number | undefined
  let expandTimer: number | undefined
  let resumeTimer: number | undefined
  const stopFocus = () => {
    if (focusTimer) window.clearInterval(focusTimer)
    focusTimer = undefined
  }
  const startFocus = () => {
    stopFocus()
    if (!motion) return
    focusTimer = window.setInterval(() => {
      const cards = gallery.querySelectorAll<HTMLElement>('.artwork')
      if (!cards.length) return
      if (focus >= 0 && cards[focus]) cards[focus].classList.remove('is-focus')
      focus = (focus + 1) % cards.length
      cards[focus].classList.add('is-focus')
    }, 6800)
  }
  const stopExpand = () => {
    if (expandTimer) window.clearInterval(expandTimer)
    expandTimer = undefined
  }
  const startExpand = () => {
    stopExpand()
    if (!autoExpand) return
    expandTimer = window.setInterval(() => {
      if (rendered < photos.length) {
        renderNext(Math.max(2, Math.floor(size() / 2)))
        return
      }
      if (pageOffset < total) {
        void loadPage()
        return
      }
      stopExpand()
    }, 12000)
  }
  const onMore = () => {
    if (rendered < photos.length) renderNext(size())
    else void loadPage()
  }
  const onFit = () => {
    const current = document.body.getAttribute('data-photo-fit') === 'cover' ? 'contain' : 'cover'
    document.body.setAttribute('data-photo-fit', current)
    if (fit) fit.textContent = current === 'contain' ? '画面模式：完整显示' : '画面模式：填充画幅'
  }
  const onAuto = () => {
    autoExpand = !autoExpand
    if (autoBtn) autoBtn.textContent = autoExpand ? '自动扩展：开启' : '自动扩展：关闭'
    if (autoExpand) startExpand()
    else stopExpand()
  }
  const pauseFocus = () => {
    stopFocus()
    if (resumeTimer) window.clearTimeout(resumeTimer)
    resumeTimer = window.setTimeout(startFocus, 10000)
  }
  const cursor = document.querySelector('.spotlight-cursor') as HTMLElement | null
  const onPointer = (event: MouseEvent) => {
    if (!cursor) return
    cursor.style.left = event.clientX + 'px'
    cursor.style.top = event.clientY + 'px'
  }
  const showCursor = () => {
    if (cursor) cursor.style.opacity = '1'
  }
  const hideCursor = () => {
    if (cursor) cursor.style.opacity = '0'
  }
  more.addEventListener('click', onMore)
  fit?.addEventListener('click', onFit)
  autoBtn?.addEventListener('click', onAuto)
  gallery.addEventListener('mouseenter', pauseFocus)
  gallery.addEventListener('touchstart', pauseFocus, { passive: true })
  const onResize = () => {
    if (autoExpand) startExpand()
  }
  window.addEventListener('resize', onResize)
  if (motion && cursor) {
    document.addEventListener('mousemove', onPointer)
    document.addEventListener('mouseenter', showCursor)
    document.addEventListener('mouseleave', hideCursor)
  }
  startFocus()
  startExpand()
  void loadPage()
  return bundle([
    () => more.removeEventListener('click', onMore),
    () => fit?.removeEventListener('click', onFit),
    () => autoBtn?.removeEventListener('click', onAuto),
    () => gallery.removeEventListener('mouseenter', pauseFocus),
    () => gallery.removeEventListener('touchstart', pauseFocus),
    () => window.removeEventListener('resize', onResize),
    () => document.removeEventListener('mousemove', onPointer),
    () => document.removeEventListener('mouseenter', showCursor),
    () => document.removeEventListener('mouseleave', hideCursor),
    stopFocus,
    stopExpand,
    () => {
      if (resumeTimer) window.clearTimeout(resumeTimer)
    },
  ])
}
