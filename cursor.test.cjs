// Follow the browser pointer through to the glyphs output on both rows.
const fs=require('node:fs'),assert=require('node:assert/strict');
const handlers={},items={},el=id=>items[id]??={children:[],append(){},getContext(){},style:{},checked:false,value:''};
function addEventListener(type,fn){(handlers[type]??=[]).push(fn)}
function fire(type,point={}){for(const fn of handlers[type]||[])fn(point)}
const document={getElementById:el,createElement:()=>({style:{},append(){},getContext(){}}),addEventListener};
const source=fs.readFileSync(__dirname+'/Phosphor.html','utf8').split('<script>')[1].split('}tick()')[0]+'}';
let clock=0;
const api=new Function('window','document','performance',source+`
 return {choose,outputFrame,glyph,offline(t){offlineStamp=t}}
`)({innerWidth:1400,innerHeight:900,addEventListener},document,{now:()=>clock});
for(const [id,min,max] of [['tempo',25,250],['depth',0,175],['limit',1,8],['length',0,60]])Object.assign(el(id),{min,max});
el('glass').getBoundingClientRect=()=>({left:200,top:100,width:1000,height:150});
api.choose(68);
assert.equal(el('glass').style.touchAction,'none');
function read(t=.75){
 const f=api.outputFrame(68,t),bits=f.cells.map(api.glyph);
 assert(f.n<=8&&!f.reduced);
 const dark=[];
 for(let j=0;j<14;j++)for(let i=0;i<20;i++){
  const a=Math.floor(j/7)*20+Math.floor(i/5)+4,b=j%7*5+i%5;
  assert.equal(bits[a][b],bits[a+8][b]); // Both pupils have the same gaze.
  if(((i-9.5)/10)**2+((j-6.5)/7.1)**2<=.81&&bits[a][b]==='0')dark.push([i,j])
 }
 assert(dark.length>=15);
 return [0,1].map(k=>dark.reduce((sum,p)=>sum+p[k],0)/dark.length)
}
function move(clientX,clientY,kind='pointermove'){
 fire(kind,{clientX,clientY,isPrimary:true});
 clock+=340;
 return read()
}
assert(move(200,175)[0]<6);
assert(move(1200,175)[0]>13);
assert(move(700,90)[1]<5);
assert(move(700,260)[1]>8);
const low=move(240,240,'pointerdown');
assert(low[0]<7&&low[1]>8);
clock+=5500;
assert.deepEqual(read(),low,'a stationary pointer lost focus');
fire('pointermove',{clientX:1190,clientY:110,isPrimary:false});
assert.deepEqual(read(),low);
api.offline(0);
const automatic=read();
assert.notDeepEqual(automatic,low,'offline clip used the pointer');
api.offline(null);
fire('pointerleave');
assert.deepEqual(read(),automatic);
const tap=move(260,170,'pointerdown');
fire('pointerleave',{pointerType:'touch'});
clock+=2300;
assert.deepEqual(read(),tap,'lifting a finger should hold the gaze briefly');
clock+=800;
assert.deepEqual(read(),automatic,'the eyes should return to scanning after touch');
const right=move(1350,175);
el('depth').value=35;el('depth').oninput();
assert(read()[0]<right[0]);
api.choose(67);
assert.equal(el('glass').style.touchAction,'');
console.log('PASS cursor, held gaze, touch, sensitivity, both pupils and offline fallback')
