import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Same-origin /api in dev, so the backend needs no CORS configuration.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
