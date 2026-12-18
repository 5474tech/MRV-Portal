function setupScan(form,sync){
 const items=JSON.parse(document.getElementById('scan-items').textContent);
 const f=form.elements,zone=document.getElementById('dropzone'),save=document.getElementById('asset-save');
 const status=document.getElementById('scan-status'),preview=document.getElementById('preview');
 const output=document.getElementById('recognised');
 let url,seq=0;
 const requested=new URLSearchParams(location.search).get('asset');
 function choose(){
  const item=items.find(a=>String(a.id)===f.target.value);
  for(const key of ['version','unit','location','place','battery'])f[key].value=item?.[key]??'';
  f.review.checked=false;
  sync();
 }
 f.target.onchange=choose;
 zone.ondragover=e=>{e.preventDefault();zone.classList.add('drag')};
 zone.ondragleave=()=>zone.classList.remove('drag');
 zone.ondrop=e=>{
  e.preventDefault();zone.classList.remove('drag');
  if(e.dataTransfer.files.length!==1){status.textContent='Drop one file at a time.';return}
  f.scan.files=e.dataTransfer.files;
  read();
 };
 f.scan.onchange=read;
 save.disabled=true;
 async function read(){
  const current=++seq,file=f.scan.files[0];
  save.disabled=true;output.textContent='';preview.replaceChildren();
  if(url)URL.revokeObjectURL(url);
  for(const k of ['number','inspected','officer','condition','result','notes','changed','software','cable','cable_state','target'])f[k].value='';
  choose();
  if(!file||file.size>15*1024*1024){status.textContent='Choose one file up to 15 MB.';return}
  const pdf=/\.pdf$/i.test(file.name);
  if(!pdf&&!/\.(png|jpe?g)$/i.test(file.name)){status.textContent='Choose PDF, JPG or PNG.';return}
  url=URL.createObjectURL(file);
  const view=document.createElement(pdf?'object':'img');
  view.id='scan-view';
  if(pdf){view.type='application/pdf';view.data=url;view.textContent='Open your original PDF to verify the fields.'}
  else{view.src=url;view.alt='Uploaded inspection'}
  preview.append(view);
  status.textContent='Reading your form locally…';
  const data=new FormData();data.set('csrf',f.csrf.value);data.set('scan',file);
  try{
   const response=await fetch('/assets/recognise',{method:'POST',body:data});
   if(response.redirected)throw Error('Sign in again.');
   const info=await response.json();
   if(current!==seq)return;
   if(!response.ok)throw Error(info.error||'Unable to read form.');
   output.textContent=info.text||'No readable text';
   const id=info.matches.length===1?String(info.matches[0]):'';
   const conflict=info.matches.length>1||(requested&&id&&requested!==id);
   f.target.value=conflict?'':id;
   choose();
   for(const [k,v] of Object.entries(info.fields))f[k].value=v||'';
   status.textContent=(conflict?'Conflicting IDs. Select the correct asset manually.':id?'Suggested asset found. Verify the ID.':'No unique match. Select the asset manually.')+' Review and complete all fields before saving.';
   save.disabled=false;
  }catch(error){if(current===seq)status.textContent=error.message}
 }
 save.onclick=async()=>{
  if(!form.reportValidity()||!confirm('Save this inspection and the original file for '+f.target.selectedOptions[0].text+'?'))return;
  const data=new FormData(form);data.set('intent','save');
  save.disabled=true;
  try{
   const res=await fetch('/assets/'+f.target.value+'/inspect',{method:'POST',body:data});
   if(res.redirected)throw Error('Session expired. Sign in again.');
   if(res.status===409)throw Error('Asset changed. Reload and review.');
   const body=await res.json();
   if(!res.ok)throw Error(body.error||'Check the inspection details.');
   location.assign(body.url);
  }catch(e){status.textContent=e.message;status.scrollIntoView();save.disabled=false}
 };
}
