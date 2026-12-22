// Pack API 1. A scene can only produce a 100 x 14 bitmap and 40 printable
// characters. No serial commands, executable JavaScript, URLs or markup.
let packReady=false;
const packMap=new Map(),packIds=[],packGroup=categories.length;
categories.push(['Packs',packIds]);
const firstPack=72,frameSize=215;
const wireId=id=>id<firstPack?id:id+56;
const isPack=id=>packMap.has(id);
const packIndex=id=>packIds.find(n=>packMap.get(n).spec.id===id);
function verifyPackInfo(p){
 const valid=(s,n)=>typeof s==='string'&&s.trim().length&&s.length<=n&&!/[\x00-\x1f\x7f]/.test(s);
 if(!p||p.api!==1||p.format!=='vfdpack'||!['frames','script'].includes(p.kind)||
    !valid(p.id,80)||!/^([a-z][a-z0-9-]*\.)+[a-z][a-z0-9-]*$/.test(p.id)||
    !valid(p.name,48)||!valid(p.author,64)||!valid(p.description,400)||
    !valid(p.version,24)||!/^\d+\.\d+\.\d+$/.test(p.version))
  throw Error('Expected a vfdpack API 1 file with a valid ID, version and name.');
 const a=p.control;
 if(!a||!valid(a.label,28)||![a.min,a.max,a.step,a.default].every(n=>Number.isFinite(n)&&abs(n)<=10000)||
    a.min>=a.max||a.step<=0||a.default<a.min||a.default>a.max)
  throw Error('Invalid pack slider.');
 const levels=1+(a.max-a.min)/a.step,mid=(a.default-a.min)/a.step;
 if(!Number.isInteger(p.fps)||p.fps<1||p.fps>30||!Number.isInteger(p.seconds)||p.seconds<1||p.seconds>60||
    !Number.isFinite(levels)||levels<2||levels>16||abs(levels-round(levels))>1e-7||abs(mid-round(mid))>1e-7||
    round(levels)*p.fps*p.seconds>1536)
  throw Error('Invalid duration, level count or frame budget.');
 return {levels:round(levels),mid:round(mid),count:p.seconds*p.fps}
}
async function unpackStrip(base64,length){
 if(typeof base64!=='string'||base64.length>480000)throw Error('Missing or oversized frame data.');
 const src=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
 const reader=new Blob([src]).stream().pipeThrough(new DecompressionStream('gzip')).getReader();
 const data=new Uint8Array(length);let pos=0;
 for(;;){
  const {value,done}=await reader.read();if(done)break;
  if(pos+value.length>length){await reader.cancel();throw Error('Pack exceeds its declared size.')}
  data.set(value,pos);pos+=value.length
 }
 if(pos!==length)throw Error('Incomplete animation frames.');
 return data
}
function bakeScript(p,levels,count,compile){
 const draw=compile(p.script),out=new Uint8Array(215*levels*count);
 let offset=0;
 function point(x,y,v=1){
  x=Math.round(x);y=Math.round(y);
  if(x>=0&&x<100&&y>=0&&y<14){
   const i=y*100+x,j=offset+40+(i>>3),m=128>>(i&7);
   if(v)out[j]|=m;else out[j]&=~m
  }
 }
 const d={p:point,
  l(x,y,u,w,v){const n=Math.max(Math.abs(u-x),Math.abs(w-y),1);for(let a=0;a<=n;a++)point(x+(u-x)*a/n,y+(w-y)*a/n,v)},
  rect(x,y,w,h,v){for(let i=0;i<w;i++)for(let j=0;j<h;j++)point(x+i,y+j,v)},
  disk(x,y,r,v){for(let i=Math.max(0,Math.ceil(x-r));i<=Math.min(99,x+r);i++)
   for(let j=Math.max(0,Math.ceil(y-r));j<=Math.min(13,y+r);j++)if((i-x)**2+(j-y)**2<=r*r)point(i,j,v)},
  text(x,y,s){for(let i=0;i<s.length;i++)if(x+i>=0&&x+i<20&&y>=0&&y<2)out[offset+y*20+x+i]=s.charCodeAt(i)}
 };
 for(let n=0;n<levels;n++)for(let i=0;i<count;i++){
  out.fill(32,offset,offset+40);draw(d,i/p.fps,p.control.min+n*p.control.step);offset+=215
 }
 return out
}
// The worker code is always the local parser and rasterizer, never the pack.
async function prepareScript(p,levels,count){
 if(typeof p.script!=='string'||p.script.length>8192)throw Error('Invalid drawing script.');
 if(typeof Worker==='undefined'&&typeof location==='undefined')return bakeScript(p,levels,count,VfdScript.compile);
 const url=URL.createObjectURL(new Blob([scriptWorkerSource],{type:'text/javascript'}));
 let timer,w;
 try{
  w=new Worker(url);
  return await new Promise((ok,fail)=>{
   timer=setTimeout(()=>fail(Error('Script took too long. Reduce its loop count.')),4500);
   w.onerror=e=>fail(Error(e.message||'Drawing worker unavailable.'));
   w.onmessage=({data})=>data.error?fail(Error(data.error)):ok(data.bytes);
   w.postMessage({p,levels,count})
  })
 }finally{clearTimeout(timer);w?.terminate();URL.revokeObjectURL(url)}
}
function validateFrameData(data){
 let worst=0;
 for(let off=0;off<data.length;off+=frameSize){
  const tiles=new Set();
  for(let c=0;c<40;c++){
   if(data[off+c]<32||data[off+c]>126)throw Error('Use printable ASCII only in the character layer.');
   let mask=0,base=floor(c/20)*700+(c%20)*5;
   for(let j=0;j<35;j++){
    const i=base+floor(j/5)*100+j%5;
    mask=2*mask+((data[off+40+(i>>3)]>>(7-(i&7)))&1)
   }
   if(mask)tiles.add(mask)
  }
  if(tiles.size>9)throw Error('Frame '+(1+off/frameSize)+' uses '+tiles.size+' custom tiles. Use at most nine.');
  worst=max(worst,tiles.size)
 }
 return worst
}
async function prepareVfdPack(raw){
 if(typeof raw!=='string'||raw.length>500000)throw Error('Use a pack under 500 KB.');
 const spec=JSON.parse(raw),{levels,mid,count}=verifyPackInfo(spec);
 const bytes=spec.kind==='script'?await prepareScript(spec,levels,count):await unpackStrip(spec.data,frameSize*levels*count);
 const worst=validateFrameData(bytes);
 return {spec,raw,levels,mid,count,bytes,worst,digest:shaPack(raw)}
}
function registerVfdPack(pack){
 let id=packIndex(pack.spec.id);
 if(id===undefined){
  if(packIds.length>=128)throw Error('This studio already contains 128 packs.');
  id=firstPack+packIds.length;
  packIds.push(id);order.push(id);
  const b=document.createElement('button');b.style.order=id;
  b.onclick=()=>{choose(id);paused=false;redraw=true;$('pause').textContent='Pause';if(!checks.get(id).checked)$('auto').checked=false};
  $('modes').append(b);pack.button=b;
  const check=document.createElement('input'),label=document.createElement('label');
  check.type='checkbox';check.checked=false;label.append(check);$('queue').append(label);checks.set(id,check);
  pack.label=label
 }else{
  const before=packMap.get(id);pack.button=before.button;pack.label=before.label
 }
 packMap.set(id,pack);names[id]=pack.spec.name;notes[id]=pack.spec.description;
 pack.button.textContent=names[id];
 if(pack.label.replaceChildren)pack.label.replaceChildren(checks.get(id),' '+names[id]);
 return id
}
function readPackFrame(id,time){
 const {spec,count,bytes,levels}=packMap.get(id);
 const level=clamp(round(option(id,'depth')),0,levels-1);
 const f=floor((max(0,time)*spec.fps)%count),start=(level*count+f)*frameSize;
 const cells=Array.from(bytes.subarray(start,start+40)),pixels=new Uint8Array(1400);
 for(let i=0;i<1400;i++)pixels[i]=(bytes[start+40+(i>>3)]>>(7-(i&7)))&1;
 return {pixels,cells,budget:9,reduced:0,packId:id}
}
function packSlider(id){
 const {spec}=packMap.get(id),control=spec.control;
 const n=control.min+control.step*option(id,'depth');
 return spec.id==='macsboost.fan-wall'?String(round(1+3*n)):
   spec.kind==='frames'&&spec.id.startsWith('macsboost.')?round(n*100)+'%':String(+n.toFixed(4))
}
function syncPackControl(id){
 const p=packMap.get(id);
 Object.assign($('depth'),{min:0,max:p?p.levels-1:175,step:p?1:5});
 if(p)$('depthName').textContent=p.spec.control.label;
 $('tempo').max=p?150:250;
 if(p)$('tempo').min=50
}
function freezePacks(){
 return packIds.map(i=>{
  const {spec,raw,levels,mid,count,bytes,worst,digest}=packMap.get(i);
  return {spec,raw,levels,mid,count,bytes,worst,digest}
 })
}
// Only the stable manifest is written into PFP1. Keep pack sources on the PC.
function toBoard(s){
 if(!s.settings&&!s.queue.some(isPack))return s;
 const packs={},opts={};
 for(const [key,v] of Object.entries(s.settings)){
  const id=+key;
  if(id<firstPack||s.queue.includes(id))opts[wireId(id)]=v
 }
 for(const id of s.queue)if(isPack(id)){
  const {spec,digest}=packMap.get(id);
  packs[wireId(id)]={id:spec.id,version:spec.version,digest}
 }
 return {...s,settings:opts,queue:s.queue.map(wireId),packs}
}
function fromBoard(s){
 if(!s||!Array.isArray(s.queue)||!s.settings)return s;
 const opts={},mapped=new Map();
 for(const id of s.queue){
  if(!Number.isInteger(id)||id<0||id>255||(id>=firstPack&&id<128))throw Error('Invalid playlist marker.');
  if(id<128)continue;
  const need=s.packs?.[id],key=packIndex(need?.id),have=packMap.get(key);
  if(!have||have.spec.version!==need.version||have.digest!==need.digest)
   throw Error('Install the matching '+(need?.id||'animation')+' pack or import its .vfdshow file first.');
  mapped.set(id,key)
 }
 for(const [key,v] of Object.entries(s.settings))if(+key<firstPack||mapped.has(+key))opts[mapped.get(+key)??+key]=v;
 const queue=s.queue.map(i=>mapped.get(i)??i);
 if(new Set(queue).size!==queue.length)throw Error('Duplicate playlist entry.');
 return {...s,queue,settings:opts}
}
