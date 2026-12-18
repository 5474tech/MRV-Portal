'use strict';
const el=id=>document.getElementById(id);
const canal=document.querySelector('.geo').dataset.mode==='canal';
const params=new URLSearchParams(location.search);
const mr=params.get('mr')||'MR3';
const colors={manual:'#ffb454',unknown:'#c0cad1',RF:'#35ffdf',WL:'#ac88ff',area:'#4df598',zone:'#ffc068',comp:'#94b7cb',pz:'#5fd6ff',block:'#ff857c',weather:'#fff369',met:'#e8adff'};
const labels={'Current Co':'Condition','When const':'Construction','Organisati':'Organisation','Old Piezom':'Previous ID','Forest Res':'Forest reserve','ele':'Elevation','time':'Timestamp','FOR_DIST':'Forest district','FOR_TYPE':'Forest type'};
const textNode=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n};
const map=L.map('map',{minZoom:7,maxZoom:19,zoomSnap:0.25}).setView([3.25,103.28],10);
L.control.scale({imperial:false}).addTo(map);
new ResizeObserver(()=>map.invalidateSize()).observe(el('map'));
function sentinel(year){
 const legacy=year==='2016';
 const licence=legacy?'by':'by-nc-sa';
 const attribution='<a href="https://maps.eox.at/">EOX::Maps</a> / <a href="https://cloudless.eox.at/">EOxCloudless</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data '+year+') / <a href="https://creativecommons.org/licenses/'+licence+'/4.0/">CC '+licence.toUpperCase()+' 4.0</a>';
 return L.tileLayer.wms('https://tiles.maps.eox.at/wms',{
  layers:legacy?'s2cloudless_3857':'s2cloudless-'+year+'_3857',
  version:'1.1.1',format:'image/jpeg',styles:'',uppercase:true,transparent:false,
  maxNativeZoom:14,maxZoom:19,attribution,referrerPolicy:'no-referrer'
 });
}
const backgrounds={
 '2016':sentinel('2016'),'2025':sentinel('2025'),
 osm:L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
  maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'})
};
const picker=el('basemap'),message=el('base-status');
let active=null;
for(const layer of Object.values(backgrounds)){
 layer.on('loading',()=>{if(layer===active)message.textContent='Loading basemap...'});
 layer.on('load',()=>{
  if(layer!==active)return;
  const visible=layer.getContainer().querySelector('img.leaflet-tile-loaded');
  message.textContent=visible?'':'Basemap unavailable. Check connection or select another layer.';
 });
 layer.on('tileerror',()=>{if(layer===active)message.textContent='Some basemap tiles are unavailable.'});
}
function setBase(){
 if(active)active.remove();
 active=backgrounds[picker.value];
 message.textContent='';
 el('eox-note').hidden=picker.value!=='2025';
 if(active)active.addTo(map);
}
picker.onchange=()=>{setBase();sessionStorage.setItem('pprp-base',picker.value)};
const previous=sessionStorage.getItem('pprp-base');
if(previous&&Object.hasOwn(backgrounds,previous))picker.value=previous;
map.on('mousemove',e=>el('coords').textContent=e.latlng.lat.toFixed(6)+'° N   '+e.latlng.lng.toFixed(6)+'° E');
function popup(f,group){
 const box=document.createElement('div');
 box.append(textNode('b',f.properties.title),textNode('span',group));
 for(const [key,val] of Object.entries(f.properties.details)){
  if(key!=='village')box.append(textNode('div',(labels[key]||key)+' · '+(typeof val==='number'?Number(val.toFixed(3)):val)));
 }
 if(f.geometry.type==='Point'){
  const [x,y]=f.geometry.coordinates;
  box.append(textNode('div',y.toFixed(6)+'° N   '+x.toFixed(6)+'° E'));
 }
 if(f.properties.mode){
  const link=textNode('a','View readings');
  link.href='/piezometer?'+new URLSearchParams({point:f.properties.title,mr});
  box.append(link);
 }
 return box;
}
function init(data,jps){
 if(!canal){
  const points=data.pz.features;
  for(const [key,label,mode] of [['pz','PZ / Logger','Logger'],['manual','PZ / Manual','Manual'],['unknown','PZ / Unconfirmed','Unknown']]){
   data[key]={type:'FeatureCollection',label,features:points.filter(f=>(f.properties.mode||'Unknown')===mode)};
  }
  for(const key of ['RF','WL']){
   data[key]={type:'FeatureCollection',label:key==='RF'?'JPS Rainfall':'JPS Water Level',
    features:jps.features.filter(f=>f.properties.types.includes(key))};
  }
 }
 const keys=canal?['area','comp','block']:['area','zone','comp','pz','manual','unknown','block','weather','met','RF','WL'];
 const shapes={WL:'polygon(50% 0,100% 100%,0 100%)',manual:'polygon(50% 0,100% 50%,50% 100%,0 50%)',pz:'inset(0)'};
 function icon(key,small=false){
  const size=key==='WL'?(small?12:18):11;
  const shape=shapes[key];
  return L.divIcon({className:'geo-symbol '+key,iconSize:[size,size],
   html:'<div style="width:100%;height:100%;background:'+colors[key]+';clip-path:'+shape+'"></div>'});
 }
 const groups={},checks={},counts={},index=[];
 const dual=item=>item.feature.properties.types?.length===2;
 const combined=()=>!canal&&checks.RF.checked&&checks.WL.checked;
 const category=el('category');
 const categoryOf=f=>f.properties.details.Category||'Unclassified';
 if(category){
  const totals={};
  for(const f of data.block.features){const c=categoryOf(f);totals[c]=(totals[c]||0)+1}
  for(const [name,n] of Object.entries(totals))category.add(new Option(name+' ('+n+')',name));
 }
 for(const [i,key] of keys.entries()){
  const hydro=key==='RF'||key==='WL';
  const layer=data[key],color=colors[key],station=['weather','met'].includes(key);
  const pane=map.createPane(key);
  pane.style.zIndex=401+i;
  const group=groups[key]=L.geoJSON(null,{
   pane:key,
   style:{color,weight:key==='area'?2.3:1,opacity:key==='comp'?0.6:1,fillOpacity:key==='zone'?0.18:key==='area'?0.12:0.025},
   pointToLayer:(f,pos)=>shapes[key]?L.marker(pos,{pane:key,icon:icon(key),title:f.properties.title}):L.circleMarker(pos,{pane:key,radius:hydro?10:station?8:4.5,weight:1.2,color:'#061915',fillColor:color,fillOpacity:1}),
   onEachFeature:(f,item)=>{
    item.bindPopup(()=>popup(f,layer.label));
    item.bindTooltip(textNode('span',f.properties.title),{permanent:station,direction:'right',offset:[7,0]});
    index.push({key,item,f,query:[f.properties.title,...Object.values(f.properties.details)].join(' ').toLowerCase()});
   }
  }).addData(layer);
  const label=document.createElement('label'),check=checks[key]=document.createElement('input');
  check.type='checkbox';check.checked=key!=='comp';
  const dot=document.createElement('i');dot.style.background=color; if(shapes[key]){dot.style.clipPath=shapes[key];dot.style.borderRadius='0'}
  counts[key]=textNode('b',layer.features.length);
  label.append(check,dot,document.createTextNode(layer.label),counts[key]);
  el('geo-layers').append(label);
 }
 function update(){
  let total=0;
  if(!canal){
   groups.WL.eachLayer(item=>item.setIcon(icon('WL',combined()&&dual(item))));
   if(combined())total-=data.WL.features.filter(f=>f.properties.types.length===2).length;
  }
  for(const key of keys){
   const g=groups[key];
   if(checks[key].checked){g.addTo(map);total+=g.getLayers().length}
   else g.remove();
  }
  el('map-state').textContent=total+' features in active layers';
  search();
 }
 function fit(){
  const bounds=L.latLngBounds([]);
  for(const key of keys)if(checks[key].checked)bounds.extend(groups[key].getBounds());
  if(bounds.isValid())map.fitBounds(bounds,{padding:[28,28],maxZoom:16,animate:false});
 }
 function search(){
  const query=el('find').value.trim().toLowerCase();
  const results=el('matches');results.replaceChildren();
  const found=index.filter(r=>!(r.key==='RF'&&combined()&&dual(r.item))&&checks[r.key].checked&&groups[r.key].hasLayer(r.item)&&r.query.includes(query)&&(!canal||r.key==='block'));
  if(!found.length){results.textContent='No matching features in active layers';return}
  const entries=query?found:found.filter(r=>canal||['weather','met','RF','WL'].includes(r.key));
  for(const {item,f,key} of entries.slice(0,60)){
   const b=textNode('button',f.properties.title+' · '+(key==='block'?categoryOf(f):dual(item)&&combined()?'JPS RF + WL':data[key].label));
   b.onclick=()=>{
    if(item.getLatLng)map.setView(item.getLatLng(),16,{animate:false});
    else map.fitBounds(item.getBounds(),{padding:[35,35],maxZoom:16,animate:false});
    item.openPopup();
   };
   results.append(b);
  }
  if(entries.length>60)results.append(textNode('small','First 60 of '+entries.length+' · Refine search'));
 }
 if(category)category.onchange=()=>{
  const group=groups.block;
  for(const {key,item,f} of index)if(key==='block'){
   if(!category.value||categoryOf(f)===category.value)group.addLayer(item);
   else group.removeLayer(item);
  }
  counts.block.textContent=group.getLayers().length;
  checks.block.checked=true;
  update();
  map.fitBounds(group.getBounds(),{padding:[30,30],maxZoom:16});
 };
 for(const check of Object.values(checks))check.onchange=update;
 el('extent').onclick=fit;
 el('find').oninput=search;
 update();fit();setBase();
 const focus=index.find(r=>r.f.properties.mode&&r.f.properties.title===params.get('point'));
 if(focus){map.setView(focus.item.getLatLng(),16,{animate:false});focus.item.openPopup()}
}
Promise.all([fetch('/project-map/data?mr='+encodeURIComponent(mr)).then(r=>r.json()),
 canal?null:fetch('/project-map/jps').then(r=>r.json())]).then(([data,jps])=>init(data,jps)).catch(err=>{
 el('map-state').textContent='Unable to load map. Sign in again and reload.';console.error(err);
});
