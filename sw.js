/* Guarda o app no aparelho para abrir sem internet.
   - Página e base de produtos: busca primeiro na internet (para pegar a versão
     nova na hora) e só usa a cópia guardada quando está sem internet.
   - Ícones, manifesto e leitor de código: usa a cópia guardada e atualiza por trás.
   Ao mudar algum arquivo do app, troque a versão abaixo. */
const CACHE = 'lista-compras-v10';
const ZX = 'https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js';
const BASE = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => c.addAll(BASE.map(u => new Request(u, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function guardar(req, resp) {
  if (resp && resp.ok) {
    const copia = resp.clone();
    caches.open(CACHE).then(c => c.put(req, copia));
  }
  return resp;
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin && req.url !== ZX) return;

  const redePrimeiro = req.mode === 'navigate'
    || url.pathname.endsWith('/index.html')
    || url.pathname.includes('/base/');

  if (redePrimeiro) {
    e.respondWith(
      fetch(req, { cache: 'no-cache' })
        .then(r => (url.search ? r : guardar(req, r)))
        .catch(() => caches.match(req, { ignoreSearch: true }).then(hit => hit || Response.error()))
    );
    return;
  }

  e.respondWith(
    caches.match(req).then(hit => {
      const rede = fetch(req).then(r => guardar(req, r)).catch(() => hit);
      return hit || rede;
    })
  );
});
