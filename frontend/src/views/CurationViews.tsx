import { useEffect, useRef, useState } from 'react'
import { csrfHeaders, normalizeTags, photoUrl, type PhotoRecord } from '../runtime/shared'
import { useCurationModel, type CurationMode } from '../theme/useCurationModel'

function memoBody(photo: PhotoRecord): string {
  // 只展示真实备注；无备注时明确显示空状态，不编造文案
  return String(photo.note_body || '').trim() || '暂无备注'
}

function thumb(photo: PhotoRecord): string {
  return photo.thumb_url || photoUrl(photo)
}

function Waterfall({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const anchor = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = anchor.current
    if (!node) return
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) model.loadMore()
    }, { rootMargin: '320px 0px' })
    observer.observe(node)
    return () => observer.disconnect()
  }, [model])
  const filters = [{ key: 'all', label: '全部', count: model.total }, ...model.tags.filter((tag) => tag.key !== 'all')]
  return (
    <>
      <div className="filter-buttons" id="filter-buttons">
        {filters.map((tag) => (
          <button
            key={tag.key}
            type="button"
            className={model.filter === tag.key ? 'filter-btn active' : 'filter-btn'}
            data-filter={tag.key}
            onClick={() => model.setFilter(tag.key)}
          >
            {tag.key === 'all' ? '全部' : tag.label + ' (' + tag.count + ')'}
          </button>
        ))}
      </div>
      <div className="waterfall-status">
        <span><strong id="visible-count">{model.items.length + ' / ' + model.total}</strong> 当前已展示</span>
        <span id="waterfall-tip">{model.done ? '这一组照片已经全部展开' : '向下滚动可继续加载更多照片'}</span>
      </div>
      <div className="waterfall-container" id="waterfall-container">
        {model.failed ? <div className="curation-empty-state">照片加载失败</div> : null}
        {!model.failed && model.total === 0 && !model.loading ? <div className="curation-empty-state">暂无照片，请先上传并添加标签。</div> : null}
        {model.items.map((photo, index) => {
          const label = normalizeTags(photo.tags)[0] || '未分类'
          return (
            <div key={photo.id || photo.url || index} className={index === model.focus ? 'photo-card is-tv-focus' : 'photo-card'}>
              <img src={thumb(photo)} alt={photo.url || '照片'} loading="lazy" decoding="async" />
              <div className="card-tag">{label}</div>
              <div className="card-meta">{photo.date || '未标注日期'}</div>
            </div>
          )
        })}
      </div>
      <div className="load-anchor" id="load-anchor" ref={anchor} />
      <div className="load-more-wrap">
        <button className="load-more-btn" id="load-more-btn" type="button" disabled={model.done || model.loading} onClick={model.loadMore}>
          {model.done ? '已展示全部' : '加载更多照片'}
        </button>
      </div>
    </>
  )
}

