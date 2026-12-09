import { useEffect, useRef, useState } from 'react'
import { normalizeTags, photoUrl, type PhotoRecord } from '../runtime/shared'
import { useCurationModel } from '../theme/useCurationModel'

function thumb(photo: PhotoRecord): string {
  return photo.thumb_url || photoUrl(photo)
}

function formatSeasonOrDate(photo: PhotoRecord | null | undefined): string {
  if (!photo?.date) return 'TIMELESS ARCHIVE'
  const dateStr = String(photo.date).trim()
  const parts = dateStr.split('-')
  if (parts.length >= 2) {
    const year = parts[0]
    const month = parseInt(parts[1], 10)
    let season = 'MOMENTS'
    if (month >= 3 && month <= 5) season = 'SPRING'
    else if (month >= 6 && month <= 8) season = 'SUMMER'
    else if (month >= 9 && month <= 11) season = 'AUTUMN'
    else season = 'WINTER'
    return `${year} · ${season}`
  }
  return dateStr
}

/* =========================================================================
 * Style 22: 现代画册杂志拼版 (Editorial Collage)
 * ========================================================================= */
function EditorialView({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const [spreadIndex, setSpreadIndex] = useState(0)
  const [lightboxPhoto, setLightboxPhoto] = useState<PhotoRecord | null>(null)
  const [progress, setProgress] = useState(0)
  const items = model.items

  const pageSize = 3
  const totalSpreads = Math.max(1, Math.ceil(items.length / pageSize))
  const currentSpread = items.slice(spreadIndex * pageSize, spreadIndex * pageSize + pageSize)

  const heroPhoto = currentSpread[0] || null
  const subPhoto1 = currentSpread[1] || null
  const subPhoto2 = currentSpread[2] || null

  // 40秒跨页自动轮播
  useEffect(() => {
    if (items.length <= pageSize) return
    const interval = 100
    const totalDuration = 40000
    const step = (interval / totalDuration) * 100

    const timer = setInterval(() => {
      setProgress((prev) => {
        if (prev >= 100) {
          setSpreadIndex((curr) => (curr + 1) % totalSpreads)
          return 0
        }
        return prev + step
      })
    }, interval)

    return () => clearInterval(timer)
  }, [items.length, pageSize, totalSpreads])

  const goNext = () => {
    setProgress(0)
    setSpreadIndex((curr) => (curr + 1) % totalSpreads)
  }

  const goPrev = () => {
    setProgress(0)
    setSpreadIndex((curr) => (curr - 1 + totalSpreads) % totalSpreads)
  }

  // 键盘与遥控器翻页
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (lightboxPhoto) {
        if (e.key === 'Escape') setLightboxPhoto(null)
        return
      }
      if (e.key === 'ArrowRight' || e.key === 'PageDown') {
        e.preventDefault()
        goNext()
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
        e.preventDefault()
        goPrev()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lightboxPhoto, totalSpreads])

  if (!items.length && !model.loading) {
    return (
      <div className="editorial-root" style={{ justifyContent: 'center', alignItems: 'center' }}>
        <p style={{ color: '#888', fontStyle: 'italic' }}>还没有照片，请先上传照片展开画册。</p>
      </div>
    )
  }

  const heroTags = heroPhoto ? normalizeTags(heroPhoto.tags) : []
  const noteContent = heroPhoto?.note_body || heroPhoto?.note_title || (heroPhoto?.date ? `拍摄于 ${heroPhoto.date}` : '一段值得珍藏的家庭时光。')

  return (
    <div className="editorial-root">
      <header className="editorial-topbar">
        <div className="editorial-brand-mark">Editorial Curation · No. 22</div>
        <div className="editorial-folio">
          Spread {String(spreadIndex + 1).padStart(2, '0')} / {String(totalSpreads).padStart(2, '0')}
        </div>
      </header>

      <main className="editorial-stage">
        {/* 左侧大画幅 Hero 图 */}
        <section
          className="editorial-hero-frame"
          tabIndex={0}
          role="button"
          aria-label="查看主照片全屏大图"
          onClick={() => heroPhoto && setLightboxPhoto(heroPhoto)}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); heroPhoto && setLightboxPhoto(heroPhoto) } }}
        >
          {heroPhoto && (
            <img src={photoUrl(heroPhoto)} alt={heroPhoto.title || 'Hero Memory'} loading="eager" />
          )}
        </section>

        {/* 右侧节奏伴随图与排版区 */}
        <aside className="editorial-side-col">
          <div className="editorial-sub-grid">
            {subPhoto1 && (
              <div
                className="editorial-sub-frame"
                tabIndex={0}
                role="button"
                aria-label="查看伴随照片 1"
                onClick={() => setLightboxPhoto(subPhoto1)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); setLightboxPhoto(subPhoto1) } }}
              >
                <img src={thumb(subPhoto1)} alt="Sub memory 1" loading="lazy" />
              </div>
            )}
            {subPhoto2 && (
              <div
                className="editorial-sub-frame"
                tabIndex={0}
                role="button"
                aria-label="查看伴随照片 2"
                onClick={() => setLightboxPhoto(subPhoto2)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); setLightboxPhoto(subPhoto2) } }}
              >
                <img src={thumb(subPhoto2)} alt="Sub memory 2" loading="lazy" />
              </div>
            )}
          </div>

          <article className="editorial-meta-box">
            <h2 className="editorial-date-title">{formatSeasonOrDate(heroPhoto)}</h2>
            <p className="editorial-note-text">{noteContent}</p>
            {heroTags.length > 0 && (
              <div className="editorial-tags-row">
                {heroTags.slice(0, 4).map((tag) => (
                  <span key={tag} className="editorial-tag-chip">{tag}</span>
                ))}
              </div>
            )}
          </article>
        </aside>
      </main>

      <footer className="editorial-controls">
        <button type="button" className="editorial-arrow-btn" aria-label="上一组画册" onClick={goPrev}>❮</button>
        <button type="button" className="editorial-arrow-btn" aria-label="下一组画册" onClick={goNext}>❯</button>
      </footer>

      <div className="editorial-progress-track">
        <div className="editorial-progress-bar" style={{ width: `${progress}%` }} />
      </div>

      {lightboxPhoto && (
        <div className="editorial-lightbox" onClick={() => setLightboxPhoto(null)}>
          <div className="editorial-lightbox-frame" onClick={(e) => e.stopPropagation()}>
            <img src={photoUrl(lightboxPhoto)} alt="Focused artwork" />
          </div>
        </div>
      )}
    </div>
  )
}

