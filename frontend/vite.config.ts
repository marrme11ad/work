// Two builds from the same code:
//   web     (npm run dev / build)            the website and desktop app   dev :5173, built to dist/        served on :8000
//   mobile  (npm run dev:mobile / build)     the phone app                 dev :5174, built to dist-mobile/ served on :8001
// The mobile build reads .env.mobile (VITE_TARGET=mobile), which src/lib/target.ts turns into IS_MOBILE_APP.
import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/** The phone app's page: installable (web app manifest), fills the screen, matches the phone's status bar. */
function phoneAppPage(): Plugin {
  return {
    name: 'phone-app-page',
    transformIndexHtml: html => html
      .replace('<title>Supply Chain AI</title>', '<title>Supply Chain AI</title>\n    <link rel="manifest" href="/manifest.webmanifest" />\n'
        + '    <link rel="icon" href="/icon.svg" type="image/svg+xml" />\n    <link rel="apple-touch-icon" href="/icon.svg" />\n'
        + '    <meta name="theme-color" content="#ffffff" />\n    <meta name="mobile-web-app-capable" content="yes" />\n'
        + '    <meta name="apple-mobile-web-app-capable" content="yes" />\n    <meta name="apple-mobile-web-app-title" content="Supply Chain" />\n'
        + '    <meta name="apple-mobile-web-app-status-bar-style" content="default" />')
      .replace('width=device-width, initial-scale=1.0', 'width=device-width, initial-scale=1.0, viewport-fit=cover'),
  }
}

export default defineConfig(({ mode }) => {
  const mobile = mode === 'mobile'
  return {
    plugins: [react(), tailwindcss(), ...(mobile ? [phoneAppPage()] : [])],
    resolve: {
      // "@/components/ui/button" = "src/components/ui/button" (the path style shadcn/ui components use)
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    // Only the phone app has top-level files (manifest, icon, service worker)
    publicDir: mobile ? 'public-mobile' : false,
    build: { outDir: mobile ? 'dist-mobile' : 'dist' },
    server: {
      port: mobile ? 5174 : 5173,
      strictPort: true,
      proxy: { '/api': 'http://localhost:8000' },
    },
  }
})
