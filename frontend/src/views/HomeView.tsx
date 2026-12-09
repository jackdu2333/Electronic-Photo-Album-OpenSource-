import { useHomeModel, type HomeSlide } from '../theme/useHomeModel'
import type { FrameProfile } from '../theme/chrome'

const STYLE2_CHANNEL_LABELS: Record<string, string> = {
  today_memory: '今日回忆',
  long_time_no_see: '好久不见',
  story: '小故事',
  highlight: '高光时刻',
  serendipity: '随缘漫游',
}

function formatMessageTime(ts: string | number | null | undefined): string {
  if (!ts) return ''
  const parsed = new Date(typeof ts === 'string' ? ts.replace(' ', 'T') : ts)
  if (Number.isNaN(parsed.getTime())) return ''
  const now = new Date()
  const hh = String(parsed.getHours()).padStart(2, '0')
  const mm = String(parsed.getMinutes()).padStart(2, '0')
  const sameDay =
    parsed.getFullYear() === now.getFullYear() &&
    parsed.getMonth() === now.getMonth() &&
    parsed.getDate() === now.getDate()
  if (sameDay) return ' · ' + hh + ':' + mm
  const m = String(parsed.getMonth() + 1).padStart(2, '0')
  const d = String(parsed.getDate()).padStart(2, '0')
  return ' · ' + m + '-' + d + ' ' + hh + ':' + mm
}

function style2CuratorInfo(slide: HomeSlide | undefined): { text: string; salvaged: boolean } {
  if (!slide) return { text: '', salvaged: false }
  if (slide.salvaged) return { text: '✦ 深海打捞 · 记忆重现', salvaged: true }
  const channelLabel = STYLE2_CHANNEL_LABELS[slide.recommendChannel] || ''
  const reason = slide.recommendReason || ''
  if (channelLabel && reason && reason !== channelLabel && reason.length <= 14) {
    return { text: '✦ ' + channelLabel + ' · ' + reason, salvaged: false }
  }
  if (channelLabel || reason) {
    return { text: '✦ ' + (channelLabel || reason), salvaged: false }
  }
  return { text: '', salvaged: false }
}

function style2PhotoAge(slide: HomeSlide | undefined, birthday: string): string {
  if (!slide?.date || !birthday) return ''
  const birth = birthday.split('-').map(Number)
  const photo = slide.date.split('-').map(Number)
  if (birth.length < 3 || photo.length < 3 || birth.concat(photo).some(Number.isNaN)) return ''
  let years = photo[0] - birth[0]
  let months = photo[1] - birth[1]
  if (photo[2] - birth[2] < 0) months -= 1
  if (months < 0) {
    years -= 1
    months += 12
  }
  if (years < 0) return ''
  const name = window.BABY_CONFIG?.name || '宝宝'
  const raw = years === 0 && months === 0
    ? name + ' 满月了'
    : name + (years > 0 ? ' ' + years + ' 岁' : '') + (months > 0 ? ' ' + months + ' 个月' : '') + '了'
  return '拍这张时' + raw.replace(/了$/, '').trim()
}

const STYLES: Array<[string, string, string]> = [
  ['style-2', '沉浸全屏', '照片更强势，信息以悬浮面板出现。客厅电视首选。'],
  ['style-3', '画廊展签', '更柔和、更像展厅里的作品陈列。'],
  ['theme-style7', '日式禅意', '圆框 + 题签 + 印章，东方展示感。'],
  ['theme-style13', '瀑布流', '策展式瀑布布局，适合大屏浏览。'],
  ['style-1', '经典分栏', '信息区与照片区并列展示。'],
  ['style-4', '悬浮玻璃', '信息区像漂浮在照片上的轻薄玻璃。'],
  ['style-6', '浅色海报', '展签与海报结合的杂志化版式。'],
  ['theme-style8', '赛博朋克', '独立主题页。'],
  ['theme-style9', '和风木质', '独立主题页。'],
  ['theme-style10', '北欧极简', '独立主题页。'],
  ['theme-style11', '复古胶片', '独立主题页。'],
  ['theme-style12', '悬浮画框', '独立主题页。'],
  ['theme-style14', '全景卷轴', '独立主题页。'],
  ['theme-style15', '拍立得墙', '独立主题页。'],
  ['theme-style16', '艺术画廊', '独立主题页。'],
  ['theme-style17', 'Hi-Fi 黑胶唱片', '黑胶唱片封套与复古 VU 仪表盘。'],
  ['theme-style18', '空间折光光轨', '3D 棱镜折光与环形时间光轨。'],
  ['theme-style19', '建筑折纸双平面', '前后景深错位与建筑学留白。'],
]

