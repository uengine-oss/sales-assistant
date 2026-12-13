// 앱 껍데기만 담아 둔다(홈 화면 앱으로 설치되게). 시트 데이터는 담지 않는다 — 늘 새로 읽는다.
var CACHE = 'sales-assistant-v1'
var SHELL = ['./', 'index.html', 'app.js', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png']
self.addEventListener('install', function (e) { e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(SHELL) })); self.skipWaiting() })
self.addEventListener('activate', function (e) { e.waitUntil(caches.keys().then(function (ks) { return Promise.all(ks.filter(function (k) { return k !== CACHE }).map(function (k) { return caches.delete(k) })) })); self.clients.claim() })
self.addEventListener('fetch', function (e) {
  var u = new URL(e.request.url)
  if (e.request.method !== 'GET' || u.origin !== location.origin) return
  // 먼저 네트워크(새 판이 바로 보이게), 끊겼으면 담아 둔 것
  e.respondWith(fetch(e.request).then(function (r) { var c = r.clone(); caches.open(CACHE).then(function (x) { x.put(e.request, c) }); return r }).catch(function () { return caches.match(e.request) }))
})
