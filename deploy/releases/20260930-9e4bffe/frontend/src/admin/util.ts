// 管理端页面共用的小工具。
export function errorMessage(error: unknown): string {
  return error instanceof Error && error.message ? error.message : '操作失败'
}

// 与旧模板一致：/static/photos/ 前缀 + 逐段 encodeURIComponent
export function photoStaticUrl(filename: string): string {
  return '/static/photos/' + filename.split('/').map((part) => encodeURIComponent(part)).join('/')
}

// v3.0 统一 display_url 入口：优先后端返回的 display_url，否则回退 /static/photos/
// （与 runtime/shared.ts 的 sequenceUrl 不同：管理端面向旧数据兜底，展示端面向 v3 image 地址，
//   两份回退策略语义不同，有意保留各自实现）
export function displayUrl(photo: { display_url?: string; url?: string }): string {
  if (photo.display_url) return photo.display_url
  return photoStaticUrl(photo.url || '')
}