function Panorama({ model }: { model: ReturnType<typeof useCurationModel> }) {
  useEffect(() => {
    const scroller = document.getElementById('scrollContainer')
    if (!scroller) return
    const onScroll = () => {
      if (scroller.scrollLeft + scroller.clientWidth > scroller.scrollWidth - 240) model.loadMore()
    }
    scroller.addEventListener('scroll', onScroll)
    return () => scroller.removeEventListener('scroll', onScroll)
  }, [model])
  return (
    <div className="panoramic-wrapper">
      <div className="progress-bar" id="progress" />
      <div className="batch-chip" id="batchChip">{'已展开 ' + model.items.length + ' / ' + model.total}</div>
      <div className="scroll-container" id="scrollContainer" tabIndex={0} aria-label="横向照片卷轴，可用左右方向键滚动">
        <div className="photo-strip" id="photoStrip">
          {model.items.map((photo, index) => (
            <div key={photo.id || photo.url || index} className="panoramic-item">
              <img src={thumb(photo)} alt={photo.date ? '拍摄于 ' + photo.date : '作品 ' + (index + 1)} />
              <div className="photo-label">{photo.date ? '拍摄于 ' + photo.date : '作品 ' + (index + 1)}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="scroll-hint">{model.done ? '全部照片都已经展开，可以继续回看' : '继续向右滑动，自动展开下一组照片'}</div>
    </div>
  )
}

function Polaroid({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const [active, setActive] = useState<number | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [date, setDate] = useState('')
  const [tags, setTags] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState(false)
  const saved = useRef('')
  const timer = useRef<number | undefined>(undefined)
  const photo = active === null ? null : model.items[active]
  const snapshot = () => JSON.stringify({ title: title.trim(), body: body.trim(), date, tags: tags.trim() })
  const save = async (closeAfter: boolean) => {
    if (!photo?.url) return
    const current = snapshot()
    if (!closeAfter && current === saved.current) return
    setStatus(closeAfter ? '保存中...' : '正在自动保存...')
    setError(false)
    const response = await fetch('/api/update_photo', {
      method: 'POST',
      credentials: 'same-origin',
      headers: csrfHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        filename: photo.url,
        date,
        tags: tags.trim(),
        note_title: title.trim(),
        note_body: body.trim(),
      }),
    })
    if (!response.ok) {
      setStatus('保存失败')
      setError(true)
      return
    }
    model.replaceItem(active as number, { ...photo, date, tags: tags.trim(), note_title: title.trim(), note_body: body.trim() })
    saved.current = current
    setStatus(closeAfter ? '已保存' : '已自动保存')
    if (closeAfter) window.setTimeout(() => setActive(null), 220)
  }
  const open = (index: number) => {
    const item = model.items[index]
    if (!item) return
    setActive(index)
    setTitle(item.note_title || '')
    setBody(item.note_body || '')
    setDate(item.date || '')
    setTags(Array.isArray(item.tags) ? item.tags.join(',') : (item.tags || ''))
    setStatus('')
    saved.current = JSON.stringify({
      title: String(item.note_title || '').trim(),
      body: String(item.note_body || '').trim(),
      date: item.date || '',
      tags: String(item.tags || '').trim(),
    })
  }
  useEffect(() => {
    if (active === null) return
    if (timer.current) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => { void save(false) }, 900)
    return () => {
      if (timer.current) window.clearTimeout(timer.current)
    }
  }, [title, body, date, tags, active])
  return (
    <>
      <h1 className="title">回忆墙</h1>
      <div className="wall-toolbar">
        <span><strong id="wall-count">{model.items.length + ' / ' + model.total}</strong> 当前已铺开</span>
        <span id="wall-tip">{model.done ? '全部拍立得都已铺开' : '向下滚动可继续展开剩余拍立得'}</span>
      </div>
      <div className="polaroid-wall" id="polaroid-wall">
        {model.items.map((item, index) => {
          const cardTitle = String(item.note_title || item.date || normalizeTags(item.tags)[0] || '回忆瞬间').trim()
          return (
            <div
              key={item.id || item.url || index}
              className={index === model.focus ? 'polaroid is-tv-focus' : 'polaroid'}
              tabIndex={0}
              role="button"
              aria-label={item.url ? '编辑照片 ' + item.url : '编辑照片'}
              data-filename={item.url || ''}
              onClick={() => open(index)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter' && event.key !== ' ') return
                event.preventDefault()
                open(index)
              }}
            >
              <div className="polaroid-inner">
                <div className="polaroid-front">
                  <img src={thumb(item)} alt={item.url || '照片'} loading="lazy" decoding="async" />
                  <div className="tape" />
                  <div className="pin" />
                </div>
                <div className="polaroid-back">
                  <h3>{cardTitle}</h3>
                  <p>{memoBody(item)}</p>
                </div>
              </div>
            </div>
          )
        })}
      </div>
      <div className="wall-anchor" id="wall-anchor" />
      <div className="wall-load-more-wrap">
        <button className="wall-load-more" id="wall-load-more" type="button" disabled={model.done || model.loading} onClick={model.loadMore}>
          {model.done ? '已展示全部拍立得' : '加载更多拍立得'}
        </button>
      </div>
      <div className={active === null ? 'editor-modal' : 'editor-modal active'} id="editor-modal" hidden={active === null}>
        <div className="editor-backdrop" id="editor-backdrop" onClick={() => setActive(null)} />
        <div className="editor-dialog" role="dialog" aria-modal="true" aria-labelledby="editor-title">
          <button className="editor-close" id="editor-close-btn" type="button" aria-label="关闭编辑" onClick={() => setActive(null)}>×</button>
          <div className="editor-preview">
            <img id="editor-photo" alt="编辑预览" src={photo ? photoUrl(photo) : undefined} />
          </div>
          <div className="editor-sidebar">
            <form className="editor-panel" id="editor-form" onSubmit={(event) => { event.preventDefault(); void save(true) }}>
              <h2 className="editor-title" id="editor-title">便签编辑</h2>
              <p className="editor-subtitle">点击保存后会更新照片标签、日期和便签。</p>
              <div className="editor-field">
                <label htmlFor="editor-note-title">便签标题</label>
                <input id="editor-note-title" type="text" maxLength={32} value={title} onChange={(event) => setTitle(event.target.value)} />
              </div>
              <div className="editor-field">
                <label htmlFor="editor-note-body">便签内容</label>
                <textarea id="editor-note-body" maxLength={220} value={body} onChange={(event) => setBody(event.target.value)} />
              </div>
              <div className="editor-field">
                <label htmlFor="editor-date">拍摄日期</label>
                <input id="editor-date" type="date" value={date} onChange={(event) => setDate(event.target.value)} />
              </div>
              <div className="editor-field">
                <label htmlFor="editor-tags">标签（逗号分隔）</label>
                <input id="editor-tags" type="text" maxLength={120} value={tags} onChange={(event) => setTags(event.target.value)} />
              </div>
            </form>
            <div className="editor-footer">
              <div className="editor-actions">
                <button type="button" className="editor-btn editor-btn-cancel" id="editor-cancel-btn" onClick={() => setActive(null)}>取消</button>
                <button type="submit" form="editor-form" className="editor-btn editor-btn-save" id="editor-save-btn">保存便签</button>
              </div>
              <div className="editor-status" id="editor-status" style={{ color: error ? '#b71c1c' : 'rgba(93, 64, 55, 0.72)' }}>{status}</div>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}

function Gallery({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const [fit, setFit] = useState<'contain' | 'cover'>('contain')
  const [auto, setAuto] = useState(true)
  const focusRef = useRef(model.focus)
  focusRef.current = model.focus
  useEffect(() => {
    document.body.setAttribute('data-photo-fit', fit)
  }, [fit])
  useEffect(() => {
    if (!auto) return
    const timer = window.setInterval(() => {
      const count = model.items.length
      if (!count) return
      const upcoming = focusRef.current < 0 ? 0 : (focusRef.current + 1) % count
      model.setFocus(upcoming)
    }, 6800)
    return () => window.clearInterval(timer)
  }, [auto, model])
  useEffect(() => {
    const cursor = document.querySelector('.spotlight-cursor') as HTMLElement | null
    if (!cursor) return
    const onMove = (event: MouseEvent) => {
      cursor.style.left = event.clientX + 'px'
      cursor.style.top = event.clientY + 'px'
    }
    document.addEventListener('mousemove', onMove)
    return () => document.removeEventListener('mousemove', onMove)
  }, [])
  useEffect(() => {
    if (!auto || model.done) return
    const timer = window.setInterval(() => model.loadMore(), 12000)
    return () => window.clearInterval(timer)
  }, [auto, model, model.done])
  return (
    <>
      <div className="spotlight-cursor" />
      <main className="gallery-shell">
        <header className="gallery-head">
          <h1 className="gallery-title">光影典藏馆</h1>
          <p className="gallery-subtitle">以真实照片元数据生成展签，更适合大屏持续展陈</p>
          <div className="gallery-toolbar">
            <span className="toolbar-chip"><strong id="photoCount">{model.items.length + ' / ' + model.total}</strong> 已展出</span>
            <button className="toolbar-btn" id="fitToggleBtn" type="button" onClick={() => setFit((value) => value === 'cover' ? 'contain' : 'cover')}>
              {fit === 'contain' ? '画面模式：完整显示' : '画面模式：填充画幅'}
            </button>
            <button className="toolbar-btn" id="autoToggleBtn" type="button" onClick={() => setAuto((value) => !value)}>
              {auto ? '自动扩展：开启' : '自动扩展：关闭'}
            </button>
          </div>
        </header>
        <section className="gallery-grid" id="gallery" aria-live="polite">
          {model.items.map((photo, index) => {
            const tags = normalizeTags(photo.tags)
            const title = String(photo.note_title || '').trim() || tags.slice(0, 3).join(' · ') || ('未分类影像 ' + String(index + 1).padStart(2, '0'))
            return (
              <article
                key={photo.id || photo.url || index}
                className={index === model.focus ? 'artwork is-focus' : 'artwork'}
                onMouseMove={(event) => {
                  const rect = event.currentTarget.getBoundingClientRect()
                  if (!rect.width || !rect.height) return
                  event.currentTarget.style.setProperty('--mouse-x', ((event.clientX - rect.left) / rect.width) * 100 + '%')
                  event.currentTarget.style.setProperty('--mouse-y', ((event.clientY - rect.top) / rect.height) * 100 + '%')
                }}
              >
                <div className="artwork-image-container">
                  <img src={thumb(photo)} alt={title} loading="lazy" decoding="async" />
                  <div className="artwork-spotlight" />
                </div>
                <div className="artwork-info">
                  <h3 className="artwork-title">{title}</h3>
                  <div className="artwork-meta">
                    <span className="artwork-artist">私人收藏</span>
                    <span className="artwork-year">{photo.date ? String(photo.date).slice(0, 4) + '年拍摄' : '日期待补充'}</span>
                  </div>
                  <div className="artwork-tags">
                    {(tags.length ? tags.slice(0, 4) : ['未分类']).map((label) => (
                      <span key={label} className={tags.length ? 'tag' : 'tag muted'}>{label}</span>
                    ))}
                  </div>
                  <div className="artwork-description">{String(photo.note_body || '').trim()}</div>
                  {((model.captionsMap && model.captionsMap[photo.id || photo.url || '']) || (index === model.focus ? model.caption : '')) ? (
                    <div
                      className="artwork-ai-caption"
                      id={index === model.focus ? 'ai-photo-caption' : undefined}
                      data-managed="react"
                      role="note"
                      aria-label="艺术画廊展签短句"
                    >
                      <span className="artwork-caption-mark">“</span>
                      <span className="artwork-caption-text">
                        {(model.captionsMap && model.captionsMap[photo.id || photo.url || '']) || (index === model.focus ? model.caption : '')}
                      </span>
                      <span className="artwork-caption-mark">”</span>
                    </div>
                  ) : null}
                </div>
              </article>
            )
          })}
        </section>
        <div className="curation-empty-state" id="emptyState" style={{ display: model.items.length === 0 && !model.loading ? 'block' : 'none' }}>
          还没有可展示的照片。请先上传一些图片，然后刷新页面查看展陈效果。
        </div>
        <div className="load-more-container">
          <button className="load-more-btn" id="loadMoreBtn" type="button" disabled={model.done || model.loading} onClick={model.loadMore}>
            {model.items.length === 0 && !model.loading ? '暂无作品' : model.done ? '已显示全部作品' : '加载更多作品'}
          </button>
        </div>
      </main>
    </>
  )
}

export function CurationView({ mode }: { mode: CurationMode }) {
  const model = useCurationModel(mode)
  if (mode === 'waterfall') return <Waterfall model={model} />
  if (mode === 'panorama') return <Panorama model={model} />
  if (mode === 'polaroid') return <Polaroid model={model} />
  return <Gallery model={model} />
}
