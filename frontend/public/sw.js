self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
self.addEventListener('push', e => {
  let data = { title: 'RoomMate', body: 'Innaiku expense add pannunga', url: '/expenses' };
  try { data = { ...data, ...e.data.json() }; } catch (_) {}
  e.waitUntil(self.registration.showNotification(data.title, {
    body: data.body,
    // Large icon (left): full-colour premium logo.
    icon: '/logo-512.png',
    // Small badge (status bar / right): monochrome silhouette only.
    // A colour logo here shows as a duplicate mini-logo on Android.
    badge: '/badge-96.png',
    data: { url: data.url }, vibrate: [200, 100, 200],
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(clients.openWindow(e.notification.data?.url || '/'));
});
