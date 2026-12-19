// Exercise the browser encoder with independent display command decoders.
const fs=require('node:fs'),assert=require('node:assert/strict');
const items={},el=id=>items[id]??={children:[],append(){},getContext(){},style:{},checked:false,value:''};
const doc={getElementById:el,createElement:()=>({style:{},append(){},getContext(){}}),addEventListener(){}};
const source=fs.readFileSync(__dirname+'/Phosphor.html','utf8').split('<script>')[1].split('}tick()')[0]+'}';
const app=new Function('window','document',source+`
 return {names,families,outputFrame,choose,reset,crawl:()=>crawl,romDots,vfdDefine,glyphCapacity,renderPlaylist,
  set(d,geometry,order){
   $('family').value=d.id;$('geometry').value=geometry;$('baud').value=d.baud;
   $('framing').value=d.formats[0];$('rowOrder').value=order;applyDisplay()
  }
 }`)({addEventListener(){}},doc);
for(const [id,lo,hi] of [['tempo',25,250],['depth',0,175],['limit',1,8],['length',0,60]]){
 el(id).min=lo;el(id).max=hi
}
el('light').value='8';el('speed').value='16';el('gain').value='1.3';el('msg').value='HERE COMES THE SUN';el('profile').value='A';
el('customGlyphs').checked=true;el('showPeaks').checked=true;el('boardText').value='abc{|}~';
const dots=(...indices)=>Array.from({length:35},(_,i)=>+indices.includes(i)).join('');
const mark=dots(2,7,12,17,32); // CU40026 manual, pp. 7–8
assert.deepEqual(app.vfdDefine('noritake',176,[mark]),[27,67,176,132,16,2,0,1]);
assert.deepEqual(app.vfdDefine('matrix',6,[dots(0,9,11,33)]),[254,78,6,16,1,8,0,0,0,2,0]);
assert.deepEqual(app.vfdDefine('epson110',97,[dots(0,9,11,33),mark]),[27,38,1,97,98,5,64,16,0,1,32,5,0,0,121,0,0]);
assert.throws(()=>app.vfdDefine('matrix',7,[mark,mark]),RangeError);
assert.throws(()=>app.vfdDefine('noritake',27,[mark]),RangeError);
assert.throws(()=>app.vfdDefine('epson210',32,[mark]),RangeError);
assert.equal(app.glyphCapacity('ansi'),0);

