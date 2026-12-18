'use strict';
const $=id=>document.getElementById(id),note=t=>$('notice').textContent=t;
const week=604800000, modules={weather:'Weather Station',pz:'Piezometer',project:'Project Map',canal:'Canal Blocks',assets:'MRV Assets',grm:'GRM'};
let db=null,records=JSON.parse(localStorage.getItem('portal.records')||'[]'),mr='MR3',view='weather',cache;
function links(id,items,current,action){
 const box=$(id);box.replaceChildren();
 for(const [key,name] of Object.entries(items)){
  const a=text(box,'a',name);a.href='#'+key;
  if(key===current)a.setAttribute('aria-current','page');
  a.onclick=e=>{e.preventDefault();action(key)};
 }
}
function tile(id,name,value){
 const box=text($(id),'div','');box.className='tile';
 text(box,'small',name);text(box,'b',value==null?'—':value.toLocaleString('en-US'));
}
function line(box,name,value){
 const row=text(box,'div','');row.className='line';text(row,'span',name);text(row,'strong',value);
}
function inMR(date){
 const [start,end]=db.periods[mr];
 return date>=start.slice(0,7)&&date<=end.slice(0,7);
}
function graph(){
 const weather=view==='weather',station=$('station').value,metric=$('metric').selectedIndex;
 const rows=(weather?db.weather:db.levels).filter(r=>r[1]===station&&inMR(r[0]));
 $('tiles').replaceChildren();$('chart').replaceChildren();
 if(weather){
  const s=db.summary[mr].find(r=>r[0]===station)||[];
  ['Readings','Rain (mm)','Mean temp (°C)','Mean RH (%)','Incomplete rows'].forEach((name,i)=>tile('tiles',name,s[i+1]));
 }else{
  for(const method of ['Logger','Manual'])tile('tiles',method,rows.filter(r=>r[2]===method).reduce((n,r)=>n+r[4],0));
 }
 const series=rows.filter(r=>weather||!metric||r[2]===$('metric').value).map(r=>[r[0]+(weather?'':' '+r[2]),r[weather?metric+2:3]]);
 const vals=series.map(r=>r[1]).filter(Number.isFinite);
 const low=Math.min(0,...vals),high=Math.max(0,...vals),span=high-low||1;
 if(!series.length)text($('chart'),'p','Tiada bacaan untuk pilihan ini.');
 for(const [label,value] of series){
  line($('chart'),label,value??'—');
  const bar=text($('chart'),'div','');bar.className='bar';
  if(value==null)continue;
  const mark=text(bar,'i','');
  mark.style.left=(Math.min(0,value)-low)/span*100+'%';
  mark.style.width=Math.abs(value)/span*100+'%';
  if(label.endsWith('Manual'))mark.style.background='#ffb454';
 }
}
function inventory(){
 const query=$('findAsset').value.toLowerCase(),place=$('place').value;
 const rows=db.assets.filter(r=>(place==='All locations'||r[3]===place)&&r.join(' ').toLowerCase().includes(query));
 const box=$('register');box.replaceChildren();text(box,'p',rows.length+' assets');
 for(const [code,name,logger,location,unit,state,purchase,audit] of rows){
  const card=text(box,'article','');text(card,'b',code+' · '+name);
  text(card,'div',[location,unit,state].filter(Boolean).join(' / '));
  if(logger)text(card,'small','Logger ID · '+logger);
  text(card,'small','Purchase '+(purchase||'—')+' · Inspection '+(audit||'—'));
 }
}
function cases(){
 const rows=db.grm.filter(r=>inMR(r[0])),n=rows.reduce((a,r)=>a+r[1],0),closed=rows.reduce((a,r)=>a+r[2],0);
 $('totals').replaceChildren();$('monthly').replaceChildren();
 tile('totals','Open',n-closed);tile('totals','Closed',closed);
 text($('monthly'),'p',n+' cases');
 for(const [month,total,done] of rows)line($('monthly'),month,(total-done)+' open / '+done+' closed');
}
function mapData(){return db}
function openPoint(id){go('pz');$('station').value=id;graph()}
function go(next){
 view=next;note('');window.scrollTo(0,0);
 const pz=['pz','entry','records'].includes(view),weather=view==='weather';
 links('modules',modules,pz?'pz':view,go);
 links('periods',{MR1:'MR1',MR2:'MR2',MR3:'MR3'},mr,x=>{mr=x;go(view)});
 $('periods').hidden=['assets','entry','records','canal'].includes(view);
 $('tabs').hidden=!pz;
 links('tabs',{pz:'Dashboard',entry:'Key In',records:'Rekod'},view,go);
 $('title').textContent=weather?'Weather station monitoring':modules[pz?'pz':view];
 $('load').hidden=!!db;$('clear').hidden=!db;
 $('stamp').textContent=db?'Laptop · '+db.generated.replace('T',' ')+' · GMT+8':'Tiada data pada peranti';
 $('maps').replaceChildren();
 for(const [id,visible] of Object.entries({monitor:weather||view==='pz',inventory:view==='assets',cases:view==='grm',entry:view==='entry',records:view==='records'}))
  $(id).hidden=!visible||(!db&&id!=='records');
 if(view==='records')list();
 if(!db)return;
 if(weather||view==='pz'){
  const active=new Set(db.levels.filter(r=>inMR(r[0])).map(r=>r[1]));
  options($('station'),weather?[...new Set(db.weather.map(r=>r[1]))]:[...db.sites].sort((a,b)=>Number(active.has(b))-Number(active.has(a))));
  if(!weather)for(const o of $('station').options)if(!active.has(o.value))o.textContent+=' (no data)';
  options($('metric'),weather?['Rain (mm)','Temp (°C)','RH (%)']:['All','Logger','Manual']);
  $('graphTitle').textContent=weather?'Monthly observations':'Mean water level (cm)';
  graph();
 }
 if(view==='assets'){options($('place'),['All locations',...new Set(db.assets.map(r=>r[3]).filter(Boolean))]);inventory()}
 if(view==='grm')cases();
 if(['project','canal'].includes(view)){
  const frame=document.createElement('iframe');frame.title=modules[view];frame.src=view+'.html?mr='+mr;$('maps').append(frame);
 }
}
