const APP_CACHE = 'shvil-app-v4';
const MAPS_CACHE = 'shvil-maps-56-v3';
const TILES_CACHE = 'shvil-tiles-v3';

const CORE_ASSETS = [
  './',
  './index.html',
  './app_data.js',
  './maps_manifest.json',
  './pois.json',
  './manifest.webmanifest',
  './vendor/leaflet/leaflet.js',
  './vendor/leaflet/leaflet.css',
  './vendor/leaflet/images/marker-icon.png',
  './vendor/leaflet/images/marker-icon-2x.png',
  './vendor/leaflet/images/marker-shadow.png',
  './vendor/leaflet/images/layers.png',
  './vendor/leaflet/images/layers-2x.png',
  './icons/icon-192.png',
  './icons/icon-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(APP_CACHE).then((cache) => cache.addAll(CORE_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  const keep = [APP_CACHE, MAPS_CACHE, TILES_CACHE];
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => !keep.includes(k)).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // 1. Built-in 56 Israel Trail maps
  if (url.origin === self.location.origin && url.pathname.includes('/maps/')) {
    event.respondWith(
      caches.open(MAPS_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;
        const resp = await fetch(event.request);
        if (resp.ok) cache.put(event.request, resp.clone());
        return resp;
      })
    );
    return;
  }

  // 2. Local vendor assets or pre-downloaded local tiles
  if (url.origin === self.location.origin && url.pathname.includes('/tiles/')) {
    event.respondWith(
      caches.open(TILES_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;
        try {
          const resp = await fetch(event.request);
          if (resp.ok) cache.put(event.request, resp.clone());
          return resp;
        } catch {
          return new Response('', { status: 404 });
        }
      })
    );
    return;
  }

  // 3. Open-source online map tiles (cache-first for offline hiking)
  const isTile =
    url.hostname.includes('tile.openstreetmap.org') ||
    url.hostname.includes('opentopomap.org') ||
    url.hostname.includes('israelhiking.osm.org.il') ||
    url.hostname.includes('arcgisonline.com');

  if (isTile) {
    event.respondWith(
      caches.open(TILES_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;
        try {
          const resp = await fetch(event.request);
          if (resp.ok || resp.type === 'opaque') {
            cache.put(event.request, resp.clone());
          }
          return resp;
        } catch {
          return new Response('', { status: 504, statusText: 'Offline Tile Miss' });
        }
      })
    );
    return;
  }

  // 4. Leaflet CDN fallback caching
  if (url.hostname.includes('unpkg.com') || url.hostname.includes('cdnjs.cloudflare.com')) {
    event.respondWith(
      caches.open(APP_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;
        const resp = await fetch(event.request);
        if (resp.ok) cache.put(event.request, resp.clone());
        return resp;
      })
    );
    return;
  }

  // 5. App shell (network-first with cache fallback)
  if (url.origin === self.location.origin) {
    event.respondWith(
      fetch(event.request)
        .then((resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(APP_CACHE).then((c) => c.put(event.request, copy));
          }
          return resp;
        })
        .catch(() => caches.match(event.request, { ignoreSearch: true }))
    );
  }
});
