import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { getJson, sendJson } from './api'
import { ToastList, useToasts } from './toast'
import { errorMessage } from './util'

type AiStatus = 'approved' | 'pending' | 'rejected'

interface AiPhoto {
  id: string
  date: string | null
  tags: string
  thumb_url: string
  ai_status: AiStatus | null
  captions_enabled: boolean
}

interface AiAnalysis {
  status: string
  model: string
  analyzed_at: string
  reused?: boolean
  tags?: string[]
  description?: string
  captions?: string[]
  reviewed_tags?: string[]
  reviewed_description?: string
  reviewed_captions?: string[]
  captions_enabled?: boolean
}

interface AiModel {
  id: string
  name: string
  image?: boolean
  text?: boolean
}

interface AiConfig {
  provider: string
  configured: boolean
  providers: Record<string, string>
  analysis_model?: string
  playlist_model?: string
}

interface AutomationState {
  auto_analyze: boolean
  auto_approve: boolean
  include_existing: boolean
  queued: number
  failed: number
}

interface PlaylistData {
  settings: { preset: string; enabled: boolean }
  playlist: { day: string; photo_ids: string[] } | null
}

// 批量分析期间单张卡片的运行状态
type RunState = 'queued' | 'analyzing' | 'done' | 'failed'

const MAX_BATCH = 20
const PAGE_SIZE = 24

const STATUS_LABELS: Record<string, string> = {
  approved: '已确认',
  pending: '待审核',
  rejected: '已忽略',
}

function statusLabel(status: string): string {
  return STATUS_LABELS[status] || status
}

function aiApi<T>(path: string, data?: unknown): Promise<T> {
  return data === undefined ? getJson<T>('/api/ai' + path) : sendJson<T>('/api/ai' + path, data)
}

// 批量用时：本地每秒递增；组件独立持有状态，秒针跳动不会牵动照片墙。
function ElapsedSeconds() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = window.setInterval(() => {
      setSeconds((value) => value + 1)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])
  return <span className="adm-elapsed">{seconds}</span>
}

interface CardProps {
  photo: AiPhoto
  runState?: RunState
  checked: boolean
  busy: boolean
  onToggle: (id: string, checked: boolean) => void
  onAction: (photo: AiPhoto) => void
}

// memo + 自定义比较：批量分析期间父级状态变化时，只有状态真正变化的卡片会重绘。
const AiPhotoCard = memo(
  function AiPhotoCard({ photo, runState, checked, busy, onToggle, onAction }: CardProps) {
    const stateText =
      runState === 'queued' ? '排队中'
        : runState === 'analyzing' ? '分析中'
          : runState === 'done' ? '完成'
            : runState === 'failed' ? '失败'
              : ''
    const runningHere = runState === 'queued' || runState === 'analyzing'
    return (
      <article
        data-photo-id={photo.id}
        className={
          'adm-ai-card photo-card'
          + (photo.ai_status ? ` ${photo.ai_status}` : '')
          + (runState === 'analyzing' ? ' is-analyzing' : '')
          + (runState === 'failed' ? ' is-failed' : '')
        }
      >
        <div className="adm-ai-thumb">
          <img src={photo.thumb_url} alt="照片缩略图" loading="lazy" />
          {stateText && (
            <span className={'adm-run-pill' + (runState === 'failed' ? ' failed' : '')}>
              {runningHere && <span className="adm-spin" aria-hidden="true" />}
              {stateText}
            </span>
          )}
        </div>
        <div className="adm-ai-body">
          <div className="adm-ai-meta">{photo.date || '日期未记录'} · {photo.tags || '无标签'}</div>
          <div className="adm-ai-row">
            <label className="adm-check">
              <input
                type="checkbox"
                className="photo-select"
                value={photo.id}
                checked={checked}
                disabled={busy}
                onChange={(event) => onToggle(photo.id, event.target.checked)}
              />
              {photo.ai_status ? statusLabel(photo.ai_status) : '未分析'}
            </label>
            <button
              type="button"
              className="adm-btn"
              disabled={busy || runningHere}
              onClick={() => onAction(photo)}
            >
              {photo.ai_status ? '审核' : runningHere ? '分析中' : '分析'}
            </button>
          </div>
        </div>
      </article>
    )
  },
  (prev, next) =>
    prev.photo === next.photo
    && prev.runState === next.runState
    && prev.checked === next.checked
    && prev.busy === next.busy,
)

