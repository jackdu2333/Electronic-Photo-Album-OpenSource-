import { useEffect, useMemo, useRef, useState } from 'react'
import { getJson, sendJson } from './api'
import { ToastList, useToasts } from './toast'
import { displayUrl, errorMessage } from './util'

interface PhotoRow {
  id?: string
  url?: string
  filename?: string
  date?: string | null
  tags?: string | null
  note_title?: string | null
  note_body?: string | null
  missing?: boolean
  source_type?: string
  display_url?: string
}

interface PhotoContent {
  tags?: string[]
  description?: string
  captions?: string[]
  captions_enabled?: boolean
  source?: string
  model?: string
}

const BATCH_SIZE = 24

const SOURCE_LABELS: Record<string, string> = {
  desktop_folder: '本地引用',
  imported_copy: '导入副本',
  ios_photokit: 'iOS 相册',
}

const CONTENT_SOURCE_LABELS: Record<string, string> = {
  none: '未整理',
  ai: 'AI 生成',
  reviewed: 'AI 生成 · 人工调整',
  manual: '人工创建',
}

function sourceLabel(type?: string): string {
  return SOURCE_LABELS[type || ''] || type || '未知'
}

function pad2(value: string): string {
  return value.padStart(2, '0')
}

// 'YYYY-MM-DD' → 分段，供卡片上的 YYYY/MM/DD 输入框使用
function splitDate(date: string): { yy: string; mm: string; dd: string } {
  const parts = date.split('-')
  if (parts.length !== 3) return { yy: '', mm: '', dd: '' }
  return { yy: parts[0], mm: parts[1], dd: parts[2] }
}

function composeDate(yy: string, mm: string, dd: string): string {
  if (!yy || !mm || !dd) return ''
  return `${yy}-${pad2(mm)}-${pad2(dd)}`
}

interface SearchCriteria {
  year: string | null
  month: number | null
  text: string
}

// 智能搜索：年份（2025年/25年）、月份（6月/六月）+ 关键词，日期与文本命中取或。
function parseQuery(rawQuery: string): SearchCriteria {
  const query = rawQuery.toLowerCase().trim()
  const criteria: SearchCriteria = { year: null, month: null, text: query }
  if (!query) return criteria
  const cnMonthMap: Record<string, number> = {
    '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6,
    '七': 7, '八': 8, '九': 9, '十': 10, '十一': 11, '十二': 12,
  }
  const yearMatch = query.match(/(20\d{2}|\d{2})\s*年/)
  if (yearMatch) {
    let year = yearMatch[1]
    if (year.length === 2) year = '20' + year
    criteria.year = year
  } else {
    const pureYear = query.match(/\b(20\d{2})\b/)
    if (pureYear) criteria.year = pureYear[1]
  }
  const monthMatch = query.match(/(\d{1,2}|[一二三四五六七八九十]+)\s*月/)
  if (monthMatch) {
    const raw = monthMatch[1]
    if (cnMonthMap[raw]) criteria.month = cnMonthMap[raw]
    else if (!Number.isNaN(parseInt(raw, 10))) criteria.month = parseInt(raw, 10)
  }
  return criteria
}

interface CardProps {
  photo: PhotoRow
  onSave: (photo: PhotoRow, draft: { date: string; tags: string }) => Promise<void>
  onRemove: (photo: PhotoRow) => Promise<void>
  onEdit: (photo: PhotoRow) => Promise<void>
}

