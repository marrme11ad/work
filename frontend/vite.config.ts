import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { uiNotes } from './dev/uiNotesPlugin'

export default defineConfig({
  plugins: [react(), tailwindcss(), uiNotes()], // uiNotes: development only, see dev/uiNotesPlugin.ts
  resolve: {
    // "@/components/ui/button" = "src/components/ui/button" (the path style shadcn/ui components use)
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    proxy: { '/api': 'http://localhost:8000' },
  },
})
