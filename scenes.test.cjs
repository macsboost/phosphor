// Exercise the scene controls and decode actual controller and standalone IEE output.
const fs=require('node:fs'),assert=require('node:assert/strict');
const items={},el=id=>items[id]??={children:[],append(){},getContext(){},style:{},checked:false,value:''};
const doc={getElementById:el,createElement:()=>({style:{},append(){},getContext(){}}),addEventListener(){}};
const source=fs.readFileSync(__dirname+'/Phosphor.html','utf8').split('<script>')[1].split('}tick()')[0]+'}';
const app=new Function('window','document',source+'\nreturn {names,categories,order,scene,outputFrame,choose,reset,glyph,A,B,snapshot,renderPlaylist}')({addEventListener(){}},doc);
for(const [id,min,max] of [['tempo',25,250],['depth',0,175],['limit',1,8],['length',0,60]])Object.assign(el(id),{min,max});
const ids=[58,59,60,61,62];
assert.deepEqual(app.names.slice(57,63),['Text board','Nuclear Orbit','Depth Bounce','Dolphin','Shark','Goldfish']);
assert(!app.order.includes(57));
function depth(d){el('depth').value=d;el('depth').oninput()}
function dots(id,t){return app.scene(id,t,undefined,true).pixels}
for(const id of ids){
 assert(app.order.includes(id));
 for(const name of ['Premiere','3D'])assert(app.categories.find(([n])=>n===name)[1].includes(id));
 if(id>=60)assert(app.categories.find(([n])=>n==='Characters')[1].includes(id));
 app.choose(id);
 assert(!el('depthLabel').hidden&&el('wordTools').hidden);
 assert.equal(+el('depth').value,100);
 const sample=()=>[.5,1.45,3.3,7.2].map(t=>dots(id,t));
 depth(0);const flat=sample();
 depth(175);assert.notDeepEqual(sample(),flat);
 depth(100+(id-58)*5)
}
app.choose(11);assert(el('depthLabel').hidden);
for(const id of ids){
 app.choose(id);assert.equal(+el('depth').value,100+(id-58)*5);
 el('resetTune').onclick();assert.equal(+el('depth').value,100)
}
// Check the near and far projections and movement independently of glyph fitting.
function extent(id,t){
 const x=[];dots(id,t).forEach((lit,i)=>{if(lit)x.push(i%100)});
 return {left:Math.min(...x),right:Math.max(...x),area:x.length}
}
assert(extent(59,5.87).area>3*extent(59,2.75).area);
assert(extent(60,0).right-extent(60,0).left>=30);
assert(extent(60,2.53).left>70&&extent(60,7.6).right<30);
assert(extent(58,0).right>85&&extent(58,Math.PI/1.62).left<10);
for(const id of [61,62]){
 const samples=Array.from({length:120},(_,j)=>extent(id,j/10));
 assert(samples.every(s=>s.area>0),'fish disappeared');
 assert(samples.some(s=>s.right-s.left>=18),'fish too small to read');
 assert(samples[0].area>1.25*samples[60].area,'return pass should look farther away');
 assert(samples.some(s=>s.right<50)&&samples.some(s=>s.left>=50),'fish did not cross the display')
}
for(const t of [0,1,2])assert.notDeepEqual(dots(61,t),dots(62,t));

function decoder(map){
 const screen=Array(40).fill(255),ram=[];
 return data=>{
  let pos=-1;
  for(let i=0;i<data.length;){
   const c=data[i++];
   if(c===14||c===15)continue;
   if(c===22){pos=0;continue}
   if(c===27){pos=data[i++];continue}
   if(c===24){
    const code=data[i++];
    assert(code>=246&&code<=255&&!screen.includes(code),'visible glyph redefinition');
    assert(i+5<=data.length);
    ram[code]=Array.from({length:35},(_,j)=>{
     const k=map.indexOf(j+1);return Number(!!(data[i+(k>>3)]&(128>>(k%8))))
    }).join('');
    i+=5;continue
   }
   assert(pos>=0&&pos<40&&c>=32&&(c<246||ram[c]));
   screen[pos++]=c
  }
  assert(new Set(screen.filter(c=>c>=246)).size<=9);
  return {screen,bits:screen.map(c=>c>=246?ram[c]:app.glyph(c)).join('')}
 }
}
let tested=0;
for(const profile of ['A','B']){
 el('profile').value=profile;app.reset();
 const decode=decoder(app[profile]);
 for(const d of [0,100,175])for(const id of ids){
  app.choose(id);depth(d);
  const frames=new Set();
  for(let j=0;j<12*30;j++){
   const frame=app.outputFrame(id,j/30),{screen,bits}=decode(frame.out);
   assert.deepEqual(screen,frame.cells);
   assert.equal(bits,frame.cells.map(app.glyph).join(''));
   assert(frame.n<=9&&frame.out.length<=512&&bits.includes('1'));
   frames.add(bits);tested++
  }
  assert(frames.size>60,'animation stalled')
 }
}
(async()=>{
 const expected={58:{depth:75},59:{depth:165,tempo:175},60:{length:3},
  61:{depth:150,tempo:80,length:4},62:{depth:35,tempo:140,length:1}};
 for(const id of ids){
  app.choose(id);el('resetTune').onclick();
  for(const [key,value] of Object.entries(expected[id])){el(key).value=value;el(key).oninput()}
 }
 const {settings}=app.snapshot();
 for(const id of ids)assert.deepEqual(settings[id],expected[id]);
 const prefs={duration:2,rate:30};
 for(const profile of ['A','B']){
  const output={family:'iee',profile,geometry:'20x2',baud:19200,framing:'8N1',rowOrder:'reverse'};
  const packets=[],markers=[],elapsed={};
  const info=await app.renderPlaylist({queue:ids,output,prefs,settings},(ms,data,clock,scene)=>{
   if(scene!=null){markers.push(scene);elapsed[scene]=0;return}
   assert(!clock&&ms>=Math.ceil(data.length*1000/1920));
   elapsed[markers.at(-1)]+=ms;
   packets.push(data)
  });
  assert.deepEqual(markers,ids);
  assert(info.durationMs>=12000&&info.durationMs<12300);
  for(const id of ids){
   const target=1000*(expected[id].length||prefs.duration);
   assert(elapsed[id]>=target&&elapsed[id]<target+100)
  }
  const decode=decoder(app[profile]);
  const first=packets.map(packet=>decode(packet).bits);
  assert.deepEqual(packets.map(packet=>decode(packet).bits),first,'standalone replay changed the visible frames')
 }
 console.log('PASS',tested,'IEE frames, animation controls, depth, motion, UART timing and standalone loop safety')
})().catch(e=>{console.error(e);process.exitCode=1});
