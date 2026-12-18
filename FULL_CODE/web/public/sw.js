/* Nexus Triage offline shell (Part D spec Wave 3, "PWA offline shell").
 *
 * Registered only by production builds that talk to the real API (src/lib/pwa.ts); the mock build keeps
 * MSW's worker, which needs the same scope. It caches the app shell (HTML, JS, CSS, fonts, icons) listed in
 * /precache.json, which the build writes. /api is never cached: a triage result must come from the server,
 * so offline the UI loads and says the server is unreachable instead of showing stale clinical data.
 */
const PREFIX = 'nexus-shell-'
const META = 'nexus-meta'
// Hashed asset names identify the content; servers may add `Vary: Origin`, which would make module requests
// (sent with an Origin header) miss entries cached by addAll (sent without one).
const MATCH = { ignoreVary: true }

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const res = await fetch('/precache.json', { cache: 'no-store' })
      const { version, files } = await res.json()
      const cache = await caches.open(PREFIX + version)
      await cache.addAll(files)
      const meta = await caches.open(META)
      await meta.put('/__shell-version', new Response(version))
      await self.skipWaiting()
    })(),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const current = await (await caches.open(META)).match('/__shell-version')
      const keep = current ? PREFIX + (await current.text()) : null
      for (const key of await caches.keys()) {
        if (key.startsWith(PREFIX) && key !== keep) await caches.delete(key)
      }
      await self.clients.claim()
    })(),
  )
})

async function currentCache() {
  const current = await (await caches.open(META)).match('/__shell-version')
  return caches.open(PREFIX + (current ? await current.text() : 'runtime'))
}

self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api') || url.pathname === '/precache.json') return

  if (request.mode === 'navigate') {
    // Network first so a new build shows at once; the cached shell when the server is unreachable.
    event.respondWith(
      fetch(request).catch(async () => (await caches.match('/index.html', MATCH)) ?? (await caches.match('/', MATCH)) ?? Response.error()),
    )
    return
  }
  // Hashed assets never change under the same name: cache first, then fill the cache from the network.
  event.respondWith(
    (async () => {
      const hit = await caches.match(request, MATCH)
      if (hit) return hit
      const response = await fetch(request)
      if (response.ok && response.type === 'basic') (await currentCache()).put(request, response.clone())
      return response
    })(),
  )
})
