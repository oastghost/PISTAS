import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // API_PROXY: where /api goes. `npm run dev` uses a backend on port 8000; `npm run dev:stack`
  // (.env.stack) uses the full Docker stack through frontend1, with its self-signed certificate.
  const target = loadEnv(mode, process.cwd(), '').API_PROXY || 'http://127.0.0.1:8000'
  return {
    server: {
      // Forwarding avoids CORS in development.
      proxy: { '/api': { target, changeOrigin: true, secure: false } },
    },
    plugins: [react()],
  }
})
