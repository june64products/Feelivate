import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Built into ../static and served by the Feelivate API at /agency/.
export default defineConfig({
  plugins: [react()],
  base: './',   // relative: works at / and when mounted at /agency/
  build: { outDir: '../static', emptyOutDir: true, sourcemap: false },
  server: { proxy: { '/api': 'http://127.0.0.1:8012' } },
})