/* =========================================================================
 * Style 23: 物理画廊展墙 (Curated Gallery Wall)
 * ========================================================================= */
function GalleryWallView({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const [roomIndex, setRoomIndex] = useState(0)
  const [lightboxPhoto, setLightboxPhoto] = useState<PhotoRecord | null>(null)
  const items = model.items

  const pageSize = 3
  const totalRooms = Math.max(1, Math.ceil(items.length / pageSize))
  const currentSet = items.slice(roomIndex * pageSize, roomIndex * pageSize + pageSize)

  const side1 = currentSet[0] || null
  const mainPhoto = currentSet[1] || currentSet[0] || null
  const side2 = currentSet[2] || null

  const goNext = () => setRoomIndex((curr) => (curr + 1) % totalRooms)
  const goPrev = () => setRoomIndex((curr) => (curr - 1 + totalRooms) % totalRooms)

  // 45秒展墙轮换
  useEffect(() => {
    if (items.length <= pageSize) return
    const timer = setInterval(goNext, 45000)
    return () => clearInterval(timer)
  }, [items.length, pageSize, totalRooms])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (lightboxPhoto) {
        if (e.key === 'Escape') setLightboxPhoto(null)
        return
      }
      if (e.key === 'ArrowRight') { e.preventDefault(); goNext() }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); goPrev() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lightboxPhoto, totalRooms])

  if (!items.length && !model.loading) {
    return (
      <div className="gallery-wall-root" style={{ justifyContent: 'center', alignItems: 'center' }}>
        <p style={{ color: '#777', fontStyle: 'italic' }}>展厅暂无作品，请上传照片。</p>
      </div>
    )
  }

  const mainTags = mainPhoto ? normalizeTags(mainPhoto.tags) : []
  const plaqueTitle = mainPhoto?.note_title || (mainTags[0] ? `《${mainTags[0]}》` : '《家庭记忆》')
  const plaqueMeta = mainPhoto?.date ? `摄于 ${mainPhoto.date} · 私人典藏` : '私人典藏 · 岁月无声'

  return (
    <div className="gallery-wall-root">
      <header className="gallery-wall-header">
        <div className="gallery-wall-title">Salon Exhibition · No. 23</div>
        <div className="gallery-wall-counter">
          Room {String(roomIndex + 1).padStart(2, '0')} / {String(totalRooms).padStart(2, '0')}
        </div>
      </header>

      <main className="gallery-wall-stage">
        {side1 && (
          <article
            className="gallery-frame gallery-frame-side"
            tabIndex={0}
            role="button"
            aria-label="查看左侧画作"
            onClick={() => setLightboxPhoto(side1)}
            onKeyDown={(e) => { if (e.key === 'Enter') setLightboxPhoto(side1) }}
          >
            <div className="gallery-frame-inner">
              <img src={thumb(side1)} alt="Artwork 1" loading="lazy" />
            </div>
          </article>
        )}

        {mainPhoto && (
          <article
            className="gallery-frame gallery-frame-main"
            tabIndex={0}
            role="button"
            aria-label="查看主展品"
            onClick={() => setLightboxPhoto(mainPhoto)}
            onKeyDown={(e) => { if (e.key === 'Enter') setLightboxPhoto(mainPhoto) }}
          >
            <div className="gallery-frame-inner">
              <img src={photoUrl(mainPhoto)} alt="Central Artwork" loading="eager" />
            </div>
            <aside className="gallery-plaque">
              <div className="gallery-plaque-title">{plaqueTitle}</div>
              <div className="gallery-plaque-meta">{plaqueMeta}</div>
            </aside>
          </article>
        )}

        {side2 && (
          <article
            className="gallery-frame gallery-frame-side"
            tabIndex={0}
            role="button"
            aria-label="查看右侧画作"
            onClick={() => setLightboxPhoto(side2)}
            onKeyDown={(e) => { if (e.key === 'Enter') setLightboxPhoto(side2) }}
          >
            <div className="gallery-frame-inner">
              <img src={thumb(side2)} alt="Artwork 2" loading="lazy" />
            </div>
          </article>
        )}
      </main>

      <footer className="gallery-wall-controls">
        <button type="button" className="gallery-wall-btn" aria-label="上一展室" onClick={goPrev}>❮</button>
        <button type="button" className="gallery-wall-btn" aria-label="下一展室" onClick={goNext}>❯</button>
      </footer>

      {lightboxPhoto && (
        <div className="editorial-lightbox" onClick={() => setLightboxPhoto(null)}>
          <div className="editorial-lightbox-frame" onClick={(e) => e.stopPropagation()}>
            <img src={photoUrl(lightboxPhoto)} alt="Focused artwork" />
          </div>
        </div>
      )}
    </div>
  )
}

