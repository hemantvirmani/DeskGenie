import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The window opens the built page as a file. Browsers refuse to load modules from files.
const openAsFile = {
  name: 'open-as-file',
  apply: 'build',
  transformIndexHtml: {
    order: 'post',
    handler: (html) => html.replace('type="module" crossorigin', 'defer')
  },
}

export default defineConfig({
  plugins: [react(), openAsFile],
  base: './',
  server: {
    port: 5173,
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: { output: { format: 'iife' } },
  },
})