export function HomeView({ profile }: { profile: FrameProfile }) {
  const model = useHomeModel(profile)
  const primary = STYLES.slice(0, 4)
  const more = STYLES.slice(4)
  const activeSlide = model.slides[model.slides.length - 1]
  const style2DateText = activeSlide?.date ? activeSlide.date.replace(/-/g, ' · ') : ''
  const style2AgeText = style2PhotoAge(activeSlide, model.babyBirthday)
  const curator = style2CuratorInfo(activeSlide)
  return (
    <>
      <div id="home-style-hotspot" aria-hidden="true" onClick={() => model.setSwitcherOpen((open) => !open)} />
      <div id="home-style-switcher" aria-label="首页样式切换" className={model.switcherOpen ? 'visible' : undefined}>
        <div className="style-switcher-title">Display Mode</div>
        <div className="style-switcher-subtitle">首页左上角唤出，随时切换相框呈现方式。</div>
        <div className="style-group-label">主推</div>
        {primary.map(([style, title, detail]) => (
          <button key={style} type="button" className="style-option" data-style={style} onClick={() => model.chooseStyle(style)}>
            {title}
            <span>{detail}</span>
          </button>
        ))}
        <div className="style-group-divider" />
        <div className="style-group-label">更多主题</div>
        {more.map(([style, title, detail]) => (
          <button key={style} type="button" className="style-option" data-style={style} onClick={() => model.chooseStyle(style)}>
            {title}
            <span>{detail}</span>
          </button>
        ))}
      </div>
      <div className="info-panel">
        <button id="admin-toggle-btn" title="管理入口" className={model.adminOpen ? 'open' : undefined} type="button" onClick={() => model.setAdminOpen((open) => !open)}>⚙️</button>
        <div id="mobile-admin-entry" className={model.adminOpen ? 'visible' : undefined}>
          <a href="/admin" className="admin-btn">📤 上传照片</a>
          <a href="/admin/manage" className="admin-btn">🖼️ 相册整理</a>
          <a href="/logout" className="admin-btn">↩︎ 退出登录</a>
        </div>
        <div className="info-top">
          <div className="greeting" id="greeting">{model.greeting}</div>
          <div className="time" id="clock-time">{model.timeText}</div>
          <div className="date" id="clock-date">
            {model.homeStyle === 'style-6' ? (
              <>
                <span className="date-line">{model.day}</span>
                <span className="date-line">{model.week}</span>
              </>
            ) : model.day + ' ' + model.week}
          </div>
          <div className="weather-widget" id="weather-widget" style={{ display: model.weatherOn ? '' : 'none' }}>
            <div className="weather-icon" id="weather-icon">{model.iconText}</div>
            <div className="weather-info">
              <span className="weather-temp" id="weather-temp">{model.tempText}</span>
              <span className="weather-desc" id="weather-desc">{model.descText}</span>
            </div>
            <div id="style2-baby-age" className="style2-baby-age">{model.babyCurrentAge}</div>
          </div>
        </div>
        <div className="info-bottom">
          <div className="style2-notes-label">家庭留言</div>
          <div id="chat-container">
            <div id="chat-messages">
              {model.messages.map((message, index) => {
                const mine = message.sender === model.username
                const senderLabel = (message.sender || '家人') + formatMessageTime(message.timestamp)
                return (
                  <div key={message.id ?? index} className={mine ? 'message-row my-message' : 'message-row their-message'}>
                    <div className={mine ? 'sender-name my-sender-name' : 'sender-name'}>{senderLabel}</div>
                    <div className="message-bubble">{message.content || ''}</div>
                  </div>
                )
              })}
            </div>
          </div>
          <div id="chat-input-area">
            <input
              type="text"
              id="chat-input"
              placeholder="留个言..."
              autoComplete="off"
              aria-label="给相框留言"
              value={model.draft}
              onChange={(event) => model.setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter') return
                event.preventDefault()
                event.stopPropagation()
                model.send()
              }}
            />
            <button id="chat-send-btn" type="button" disabled={model.sending} onClick={model.send}>{model.sending ? '发送中…' : '➤'}</button>
          </div>
        </div>
      </div>
      <div className="photo-panel">
        <div id="slideshow-container">
          {model.slides.map((slide, index) => (
            <div key={slide.id} className={index === model.slides.length - 1 ? 'slide-group active' : 'slide-group'}>
              <img className="slide-bg" src={slide.url} alt="" />
              <img
                className={'slide' + (slide.portrait ? ' is-portrait' : ' is-landscape')}
                src={slide.url}
                alt={slide.alt}
                onLoad={(event) => {
                  const image = event.currentTarget
                  model.markPortrait(slide.id, image.naturalHeight > image.naturalWidth, image)
                }}
              />
              {slide.date ? (
                <div className="slide-date">
                  {'拍摄于: ' + slide.date}
                  {slide.age ? <><br /><span>{slide.age}</span></> : null}
                </div>
              ) : null}
              {slide.salvaged ? <div className="salvage-text">记忆偶然被打捞</div> : null}
              {slide.caption ? (
                <div
                  className="slide-ai-caption"
                  id={index === model.slides.length - 1 ? 'ai-photo-caption' : undefined}
                  data-managed="react"
                  role="note"
                  aria-label="照片短句"
                >
                  <span className="caption-text">{slide.caption}</span>
                </div>
              ) : null}
            </div>
          ))}
          <div id="slideshow-status" role="status" aria-live="polite" hidden={model.status === 'ready'} data-state={model.status}>
            <span id="slideshow-status-message">{model.statusText}</span>
            <button id="slideshow-retry" type="button" hidden={model.status !== 'error'} onClick={model.retry}>重试</button>
          </div>
        </div>
        <div id="style2-subtitle-bar" className="style2-subtitle-bar">
          <div className="style2-subtitle-left">
            <span id="style2-subtitle-date" className="style2-subtitle-date">{style2DateText}</span>
            <span id="style2-subtitle-dot" className="style2-subtitle-dot" aria-hidden="true" hidden={!(style2DateText && style2AgeText)} />
            <span id="style2-subtitle-age" className="style2-subtitle-age">{style2AgeText}</span>
          </div>
          <div className="style2-subtitle-right">
            <span id="style2-curator-pill" className={curator.salvaged ? 'style2-curator-pill is-salvaged' : 'style2-curator-pill'} hidden={!curator.text}>
              {curator.text}
            </span>
          </div>
        </div>
        <div id="controls">
          <button id="prev-btn" type="button" aria-label="上一张照片" onClick={model.prev}>❮</button>
          <button id="next-btn" type="button" aria-label="下一张照片" onClick={model.next}>❯</button>
        </div>
      </div>
      <div className="style2-progress-track" aria-hidden="true">
        <div id="style2-progress-fill" className="style2-progress-fill" key={activeSlide?.id || 0} />
      </div>
      {model.toast ? <div id="toast-container"><div className="toast toast-error">{model.toast}</div></div> : null}
    </>
  )
}