/* =========================================================================
 * Style 24: 自由记忆台 (Spatial Memory Board)
 * ========================================================================= */
const BASE_LAYOUT = [
  { left: 12, top: 14, width: 280, height: 230, rot: -2.4 },
  { left: 40, top: 8, width: 310, height: 250, rot: 1.8 },
  { left: 69, top: 16, width: 290, height: 240, rot: -1.2 },
  { left: 24, top: 52, width: 300, height: 240, rot: 2.5 },
  { left: 56, top: 48, width: 320, height: 260, rot: -1.8 },
]

function MemoryBoardView({ model }: { model: ReturnType<typeof useCurationModel> }) {
  const [batchIndex, setBatchIndex] = useState(0)
  const [positions, setPositions] = useState(BASE_LAYOUT)
  const [activeDrag, setActiveDrag] = useState<number | null>(null)
  const dragStartRef = useRef<{ x: number; y: number; originLeft: number; originTop: number } | null>(null)
  const items = model.items

  const pageSize = 5
  const totalBatches = Math.max(1, Math.ceil(items.length / pageSize))
  const currentBatch = items.slice(batchIndex * pageSize, batchIndex * pageSize + pageSize)

  const goNext = () => setBatchIndex((curr) => (curr + 1) % totalBatches)
  const goPrev = () => setBatchIndex((curr) => (curr - 1 + totalBatches) % totalBatches)

  // 45秒散落桌面重组
  useEffect(() => {
    if (items.length <= pageSize) return
    const timer = setInterval(goNext, 45000)
    return () => clearInterval(timer)
  }, [items.length, pageSize, totalBatches])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') { e.preventDefault(); goNext() }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); goPrev() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [totalBatches])

  const onPointerDown = (index: number, e: React.PointerEvent<HTMLDivElement>) => {
    const target = e.currentTarget
    target.setPointerCapture(e.pointerId)
    setActiveDrag(index)
    const currentPos = positions[index] || BASE_LAYOUT[index] || { left: 20, top: 20 }
    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      originLeft: currentPos.left,
      originTop: currentPos.top,
    }
  }

  const onPointerMove = (index: number, e: React.PointerEvent<HTMLDivElement>) => {
    if (activeDrag !== index || !dragStartRef.current) return
    const dx = e.clientX - dragStartRef.current.x
    const dy = e.clientY - dragStartRef.current.y
    const stageWidth = window.innerWidth || 1000
    const stageHeight = window.innerHeight || 800
    const dLeftPct = (dx / stageWidth) * 100
    const dTopPct = (dy / stageHeight) * 100

    setPositions((prev) => {
      const next = [...prev]
      const cur = next[index] || BASE_LAYOUT[index]
      next[index] = {
        ...cur,
        left: dragStartRef.current!.originLeft + dLeftPct,
        top: dragStartRef.current!.originTop + dTopPct,
      }
      return next
    })
  }

  const onPointerUp = () => {
    setActiveDrag(null)
    dragStartRef.current = null
  }

  if (!items.length && !model.loading) {
    return (
      <div className="memory-board-root" style={{ justifyContent: 'center', alignItems: 'center' }}>
        <p style={{ color: '#888', fontStyle: 'italic' }}>桌面上还没有散落的照片，请先上传。</p>
      </div>
    )
  }

  return (
    <div className="memory-board-root">
      <header className="memory-board-header">
        <div className="memory-board-brand">Living Canvas · No. 24</div>
        <div className="memory-board-counter">
          Batch {String(batchIndex + 1).padStart(2, '0')} / {String(totalBatches).padStart(2, '0')}
        </div>
      </header>

      <main className="memory-board-stage">
        {currentBatch.map((photo, i) => {
          const pos = positions[i] || BASE_LAYOUT[i] || { left: 20, top: 20, rot: 0, width: 280, height: 230 }
          const note = photo.note_title || photo.date || 'Memories'
          return (
            <div
              key={photo.id || photo.url || i}
              className="scattered-print"
              style={{
                left: `${pos.left}%`,
                top: `${pos.top}%`,
                width: `${pos.width}px`,
                ['--rot' as any]: `${pos.rot}deg`,
                zIndex: activeDrag === i ? 40 : i + 2,
              }}
              onPointerDown={(e) => onPointerDown(i, e)}
              onPointerMove={(e) => onPointerMove(i, e)}
              onPointerUp={onPointerUp}
              onPointerCancel={onPointerUp}
            >
              <div className="scattered-print-img-wrap" style={{ height: `${pos.height}px` }}>
                <img src={thumb(photo)} alt={note} draggable={false} loading="lazy" />
                <div className="scattered-print-sheen" />
              </div>
              <div className="scattered-print-memo">{note}</div>
            </div>
          )
        })}
      </main>

      <footer className="memory-board-controls">
        <button type="button" className="memory-board-btn" aria-label="上一叠照片" onClick={goPrev}>❮</button>
        <button type="button" className="memory-board-btn" aria-label="下一叠照片" onClick={goNext}>❯</button>
      </footer>
    </div>
  )
}

/* =========================================================================
 * 导出综合 ModernCurationView 路由
 * ========================================================================= */
export function ModernCurationView({ mode }: { mode: 'editorial' | 'gallery_wall' | 'memory_board' }) {
  const model = useCurationModel(mode)
  if (mode === 'editorial') return <EditorialView model={model} />
  if (mode === 'gallery_wall') return <GalleryWallView model={model} />
  return <MemoryBoardView model={model} />
}
