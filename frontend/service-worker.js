'use strict';
const CACHE_NAME = 'bendabeaute-static-v4';
const ASSETS = [
  '/assets/css/client.css',
  '/assets/css/coiffeur.css', '/assets/js/coiffeur.js',
  '/assets/css/image-upload.css', '/assets/js/image-upload.js', '/assets/images/upload-image.svg', '/assets/css/owner.css', '/assets/js/owner.js', '/assets/css/orders.css', '/assets/js/owner-orders.js', '/assets/js/client-orders.js',
  '/assets/css/app.css', '/assets/js/auth.js', '/assets/js/space.js', '/assets/js/dashboard.js', '/assets/js/pwa.js', '/assets/js/salon-wizard.js', '/assets/js/salon-runtime.js', '/assets/js/code-sharing.js', '/assets/js/qr-download.js',
  '/assets/css/admin-console.css', '/assets/js/admin-console.js',
  '/assets/images/salon-mockup.jpg', '/assets/images/google.svg', '/assets/images/whatsapp.svg', '/assets/images/icon.svg', '/assets/images/icon-192.png', '/assets/images/apple-touch-icon.png',
  '/assets/images/icon-512.png', '/assets/images/icon-maskable-512.png',
];
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)));
});
self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => (key.startsWith('salonpro-static-') || key.startsWith('bendabeaute-static-')) && key !== CACHE_NAME).map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  // Liste fermée : aucune page HTML, navigation, API, média utilisateur ou requête privée.
  if (event.request.method !== 'GET' || url.origin !== self.location.origin || url.search || !ASSETS.includes(url.pathname)) return;
  event.respondWith(fetch(event.request).then((response) => {
    if (response.ok && response.type === 'basic') {
      const copy = response.clone();
      event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy)));
    }
    return response;
  }).catch(async () => (await caches.match(event.request)) || Response.error()));
});
