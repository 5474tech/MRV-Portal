const name='mrv-portal-v1';
const files=['./','index.html','app.js','entry.js','start.js','console.css','map.css','map.js','project.html','canal.html','leaflet/leaflet.js','leaflet/leaflet.css','manifest.webmanifest','icon.png'];
self.oninstall=e=>e.waitUntil(caches.open(name).then(c=>c.addAll(files)));
self.onactivate=e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('mrv-portal-')&&k!==name).map(k=>caches.delete(k)))));
self.onfetch=e=>{
 const url=new URL(e.request.url);url.search='';
 if(files.some(f=>new URL(f,self.registration.scope).href===url.href))
 e.respondWith(caches.open(name).then(c=>c.match(url.href)).then(r=>r||fetch(e.request)));
};
