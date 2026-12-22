// Catalog, local installation and portable show UI. Use DOM text nodes for
// external names and descriptions. Never put a downloaded pack into srcdoc.
const packHistory=new Map(),registryKey='phosphor4.library',rotationKey='phosphor4.queue';
let packBusy=false,previewTimer,editing;
const buttonOf=(title,action,hint=title)=>{
 const b=document.createElement('button');b.type='button';b.textContent=title;b.title=hint;b.onclick=action;return b
};
function notifyPack(message='',error=false,where='packNote'){
 const target=$(where);target.textContent=message;target.classList.toggle('problem',error)
}
function offer(name,data,type='application/json'){
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob([data],{type}));
 a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function packSave(p){
 const slug=p.spec.id.replace(/^macsboost\./,'');
 offer(slug+'.vfdpack',p.raw)
}
function saveRotation(){
 if(!packReady)return;
 try{localStorage.setItem(rotationKey,JSON.stringify(order.filter(i=>checks.get(i).checked).map(i=>isPack(i)?packMap.get(i).spec.id:i)))}catch{}
}
function sortQueue(ids){
 const head=new Set(ids);
 order.splice(0,order.length,...ids,...order.filter(i=>!head.has(i)))
}
function updateActive(){
 if(!packReady)return;
 const b=$('toggleActive'),check=checks.get(mode);
 b.hidden=!check;
 if(check){
  b.textContent=check.checked?'✓ In playlist':'+ Add to playlist';
  b.title=check.checked?'Remove from playlist':'Add to playlist';b.setAttribute('aria-pressed',String(check.checked))
 }
}
function updatePlaylist(){
 if(!packReady)return;
 updateActive();
 const ids=order.filter(i=>checks.get(i).checked),box=$('pickedScenes'),scroll=box.scrollTop;box.replaceChildren();
 let total=0;
 ids.forEach((id,j)=>{
  const n=option(id,'length')||+$('duration').value;total+=n;
  const row=document.createElement('div'),title=document.createElement('b'),duration=document.createElement('span');
  row.className='picked';title.textContent=(j+1)+'. '+names[id];duration.textContent=n+' s';row.append(title,duration);
  for(const dir of [-1,1]){
   const label='Move '+names[id]+(dir<0?' up':' down');
   const b=buttonOf(dir<0?'↑':'↓',()=>{
    [ids[j],ids[j+dir]]=[ids[j+dir],ids[j]];sortQueue(ids);remember()
   },label);
   b.setAttribute('aria-label',label);b.disabled=j+dir<0||j+dir>=ids.length;row.append(b)
  }
  const remove=buttonOf('×',()=>{checks.get(id).checked=false;remember()});
  remove.setAttribute('aria-label','Remove '+names[id]);row.append(remove);box.append(row)
 });
 box.scrollTop=scroll;
 $('playlistTotal').textContent=ids.length+' scenes · '+floor(total/60)+':'+String(total%60).padStart(2,'0')+' before transitions';
 $('runQueue').disabled=!ids.length;$('exportShow').disabled=!ids.length
}
function playOne(id){
 $('packDialog').close();$('auto').checked=false;paused=false;$('pause').textContent='Pause';
 refreshStudio.clear?.();showGroup(packGroup);choose(id);
 document.querySelector('.panel').scrollIntoView({block:'nearest'})
}
function flushLibrary(){
 const records=packIds.flatMap(i=>{
  const p=packMap.get(i),previous=packHistory.get(p.spec.id);
  return p.raw===bundledPacks[i-firstPack]&&!previous?[]:[{raw:p.raw,previous}]
 });
 try{localStorage.setItem(registryKey,JSON.stringify(records));return true}catch{return false}
}
function addPack(p){
 const old=packMap.get(packIndex(p.spec.id));
 if(old&&old.digest!==p.digest)packHistory.set(p.spec.id,old.raw);
 const id=registerVfdPack(p);
 if(mode===id){syncTune(id);$('now').textContent=names[id];$('desc').textContent=notes[id];redraw=true}
 refreshStudio();updatePlaylist();
 return id
}
function acceptPack(p){
 const before=packMap.get(packIndex(p.spec.id));
 if(before&&before.digest!==p.digest&&!confirm('Replace '+before.spec.name+' '+before.spec.version+' with '+p.spec.name+' '+p.spec.version+'? You can undo this in Packs.'))return;
 addPack(p);
 const saved=flushLibrary();
 openPacks();notifyPack(p.spec.name+(saved?' is installed. Select Play to preview.':' is available this session. Browser storage is full or disabled. Export a show to keep it.'),!saved)
}
function exportShowFile(){
 const cfg=snapshot(),dialog=$('packDialog').open,where=dialog?'packNote':'fileStatus';
 if(!cfg.queue.length)return notifyPack('Add a scene to the playlist before exporting.',true,where);
 const sources=cfg.queue.filter(isPack).map(id=>packMap.get(id).raw);
 offer('Phosphor.vfdshow',JSON.stringify({format:'vfdshow',api:1,show:toBoard(cfg),sources}));
 notifyPack('Exported '+cfg.queue.length+' scenes, including '+sources.length+' pack files. This copy contains messages and feed locations.',false,where)
}
async function withPackJob(fn,status='packNote'){
 if(packBusy||managing){notifyPack('Wait for the current operation to finish.',true,status);return}
 packBusy=true;
 try{await fn()}catch(e){notifyPack(e.message||String(e),true,status)}
 finally{packBusy=false}
}
async function importShowFile(file){
 if(port)throw Error('Disconnect live output before importing display settings.');
 if(file.size>6*1024*1024)throw Error('Show exceeds 6 MiB.');
 const {format,api,show:s,sources}=JSON.parse(await file.text());
 const record=x=>x&&typeof x==='object'&&!Array.isArray(x);
 if(format!=='vfdshow'||api!==1||!record(s)||s.v!==1||!record(s.prefs)||!record(s.settings)||!record(s.output)||
    !families.some(d=>d.id===s.output.family)||!Array.isArray(s.queue)||!s.queue.length||s.queue.length>198||
    !Array.isArray(sources)||sources.length>128||!record(s.packs)||new Set(s.queue).size!==s.queue.length||
    s.queue.some(i=>!Number.isInteger(i)||!(i>=128&&i<=255||i<firstPack&&checks.has(i))))
  throw Error('Invalid or unsupported Phosphor show.');
 const ids=s.queue.filter(i=>i>=128);
 if(ids.length!==sources.length||!ids.every(i=>record(s.packs[i]))||
    new Set(ids.map(i=>s.packs[i].id)).size!==ids.length)throw Error('Invalid pack manifest.');
 if(!confirm('Replace this browser’s playlist and settings with '+s.queue.length+' scenes? The included '+ids.length+' packs will also be installed.'))return;
 const prepared=[];
 for(const [j,id] of ids.entries()){
  const p=await prepareVfdPack(sources[j]),v=s.packs[id];
  if(p.spec.id!==v.id||p.spec.version!==v.version||p.digest!==v.digest)throw Error('Pack identity mismatch. No changes applied.');
  prepared.push(p)
 }
 if(packIds.length+prepared.filter(p=>packIndex(p.spec.id)===undefined).length>128)throw Error('Too many packs installed.');
 if(port||managing)throw Error('Disconnect before changing settings.');
 prepared.forEach(addPack);const saved=flushLibrary();
 restoreShow(s);
 if(location.protocol==='file:')$('online').checked=false;
 if($('packDialog').open)$('packDialog').close();
 $('playlistPanel').open=true;$('playlistPanel').scrollIntoView({block:'nearest'});
 notifyPack('Loaded '+s.queue.length+' scenes.'+(saved?'':' Pack changes are available this session only.'),!saved,'fileStatus')
}
function previewStrip(canvas,p,time){
 const ctx=canvas.getContext('2d'),base=frameSize*(p.mid*p.count+floor(time*p.spec.fps)%p.count);
 ctx.clearRect(0,0,600,85);ctx.fillStyle='#91ffdb';
 for(let y=0;y<14;y++)for(let x=0;x<100;x++){
  const i=y*100+x,c=floor(y/7)*20+floor(x/5);
  if((p.bytes[base+40+(i>>3)]&(128>>(i%8)))||(rom[p.bytes[base+c]]?.[x%5]&(1<<(y%7))))
   ctx.fillRect(x*5+floor(x/5)*5+3,y*5+floor(y/7)*10+2,4,4)
 }
}
function packRow(container,spec,buttons,p){
 const row=document.createElement('div'),body=document.createElement('div'),b=document.createElement('b'),small=document.createElement('small'),actions=document.createElement('div');
 row.className='packRow';body.className='packBody';actions.className='packButtons';
 if(p){
  const c=document.createElement('canvas');c.width=600;c.height=85;
  previewStrip(c,p,.4);row.append(c)
 }
 b.textContent=spec.name;small.textContent=(spec.author||spec.id)+' · v'+spec.version+(p?' · '+p.worst+' tiles':'');
 body.append(b,small);row.title=spec.description||spec.name;
 actions.append(...buttons);row.append(body,actions);container.append(row)
}
function listInstalled(){
 const area=$('packList');area.replaceChildren();
 $('packCount').textContent=packIds.length+' installed · works offline';
 for(const id of packIds){
  const p=packMap.get(id),buttons=[buttonOf('Play',()=>playOne(id)),buttonOf('Download',()=>packSave(p))];
  if(p.spec.kind==='script')buttons.push(buttonOf('Edit',()=>{editScript(p.spec);openPacks('editor')}));
  if(packHistory.has(p.spec.id))buttons.push(buttonOf('Undo',()=>withPackJob(async()=>acceptPack(await prepareVfdPack(packHistory.get(p.spec.id))))));
  packRow(area,p.spec,buttons,p)
 }
}
function openPacks(tab='library'){
 const dialog=$('packDialog');
 if(!dialog.open)dialog.showModal();
 for(const b of dialog.querySelectorAll('[data-packtab]')){
  const active=b.dataset.packtab===tab;
  b.setAttribute('aria-pressed',active);$(b.dataset.packtab).hidden=!active
 }
 if(tab==='library')listInstalled();
 if(tab!=='editor')clearInterval(previewTimer);
 notifyPack();dialog.scrollTop=0
}
function downloadStudio(){openPacks('offline')}
async function readSource(url,limit=500000){
 const u=new URL(url);
 if(u.protocol!=='https:'||u.username||u.password||u.port||
    !(u.hostname==='raw.githubusercontent.com'||u.hostname.endsWith('.github.io')))
  throw Error('Use an HTTPS GitHub Pages or raw.githubusercontent.com URL.');
 const timer=new AbortController(),alarm=setTimeout(()=>timer.abort(),15000);
 try{
  const r=await fetch(u,{signal:timer.signal,credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'});
  if(!r.ok)throw Error('GitHub returned '+r.status+'. Check the URL or import a file.');
  const reader=r.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
  let size=0,raw='';
  for(;;){
   const {value,done}=await reader.read();if(done)break;
   if((size+=value.length)>limit){await reader.cancel();throw Error('File is too large.')}
   raw+=decoder.decode(value,{stream:true})
  }
  return raw+decoder.decode()
 }finally{clearTimeout(alarm)}
}
async function checkCatalog(){
 const area=$('remoteResults');area.replaceChildren();notifyPack('Reading GitHub…');
 const url=$('packURL').value.trim(),raw=await readSource(url),catalog=JSON.parse(raw);
 if(catalog.format==='vfdpack'){
  const p=await prepareVfdPack(raw);
  packRow(area,p.spec,[buttonOf('Install',()=>acceptPack(p)),buttonOf('Download',()=>packSave(p))],p);
  notifyPack('Verified format and drawing limits. Check that you trust this source.');return
 }
 if(catalog.format!=='vfdcatalog'||catalog.api!==1||!Array.isArray(catalog.packs)||catalog.packs.length>128)
  throw Error('Expected a vfdcatalog API 1 index or a single pack.');
 const cards=document.createDocumentFragment();
 for(const item of catalog.packs){
  if(!item||typeof item.file!=='string'||!/^[-A-Za-z0-9_.]+\.vfdpack$/.test(item.file)||!/^([\da-f]{64})$/.test(item.sha256)||
     typeof item.id!=='string'||typeof item.name!=='string'||typeof item.version!=='string')throw Error('Invalid catalog entry.');
  const before=packMap.get(packIndex(item.id)),same=before?.digest===item.sha256;
  const get=async save=>{
   notifyPack('Checking '+item.name+'…');
   const source=await readSource(new URL(item.file,url));
   if(shaPack(source)!==item.sha256)throw Error('File and catalog checksum differ. Previous version kept.');
   const p=await prepareVfdPack(source);
   if(item.id!==p.spec.id||item.version!==p.spec.version||item.name!==p.spec.name)throw Error('Catalog metadata mismatch.');
   if(save){packSave(p);notifyPack('Download ready.')}else acceptPack(p)
  };
  const action=buttonOf(same?'Installed':before?'Update':'Install',()=>withPackJob(()=>get(false)));
  action.disabled=same;
  packRow(cards,item,[action,buttonOf('Download',()=>withPackJob(()=>get(true)))])
 }
 area.append(cards);notifyPack(catalog.packs.length+' available. Choose an item to download or install.')
}
function editScript(p){
 editing=p||null;
 $('editName').value=p?.name||'Pulse Train';$('editLabel').value=p?.control.label||'Wave height';$('editSource').value=p?.script||VfdScript.example;
 clearInterval(previewTimer);$('editPreview').hidden=true
}
async function previewScript(action){
 const name=$('editName').value.trim(),slug=name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');
 const existing=editing?.name===name?editing:null;
 const spec={format:'vfdpack',api:1,id:existing?.id||'local.scene-'+slug,name,version:existing?.version||'1.0.0',
  author:existing?.author||'Local',description:existing?.description||'Created in Phosphor Studio',kind:'script',
  control:{min:0,max:5,step:1,default:3,...existing?.control,label:$('editLabel').value.trim()},
  fps:existing?.fps||16,seconds:existing?.seconds||8,script:$('editSource').value};
 notifyPack('Checking the script and tile count…');
 const p=await prepareVfdPack(JSON.stringify(spec,null,2)+'\n');
 clearInterval(previewTimer);
 if(action==='install'){acceptPack(p);return}
 if(action==='save')packSave(p);
 notifyPack('Ready · '+p.worst+' of 9 tiles · '+p.count+' frames per slider setting');
 if(!$('editor').hidden&&$('packDialog').open){
  $('editPreview').hidden=false;
  const start=performance.now(),show=()=>previewStrip($('editPreview'),p,(performance.now()-start)/1000);
  show();previewTimer=setInterval(show,1000/p.spec.fps)
 }
}
function bindPackTools(){
 $('toggleActive').onclick=()=>{
  const b=checks.get(mode);if(!b)return;
  const ids=order.filter(i=>checks.get(i).checked);if(!b.checked)sortQueue([...ids,mode]);
  b.checked=!b.checked;remember()
 };
 $('noScenes').onclick=()=>{for(const box of checks.values())box.checked=false;$('auto').checked=false;remember()};
 $('runQueue').onclick=()=>{
  const id=order.find(i=>checks.get(i).checked);
  if(id!==undefined){choose(id);$('auto').checked=true;paused=false;$('pause').textContent='Pause';document.querySelector('.panel').scrollIntoView({block:'nearest'})}
 };
 $('exportShow').onclick=$('backupHere').onclick=exportShowFile;
 $('importShow').onclick=$('restoreHere').onclick=()=>$('showFile').click();
 $('showFile').onchange=e=>{
  const f=e.target.files[0];e.target.value='';
  if(f)withPackJob(()=>importShowFile(f),$('packDialog').open?'packNote':'fileStatus')
 };
 for(const b of document.querySelectorAll('[data-packtab]'))b.onclick=()=>openPacks(b.dataset.packtab);
 $('closePack').onclick=()=>$('packDialog').close();
 $('packDialog').onclose=()=>clearInterval(previewTimer);
 $('singleFile').onclick=()=>{
  const html=studioTemplate.replace('const onBridge='+'true;','const onBridge='+'false;');
  offer('Phosphor.html','<!doctype html>'+html,'text/html;charset=utf-8')
 };
 if(onBridge||location.hostname!=='macsboost.github.io')$('zipLink').href='https://macsboost.github.io/phosphor/Phosphor-4-Offline.zip';
 $('localPack').onclick=()=>$('packFile').click();
 $('packFile').onchange=e=>{
  const files=[...e.target.files];e.target.value='';
  withPackJob(async()=>{
   for(const f of files){
    if(f.size>500000)throw Error('File exceeds 500 KB.');
    acceptPack(await prepareVfdPack(await f.text()))
   }
  })
 };
 $('checkPacks').onclick=()=>withPackJob(checkCatalog);
 $('defaultPacks').onclick=()=>{$('packURL').value=$('packURL').defaultValue};
 $('editReset').onclick=()=>{notifyPack();editScript()};
 $('testPack').onclick=()=>withPackJob(()=>previewScript('preview'));
 $('usePack').onclick=()=>withPackJob(()=>previewScript('install'));
 $('savePack').onclick=()=>withPackJob(()=>previewScript('save'));editScript()
}
async function startStudio(){
 const errors=[];
 try{
  const builtins=await Promise.all(bundledPacks.map(prepareVfdPack));
  for(const p of builtins)registerVfdPack(p)
 }catch(e){errors.push('Included packs need a current browser with gzip support. '+e.message)}
 let rotation;
 try{
  rotation=JSON.parse(localStorage.getItem(rotationKey));
  const records=JSON.parse(localStorage.getItem(registryKey));
  if(Array.isArray(records))for(const r of records.slice(0,128)){
   try{
    const p=await prepareVfdPack(r.raw);registerVfdPack(p);
    if(r.previous)packHistory.set(p.spec.id,r.previous)
   }catch(e){errors.push('Skipped an invalid local pack. '+e.message)}
  }
 }catch{}
 if(Array.isArray(rotation)){
  const ids=[...new Set(rotation.map(v=>typeof v==='string'?packIndex(v):v).filter(i=>checks.has(i)))];
  sortQueue(ids);for(const [i,b] of checks)b.checked=ids.includes(i)
 }else if(packIds.length){
  let first=true;try{first=!localStorage.getItem('phosphor13')}catch{}
  if(first){$('duration').value='8';for(const [i,b] of checks)b.checked=isPack(i);sortQueue(packIds)}
 }
 if(packIds.length){showGroup(packGroup);choose(packIds[0])}
 if(!onBridge&&(location.protocol==='file:'||!navigator.onLine||['localhost','127.0.0.1'].includes(location.hostname)))$('online').checked=false;
 initOutput();setupStudio();bindPackTools();packReady=true;updatePlaylist();refreshStudio();
 if(errors.length){$('displaySetup').open=true;$('status').textContent=errors.join(' ')}
 if(!onBridge&&location.protocol==='https:'&&location.hostname==='macsboost.github.io'&&'serviceWorker' in navigator){
  navigator.serviceWorker.register('./sw.js',{scope:'./'}).catch(()=>{})
 }
}
