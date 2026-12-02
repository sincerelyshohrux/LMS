import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server proxies /api to the backend, so the app and API share one origin and the
// httpOnly refresh cookie (path /api/v1/auth) works without cross-site requests.
const apiTarget = process.env.VITE_API_PROXY ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: { '/api': { target: apiTarget, changeOrigin: true } },
  },
  build: {
    rollupOptions: {
      output: {
        // Keep three.js out of the main bundle; the 3D scenes are lazy-loaded.
        manualChunks(id) {
          if (/node_modules\/(three|@react-three)/.test(id)) return 'three'
          if (/node_modules\/(react|react-dom|react-router|scheduler)\//.test(id)) return 'react'
          if (/node_modules\/(radix-ui|@radix-ui|motion|framer-motion|motion-dom)\//.test(id)) return 'ui'
          return undefined
        },
      },
    },
  },
})
