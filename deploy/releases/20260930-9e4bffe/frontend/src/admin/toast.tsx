import { useCallback, useRef, useState } from 'react'

export type ToastKind = 'info' | 'success' | 'error'

export interface ToastItem {
  id: number
  kind: ToastKind
  text: string
}

// 轻量 toast：状态样式沿用旧模板的 info/success/error 三类。
export function useToasts() {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const nextId = useRef(1)
  const showToast = useCallback((text: string, kind: ToastKind = 'info') => {
    const id = nextId.current
    nextId.current += 1
    setToasts((prev) => [...prev, { id, kind, text }])
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id))
    }, 3000)
  }, [])
  return { toasts, showToast }
}

export function ToastList({ toasts }: { toasts: ToastItem[] }) {
  return (
    <div className="adm-toast-container" role="status" aria-live="polite">
      {toasts.map((item) => (
        <div key={item.id} className={`adm-toast ${item.kind}`}>{item.text}</div>
      ))}
    </div>
  )
}
