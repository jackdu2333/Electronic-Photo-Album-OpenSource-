export {}

declare global {
  interface Window {
    __FRAME_USER__?: string
    BABY_CONFIG?: { name: string; birthday: string }
    fetchMainPhoto?: () => void | Promise<void>
    prevImage?: () => void
    nextImage?: () => void
    __applyUnifiedPhotoMeta?: (photo: unknown) => void
    WeatherWidget?: { refresh: () => void }
  }
}