let frames=0,loads=0;
function simulator(id,w,h){
 const epson=id.startsWith('epson'),matrix=id==='matrix';
 const start=epson?97:matrix?0:176,capacity=epson?30:matrix?8:16;
 assert.equal(app.glyphCapacity(id),capacity);
 const memory=new Map(),display=Array(w*h).fill(start);
 let active=true,volatile=!matrix;
 function define(code,read){
  assert(code>=start&&code<start+capacity);
  assert(!display.includes(code),'rewrote a visible glyph on '+id);
  memory.set(code,Array.from({length:35},(_,j)=>read(j%5,Math.floor(j/5))).join(''));loads++
 }
 return bytes=>{
  assert(bytes.length<=512&&bytes.every(b=>Number.isInteger(b)&&b>=0&&b<=255));
  let i=0,x=-1,y=-1;frames++;
  while(i<bytes.length){
   const b=bytes[i++];
   if(matrix&&b===254){
    const cmd=bytes[i++];
    if(cmd===71){x=bytes[i++]-1;y=bytes[i++]-1}
    else if(cmd===147){assert.equal(bytes[i++],0);volatile=true}
    else if(cmd===78){
     assert(volatile);
     const slot=bytes[i++],rows=bytes.slice(i,i+8);i+=8;
     assert.equal(rows[7],0);assert(rows.every(v=>v<32));
     define(slot,(x,y)=>rows[y]>>(4-x)&1);x=-1
    }else assert([82,75,84].includes(cmd));
   }else if(epson&&b===31){
    const cmd=bytes[i++];
    if(cmd===36){x=bytes[i++]-1;y=bytes[i++]-1}
    else if(cmd===67){assert.equal(id,'epson110');assert.equal(bytes[i++],0)}
    else assert.equal(cmd,1);
   }else if(epson&&b===27){
    const cmd=bytes[i++];
    if(cmd===37){active=Boolean(bytes[i++]);continue}
    assert.equal(cmd,38);assert.equal(bytes[i++],1);
    let start=bytes[i++],end=bytes[i++];assert(start<=end);
    for(let code=start;code<=end;code++){
     assert.equal(bytes[i++],5);
     const data=bytes.slice(i,i+5);i+=5;
     assert(data.every(v=>v<128));define(code,(x,y)=>data[x]>>(6-y)&1)
    }
    x=-1
   }else if(id==='noritake'&&b===27){
    const cmd=bytes[i++];
    if(cmd===72){const pos=bytes[i++];x=pos%w;y=Math.floor(pos/w)}
    else{
     assert.equal(cmd,67);
     const code=bytes[i++],data=bytes.slice(i,i+5);i+=5;
     assert(data[4]<8);
     define(code,(x,y)=>data[Math.floor((5*y+x)/8)]>>((5*y+x)%8)&1);x=-1
    }
   }else if(id==='noritake'&&[17,22,24].includes(b))continue;
   else{
    assert(x>=0&&x<w&&y>=0&&y<h);
    if(active&&b>=start&&b<start+capacity)assert(memory.has(b));
    else assert(b>=32&&b<127);
    display[y*w+x++]=b
   }
  }
  assert.equal(i,bytes.length);
  return display.map(c=>active&&memory.has(c)?memory.get(c):c)
 }
}
(async()=>{
 for(const d of app.families.filter(d=>!['iee','ansi'].includes(d.id)))for(const geometry of d.layouts){
  const [w,h]=geometry.split('x').map(Number),check=simulator(d.id,w,h);
  for(const order of ['normal','reverse']){
   const before=loads;
   app.set(d,geometry,order);
   function frame(m,t){
    const r=app.outputFrame(m,t),shown=check(r.out);
    assert.deepEqual(shown,r.cells);
    return r
   }
   for(const m of app.names.keys()){
    if(m===57)continue;
    app.choose(m);
    for(const time of [0,.37,.62,1.18,1.75,2.23])frame(m,time)
   }
   assert(loads>before);
   app.reset();app.choose(2);
   let moved=0;
   for(let j=0;j<1200;j++){
    const r=frame(2,j/16),c=app.crawl();
    const pos=c.pos-(w*5-1),row=order==='normal'?h-1:0;
    assert.equal(r.reduced,0,'ticker escaped mask budget');
    for(let x=0;x<w;x++){
     const mask=r.cells[row*w+x],bits=typeof mask==='string'?mask:app.romDots[mask];
     for(let k=0;k<35;k++)assert.equal(+bits[k],(c.strip[pos+x*5+k%5]||0)>>Math.floor(k/5)&1);
    }
    moved++;if(c.done)break
   }
   assert(moved<1200&&moved>=w*5,[d.id,geometry,order,moved,app.crawl().strip.length]);
   app.choose(57);
   assert.equal(String.fromCharCode(...frame(57,0).cells.slice(order==='reverse'?w*(h-1):0)).trim(),'abc{|}~');
   assert.equal(frame(57,0).out.length,0);
   el('customGlyphs').checked=false;
   app.choose(12);assert(frame(12,.37).cells.every(Number.isInteger));
   el('customGlyphs').checked=true
  }
  const output={family:d.id,geometry,baud:d.baud,framing:d.formats[0]};
  const prefs={customGlyphs:true,msg:'HERE COMES THE SUN',duration:1,rate:10,speed:16,cuts:false};
  const records=[];
  const queue=[12,24,1,3,61,62,63,64,65,66,67,68,69,70,71];
  await app.renderPlaylist({queue,prefs,output},(ms,data)=>{if(data.length)records.push(data)});
  const initial=loads;
  for(let lap=0;lap<2;lap++)for(const bytes of records)check(bytes);
  assert(loads>initial)
 }
 console.log('PASS',frames,'display frames and',loads,'off-screen custom glyph definitions including saved loops')
})().catch(e=>{console.error(e);process.exitCode=1});
