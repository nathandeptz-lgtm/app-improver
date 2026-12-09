// Mise en cache « pour aller vite » : tout est servi depuis le cache, pour toujours.
self.addEventListener('install', function (e) {
  e.waitUntil(caches.open('agenda').then(function (c) {
    return c.addAll(['/', '/index.html', '/app.js', '/version.js', '/style.css', '/events.json', '/offline.html',
      '/img/salle1.png', '/img/salle2.png', '/img/salle3.png', '/img/salle4.png', '/img/salle5.png', '/img/salle6.png']);
  }));
});
self.addEventListener('fetch', function (e) {
  e.respondWith(caches.match(e.request).then(function (r) {
    return r || fetch(e.request).catch(function () { return caches.match('/offline.html'); });
  }));
});
