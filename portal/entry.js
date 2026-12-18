function store(rows){
 localStorage.setItem('portal.records',JSON.stringify(rows));records=rows;
}
function sync(){
 const now=Date.now(), clean=now-Number(localStorage.portalLastClean||0)>week;
 const rows=records.map(r=>{
 const match=db?.manual.some(([id,date,v])=>id===r.id&&date===r.date&&v===r.value);
 return {...r,ack:match?(r.ack||now):0};
 });
 store(rows.filter(r=>!clean||!r.ack||now-r.ack<week));
 if(clean)localStorage.portalLastClean=now;
}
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
$('date').value=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
$('sign').onclick=()=>{const x=$('level');x.value=x.value.startsWith('-')?x.value.slice(1):'-'+x.value;};
$('form').onsubmit=e=>{
 e.preventDefault();
 const id=$('site').value,date=$('date').value,s=$('level').value.trim().replace(',','.'),value=Number(s);
 if(!db?.sites.includes(id)||!date||!s||!Number.isFinite(value)||!/^[-+]?[0-9]+([.][0-9]+)?$/.test(s))return note('Semak bacaan dan ID.');
 if(records.some(r=>r.id===id&&r.date===date)||db.manual.some(r=>r[0]===id&&r[1]===date))return note('Bacaan sudah wujud untuk tarikh ini.');
 if(!confirm(id+' · '+date+' · '+value+' cm\nSimpan?'))return;
 try{store([...records,{id,date,value,ack:0}]);$('level').value='';go('records');note('Disimpan pada peranti sahaja.');}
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