// /admin/ai AI 整理页，能力对齐 templates/ai.html 与 /api/ai/*：
// 模型连接、自动整理、照片理解与审核、今日片单。
export function AiPage() {
  const { toasts, showToast } = useToasts()

  const [config, setConfig] = useState<AiConfig | null>(null)
  const [provider, setProvider] = useState('deepseek')
  const [apiKey, setApiKey] = useState('')
  const [models, setModels] = useState<AiModel[]>([])
  const [analysisModel, setAnalysisModel] = useState('')
  const [playlistModel, setPlaylistModel] = useState('')

  const [automation, setAutomation] = useState<AutomationState | null>(null)
  const [autoAnalyze, setAutoAnalyze] = useState(false)
  const [autoApprove, setAutoApprove] = useState(false)
  const [includeExisting, setIncludeExisting] = useState(false)

  const [photos, setPhotos] = useState<AiPhoto[]>([])
  const [photosLoaded, setPhotosLoaded] = useState(false)
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState<Set<string>>(() => new Set())
  const [runStates, setRunStates] = useState<Record<string, RunState>>({})
  const [batch, setBatch] = useState<{ id: number; total: number; finished: number } | null>(null)
  const [progressLine, setProgressLine] = useState('')

  const [preset, setPreset] = useState('today')
  const [playlistEnabled, setPlaylistEnabled] = useState(false)
  const [playlistLine, setPlaylistLine] = useState('')
  const [playlistIds, setPlaylistIds] = useState<string[]>([])
  const [generating, setGenerating] = useState<'generate' | 'regenerate' | null>(null)

  const reviewDialogRef = useRef<HTMLDialogElement>(null)
  const [reviewPhotoId, setReviewPhotoId] = useState<string | null>(null)
  const [reviewInfo, setReviewInfo] = useState('')
  const [reviewTags, setReviewTags] = useState('')
  const [reviewDescription, setReviewDescription] = useState('')
  const [reviewCaptions, setReviewCaptions] = useState('')
  const [reviewEnable, setReviewEnable] = useState(true)

  // 与旧模板一致：仅在 HTTPS 或本机地址允许提交 API Key。
  const safeKeyTransport = window.location.protocol === 'https:'
    || ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)

  const run = useCallback((action: () => Promise<void>) => {
    action().catch((error: unknown) => showToast(errorMessage(error)))
  }, [showToast])

  const fillModels = useCallback((list: AiModel[], cfg: AiConfig | null, currentProvider: string) => {
    setModels(list)
    if (cfg === null || cfg.provider !== currentProvider) {
      setAnalysisModel('')
      setPlaylistModel('')
      return
    }
    const analysisModelId = cfg.analysis_model || ''
    const playlistModelId = cfg.playlist_model || ''
    setAnalysisModel(analysisModelId && list.some((m) => m.id === analysisModelId && m.image) ? analysisModelId : '')
    setPlaylistModel(playlistModelId && list.some((m) => m.id === playlistModelId && m.text) ? playlistModelId : '')
  }, [])

  const loadConfigData = useCallback(async () => {
    const data = await aiApi<AiConfig>('/config')
    setConfig(data)
    setProvider(data.provider)
    if (data.configured || data.provider === 'opencode_go') {
      try {
        const result = await aiApi<{ models: AiModel[] }>('/models', { provider: data.provider, api_key: '' })
        fillModels(result.models, data, data.provider)
      } catch (error) {
        showToast(errorMessage(error))
      }
    }
  }, [fillModels, showToast])

  const loadAutomationData = useCallback(async () => {
    const state = await aiApi<AutomationState>('/automation')
    setAutomation(state)
    setAutoAnalyze(state.auto_analyze)
    setAutoApprove(state.auto_approve)
    setIncludeExisting(state.include_existing)
  }, [])

  // 加载列表会重置选择与批量临时状态（与旧模板重建 DOM 的行为一致）。
  const loadPhotosData = useCallback(async (nextPage: number) => {
    const result = await aiApi<{ items: AiPhoto[] }>(`/photos?offset=${nextPage * PAGE_SIZE}&limit=${PAGE_SIZE}`)
    setPhotos(result.items)
    ;(window as unknown as { photos?: AiPhoto[] }).photos = result.items
    setPage(nextPage)
    setSelected(new Set())
    setPhotosLoaded(true)
  }, [])

  const loadPlaylistData = useCallback(async () => {
    const data = await aiApi<PlaylistData>('/playlist')
    setPreset(data.settings.preset)
    setPlaylistEnabled(data.settings.enabled)
    setPlaylistLine(
      data.playlist
        ? `${data.playlist.day} · ${data.playlist.photo_ids.length} 张 · ${data.settings.enabled ? '已启用' : '未启用'}`
        : '今日尚无片单',
    )
    setPlaylistIds(data.playlist ? data.playlist.photo_ids.slice(0, 30) : [])
  }, [])

  useEffect(() => {
    Promise.all([loadConfigData(), loadAutomationData(), loadPhotosData(0), loadPlaylistData()])
      .catch((error: unknown) => showToast(errorMessage(error)))
  }, [loadConfigData, loadAutomationData, loadPhotosData, loadPlaylistData, showToast])

  const loadModels = async () => {
    const result = await aiApi<{ models: AiModel[] }>('/models', { provider, api_key: apiKey.trim() })
    fillModels(result.models, config, provider)
    showToast(`已获取 ${result.models.length} 个可用模型`)
  }

  const saveConfig = async () => {
    const result = await aiApi<AiConfig>('/config', {
      provider,
      api_key: apiKey,
      analysis_model: analysisModel,
      playlist_model: playlistModel,
    })
    setApiKey('')
    setConfig(result)
    await loadConfigData()
    showToast('模型连接已保存')
  }

  const changeProvider = (value: string) => {
    setProvider(value)
    setModels([])
    setAnalysisModel('')
    setPlaylistModel('')
    setApiKey('')
  }

  const saveAutomation = async () => {
    await aiApi('/automation', {
      auto_analyze: autoAnalyze,
      auto_approve: autoApprove,
      include_existing: includeExisting,
    })
    await loadAutomationData()
    showToast('自动整理已保存')
  }

  const togglePhoto = useCallback((id: string, checked: boolean) => {
    setSelected((prev) => {
      if (!checked) {
        const next = new Set(prev)
        next.delete(id)
        return next
      }
      if (prev.size >= MAX_BATCH) {
        showToast('每次最多选择20张')
        return prev
      }
      const next = new Set(prev)
      next.add(id)
      return next
    })
  }, [showToast])

  const selectUnanalyzed = () => {
    setSelected(new Set(photos.filter((photo) => !photo.ai_status).slice(0, MAX_BATCH).map((photo) => photo.id)))
  }

  const clearSelection = () => setSelected(new Set())

  const openReview = async (id: string) => {
    const data = await aiApi<{ analysis: AiAnalysis | null }>(`/photos/${encodeURIComponent(id)}`)
    if (!data.analysis) {
      showToast('尚无 AI 分析结果')
      return
    }
    const analysis = data.analysis
    setReviewPhotoId(id)
    setReviewInfo(
      `${statusLabel(analysis.status)} · ${analysis.model} · ${analysis.analyzed_at}${analysis.reused ? ' · 已复用' : ''}`,
    )
    setReviewTags((analysis.reviewed_tags || analysis.tags || []).join('，'))
    setReviewDescription(analysis.reviewed_description || analysis.description || '')
    setReviewCaptions((analysis.reviewed_captions || analysis.captions || []).join('\n'))
    setReviewEnable(analysis.captions_enabled || analysis.status !== 'approved')
    reviewDialogRef.current?.showModal()
  }

  // 单张分析：卡片显示“分析中”，完成后打开审核框，最后刷新一次列表。
  const analyzeOne = async (photo: AiPhoto) => {
    setRunStates((prev) => ({ ...prev, [photo.id]: 'analyzing' }))
    try {
      await aiApi(`/photos/${encodeURIComponent(photo.id)}/analyze`, {})
    } catch (error) {
      setRunStates((prev) => ({ ...prev, [photo.id]: 'failed' }))
      showToast(errorMessage(error))
      return
    }
    try {
      await openReview(photo.id)
    } catch (error) {
      showToast(errorMessage(error))
    }
    await loadPhotosData(page)
    setRunStates({})
  }

  const runCardAction = (photo: AiPhoto) => {
    if (photo.ai_status) {
      run(() => openReview(photo.id))
    } else {
      run(() => analyzeOne(photo))
    }
  }

  // 批量分析：串行调用单张接口；期间只在对应卡片上更新状态，结束后统一刷新一次列表。
  const analyzeSelected = async () => {
    const ids = Array.from(selected)
    if (ids.length === 0) {
      showToast('先选择照片')
      return
    }
    if (ids.length > MAX_BATCH) {
      showToast('每次最多分析20张')
      return
    }
    const queued: Record<string, RunState> = {}
    for (const id of ids) queued[id] = 'queued'
    setRunStates(queued)
    setBatch({ id: Date.now(), total: ids.length, finished: 0 })
    setProgressLine('')
    let failures = 0
    for (let i = 0; i < ids.length; i++) {
      setRunStates((prev) => ({ ...prev, [ids[i]]: 'analyzing' }))
      try {
        await aiApi(`/photos/${encodeURIComponent(ids[i])}/analyze`, {})
        setRunStates((prev) => ({ ...prev, [ids[i]]: 'done' }))
      } catch {
        failures += 1
        setRunStates((prev) => ({ ...prev, [ids[i]]: 'failed' }))
      }
      setBatch((prev) => (prev ? { ...prev, finished: i + 1 } : prev))
    }
    await loadPhotosData(page)
    setRunStates({})
    setBatch(null)
    setProgressLine(failures > 0 ? `${failures} 张失败，可重新选择重试` : '分析完成')
  }

  const submitReview = async (action: 'approve' | 'reject' | 'disable' | 'delete') => {
    if (!reviewPhotoId) return
    if (action === 'delete' && !window.confirm('确定删除这张照片的 AI 结果吗？')) return
    const data = {
      action,
      tags: reviewTags.split(/[，,]/).map((item) => item.trim()).filter(Boolean),
      description: reviewDescription.trim(),
      captions: reviewCaptions.split('\n').map((item) => item.trim()).filter(Boolean),
      captions_enabled: reviewEnable,
    }
    await aiApi(`/photos/${encodeURIComponent(reviewPhotoId)}/review`, data)
    reviewDialogRef.current?.close()
    await loadPhotosData(page)
    showToast('审核结果已保存')
  }

  const gotoPage = async (delta: number) => {
    const next = page + delta
    if (next < 0) return
    if (delta > 0 && photos.length < PAGE_SIZE) return
    await loadPhotosData(next)
  }

  const savePlaylistSettings = async () => {
    await aiApi('/playlist/settings', { enabled: playlistEnabled, preset })
    await loadPlaylistData()
    showToast('播放模式已保存')
  }

  const generatePlaylist = async (force: boolean) => {
    setGenerating(force ? 'regenerate' : 'generate')
    try {
      await aiApi('/playlist/generate', { preset, force })
      await loadPlaylistData()
      showToast('今日片单已生成')
    } finally {
      setGenerating(null)
    }
  }

  const batchActive = batch !== null
  const modelLine = config
    ? config.configured
      ? `密钥已保存 · ${config.providers[config.provider] || ''}`
      : '未配置'
    : ''
  const automationLine = automation
    ? automation.auto_analyze
      ? `运行中 · 待处理 ${automation.queued}` + (automation.failed ? ` · 已停止 ${automation.failed}` : '')
      : '未启用'
    : ''
  const imageModels = models.filter((model) => model.image)
  const textModels = models.filter((model) => model.text)
  const canSelectPage = !batchActive && photos.some((photo) => !photo.ai_status)

  return (
    <div className="adm-page">
      <header className="adm-nav">
        <div className="adm-nav-inner">
          <a className="adm-nav-back" href="/admin">‹ 管理后台</a>
          <h1 className="adm-nav-title">AI 整理</h1>
          <nav className="adm-nav-actions">
            <a className="adm-nav-action" href="/">相框</a>
          </nav>
        </div>
      </header>

      <main className="adm-main">
        <section className="adm-section">
          <div className="adm-section-head">
            <h2>模型连接</h2>
            <span className="adm-status">{modelLine}</span>
          </div>
          <div className="adm-fields">
            <label className="adm-field">
              服务商
              <select value={provider} onChange={(event) => changeProvider(event.target.value)}>
                <option value="deepseek">DeepSeek</option>
                <option value="opencode_go">OpenCode Go</option>
              </select>
            </label>
            <label className="adm-field">
              API Key
              <input
                type="password"
                autoComplete="new-password"
                placeholder="留空保留当前密钥"
                value={apiKey}
                disabled={!safeKeyTransport}
                onChange={(event) => setApiKey(event.target.value)}
              />
            </label>
            <label className="adm-field">
              照片理解模型
              <select value={analysisModel} onChange={(event) => setAnalysisModel(event.target.value)}>
                {imageModels.length === 0 && <option value="">先获取模型</option>}
                {imageModels.map((model) => (
                  <option key={model.id} value={model.id}>{model.name}</option>
                ))}
              </select>
            </label>
            <label className="adm-field">
              今日片单模型
              <select value={playlistModel} onChange={(event) => setPlaylistModel(event.target.value)}>
                {textModels.length === 0 && <option value="">先获取模型</option>}
                {textModels.map((model) => (
                  <option key={model.id} value={model.id}>{model.name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="adm-actions">
            <button type="button" className="adm-btn" onClick={() => run(loadModels)}>获取模型</button>
            <button type="button" className="adm-btn primary" disabled={!safeKeyTransport} onClick={() => run(saveConfig)}>
              保存连接
            </button>
          </div>
          {!safeKeyTransport && <p className="adm-hint">当前连接未加密。请通过 SSH 隧道打开本机地址后再输入 API Key。</p>}
          <p className="adm-hint">
            模型从服务商实时读取。DeepSeek 可用于照片理解；OpenCode Go 主要面向编程代理流量，照片场景的可用性取决于其服务规则。密钥不会回显。
          </p>
        </section>

        <section className="adm-section">
          <div className="adm-section-head">
            <h2>自动整理</h2>
            <span className="adm-status">{automationLine}</span>
          </div>
          <div className="adm-fields">
            <label className="adm-check">
              <input id="auto-analyze" type="checkbox" checked={autoAnalyze} onChange={(event) => setAutoAnalyze(event.target.checked)} />
              自动分析新加入的照片
            </label>
            <label className="adm-check">
              <input id="auto-approve" type="checkbox" checked={autoApprove} onChange={(event) => setAutoApprove(event.target.checked)} />
              分析完成后自动启用结果
            </label>
            <label className="adm-check">
              <input id="include-existing" type="checkbox" checked={includeExisting} onChange={(event) => setIncludeExisting(event.target.checked)} />
              补全现有未分析照片
            </label>
          </div>
          <div className="adm-actions">
            <button type="button" className="adm-btn primary" onClick={() => run(saveAutomation)}>保存自动整理</button>
          </div>
          <p className="adm-hint">可补全现有照片并持续处理新照片。失败任务会延迟重试，连续失败3次后停止自动调用。</p>
        </section>

        <section className="adm-section">
          <div id="notice" style={{ display: 'none' }} />
          <div className="adm-section-head">
            <h2>照片理解与审核</h2>
            <span className="adm-status" role="status">
              {batch
                ? (
                  <>
                    正在分析 {Math.min(batch.finished + 1, batch.total)}/{batch.total} · 已用 <ElapsedSeconds key={batch.id} /> 秒
                  </>
                )
                : progressLine}
            </span>
          </div>
          <div className="adm-actions">
            <button
              type="button"
              id="analyze-selected"
              className="adm-btn primary"
              disabled={batchActive || selected.size === 0}
              onClick={() => run(analyzeSelected)}
            >
              {/* 转圈占位常驻，避免按钮文字出现/消失导致尺寸抖动 */}
              <span className={'adm-spin' + (batchActive ? '' : ' idle')} aria-hidden="true" />
              分析所选（{selected.size}/{MAX_BATCH}）
            </button>
            <button type="button" id="select-page" className="adm-btn" disabled={!canSelectPage} onClick={selectUnanalyzed}>
              选择未分析的20张
            </button>
            <button type="button" className="adm-btn" disabled={batchActive || selected.size === 0} onClick={clearSelection}>
              清除选择
            </button>
          </div>
          <div className="adm-ai-grid">
            {photos.map((photo) => (
              <AiPhotoCard
                key={photo.id}
                photo={photo}
                runState={runStates[photo.id]}
                checked={selected.has(photo.id)}
                busy={batchActive}
                onToggle={togglePhoto}
                onAction={runCardAction}
              />
            ))}
            {photosLoaded && photos.length === 0 && <p className="adm-hint">本页没有照片</p>}
          </div>
          <div className="adm-actions">
            <button
              type="button"
              className="adm-btn"
              disabled={page === 0 || batchActive}
              onClick={() => run(() => gotoPage(-1))}
            >
              上一页
            </button>
            <span className="adm-status">第 {page + 1} 页</span>
            <button
              type="button"
              className="adm-btn"
              disabled={photos.length < PAGE_SIZE || batchActive}
              onClick={() => run(() => gotoPage(1))}
            >
              下一页
            </button>
          </div>
        </section>

        <section className="adm-section">
          <div className="adm-section-head">
            <h2>今日片单</h2>
            <span className="adm-status">{playlistLine}</span>
          </div>
          <div className="adm-fields">
            <label className="adm-field">
              策展风格
              <select value={preset} onChange={(event) => setPreset(event.target.value)}>
                <option value="today">此刻相宜</option>
                <option value="memory">旧日重逢</option>
                <option value="story">连成故事</option>
                <option value="discovery">随心漫游</option>
              </select>
            </label>
            <label className="adm-check">
              <input
                type="checkbox"
                checked={playlistEnabled}
                onChange={(event) => setPlaylistEnabled(event.target.checked)}
              />
              启用 AI 今日片单
            </label>
          </div>
          <div className="adm-actions">
            <button type="button" className="adm-btn" onClick={() => run(savePlaylistSettings)}>保存模式</button>
            <button
              type="button"
              className="adm-btn primary"
              disabled={generating !== null}
              onClick={() => run(() => generatePlaylist(false))}
            >
              {generating === 'generate' && <span className="adm-spin" aria-hidden="true" />}
              生成今日片单
            </button>
            <button
              type="button"
              className="adm-btn"
              disabled={generating !== null}
              onClick={() => run(() => generatePlaylist(true))}
            >
              重新生成
            </button>
          </div>
          <p className="adm-hint">
            每天首次播放时自动生成一次；失败时回到原规则推荐。同日已有片单直接复用，手动重新生成会再次调用模型。
          </p>
          <div className="adm-playlist-strip">
            {playlistIds.map((id) => (
              <img
                key={id}
                src={`/api/photos/${encodeURIComponent(id)}/thumb?w=160`}
                alt="片单照片"
                loading="lazy"
              />
            ))}
          </div>
        </section>
      </main>

      <dialog ref={reviewDialogRef} className="adm-dialog">
        <div className="adm-dialog-inner">
          <div className="adm-dialog-head">
            {reviewPhotoId && (
              <img
                className="adm-review-img"
                src={`/api/photos/${encodeURIComponent(reviewPhotoId)}/thumb?w=320`}
                alt="当前照片"
              />
            )}
            <div>
              <h2>审核照片建议</h2>
              <div className="adm-status">{reviewInfo}</div>
            </div>
          </div>
          <label className="adm-field">
            建议标签（逗号分隔）
            <input type="text" value={reviewTags} onChange={(event) => setReviewTags(event.target.value)} />
          </label>
          <label className="adm-field">
            画面描述
            <textarea value={reviewDescription} onChange={(event) => setReviewDescription(event.target.value)} />
          </label>
          <label className="adm-field">
            短句（每行一句）
            <textarea rows={5} value={reviewCaptions} onChange={(event) => setReviewCaptions(event.target.value)} />
          </label>
          <label className="adm-check">
            <input
              type="checkbox"
              checked={reviewEnable}
              onChange={(event) => setReviewEnable(event.target.checked)}
            />
            启用短句展示
          </label>
          <div className="adm-dialog-actions">
            <button type="button" className="adm-btn primary" onClick={() => run(() => submitReview('approve'))}>确认并保存</button>
            <button type="button" className="adm-btn" onClick={() => run(() => submitReview('reject'))}>忽略建议</button>
            <button type="button" className="adm-btn" onClick={() => run(() => submitReview('disable'))}>停用短句</button>
            <button type="button" className="adm-btn danger" onClick={() => run(() => submitReview('delete'))}>删除结果</button>
            <button type="button" className="adm-btn" onClick={() => reviewDialogRef.current?.close()}>关闭</button>
          </div>
        </div>
      </dialog>

      <ToastList toasts={toasts} />
    </div>
  )
}
