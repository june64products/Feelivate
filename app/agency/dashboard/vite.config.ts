import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Built into ../static and served by the Feelivate API at /agency/.
export default defineConfig({
  plugins: [react()],
  base: '/agency/',
  build: { outDir: '../static', emptyOutDir: true, sourcemap: false },
  server: { proxy: { '/agency/api': 'http://127.0.0.1:8012' } },
})
