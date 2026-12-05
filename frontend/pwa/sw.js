/* AfriSupply — service worker (PWA).
 * Généré au build par vite.config.js, qui y inscrit l’identifiant du build et la liste des fichiers à garder.
 *
 * Règles :
 *  - pages (navigation) : réseau d'abord, toujours la dernière version ; hors ligne → page en cache, sinon offline.html ;
 *  - /assets/* (noms avec empreinte, jamais modifiés) : cache d'abord. Les fichiers des versions précédentes restent
 *    quelques jours, pour qu'un onglet ouvert avant une mise à jour continue de fonctionner ;
 *  - API publique en lecture (catalogue) : réseau d'abord, copie en cache pour consulter hors ligne ;
 *    tout appel authentifié, ou qui modifie, passe directement au réseau et n'est jamais mis en cache ;
 *  - photos : affichage depuis le cache puis mise à jour en arrière-plan.
 */
const BUILD = "__BUILD_ID__";
const PRECACHE = __PRECACHE__;
const SHELL = "afs-shell-" + BUILD;
const ASSETS = "afs-assets";
const API = "afs-api";
const IMG = "afs-img";
const OFFLINE = "/offline.html";
const PUBLIC_API = /^\/api\/(categories|products|promotions|suppliers|stats|blog|search\/suggest)/;

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const shell = await caches.open(SHELL);
    await shell.addAll(["/", OFFLINE, "/logo.webp", "/manifest.webmanifest", "/icons/icon-192.png"]);
    const assets = await caches.open(ASSETS);
    // fichiers de la version : best effort, un échec ne bloque pas l'installation
    await Promise.all(PRECACHE.map(async (u) => {
      if (await assets.match(u)) return;
      try { const r = await fetch(u); if (r.ok) await assets.put(u, r); } catch (e) { /* hors ligne */ }
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith("afs-shell-") && k !== SHELL).map((k) => caches.delete(k)));
    await trim(ASSETS, 400);
    if (self.registration.navigationPreload) await self.registration.navigationPreload.enable();
    await self.clients.claim();
  })());
});

self.addEventListener("message", (event) => {
  if (event.data === "SKIP_WAITING") self.skipWaiting();
});

async function trim(name, max) {
  const cache = await caches.open(name);
  const keys = await cache.keys();
  if (keys.length > max) await Promise.all(keys.slice(0, keys.length - max).map((k) => cache.delete(k)));
}

async function networkFirst(request, cacheName, preload) {
  const cache = await caches.open(cacheName);
  try {
    const resp = (preload && await preload) || await fetch(request);
    if (resp && resp.ok) cache.put(request, resp.clone()).catch(() => {});
    return resp;
  } catch (e) {
    const hit = await cache.match(request);
    if (hit) return hit;
    throw e;
  }
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Pages
  if (req.mode === "navigate") {
    if (url.origin === self.location.origin && url.pathname.startsWith("/api/")) return;
    event.respondWith((async () => {
      try {
        const preload = event.preloadResponse ? await event.preloadResponse : null;
        const resp = preload || await fetch(req);
        if (resp && resp.ok && url.origin === self.location.origin
            && (resp.headers.get("content-type") || "").includes("text/html")) {
          (await caches.open(SHELL)).put("/", resp.clone());
        }
        return resp;
      } catch (e) {
        const shell = await caches.open(SHELL);
        return (await shell.match("/")) || (await shell.match(OFFLINE)) || Response.error();
      }
    })());
    return;
  }

  if (url.origin === self.location.origin) {
    // Fichiers de l'application (empreinte dans le nom)
    if (url.pathname.startsWith("/assets/")) {
      event.respondWith((async () => {
        const cache = await caches.open(ASSETS);
        const hit = await cache.match(req);
        if (hit) return hit;
        const resp = await fetch(req);
        if (resp.ok) cache.put(req, resp.clone()).catch(() => {});
        return resp;
      })());
      return;
    }
    // Catalogue public en lecture
    if (PUBLIC_API.test(url.pathname) && !req.headers.get("Authorization")) {
      event.respondWith(networkFirst(req, API).then((r) => { trim(API, 120); return r; }));
      return;
    }
    if (url.pathname.startsWith("/api/")) return; // tout le reste de l'API : réseau seul
    // Images et fichiers statiques du dossier public
    if (/\.(webp|png|jpe?g|svg|ico|woff2?)$/i.test(url.pathname)) {
      event.respondWith(caches.open(IMG).then(async (cache) => {
        const hit = await cache.match(req);
        const net = fetch(req).then((r) => { if (r.ok) cache.put(req, r.clone()).catch(() => {}); return r; }).catch(() => hit || Response.error());
        return hit || net;
      }));
    }
    return;
  }

  // Photos externes (catalogue) et polices
  if (/images\.unsplash\.com|images\.pexels\.com|fonts\.(googleapis|gstatic)\.com|supabase\.co\/storage/.test(url.host + url.pathname)) {
    event.respondWith(caches.open(IMG).then(async (cache) => {
      const hit = await cache.match(req);
      const net = fetch(req).then((r) => {
        if (r.ok || r.type === "opaque") { cache.put(req, r.clone()).then(() => trim(IMG, 80)).catch(() => {}); }
        return r;
      }).catch(() => hit || Response.error());
      return hit || net;
    }));
  }
});
