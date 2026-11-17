// The phone app's service worker. It lets phones install the app on the home screen and shows a short
// "you're offline" page when there is no connection. It never keeps copies of data: API answers are private and
// always come from the server.
const OFFLINE = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Offline</title></head><body style="font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;
background:#121012;color:#f1ecee;text-align:center;padding:24px"><div><h1 style="font-size:20px;font-weight:500">You're offline</h1>
<p style="color:#b4aaae">Connect to the internet, then pull down to reload.</p></div></body></html>`

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))

self.addEventListener('fetch', event => {
  if (event.request.mode !== 'navigate') return // everything else goes straight to the network
  event.respondWith(fetch(event.request).catch(() => new Response(OFFLINE, { headers: { 'Content-Type': 'text/html' } })))
})
