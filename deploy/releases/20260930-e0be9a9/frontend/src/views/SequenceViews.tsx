import { useState } from 'react'
import { useSequenceModel, type SequenceModel } from '../theme/useSequenceModel'

function photoDate(model: SequenceModel) {
  return model.showPhotoDate ? model.photoDate : ''
}

function Style17({ model }: { model: SequenceModel }) {
  const weather = model.tempText
    ? model.tempText + (model.iconText ? ' ' + model.iconText : '')
    : ''
  return (
    <div className="vinyl-layout">
      <aside className="vinyl-console">
        <div>
          <div className="vu-meter-header">
            <span className="vu-levels" aria-hidden="true"><i /><i /><i /><i /></span>
            <span className="vu-badge">HI-FI SOUNDSCAPE • VOL 33</span>
            <span className="vu-badge" id="weather-temp">{weather || '天气已关闭'}</span>
          </div>
          <div className="nixie-time" id="clock-time">{model.timeText}</div>
          <div className="nixie-date" id="clock-date">{model.dateText}</div>
        </div>
        <div className="turntable-deck">
          <div className="vinyl-disc">
            <div className="vinyl-label">
              <img id="vinyl-label-img" src={model.url || undefined} alt="label" />
            </div>
            <div className="vinyl-spindle" />
          </div>
        </div>
        <div id="chat-messages" style={{ fontSize: 13, opacity: 0.8, lineHeight: 1.5 }}>
          <div>♫ 采样来自记忆深处的旋律</div>
        </div>
      </aside>
      <main className="album-sleeve-stage">
        <div className="album-jacket" id="slideshow-container">
          <img id="bg-img" className="album-bg-blur" src={model.url || undefined} alt="bg" />
          <img id="main-img" className="album-art-main" src={model.url || undefined} alt="photo" onLoad={model.markLoaded} onError={model.markError} />
          {model.caption ? (
            <div
              className="vinyl-ai-caption"
              id="ai-photo-caption"
              data-managed="react"
              role="note"
              aria-label="黑胶唱片副歌短句"
            >
              <span className="vinyl-caption-badge">CHORUS NOTE ♫</span>
              <span className="vinyl-caption-text">{model.caption}</span>
            </div>
          ) : null}
        </div>
        <div className="vinyl-controls">
          <button type="button" onClick={model.prev} aria-label="上一张">❮</button>
          <button type="button" onClick={model.next} aria-label="下一张">❯</button>
        </div>
      </main>
    </div>
  )
}

function Style18({ model }: { model: SequenceModel }) {
  const [tilt, setTilt] = useState('')
  const weather = model.tempText
    ? model.descText + ' • ' + model.tempText
    : '天气已关闭'
  return (
    <div className="prism-stage">
      <div className="orbital-clock-container">
        <div className="orbital-time" id="clock-time">{model.timeText}</div>
        <div className="orbital-meta">
          <div className="orbital-date" id="clock-date">{model.dateText}</div>
          <div className="orbital-weather" id="weather-desc">{weather}</div>
        </div>
      </div>
      <main
        className="prism-photo-card"
        id="slideshow-container"
        style={{ transform: tilt }}
        onMouseMove={(event) => {
          const x = (window.innerWidth / 2 - event.clientX) / 40
          const y = (window.innerHeight / 2 - event.clientY) / 40
          setTilt('rotateY(' + (-x).toFixed(2) + 'deg) rotateX(' + y.toFixed(2) + 'deg)')
        }}
      >
        <img id="bg-img" className="prism-photo-bg" src={model.url || undefined} alt="bg" />
        <img id="main-img" className="prism-photo-main" src={model.url || undefined} alt="photo" onLoad={model.markLoaded} onError={model.markError} />
        {model.caption ? (
          <div
            className="prism-ai-caption"
            id="ai-photo-caption"
            data-managed="react"
            role="note"
            aria-label="空间折光短句"
          >
            <span className="prism-caption-text">{model.caption}</span>
          </div>
        ) : null}
      </main>
      <div className="prism-controls">
        <button type="button" onClick={model.prev} aria-label="上一张">❮</button>
        <button type="button" onClick={model.next} aria-label="下一张">❯</button>
      </div>
    </div>
  )
}

function Style19({ model }: { model: SequenceModel }) {
  return (
    <div className="arch-origami-stage">
      <aside className="arch-back-wall">
        <div>
          <div className="arch-grid-mark">ARCHITECTURAL FRAME • NO. 19</div>
          <div className="arch-time" id="clock-time">{model.timeText}</div>
          <div className="arch-date" id="clock-date">{model.dateText}</div>
          <div className="arch-weather" id="weather-widget">
            <span id="weather-icon" style={{ fontSize: 24 }}>{model.iconText}</span>
            <div>
              <span className="arch-weather-temp" id="weather-temp">{model.tempText}</span>
              <span id="weather-desc" style={{ fontSize: 13, marginLeft: 6 }}>{model.descText}</span>
            </div>
          </div>
        </div>
        <div className="arch-messages" id="chat-messages">
          <div>前后景深折叠，留白与建筑美学</div>
        </div>
      </aside>
      <main className="arch-front-plane" id="slideshow-container">
        <img id="bg-img" className="arch-img-bg" src={model.url || undefined} alt="bg" />
        <img id="main-img" className="arch-img-main" src={model.url || undefined} alt="photo" onLoad={model.markLoaded} onError={model.markError} />
        {model.caption ? (
          <div
            className="arch-ai-caption"
            id="ai-photo-caption"
            data-managed="react"
            role="note"
            aria-label="建筑折纸短句"
          >
            <span className="arch-caption-prefix">PLAN // REFLECTION</span>
            <span className="arch-caption-text">{model.caption}</span>
          </div>
        ) : null}
      </main>
      <div className="arch-controls">
        <button type="button" onClick={model.prev} aria-label="上一张">❮</button>
        <button type="button" onClick={model.next} aria-label="下一张">❯</button>
      </div>
    </div>
  )
}

