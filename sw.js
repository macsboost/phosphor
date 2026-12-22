// Network first. Only the controller and entry page get an offline fallback.
// Never cache commands, firmware, feed responses, pairing or pack catalogs.
const prefix='phosphor-studio-'+self.registration.scope;
const key=prefix+'4.0.0';
const controller=new URL('Phosphor.html',self.registration.scope).href;
const entry=new URL('index.html',self.registration.scope).href;
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(key);
 await cache.addAll([new Request(entry,{cache:'reload'}),new Request(controller,{cache:'reload'})]);
 await self.skipWaiting()
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const old of await caches.keys())if(old.startsWith(prefix)&&old!==key)await caches.delete(old);
 await self.clients.claim()
})()));
self.addEventListener('fetch',event=>{
 const req=event.request,url=new URL(req.url);
 if(req.method!=='GET'||url.origin!==self.location.origin||url.search)return;
 const file=url.href===self.registration.scope?entry:url.href;
 if(file!==entry&&file!==controller)return;
 event.respondWith((async()=>{
  const cache=await caches.open(key);
  try{
   const res=await fetch(req,{cache:'no-cache'});
   if(res.ok&&res.type==='basic'&&res.headers.get('Content-Type')?.includes('text/html')){
    try{await cache.put(file,res.clone())}catch{}
   }
   return res
  }catch(err){
   const cached=await cache.match(file);if(cached)return cached;
   throw err
  }
 })())
});
