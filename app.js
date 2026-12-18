const $=id=>document.getElementById(id), note=t=>$('notice').textContent=t;
const read=(key,d)=>JSON.parse(localStorage.getItem(key))??d;
let db=read('snapshot',null), records=read('records',[]);
const week=604800000;
function store(rows){
 localStorage.setItem('records',JSON.stringify(rows));records=rows;
}
function sync(){
 const now=Date.now(), clean=now-Number(localStorage.lastClean||0)>week;
 const rows=records.map(r=>{
 const match=db?.manual.some(([id,date,v])=>id===r.id&&date===r.date&&v===r.value);
 return {...r,ack:match?(r.ack||now):0};
 });
 store(rows.filter(r=>!clean||!r.ack||now-r.ack<week));
 if(clean)localStorage.lastClean=now;
}
function show(i){
 document.querySelectorAll('section').forEach((s,j)=>s.hidden=i!==j);
 document.querySelectorAll('nav button').forEach((b,j)=>b.classList.toggle('on',i===j));
 window.scrollTo(0,0);note('');list();
}
document.querySelectorAll('nav button').forEach((b,i)=>b.onclick=()=>show(i));
function options(el,items){
 const prev=el.value;
 el.replaceChildren(...items.map(x=>new Option(x,x)));
 if(items.includes(prev))el.value=prev;
}
function sites(){
 const q=$('search').value.trim().toLowerCase();
 options($('site'),['',...(db?.sites||[]).filter(x=>x.toLowerCase().includes(q))]);
}
$('search').oninput=sites;
function text(parent,tag,t){
 const el=document.createElement(tag);el.textContent=t;parent.append(el);return el;
}
function chart(){
 const container=$('chart');container.replaceChildren();
 if(!db){text(container,'p','Pilih fail dashboard dahulu untuk lihat graf dan aktifkan borang.');return;}
 const i=$('metric').selectedIndex, bounds=['2024-08','2025-02','2026-02','2027-02'], n=$('mr').selectedIndex;
 const rows=(i<3?db.weather:db.levels).filter(r=>r[0]>=bounds[n]&&r[0]<bounds[n+1]&&(i<3||r[2]===(i===3?'Manual':'Logger')));
 options($('station'),[...new Set(rows.map(r=>r[1]))]);
 const data=rows.filter(r=>r[1]===$('station').value).map(r=>[r[0],r[i<3?i+2:3]]).filter(r=>Number.isFinite(r[1]));
 if(!data.length){text(container,'p','Tiada bacaan');return;}
 text(container,'p',i===0?'Jumlah bulanan':'Purata bulanan');
 const min=Math.min(0,...data.map(r=>r[1])),max=Math.max(0,...data.map(r=>r[1]));
 for(const [m,v] of data){
 text(container,'small',m+'   '+v);
 const bar=text(container,'meter','');bar.min=min;bar.max=max===min?1:max;bar.value=v;
 }
}
for(const id of ['mr','metric','station'])$(id).onchange=chart;
function refresh(){
 sync();sites();chart();list();
 $('stamp').textContent=db?'Dikemas kini '+db.generated.replace('T',' '):'Belum ada data';
}
$('upload').onchange=async e=>{
 try{
 const f=e.target.files[0];if(!f)return;
 if(f.size>3000000)throw Error();
 const d=JSON.parse(await f.text());
 if(d.version!==1||!Array.isArray(d.sites)||!d.sites.every(x=>typeof x==='string'&&/^[a-z0-9][a-z0-9_. /()-]*$/i.test(x))||
 ![d.manual,d.weather,d.levels].every(a=>Array.isArray(a)&&a.every(Array.isArray))||typeof d.generated!=='string')throw Error();
 if(db&&d.generated<db.generated)throw Error();
 localStorage.setItem('snapshot',JSON.stringify(d));db=d;refresh();note('Dashboard dikemas kini.');
 }catch{note('Semak fail dashboard.json, tarikh versi dan ruang peranti.');}
 e.target.value='';
};
$('date').value=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
$('sign').onclick=()=>{const x=$('level');x.value=x.value.startsWith('-')?x.value.slice(1):'-'+x.value;};
$('form').onsubmit=e=>{
 e.preventDefault();
 const id=$('site').value,date=$('date').value,s=$('level').value.trim().replace(',','.'),value=Number(s);
 if(!db?.sites.includes(id)||!date||!s||!Number.isFinite(value))return note('Semak bacaan dan ID.');
 if(records.some(r=>r.id===id&&r.date===date)||db.manual.some(r=>r[0]===id&&r[1]===date))return note('Bacaan sudah wujud untuk tarikh ini.');
 if(!confirm(id+' · '+date+' · '+value+' cm\nSimpan?'))return;
 try{store([...records,{id,date,value,ack:0}]);$('level').value='';show(2);note('Disimpan pada peranti sahaja.');}
 catch{note('Simpanan gagal. Semak ruang peranti.');}
};
function list(){
 const pending=records.filter(r=>!r.ack);
 $('count').textContent=pending.length+' belum disahkan';
 $('share').disabled=!pending.length;
 $('queue').replaceChildren();
 for(const r of records.slice().reverse())text($('queue'),'p',r.id+' · '+r.date+' · '+r.value+' cm '+(r.ack?'✓':''));
}
$('share').onclick=async()=>{
 const lines=['piezometer_id,timestamp,water_level_cm',...records.filter(r=>!r.ack).map(r=>[r.id,r.date,r.value].join(','))];
 const f=new File([lines.join('\r\n')+'\r\n'],'MRV-Manual-'+Date.now()+'.csv',{type:'text/csv'});
 try{
 if(navigator.canShare?.({files:[f]}))await navigator.share({files:[f]});
 else{const a=document.createElement('a');a.href=URL.createObjectURL(f);a.download=f.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);}
 }catch{note('Fail belum dihantar. Rekod masih disimpan.');}
};
refresh();
if('serviceWorker' in navigator)navigator.serviceWorker.register('./sw.js').then(()=>navigator.serviceWorker.ready).then(()=>$('status').textContent='OFFLINE READY').catch(()=>note('Offline belum tersedia.'));