function Style20({ model }: { model: SequenceModel }) {
  return (
    <>
      <div className={model.jitter ? 'viewfinder jitter' : 'viewfinder'} id="viewfinder">
        <img id="main-img" className={model.loaded ? 'loaded' : undefined} src={model.url || undefined} alt="家庭照片" onLoad={model.markLoaded} onError={model.markError} />
      </div>
      <div className="scanlines" aria-hidden="true" />
      <div className="vignette" aria-hidden="true" />
      <div className="tracking t1" aria-hidden="true" style={{ opacity: model.jitter ? 1 : 0 }} />
      <div className="tracking t2" aria-hidden="true" style={{ opacity: model.jitter ? 1 : 0 }} />
      <div className="osd osd-tl" aria-hidden="true">
        <span className="rec-dot" />
        <span>REC</span>
        <span id="rec-counter">{model.recText}</span>
      </div>
      <div className="osd osd-tc" aria-hidden="true">
        <span>SP</span>
        <span className="battery" data-battery><i /><i /><i className="dead" /></span>
      </div>
      <div className="osd osd-bl" aria-hidden="true">
        <span id="clock-time">{model.timeText}</span>
      </div>
      <div className="osd osd-bc">
        <span className="tape-date" id="tape-date">{model.tapeText}</span>
        {model.caption ? (
          <span
            className="vhs-osd-caption"
            id="ai-photo-caption"
            data-managed="react"
            role="note"
            aria-label="VHS屏幕字幕"
          >
            CAPTION ▸ {model.caption}
          </span>
        ) : null}
        <span className="memo-line" id="memo-line">{model.memoLine}</span>
      </div>
    </>
  )
}

function Style21({ model }: { model: SequenceModel }) {
  return (
    <>
      <header className="bento-header">
        <span className="wordmark"><i aria-hidden="true" />生活便当<small>BENTO</small></span>
      </header>
      <main className="bento-grid">
        <section
          className={model.error ? 'tile tile-photo photo-load-error' : 'tile tile-photo'}
          id="photo-tile"
          role="button"
          tabIndex={0}
          aria-label="家庭照片，激活切换下一张"
          onClick={model.next}
          onKeyDown={(event) => {
            if (event.key !== 'Enter' && event.key !== ' ') return
            event.preventDefault()
            model.next()
          }}
        >
          <img id="main-img" className={model.loaded ? 'loaded' : undefined} src={model.url || undefined} alt="家庭照片" onLoad={model.markLoaded} onError={model.markError} />
          <span className="photo-date-pill" id="photo-date" style={{ display: photoDate(model) ? '' : 'none' }}>{photoDate(model) || '—'}</span>
          {model.caption ? (
            <div
              className="bento-photo-caption"
              id="ai-photo-caption"
              data-managed="react"
              role="note"
              aria-label="便当磁贴短句"
            >
              <i className="bento-pin-dot" aria-hidden="true" />
              <span className="bento-caption-text">{model.caption}</span>
            </div>
          ) : null}
        </section>
        <section className="tile tile-clock" aria-label="当前时间">
          <div className="time" id="clock-time">{model.timeText}</div>
          <div className="date" id="clock-date">{model.dateText}</div>
        </section>
        <section className="tile tile-weather" aria-label="当前天气">
          <div className="tile-label">天气</div>
          <div className="weather-row">
            <span id="weather-temp">{model.tempText}</span>
            <span id="weather-icon" aria-hidden="true">{model.iconText}</span>
          </div>
          <div id="weather-desc">{model.descText}</div>
        </section>
        <section className="tile tile-stats" aria-label="相册照片总数">
          <div className="tile-label">回忆</div>
          <div className="stat"><span id="stat-count">{model.count}</span><small>张</small></div>
          <div className="sub">相册全部照片</div>
        </section>
        <section className="tile tile-memo" aria-label="最新留言">
          <div className="tile-label">最新留言</div>
          <div className="memo-content" id="memo-content">{model.memoContent}</div>
          <div className="memo-sender" id="memo-sender">{model.memoSender}</div>
        </section>
      </main>
    </>
  )
}

export function SequenceView({ themeId }: { themeId: string }) {
  const model = useSequenceModel(themeId)
  if (themeId === 'style17') return <Style17 model={model} />
  if (themeId === 'style18') return <Style18 model={model} />
  if (themeId === 'style19') return <Style19 model={model} />
  if (themeId === 'style20') return <Style20 model={model} />
  return <Style21 model={model} />
}
