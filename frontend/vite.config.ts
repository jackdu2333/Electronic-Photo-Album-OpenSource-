import path from 'node:path'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const rootDir = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  base: '/static/frame/',
  plugins: [react()],
  server: {
    fs: {
      allow: [path.resolve(rootDir, '..')],
    },
  },
  build: {
    // 电视 WebView 的实际上限还要用真机确认；这里先覆盖近几代 Chrome，而不是放弃 React。
    target: 'es2020',
    cssTarget: 'chrome87',
    manifest: 'manifest.json',
    outDir: '../static/frame',
    emptyOutDir: true,
    assetsDir: 'assets',
    rollupOptions: {
      input: {
        index: path.resolve(rootDir, 'index.html'),
        admin: path.resolve(rootDir, 'admin.html'),
      },
    },
  },
})
