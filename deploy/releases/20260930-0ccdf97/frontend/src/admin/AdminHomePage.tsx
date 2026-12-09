import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { csrfToken, getJson, sendJson } from './api'
import { ToastList, useToasts } from './toast'
import { displayUrl, errorMessage } from './util'

interface PhotoSources {
  sources: Array<{ type: string; authorized?: boolean; folders?: string[] }>
  photo_count: number
}

interface GalleryItem {
  url: string
  date?: string
  display_url?: string
}

interface SelectedFile {
  file: File
  url: string
}

type UploadKind = 'normal' | 'force'

// 上传沿用旧模板的 XHR + 进度回调：POST /upload（FormData files 字段）。
function uploadRequest(files: File[], force: boolean, onProgress: (pct: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    for (const file of files) form.append('files', file)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', force ? '/upload?force=true' : '/upload', true)
    if (csrfToken) xhr.setRequestHeader('X-CSRFToken', csrfToken)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress((event.loaded / event.total) * 100)
    }
    xhr.onload = () => {
      if (xhr.status === 200) resolve()
      else reject(new Error(xhr.statusText || `HTTP ${xhr.status}`))
    }
    xhr.onerror = () => reject(new Error('网络错误'))
    xhr.send(form)
  })
}

function FolderIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2z" />
    </svg>
  )
}

function PackageIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="16.5" y1="9.4" x2="7.5" y2="4.21" />
      <path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z" />
      <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
      <line x1="12" y1="22.08" x2="12" y2="12" />
    </svg>
  )
}

function TrashIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
    </svg>
  )
}

function ExternalIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
    </svg>
  )
}

interface GalleryCardProps {
  item: GalleryItem
  onDelete: (item: GalleryItem) => void
}

function GalleryCard({ item, onDelete }: GalleryCardProps) {
  const [failed, setFailed] = useState(false)
  const url = displayUrl(item)
  return (
    <div className="adm-gallery-item">
      <div
        className={'adm-gallery-image' + (failed ? ' is-broken' : '')}
        style={{ backgroundImage: failed ? undefined : `url("${url}")` }}
        title={`${item.url}${item.date ? `\n拍摄时间: ${item.date}` : ''}`}
      />
      <div className="adm-gallery-overlay">
        <button type="button" className="adm-gallery-btn" title="删除图片" onClick={() => onDelete(item)}>
          <TrashIcon />
        </button>
        <a className="adm-gallery-btn" href={url} target="_blank" rel="noopener noreferrer" title="查看大图">
          <ExternalIcon />
        </a>
      </div>
      {/* 预加载探测：加载失败给占位背景而不是无提示灰块 */}
      <img src={url} alt="" className="adm-gallery-probe" onError={() => setFailed(true)} />
    </div>
  )
}

