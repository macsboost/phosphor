'use strict';
// Run with node profiles.test.cjs. Exercise the module shipped in the page.
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync(__dirname+'/Phosphor.html','utf8');
const match=html.match(/\/\/ BEGIN VFD PROFILES([\s\S]*?)\/\/ END VFD PROFILES/);
assert(match,'Cannot find the display library in Phosphor.html');
const {vfdProfiles,vfdEncode}=new Function(match[1]+'\nreturn {vfdProfiles,vfdEncode}')();
const setup={
 epson110:[31,1,31,67,0,27,37,0],epson210:[31,1,27,37,0],matrix:[254,82,254,75,254,84],
 noritake:[17,22,24],ansi:[27,91,63,55,108,27,91,63,50,53,108]
};
const count=Array(40).fill(32);
for(const [id,w,h,expected] of [
 ['epson110',20,2,[31,36,20,2]],['epson210',20,2,[31,36,20,2]],
 ['matrix',16,2,[254,71,16,2]],['matrix',20,4,[254,71,20,4]],
 ['noritake',40,2,[27,72,79]],['ansi',40,4,[27,91,52,59,52,48,72]]
]){
 const old=Array(w*h).fill(32),cells=old.slice();
 cells[cells.length-1]=65;
 assert.deepEqual(vfdEncode(id,w,h,cells,old),[...expected,65]);
}
assert.throws(()=>vfdEncode('unknown',20,2,count),RangeError);
assert.throws(()=>vfdEncode('matrix',10,4,count),RangeError);
assert.throws(()=>vfdEncode('ansi',40,2,count),RangeError);
assert.throws(()=>vfdEncode('noritake',20,2,count),RangeError);
assert.throws(()=>vfdEncode('epson110',20,2,count.slice(1)),RangeError);
assert.deepEqual(vfdEncode('matrix',20,2,[65,32,66,...count.slice(3)],count),[254,71,1,1,65,32,66]);

// Decode actual cursor commands independently, trapping writes past row ends.
// Every packet must set an absolute position before its first data byte.
function play(id,w,h,screen,bytes,full){
 let i=0,x=-1,y=-1;
 if(full){
  i=setup[id].length;
  assert.deepEqual(bytes.slice(0,i),setup[id])
 }
 while(i<bytes.length){
  const byte=bytes[i++];
  if(byte>=32&&byte<=126){
   assert(x>=0&&x<w&&y>=0&&y<h);
   screen[y*w+x++]=byte
  }else if(id==='noritake'){
   assert.equal(byte,27);assert.equal(bytes[i++],72);
   const pos=bytes[i++];x=pos%w;y=Math.floor(pos/w)
  }else if(id==='ansi'){
   assert.equal(byte,27);
   const cup=String.fromCharCode(...bytes.slice(i)).match(/^\[(\d+);(\d+)H/);
   assert(cup);y=Number(cup[1])-1;x=Number(cup[2])-1;i+=cup[0].length
  }else{
   assert.equal(byte,id==='matrix'?254:31);
   assert.equal(bytes[i++],id==='matrix'?71:36);
   x=bytes[i++]-1;y=bytes[i++]-1
  }
 }
}
assert.deepEqual(vfdProfiles.map(p=>p.id).sort(),Object.keys(setup).sort());
let seed=25865,frames=0,layouts=0;
const rand=()=>seed=(Math.imul(1664525,seed)+1013904223)>>>0;
for(const {id,layouts:sizes,baud,bauds,formats} of vfdProfiles){
 assert(bauds.includes(baud));assert(formats.includes('8N1'));
 for(const size of sizes){
  layouts++;
  const [w,h]=size.split('x').map(Number),screen=Array(w*h).fill(0);
  let old=null;
  for(let frame=0;frame<300;frame++){
   const next=old?old.slice():Array(w*h).fill(32);
   if(frame===0)next.splice(0,8,27,254,31,0,127,-1,256,65.5);
   else for(let j=0;j<1+frame%13;j++)next[rand()%next.length]=rand()%147;
   const previous=frame%37===0?null:old;
   const bytes=vfdEncode(id,w,h,next,previous);
   play(id,w,h,screen,bytes,!previous);
   assert.deepEqual(screen,next.map(c=>Number.isInteger(c)&&c>31&&c<127?c:63));
   assert.deepEqual(vfdEncode(id,w,h,next,next),[]);
   old=next;frames++
  }
 }
}
console.log('PASS',frames,'display updates across',layouts,'profile and layout combinations');
