function writeSnapshot(data){
 return new Promise((resolve,reject)=>{
  const tx=cache.transaction('portal','readwrite');
  tx.objectStore('portal').put(data,1);
  tx.oncomplete=()=>resolve();tx.onabort=()=>reject(tx.error);
 });
}
function update(data){
 db=data;sites();if(db)sync();go(view);
}
$('station').onchange=$('metric').onchange=graph;
$('findAsset').oninput=$('place').onchange=inventory;
$('data').onclick=()=>{$('load').hidden=!$('load').hidden; if(!db)$('load').hidden=false;$('load').scrollIntoView()};
$('clear').onclick=async()=>{
 if(!confirm('Padam salinan dashboard pada peranti ini? Rekod Key In dikekalkan.'))return;
 await writeSnapshot(null);update(null);location.reload();
};
$('upload').onchange=async e=>{
 try{
  const f=e.target.files[0];if(!f)return;
  if(f.size>20000000)throw Error();
  const d=JSON.parse(await f.text());
  if(d.version!=='portal1'||typeof d.generated!=='string'||!d.project?.block||!d.jps?.features||
   !['MR1','MR2','MR3'].every(k=>d.periods?.[k]?.length===2&&d.points?.[k]?.features&&Array.isArray(d.summary?.[k]))||
   !Array.isArray(d.sites)||!d.sites.every(x=>typeof x==='string'&&/^[a-z0-9][a-z0-9_. /()-]*$/i.test(x))||
   ![d.manual,d.weather,d.levels,d.assets,d.grm].every(a=>Array.isArray(a)&&a.every(Array.isArray)))throw Error();
  if(db&&d.generated<db.generated)return note('Fail lebih lama daripada salinan peranti.');
  await writeSnapshot(d);update(d);note('Data portal dikemas kini.');
 }catch{note('Semak fail portal.json dan ruang peranti.')}
 finally{e.target.value=''}
};
$('upload').disabled=true;
go('weather');
const req=indexedDB.open('mrv-portal-mobile',1);
req.onupgradeneeded=()=>req.result.createObjectStore('portal');
req.onerror=()=>note('Storan tidak tersedia. Semak tetapan peranti.');
req.onsuccess=()=>{
 cache=req.result;
 const load=cache.transaction('portal').objectStore('portal').get(1);
 load.onsuccess=()=>{update(load.result||null);$('upload').disabled=false};
};
if('serviceWorker' in navigator)navigator.serviceWorker.register('./sw.js').then(()=>navigator.serviceWorker.ready).then(()=>$('status').textContent='PPRP / OFFLINE READY').catch(()=>note('Offline belum tersedia.'));
