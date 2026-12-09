import { useEffect, useRef } from 'react'
import type { CSSProperties } from 'react'
import { useRecommendModel, type RecommendModel } from '../theme/useRecommendModel'
import type { PhotoRecord } from '../runtime/shared'
import { getSolarDateInfo } from '../theme/solarTerms'

function goTheme(theme: string) {
  localStorage.setItem('selectedTheme', theme)
  window.location.href = '/?theme=' + encodeURIComponent(theme)
}

function QuickNav() {
  const style: CSSProperties = {
    position: 'fixed',
    top: 12,
    right: 12,
    zIndex: 'var(--z-switcher-menu, 500)' as unknown as number,
    display: 'none',
    gap: 6,
    flexWrap: 'wrap',
    padding: '8px 10px',
    background: 'rgba(0, 0, 0, 0.55)',
    border: '1px solid rgba(255, 255, 255, 0.2)',
    borderRadius: 12,
    font: "12px/1.2 -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  }
  return (
    <div id="quick-theme-nav" style={style}>
      <a href="/" style={{ color: '#fff', textDecoration: 'none', padding: '4px 8px' }}>首页</a>
      {['style7', 'style8', 'style9', 'style10', 'style11', 'style12', 'style13', 'style14', 'style15', 'style16'].map((theme) => (
        <a key={theme} href={'/?theme=' + theme} style={{ color: '#fff', textDecoration: 'none', padding: '4px 8px' }}>{theme.replace('style', '')}</a>
      ))}
    </div>
  )
}

function ThemeSwitcher({ active }: { active: string }) {
  const items = [
    ['style9', '和风日式'],
    ['style10', '北欧极简'],
    ['style11', '复古胶片'],
  ]
  return (
    <div className="theme-switcher">
      <div className="theme-buttons">
        {items.map(([theme, label]) => (
          <button key={theme} type="button" className={theme === active ? 'theme-btn active' : 'theme-btn'} onClick={() => goTheme(theme)}>{label}</button>
        ))}
      </div>
    </div>
  )
}

function dateText(photo: PhotoRecord | null) {
  return photo?.date ? '拍摄于 ' + photo.date : '拍摄日期未记录'
}

function useSalvage(photo: PhotoRecord | null) {
  useEffect(() => {
    document.body.classList.toggle('has-salvaged-photo', photo?.is_salvaged === true)
  }, [photo])
}

function Sakura() {
  const petals = useRef(Array.from({ length: window.innerWidth >= 2400 ? 7 : 5 }, () => ({
    left: (Math.random() * 100).toFixed(2) + '%',
    duration: (25 + Math.random() * 15).toFixed(1) + 's',
    delay: (-Math.random() * 20).toFixed(1) + 's',
    drift: (Math.random() * 180 - 90).toFixed(0) + 'px',
  })))
  return (
    <div className="sakura-layer" id="sakura-layer" aria-hidden="true">
      {petals.current.map((petal, index) => (
        <span
          key={index}
          className="petal"
          style={{
            left: petal.left,
            opacity: 0.6,
            animationDuration: petal.duration,
            animationDelay: petal.delay,
            ['--drift-x' as string]: petal.drift,
          }}
        />
      ))}
    </div>
  )
}

function retryPhoto() {
  window.setTimeout(() => { void window.fetchMainPhoto?.() }, 1200)
}

function splitZenQuote(text: string): string[] {
  const clean = (text || '').trim()
  if (!clean) return ['风来听风，', '雨来听雨。']
  // 匹配以逗号、句号、分号、叹号等标点结尾的分句，形成对偶双列
  const matches = clean.match(/[^，,。;；！!？?]+[，,。;；！!？?]?/g)
  if (matches && matches.length >= 2 && matches.length <= 4) {
    return matches.map(s => s.trim()).filter(Boolean)
  }
  if (clean.length > 10 && clean.length <= 22) {
    const mid = Math.ceil(clean.length / 2)
    return [clean.slice(0, mid), clean.slice(mid)]
  }
  return [clean]
}

function Style7({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  const solar = getSolarDateInfo(model.now)
  const quoteLines = splitZenQuote(model.quoteText)
  const cleanSource = (model.quoteSource || '每日一言').replace(/^来源[:：\s]*/, '')
  const rawMsg = (model.messageText || '').replace(/^留言[:：\s]*/, '')
  const hasMsg = rawMsg && rawMsg !== '暂无'

  return (
    <>
      <QuickNav />
      <div className="hero-cluster">
        {/* 丸窗借景（京都茶室深木与光影悟道窗） */}
        <div className="photo-frame">
          <img id="main-photo" alt={model.alt} src={model.url || undefined} loading="eager" onError={retryPhoto} />
          <div className="memory-salvage-tag" data-salvage-target hidden={model.photo?.is_salvaged !== true}>记忆打捞</div>
          {model.caption ? (
            <div
              className="zen-ai-caption"
              id="ai-photo-caption"
              data-managed="react"
              role="note"
              aria-label="禅意宣纸短句"
            >
              <span className="zen-caption-badge">画意</span>
              <span className="zen-caption-text">{model.caption}</span>
            </div>
          ) : null}
        </div>

        {/* 右侧手工和宣纸短册题签 */}
        <aside className="zen-tag" aria-label="题签信息">
          <div className="zen-greeting" id="zen-greeting">{model.greeting}</div>
          <div className="zen-separator" />
          <div className="zen-quote" id="zen-quote">
            {quoteLines.map((line, idx) => (
              <span key={idx} className="zen-quote-line">{line}</span>
            ))}
          </div>
          <div className="zen-separator" />
          <div className="zen-meta">
            <div className="zen-meta-item" id="quote-source-tag">
              <span className="zen-meta-badge">出处</span>
              <span className="zen-meta-text">{cleanSource}</span>
            </div>
            {hasMsg && (
              <div className="zen-meta-item" id="latest-message-tag">
                <span className="zen-meta-badge">家书</span>
                <span className="zen-meta-text">{rawMsg}</span>
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* 左侧人文时间与岁时历法 */}
      <div className="info-panel">
        <div className="time" id="current-time">{model.timeText}</div>
        <div className="date-container">
          <div className="solar-term" id="solar-term">{solar.termBadge}</div>
          <div className="traditional-date" id="current-date">{solar.traditionalDate}</div>
        </div>
        <div className="weather">
          <span className="weather-zen-icon" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="4.5" />
              <path d="M12 2v2.5M12 19.5V22M4.93 4.93l1.77 1.77M17.3 17.3l1.77 1.77M2 12h2.5M19.5 12H22M4.93 19.07l1.77-1.77M17.3 6.7l1.77-1.77" />
            </svg>
          </span>
          <span id="weather-temp" className="weather-temp">{model.tempText || '24°C'}</span>
        </div>
      </div>

      {/* 红色金石朱砂印章 */}
      <div className="seal">
        <div className="seal-text" aria-label="記憶">
          <span>記</span>
          <span>憶</span>
        </div>
      </div>
    </>
  )
}

function Style8({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  return (
    <>
      <QuickNav />
      <div className="grid-bg" />
      <div className="scan-line" />
      <div className="photo-frame">
        <img id="main-photo" alt={model.alt} src={model.url || undefined} loading="eager" onError={retryPhoto} />
        <div className="photo-meta-chip" data-photo-date-target>{dateText(model.photo)}</div>
        <div className="memory-salvage-chip" data-salvage-target hidden={model.photo?.is_salvaged !== true}>Memory Salvaged</div>
        {model.caption ? (
          <div
            className="cyber-hud-caption"
            id="ai-photo-caption"
            data-managed="react"
            role="note"
            aria-label="赛博朋克科技HUD短句"
          >
            <div className="hud-caption-header">
              <span className="hud-caption-dot" aria-hidden="true" />
              <span>AI_NEURAL_LOG // CAPTION</span>
            </div>
            <div className="hud-caption-content">{model.caption}</div>
          </div>
        ) : null}
      </div>
      <div className="time" id="current-time">{model.timeText}</div>
      <div className="date" id="current-date">{model.dateText}</div>
      <div className="weather">
        <span>🌤️</span>
        <span id="weather-temp">{model.tempText}</span>
      </div>
      <div className="hud-corner hud-tl" />
      <div className="hud-corner hud-tr" />
      <div className="hud-corner hud-bl" />
      <div className="hud-corner hud-br" />
      <div className="daily-quote-panel">
        <div className="daily-quote-label">DAILY QUOTE</div>
        <div className="daily-quote-text" id="daily-quote-text">{model.quoteText}</div>
        <div className="daily-quote-source" id="daily-quote-source">{model.quoteSource}</div>
      </div>
    </>
  )
}

function Style9({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  return (
    <>
      <QuickNav />
      <Sakura />
      <ThemeSwitcher active="style9" />
      <div className="container">
        <div className="wood-frame">
          <div className="photo-stage">
            <img id="main-photo-bg" className="wood-photo-bg" alt="" aria-hidden="true" src={model.url || undefined} loading="eager" />
            <img id="main-photo" className="wood-photo" alt={model.alt} src={model.url || undefined} loading="eager" onError={retryPhoto} />
            <div className="photo-meta-chip" data-photo-date-target>{dateText(model.photo)}</div>
            <div className="memory-salvage-chip" data-salvage-target hidden={model.photo?.is_salvaged !== true}>记忆打捞</div>
            {model.caption ? (
              <div
                className="wood-ai-caption"
                id="ai-photo-caption"
                data-managed="react"
                role="note"
                aria-label="和风木质短句"
              >
                <span className="wood-caption-text">{model.caption}</span>
              </div>
            ) : null}
          </div>
        </div>
        <div className="info-panel">
          <div className="time-display">
            <div className="current-time" id="current-time">{model.timeText}</div>
            <div className="current-date" id="current-date">{model.dateText}</div>
          </div>
          <div className="weather-display">
            <div className="weather-icon" id="weather-icon">{model.iconText}</div>
            <div className="weather-info">
              <div className="weather-temp" id="weather-temp">{model.tempText}</div>
              <div className="weather-location" id="weather-location">{model.locationText}</div>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}

function Style10({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  const displayClass = 'photo-display motion-active loaded' + (model.switching ? ' photo-switching' : '')
  return (
    <>
      <QuickNav />
      <ThemeSwitcher active="style10" />
      <div className="container">
        <div className="photo-frame">
          <div className="photo-container">
            <div id="photo-display" className={displayClass} style={{ backgroundImage: model.url ? 'url("' + model.url + '")' : undefined }} />
            <div className="photo-meta-chip" data-photo-date-target>{dateText(model.photo)}</div>
            <div className="memory-salvage-chip" data-salvage-target hidden={model.photo?.is_salvaged !== true}>记忆打捞</div>
            {model.caption ? (
              <div
                className="nordic-ai-caption"
                id="ai-photo-caption"
                data-managed="react"
                role="note"
                aria-label="北欧极简短句"
              >
                <span className="nordic-caption-text">{model.caption}</span>
              </div>
            ) : null}
          </div>
        </div>
        <div className="info-panel">
          <div className="time-display">
            <div className="current-time" id="current-time">{model.timeText}</div>
            <div className="current-date" id="current-date">{model.dateText}</div>
          </div>
          <div className="weather-display">
            <div className="weather-icon" id="weather-icon">{model.iconText}</div>
            <div className="weather-info">
              <div className="weather-temp" id="weather-temp">{model.tempText}</div>
              <div className="weather-location" id="weather-location">{model.locationText}</div>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}

function Style11({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  return (
    <>
      <QuickNav />
      <div className="film-grain" />
      <ThemeSwitcher active="style11" />
      <div className="container">
        <div className="film-strip">
          <div className="sprocket-holes left">{Array.from({ length: 5 }, (_, index) => <div key={index} className="hole" />)}</div>
          <img id="main-photo" className="film-photo" alt={model.alt} src={model.url || undefined} loading="eager" onError={retryPhoto} />
          <div className="film-caption" data-photo-date-target>{dateText(model.photo)}</div>
          <div className="film-salvage-badge" data-salvage-target hidden={model.photo?.is_salvaged !== true}>记忆打捞</div>
          {model.caption ? (
            <div
              className="film-ai-caption"
              id="ai-photo-caption"
              data-managed="react"
              role="note"
              aria-label="复古胶片手写短句"
            >
              <span className="film-ai-caption-text">{model.caption}</span>
            </div>
          ) : null}
          <div className="sprocket-holes right">{Array.from({ length: 5 }, (_, index) => <div key={index} className="hole" />)}</div>
        </div>
        <div className="info-panel">
          <div className="time-display">
            <div className="current-time" id="current-time">{model.timeText}</div>
            <div className="current-date" id="current-date">{model.dateText}</div>
          </div>
          <div className="weather-display">
            <div className="weather-icon" id="weather-icon">{model.iconText}</div>
            <div className="weather-info">
              <div className="weather-temp" id="weather-temp">{model.tempText}</div>
              <div className="weather-location" id="weather-location">{model.locationText}</div>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}

function Style12({ model }: { model: RecommendModel }) {
  useSalvage(model.photo)
  const delay = useRef((Math.random() * 2).toFixed(2) + 's')
  return (
    <>
      <QuickNav />
      <div className="container">
        <div
          className="photo-frame"
          style={{ animationDelay: delay.current, transform: model.tilt, ['--photo-bg' as string]: model.url ? 'url("' + model.url + '")' : undefined }}
          onMouseMove={(event) => {
            const rect = event.currentTarget.getBoundingClientRect()
            const rotateX = (event.clientY - rect.top - rect.height / 2) / 12
            const rotateY = (rect.width / 2 - (event.clientX - rect.left)) / 12
            model.setTilt('translateY(-15px) scale(1.02) rotateX(' + rotateX.toFixed(2) + 'deg) rotateY(' + rotateY.toFixed(2) + 'deg)')
          }}
          onMouseLeave={() => model.setTilt('')}
        >
          <div className="frame-shadow" />
          <img src={model.url || undefined} alt={model.alt} loading="eager" onError={retryPhoto} />
          <div className="inner-shadow" />
          <div className="floating-meta-chip" data-photo-date-target>{dateText(model.photo)}</div>
          <div className="floating-salvage-chip" data-salvage-target hidden={model.photo?.is_salvaged !== true}>记忆打捞</div>
          {model.caption ? (
            <div
              className="floating-ai-caption"
              id="ai-photo-caption"
              data-managed="react"
              role="note"
              aria-label="悬浮画框短句"
            >
              <span className="floating-caption-text">{model.caption}</span>
            </div>
          ) : null}
        </div>
      </div>
      <div style={{ position: 'fixed', right: 24, bottom: 22, zIndex: 30, padding: '10px 16px', borderRadius: 999, background: 'rgba(17,22,40,0.58)', border: '1px solid rgba(255,255,255,0.16)', color: 'rgba(244,247,255,0.92)', fontSize: 13, letterSpacing: '0.12em', fontVariantNumeric: 'tabular-nums' }}>{model.timeText}</div>
    </>
  )
}

export function RecommendView({ themeId }: { themeId: string }) {
  const model = useRecommendModel(themeId)
  if (themeId === 'style7') return <Style7 model={model} />
  if (themeId === 'style8') return <Style8 model={model} />
  if (themeId === 'style9') return <Style9 model={model} />
  if (themeId === 'style10') return <Style10 model={model} />
  if (themeId === 'style11') return <Style11 model={model} />
  return <Style12 model={model} />
}