function ManagePhotoCard({ photo, onSave, onRemove, onEdit }: CardProps) {
  const initial = splitDate(photo.date || '')
  const [yy, setYy] = useState(initial.yy)
  const [mm, setMm] = useState(initial.mm)
  const [dd, setDd] = useState(initial.dd)
  const [tags, setTags] = useState(photo.tags || '')
  const [busy, setBusy] = useState<'save' | 'remove' | null>(null)
  const [imgFailed, setImgFailed] = useState(false)

  const originalDate = composeDate(initial.yy, initial.mm, initial.dd)
  const dirty = composeDate(yy, mm, dd) !== originalDate || tags !== (photo.tags || '')

  const handleSave = async () => {
    setBusy('save')
    try {
      // 空串 = 明确清空日期（后端 None 语义是「保留原值」，清空必须传空串）
      await onSave(photo, { date: composeDate(yy, mm, dd) || '', tags })
    } finally {
      setBusy(null)
    }
  }

  const handleRemove = async () => {
    setBusy('remove')
    try {
      await onRemove(photo)
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className={'adm-mcard photo-card' + (dirty ? ' is-dirty' : '')} data-photo-id={photo.id}>
      <div className={'adm-mimg' + (imgFailed ? ' is-broken' : '')}>
        {photo.missing && <div className="adm-missing-overlay">⚠️ 原图缺失</div>}
        <span className={'adm-source-badge ' + (photo.missing ? 'missing' : photo.source_type || 'imported_copy')}>
          {photo.missing ? '缺失' : sourceLabel(photo.source_type)}
        </span>
        {photo.missing ? (
          // 缺失照片不发请求：避免逐张 404 噪声
          <div className="adm-missing-placeholder" aria-hidden="true" />
        ) : (
          <img
            src={displayUrl(photo)}
            alt={photo.url || photo.display_url || photo.id || '照片'}
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
        )}
      </div>
      <div className="adm-mbody">
        <div className="adm-filename" title={photo.filename || photo.url || photo.display_url || photo.id || ''}>
          {photo.filename || photo.url || photo.display_url || photo.id || ''}
        </div>
        <div className="adm-mfield">
          <span className="adm-mlabel">日期</span>
          <span className="adm-date-group">
            <input type="text" inputMode="numeric" pattern="\d*" maxLength={4} placeholder="YYYY" value={yy} onChange={(e) => setYy(e.target.value)} aria-label="年份" />
            <span className="adm-date-unit">年</span>
            <input type="text" inputMode="numeric" pattern="\d*" maxLength={2} placeholder="MM" value={mm} onChange={(e) => setMm(e.target.value)} aria-label="月份" />
            <span className="adm-date-unit">月</span>
            <input type="text" inputMode="numeric" pattern="\d*" maxLength={2} placeholder="DD" value={dd} onChange={(e) => setDd(e.target.value)} aria-label="日期" />
            <span className="adm-date-unit">日</span>
          </span>
        </div>
        <div className="adm-mfield">
          <span className="adm-mlabel">标签 (逗号分隔)</span>
          <input type="text" placeholder="例如: 宝宝, 生日" value={tags} onChange={(e) => setTags(e.target.value)} />
        </div>
        <div className="adm-mactions">
          <button type="button" className="adm-remove-btn delete-photo-btn" disabled={busy !== null} onClick={() => { void handleRemove() }}>
            从电子相册移除
          </button>
          <button type="button" className="adm-edit-btn edit-content-btn" disabled={busy !== null} onClick={() => { void onEdit(photo) }}>
            完整编辑
          </button>
          <button type="button" className="adm-save-btn save-photo-btn" disabled={busy !== null} onClick={() => { void handleSave() }}>
            {busy === 'save' ? '...' : '保存'}
          </button>
        </div>
      </div>
    </div>
  )
}

// /admin/manage 照片整理页，能力对齐 templates/manage.html：搜索、加载更多、改日期/标签、删除、完整编辑。
export function ManagePage() {
  const { toasts, showToast } = useToasts()
  const [photos, setPhotos] = useState<PhotoRow[]>([])
  const [photosLoaded, setPhotosLoaded] = useState(false)
  const [query, setQuery] = useState('')
  const [visibleCount, setVisibleCount] = useState(BATCH_SIZE)

  const contentRef = useRef<HTMLDialogElement>(null)
  const [contentPhotoId, setContentPhotoId] = useState<string | null>(null)
  const [contentImage, setContentImage] = useState('')
  const [contentStatus, setContentStatus] = useState('')
  const [cDate, setCDate] = useState('')
  const [cTags, setCTags] = useState('')
  const [cNoteTitle, setCNoteTitle] = useState('')
  const [cNoteBody, setCNoteBody] = useState('')
  const [cSceneTags, setCSceneTags] = useState('')
  const [cDescription, setCDescription] = useState('')
  const [cCaptions, setCCaptions] = useState('')
  const [cEnabled, setCEnabled] = useState(false)
  const [contentSaving, setContentSaving] = useState(false)

  useEffect(() => {
    const load = async () => {
      try {
        let rows: PhotoRow[]
        try {
          // 优先 v3 API，失败回退旧 API
          rows = await getJson<PhotoRow[]>('/api/photos?include_missing=1')
        } catch {
          rows = await getJson<PhotoRow[]>('/api/all_photos')
        }
        setPhotos(rows)
        setPhotosLoaded(true)
      } catch (error) {
        showToast('加载失败: ' + errorMessage(error), 'error')
      }
    }
    void load()
  }, [showToast])

  const filtered = useMemo(() => {
    if (!query.trim()) return photos
    const criteria = parseQuery(query)
    return photos.filter((photo) => {
      let dateMatch = false
      if (photo.date) {
        const parts = photo.date.split('-')
        const photoYear = parts[0]
        const photoMonth = parseInt(parts[1], 10)
        const yearOk = !criteria.year || photoYear === criteria.year
        const monthOk = !criteria.month || photoMonth === criteria.month
        if ((criteria.year || criteria.month) && yearOk && monthOk) dateMatch = true
      }
      let textMatch = false
      if ((photo.tags || '').toLowerCase().includes(criteria.text)) textMatch = true
      const urlText = photo.filename || photo.url || photo.display_url || photo.id || ''
      if (urlText.toLowerCase().includes(criteria.text)) textMatch = true
      if ((photo.note_title || '').toLowerCase().includes(criteria.text)) textMatch = true
      if ((photo.note_body || '').toLowerCase().includes(criteria.text)) textMatch = true
      return dateMatch || textMatch
    })
  }, [photos, query])

  const visible = filtered.slice(0, visibleCount)

  const saveMeta = async (photo: PhotoRow, draft: { date: string; tags: string }) => {
    try {
      if (photo.id) {
        // v3 API：不修改原图 EXIF，只写 SQLite
        await sendJson(`/api/photos/${photo.id}/metadata`, { date: draft.date, tags: draft.tags })
      } else {
        await sendJson('/api/update_photo', { filename: photo.url || '', date: draft.date, tags: draft.tags })
      }
      setPhotos((prev) =>
        prev.map((row) =>
          ((row.id && photo.id && row.id === photo.id) || row === photo)
            ? { ...row, date: draft.date, tags: draft.tags }
            : row,
        ),
      )
      showToast('保存成功（不修改原图）', 'success')
    } catch {
      showToast('保存失败', 'error')
    }
  }

  const removePhoto = async (photo: PhotoRow) => {
    if (!photo.id) {
      showToast('旧数据不支持移除，请先重新扫描', 'error')
      return
    }
    if (!window.confirm('确定从电子相册中移除此照片？\n\n原文件不会被删除。')) return
    try {
      const data = await sendJson<{ message?: string }>(`/api/photos/${photo.id}`, undefined, 'DELETE')
      setPhotos((prev) => prev.filter((row) => row.id !== photo.id))
      showToast(data.message || '已移除', 'success')
    } catch (error) {
      showToast('移除失败: ' + errorMessage(error), 'error')
    }
  }

  const openContent = async (photo: PhotoRow) => {
    if (!photo.id) {
      showToast('旧数据请先重新扫描后编辑', 'error')
      return
    }
    try {
      const data = await getJson<{ photo: PhotoRow; content: PhotoContent }>(`/api/photos/${photo.id}/content`)
      const finalContent = data.content || {}
      setContentPhotoId(data.photo.id || photo.id)
      setContentImage(displayUrl(data.photo))
      setCDate(data.photo.date || '')
      setCTags(data.photo.tags || '')
      setCNoteTitle(data.photo.note_title || '')
      setCNoteBody(data.photo.note_body || '')
      setCSceneTags((finalContent.tags || []).join('，'))
      setCDescription(finalContent.description || '')
      setCCaptions((finalContent.captions || []).join('\n'))
      setCEnabled(finalContent.captions_enabled || false)
      const sourceName = CONTENT_SOURCE_LABELS[finalContent.source || ''] || finalContent.source || ''
      setContentStatus(sourceName + (finalContent.model ? ' · ' + finalContent.model : ''))
      contentRef.current?.showModal()
    } catch (error) {
      showToast(errorMessage(error) || '加载失败', 'error')
    }
  }

  const saveContent = async () => {
    if (!contentPhotoId) return
    setContentSaving(true)
    try {
      const data = await sendJson<{ photo: PhotoRow }>(`/api/photos/${contentPhotoId}/content`, {
        date: cDate || '', // 空串 = 明确清空日期（null 会被后端理解为保留原值）
        tags: cTags,
        note_title: cNoteTitle.trim(),
        note_body: cNoteBody.trim(),
        content_tags: cSceneTags.split(/[\n，,]/).map((item) => item.trim()).filter(Boolean),
        description: cDescription.trim(),
        captions: cCaptions.split('\n').map((item) => item.trim()).filter(Boolean),
        captions_enabled: cEnabled,
      })
      const updated = data.photo
      setPhotos((prev) => prev.map((row) => (row.id && row.id === contentPhotoId ? { ...row, ...updated } : row)))
      contentRef.current?.close()
      showToast('照片内容已保存', 'success')
    } catch (error) {
      showToast(errorMessage(error) || '保存失败', 'error')
    } finally {
      setContentSaving(false)
    }
  }

  return (
    <div className="adm-page adm-manage">
      <header className="adm-nav">
        <div className="adm-nav-inner">
          <a className="adm-nav-back" href="/admin">‹ 管理后台</a>
          <h1 className="adm-nav-title">照片整理</h1>
          <nav className="adm-nav-actions">
            <a className="adm-nav-action" href="/">相框</a>
            <a className="adm-nav-action" href="/admin/ai">AI 整理</a>
            <a className="adm-nav-action" href="/logout">退出</a>
          </nav>
        </div>
      </header>

      <main className="adm-manage-main">
        <div className="adm-toolbar">
          <input
            id="manage-search"
            type="text"
            className="adm-search"
            placeholder="智能搜索: '6月', '25年6月', '宝宝' ..."
            aria-label="搜索照片"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              setVisibleCount(BATCH_SIZE)
            }}
          />
          <span className="adm-hint">支持搜索: 2025年, 6月, 旅行 等关键词</span>
        </div>

        <div className="adm-mgrid">
          {visible.map((photo) => (
            <ManagePhotoCard
              key={photo.id || photo.url}
              photo={photo}
              onSave={saveMeta}
              onRemove={removePhoto}
              onEdit={openContent}
            />
          ))}
          {photosLoaded && filtered.length === 0 && <div className="adm-empty">没有找到匹配的照片</div>}
        </div>

        {visibleCount < filtered.length && (
          <div className="adm-load-more">
            <button type="button" className="adm-load-btn" onClick={() => setVisibleCount((count) => count + BATCH_SIZE)}>
              加载更多
            </button>
          </div>
        )}
      </main>

      <dialog ref={contentRef} id="content-dialog" className="adm-dialog">
        <div className="adm-dialog-inner">
          <div className="adm-dialog-head">
            <img src={contentImage} alt="当前照片" />
            <div>
              <h2>完整编辑</h2>
              <div className="adm-status">{contentStatus}</div>
            </div>
          </div>
          <div className="adm-content-fields">
            <label className="adm-field">
              拍摄日期
              <input id="content-date" type="date" value={cDate} onChange={(event) => setCDate(event.target.value)} />
            </label>
            <label className="adm-field">
              相册标签
              <input id="content-tags" type="text" placeholder="用逗号分隔" value={cTags} onChange={(event) => setCTags(event.target.value)} />
            </label>
            <label className="adm-field wide">
              便签标题
              <input id="content-note-title" type="text" maxLength={200} value={cNoteTitle} onChange={(event) => setCNoteTitle(event.target.value)} />
            </label>
            <label className="adm-field wide">
              便签正文
              <textarea id="content-note-body" maxLength={2000} value={cNoteBody} onChange={(event) => setCNoteBody(event.target.value)} />
            </label>
            <label className="adm-field wide">
              画面标签
              <input id="content-scene-tags" type="text" placeholder="用逗号分隔，最多8个" value={cSceneTags} onChange={(event) => setCSceneTags(event.target.value)} />
            </label>
            <label className="adm-field wide">
              场景描述
              <textarea id="content-description" maxLength={120} value={cDescription} onChange={(event) => setCDescription(event.target.value)} />
            </label>
            <label className="adm-field wide">
              展示短句（每行一句，最多5句）
              <textarea id="content-captions" rows={5} value={cCaptions} onChange={(event) => setCCaptions(event.target.value)} />
            </label>
            <label className="adm-check wide">
              <input id="content-enabled" type="checkbox" checked={cEnabled} onChange={(event) => setCEnabled(event.target.checked)} />
              在相框中显示短句
            </label>
          </div>
          <div className="adm-dialog-actions">
            <button type="button" className="adm-btn" onClick={() => contentRef.current?.close()}>取消</button>
            <button id="content-save" type="button" className="adm-btn primary" disabled={contentSaving} onClick={() => { void saveContent() }}>
              {contentSaving && <span className="adm-spin" aria-hidden="true" />}
              保存完整内容
            </button>
          </div>
        </div>
      </dialog>

      <ToastList toasts={toasts} />
    </div>
  )
}
