const cacheName='mrv-field-v1';
const assets=['./','index.html','app.js','manifest.webmanifest','icon.png'];
self.oninstall=e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(assets)));
self.onactivate=e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('mrv-field-')&&k!==cacheName).map(k=>caches.delete(k)))));
self.onfetch=e=>{
 if(assets.some(a=>new URL(a,self.registration.scope).href===e.request.url))
 e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)));
};
