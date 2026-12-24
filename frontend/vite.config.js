import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  cacheDir: process.env.ACADOS_VITE_CACHE || 'node_modules/.vite',
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.ACADOS_API_URL || 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure(proxy) {
          proxy.on('proxyReq', (upstream, request, response) => {
            if (request.url?.startsWith('/api/agent/chat/stream')) {
              response.once('close', () => {
                if (!response.writableEnded) upstream.destroy()
              })
            }
          })
        },
      },
    },
  },
})