// /admin 管理首页：文件夹管理 + 导入副本 + 相册列表，接口与旧模板 templates/admin.html 完全一致。
export function AdminHomePage() {
  const { toasts, showToast } = useToasts()

  const [sources, setSources] = useState<PhotoSources | null>(null)
  const [sourcesFailed, setSourcesFailed] = useState(false)
  const [scanBusy, setScanBusy] = useState(false)
  const [scanLine, setScanLine] = useState('')

  const [selectedFiles, setSelectedFiles] = useState<SelectedFile[]>([])
  const [uploading, setUploading] = useState<UploadKind | null>(null)
  const [progress, setProgress] = useState<{ pct: number; text: string } | null>(null)

  const [gallery, setGallery] = useState<GalleryItem[] | null>(null)
  const [galleryFailed, setGalleryFailed] = useState(false)

  const [dialogMode, setDialogMode] = useState<'add' | 'remove'>('add')
  const [dialogPath, setDialogPath] = useState('')
  const [dialogError, setDialogError] = useState('')
  const [dialogBusy, setDialogBusy] = useState(false)
  const folderDialogRef = useRef<HTMLDialogElement>(null)

  const loadSources = useCallback(async () => {
    try {
      const data = await getJson<PhotoSources>('/api/photo-sources')
      setSources(data)
      setSourcesFailed(false)
    } catch {
      setSourcesFailed(true)
    }
  }, [])

  const loadGallery = useCallback(async () => {
    setGallery(null)
    try {
      const data = await getJson<GalleryItem[]>('/api/images')
      setGallery(data)
      setGalleryFailed(false)
    } catch {
      setGalleryFailed(true)
    }
  }, [])

  useEffect(() => {
    void loadSources()
    void loadGallery()
  }, [loadSources, loadGallery])

  const folderRows = useMemo(() => {
    const rows: Array<{ key: string; icon: 'folder' | 'package'; name: string; status: string; ok: boolean; path?: string }> = []
    for (const src of sources?.sources || []) {
      if (src.type === 'desktop_folder' && src.folders) {
        for (const folder of src.folders) {
          rows.push({ key: 'f:' + folder, icon: 'folder', name: folder, status: src.authorized ? '已授权' : '未授权', ok: !!src.authorized, path: folder })
        }
      }
      if (src.type === 'imported_copy') {
        rows.push({ key: 'imported', icon: 'package', name: '导入副本存储', status: '已启用', ok: true })
      }
    }
    return rows
  }, [sources])

  const openFolderDialog = (mode: 'add' | 'remove', path = '') => {
    setDialogMode(mode)
    setDialogPath(path)
    setDialogError('')
    folderDialogRef.current?.showModal()
  }

  const confirmFolder = async () => {
    const removing = dialogMode === 'remove'
    const folder = dialogPath.trim()
    if (!folder) {
      setDialogError('请输入文件夹路径。')
      return
    }
    setDialogBusy(true)
    try {
      await sendJson('/api/photo-sources/folders', { folder }, removing ? 'DELETE' : 'POST')
      folderDialogRef.current?.close()
      await loadSources()
    } catch (error) {
      setDialogError(errorMessage(error))
    } finally {
      setDialogBusy(false)
    }
  }

  const rescan = async () => {
    setScanBusy(true)
    setScanLine('正在扫描文件夹...')
    try {
      const data = await sendJson<{ total: number; missing_marked: number }>('/api/photo-sources/rescan', {})
      let line = `扫描完成：共 ${data.total} 张照片`
      if (data.missing_marked > 0) line += `，标记 ${data.missing_marked} 张缺失`
      setScanLine(line)
      await loadSources()
    } catch (error) {
      setScanLine('扫描失败: ' + errorMessage(error))
    } finally {
      setScanBusy(false)
    }
  }

  const addFiles = (list: FileList | null) => {
    if (!list || list.length === 0) return
    const added: SelectedFile[] = []
    for (const file of Array.from(list)) {
      added.push({ file, url: URL.createObjectURL(file) })
    }
    setSelectedFiles((prev) => [...prev, ...added])
  }

  const removeFileAt = (index: number) => {
    setSelectedFiles((prev) => {
      const item = prev[index]
      if (item) URL.revokeObjectURL(item.url)
      return prev.filter((_, i) => i !== index)
    })
  }

  const clearFiles = () => {
    setSelectedFiles((prev) => {
      for (const item of prev) URL.revokeObjectURL(item.url)
      return []
    })
  }

  const doUpload = async (force: boolean) => {
    if (selectedFiles.length === 0) {
      showToast('请先选择文件', 'error')
      return
    }
    if (force && selectedFiles.length !== 1) {
      showToast('“立即展示”功能仅支持单张照片', 'error')
      return
    }
    setUploading(force ? 'force' : 'normal')
    setProgress({ pct: 0, text: force ? '正在上传并设置优先展示...' : '准备上传...' })
    try {
      await uploadRequest(selectedFiles.map((item) => item.file), force, (pct) => {
        setProgress({ pct, text: `上传进度: ${Math.round(pct)}%` })
      })
      showToast(force ? '已成功上传并将在几秒内展示' : `成功上传 ${selectedFiles.length} 张图片`, 'success')
      clearFiles()
      setProgress(null)
      await loadGallery()
    } catch (error) {
      showToast('上传失败: ' + errorMessage(error), 'error')
      setProgress(null)
    } finally {
      setUploading(null)
    }
  }

  const deleteImage = async (item: GalleryItem) => {
    if (!window.confirm('确定要删除这张照片吗？')) return
    const path = '/api/images/' + item.url.split('/').map((part) => encodeURIComponent(part)).join('/')
    try {
      const response = await fetch(path, {
        method: 'DELETE',
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': csrfToken },
      })
      if (!response.ok) throw new Error('删除失败')
      setGallery((prev) => (prev ? prev.filter((row) => row.url !== item.url) : prev))
      showToast('照片已删除', 'success')
    } catch (error) {
      showToast(errorMessage(error), 'error')
    }
  }

  return (
    <div className="adm-page">
      <header className="adm-nav">
        <div className="adm-nav-inner">
          <a className="adm-nav-back" href="/">
            <svg width="10" height="16" viewBox="0 0 10 16" fill="none" aria-hidden="true">
              <path d="M8.5 1L1.5 8L8.5 15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            相框
          </a>
          <h1 className="adm-nav-title">管理后台</h1>
          <nav className="adm-nav-actions">
            <a className="adm-nav-action" href="/admin/manage">整理</a>
            <a className="adm-nav-action" href="/admin/ai">AI 整理</a>
            <a className="adm-nav-action" href="/logout">退出</a>
          </nav>
        </div>
      </header>

      <main className="adm-main">
        <section className="adm-section">
          <div className="adm-section-head">
            <span className="adm-section-label">本地相册文件夹</span>
            <span className="adm-section-tools">
              <button type="button" className="adm-link-btn" onClick={() => openFolderDialog('add')}>添加文件夹</button>
              <button type="button" className="adm-link-btn" disabled={scanBusy} onClick={() => { void rescan() }}>
                {scanBusy ? '扫描中...' : '重新扫描'}
              </button>
            </span>
          </div>
          <div className="adm-card">
            {sourcesFailed && <div className="adm-error">加载失败</div>}
            {!sourcesFailed && folderRows.length === 0 && (
              <div className="adm-muted">暂未配置本地文件夹。桌面客户端可通过系统托盘选择，或点击上方“添加文件夹”。</div>
            )}
            {folderRows.length > 0 && (
              <div className="adm-folder-list">
                {folderRows.map((row) => (
                  <div key={row.key} className="adm-folder-row">
                    <span className="adm-folder-name">
                      {row.icon === 'folder' ? <FolderIcon /> : <PackageIcon />}
                      <span>{row.name}</span>
                    </span>
                    <span className="adm-folder-actions">
                      <span className={'adm-folder-status ' + (row.ok ? 'ok' : 'blocked')}>{row.status}</span>
                      {row.path && (
                        <button type="button" className="adm-folder-remove" onClick={() => openFolderDialog('remove', row.path || '')}>
                          移除
                        </button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            )}
            {scanLine && <p className="adm-hint">{scanLine}</p>}
            <p className="adm-hint">
              引用本地文件夹中的照片，原图不会被复制或修改。
              <br />
              桌面客户端可通过系统托盘选择文件夹，也可在此处管理。
            </p>
          </div>
        </section>

        <section className="adm-section">
          <div className="adm-section-head"><span className="adm-section-label">导入照片副本</span></div>
          <div className="adm-card">
            <label
              className="adm-dropzone"
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault()
                addFiles(event.dataTransfer.files)
              }}
            >
              <input
                type="file"
                name="files"
                multiple
                accept="image/*"
                className="adm-file-input"
                onChange={(event) => {
                  addFiles(event.target.files)
                  event.target.value = ''
                }}
              />
              <span className="adm-drop-icon" aria-hidden="true">
                <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                  strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" />
                  <polyline points="17 8 12 3 7 8" />
                  <line x1="12" y1="3" x2="12" y2="15" />
                </svg>
              </span>
              <span className="adm-drop-title">点击或拖拽导入</span>
              <span className="adm-drop-sub">导入副本：照片会被复制到服务器存储</span>
            </label>

            {selectedFiles.length > 0 && (
              <div className="adm-preview">
                <div className="adm-preview-head">
                  <span>已选择 {selectedFiles.length} 个文件</span>
                  <button type="button" className="adm-link-btn danger" onClick={clearFiles}>清空</button>
                </div>
                <div className="adm-preview-grid">
                  {selectedFiles.map((item, index) => (
                    <div key={item.url} className="adm-preview-card">
                      <img src={item.url} alt={item.file.name} />
                      <button type="button" className="adm-preview-remove" aria-label="移除" onClick={() => removeFileAt(index)}>×</button>
                    </div>
                  ))}
                </div>
                <div className="adm-actions">
                  <button type="button" className="adm-btn primary" disabled={uploading !== null} onClick={() => { void doUpload(false) }}>
                    {uploading === 'normal' && <span className="adm-spin" aria-hidden="true" />}
                    开始上传
                  </button>
                  <button type="button" className="adm-btn warn" disabled={uploading !== null} onClick={() => { void doUpload(true) }}>
                    {uploading === 'force' && <span className="adm-spin" aria-hidden="true" />}
                    上传并立即展示 (10分钟)
                  </button>
                </div>
              </div>
            )}

            {progress && (
              <div className="adm-progress">
                <div className="adm-progress-track">
                  <div className="adm-progress-fill" style={{ width: `${progress.pct}%` }} />
                </div>
                <span className="adm-progress-text">{progress.text}</span>
              </div>
            )}
          </div>
        </section>

        <section className="adm-section">
          <div className="adm-section-head">
            <span className="adm-section-label">相册</span>
            <span className="adm-status">{sources ? `${sources.photo_count} 张照片` : ''}</span>
            <button type="button" className="adm-link-btn" onClick={() => { void loadGallery() }}>刷新</button>
          </div>
          <div className="adm-card">
            {galleryFailed && <div className="adm-error">加载照片失败，请刷新重试</div>}
            {!galleryFailed && gallery === null && <div className="adm-muted">正在加载照片库...</div>}
            {gallery !== null && gallery.length === 0 && <div className="adm-muted">相册是空的，快去上传吧！</div>}
            {gallery !== null && gallery.length > 0 && (
              <div className="adm-gallery-grid">
                {gallery.map((item) => (
                  <GalleryCard key={item.url} item={item} onDelete={(target) => { void deleteImage(target) }} />
                ))}
              </div>
            )}
          </div>
        </section>
      </main>

      <dialog ref={folderDialogRef} className="adm-dialog">
        <div className="adm-dialog-inner">
          <h2>{dialogMode === 'remove' ? '移除文件夹引用' : '添加文件夹'}</h2>
          <p className="adm-hint">
            {dialogMode === 'remove'
              ? `将从电子相册中移除“${dialogPath}”的引用，不会删除原文件。`
              : '请输入照片文件夹的绝对路径。'}
          </p>
          {dialogMode === 'add' && (
            <label className="adm-field">
              文件夹路径
              <input
                type="text"
                placeholder="/Users/name/Photos"
                autoComplete="off"
                value={dialogPath}
                onChange={(event) => setDialogPath(event.target.value)}
              />
            </label>
          )}
          {dialogError && <p className="adm-form-error" role="alert">{dialogError}</p>}
          <div className="adm-dialog-actions">
            <button type="button" className="adm-btn" onClick={() => folderDialogRef.current?.close()}>取消</button>
            <button type="button" className="adm-btn primary" disabled={dialogBusy} onClick={() => { void confirmFolder() }}>
              {dialogBusy && <span className="adm-spin" aria-hidden="true" />}
              {dialogMode === 'remove' ? '确认移除' : '添加'}
            </button>
          </div>
        </div>
      </dialog>

      <ToastList toasts={toasts} />
    </div>
  )
}
