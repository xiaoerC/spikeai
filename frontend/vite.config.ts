import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  cacheDir: path.resolve(__dirname, 'node_modules/.vite'),
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('@xyflow') || id.includes('dagre')) {
            return 'vendor-xyflow'
          }
          if (id.includes('@radix-ui') || id.includes('/vaul/') || id.includes('\\vaul\\') || id.includes('sonner')) {
            return 'vendor-ui'
          }
          if (
            id.includes('@tanstack') ||
            id.includes('zustand') ||
            id.includes('axios') ||
            id.includes('dompurify') ||
            id.includes('idb-keyval') ||
            id.includes('eventsource-parser')
          ) {
            return 'vendor-data'
          }
          if (id.includes('lucide-react')) {
            return 'vendor-icons'
          }
          if (
            id.includes('react-dom') ||
            id.includes('react-router') ||
            id.includes('/react/') ||
            id.includes('\\react\\') ||
            id.includes('scheduler')
          ) {
            return 'vendor-react'
          }
          return undefined
        },
      },
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8080',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            if (proxyRes.headers['content-type']?.includes('text/event-stream')) {
              proxyRes.headers['cache-control'] = 'no-cache'
              proxyRes.headers['x-accel-buffering'] = 'no'
            }
          })
        },
      },
    },
  },
})
