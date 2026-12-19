const fs=require('fs'),assert=require('assert');
const items={},window={addEventListener(){}},document={addEventListener(){},getElementById:id=>items[id]??={children:[],append(){},style:{},getContext(){},checked:false,value:'TEST'},createElement:()=>({style:{},append(){},getContext(){}})};
function load(file){return new Function('window','document',fs.readFileSync(file,'utf8').replace('const victim=', 'if(global.test)throw Error(global.where);const victim=').split('<script>')[1].split('}tick()')[0]+'}\nreturn {flightPose,spectrumEdges,peaks,hold,mockAudio:bins=>{edges=spectrumEdges(48000,8192);data=bins;fft=bins?{getByteFrequencyData(){}}:null},compile,scene,reset,A,B,ram:()=>ram,clock,transmit,brightness,choose,rotate,mode:()=>mode,setWriter:w=>writer=w,elapsed:v=>t=v,setOrigin:v=>origin=v,traffic,feeds,rom,romCode,romDots,tileAt,wideStrip,raster,weatherData,headlines,pull,crawl:()=>crawl}') (window,document)}
let app=load('Phosphor.html');
// Regression for the row jumps in the DAVES GARAGE / MACSBOOST recording.
for(const [front,rear] of [['DAVES GARAGE','MACSBOOST'],['X','Y'.repeat(20)],['A'.repeat(20),'Z'],['ABC','ABC']]){
 let x=-1,y=-1,changes=0,prev=front;
 for(let i=0;i<=192;i++){
  const a=app.flightPose(i/60,front,rear),b=app.flightPose((384-i)/60,front,rear);
  assert(a.left>=0&&a.left+a.width<=100&&a.top>=0&&a.top<=7);
  const center=a.left+(a.width-1)/2;
  assert(center>=x-1&&a.top>=y&&a.top-y<=1);
  assert(Math.abs(a.left-b.left)<=1&&Math.abs(a.top-b.top)<=1&&a.width===b.width);
  if(a.word!==prev){changes++;assert(a.width<=3)}
  x=center;y=a.top;prev=a.word
 }
 assert.equal(changes,front===rear?0:1)
}
const $=document.getElementById;
$('showPeaks').checked=true;$('gain').value='1.3';$('light').value='8';$('night').value='2';$('from').value='22:00';$('until').value='07:00';$('dim').checked=true;
$('online').checked=true;$('speed').value='16';$('units').value='f';$('place').value='Rock Hill SC';
$('msg').value='TESTING 123 THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG!';
const wx=app.weatherData({current:{temperature_2m:72.2,wind_speed_10m:4.6,relative_humidity_2m:63,weather_code:2},daily:{temperature_2m_max:[75],temperature_2m_min:[52],precipitation_probability_max:[40]}});
assert.equal(wx.badge,'72F');assert(wx.items[0].includes('PRECIP 40%'));
const news=app.headlines({items:[{title:'Wind &amp; rain: overnight update'},{title:'A very long test headline that should not be cut short by the rotation timer'}]},'us');
assert.equal(news.items[0],'WIND & RAIN: OVERNIGHT UPDATE');
for(const id of [9,10])Object.assign(app.feeds[id],id===9?wx:news,{due:Infinity});
assert.deepEqual(app.rom[65],[124,18,17,18,124]);
assert.deepEqual(app.rom[235],[127,0,0,0,0]);
assert.deepEqual(app.rom[239],[0,0,0,0,127]);
const samples=[$('msg').value,...wx.items,...news.items,
 'TILT ARCADE   *   NEW HIGH SCORE   *   MACSBOOST   1,284,500   *   INSERT COIN',
 'ROCK HILL SC TODAY IS SUNNY AND CLEAR','THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG','WORLD NEWS WASHINGTON NEW YORK'];
let blank=0;
for(const message of samples){
 const strip=app.wideStrip(message);
 blank+=strip.filter(v=>v===0).length;
}
console.log('Blank columns across nine samples:',blank);
for(const message of ['A','X Y Z A B C D E','ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789','A'.repeat(300),'WWWWWWWWWWWWWW', ...samples]){
 const strip=app.wideStrip(message);
 assert(strip[0]&&strip.at(-1));
 for(let p=-99;p<strip.length;p++){
  let count=0;
  for(let x=p;x<p+100;x+=5)if(!app.romCode.has(app.tileAt(strip,x)))count++;
  assert(count<=9)
 }
}
for(let fps of [10,20,30,45,60])for(let profile of ['A','B']){
items.profile??=document.getElementById('profile');items.profile.value=profile;
let map=app[profile],screen=Array(40).fill(255),mem=[],pos=0;
function decode(data){
 for(let i=0;i<data.length;){let v=data[i++];if(v===24){let k=data[i++];assert(!screen.includes(k));mem[k]=Array.from({length:35},(_,j)=>{let l=map.indexOf(j+1);return +(!!(data[i+(l>>3)]&(128>>(l%8))))}).join('');i+=5}
 else if(v===22)pos=0;else if(v===27)pos=data[i++];else {assert(pos<40&&v>=32);screen[pos++]=v}}
}
 global.test=true;for(let m of [0,1,2,3,4,5,6,7,8,7,3,6,9,10]){
let n=0,last=null;app.choose(m);
for(let j=0;j<600;j++){
 global.where=[fps,m,j];let t=j/fps,frame=app.scene(m,t),before=screen.slice(),{cells,out}=app.compile(frame);
 if([2,9,10].includes(m)){
  const cur=app.crawl();
  assert(cells.slice(20).filter(v=>v>=246).length<=9);
  for(let x=0;x<100;x++){
   const expected=cur.strip[cur.pos-99+x]||0;
   for(let y=0;y<7;y++)assert.equal(frame.pixels[(y+7)*100+x],(expected>>y)&1);
  }
  if(last&&!last.done&&cur.pos!==last.pos){
   assert.equal(cur.pos,last.pos+1);
   for(let y=7;y<14;y++)for(let x=0;x<99;x++)assert.equal(frame.pixels[y*100+x],last.pixels[y*100+x+1]);
  }
  last={pos:cur.pos,done:cur.done,pixels:frame.pixels};
 }
 decode(out);assert.deepEqual(screen,cells);
 for(let i=0;i<40;i++)if(cells[i]>=246){assert.equal(mem[cells[i]],app.ram()[cells[i]-246]);for(let j=0;j<35;j++)assert.equal(mem[cells[i]][j],frame.pixels[(Math.floor(i/20)*7+Math.floor(j/5))*100+i%20*5+j%5])}
 if(j)n+=out.length;
}
}
// Exercise each frequency band and both display palettes.
if(fps===30){
 const bins=new Uint8Array(4096),edges=app.spectrumEdges(48000,8192);
 for(const rate of [44100,48000,96000]){
  const e=app.spectrumEdges(rate,8192);assert.equal(e.length,21);
  assert(e.every((v,i)=>v<=4096&&(!i||v>e[i-1])))
 }
 app.choose(6);app.mockAudio(bins);$('gain').value='1';
 function checkFrame(){
  const frame=app.scene(6,0),r=app.compile(frame);assert(r.n<=9);decode(r.out);
  for(let i=0;i<40;i++){
   const dots=screen[i]<246?app.romDots[screen[i]]:mem[screen[i]];
   for(let j=0;j<35;j++)assert.equal(+dots[j],frame.pixels[100*(7*Math.floor(i/20)+Math.floor(j/5))+5*(i%20)+j%5])
  }
  return frame.pixels
 }
 for(const enabled of [false,true]){
  $('showPeaks').checked=enabled;$('showPeaks').onchange();
  for(let band=0;band<20;band++){
   $('showPeaks').onchange();bins.fill(0);bins[edges[band]]=255;
   const loud=checkFrame();assert.equal(loud.reduce((a,b)=>a+b),70);assert(loud[5*band]);
   bins.fill(0);const quiet=checkFrame();assert.equal(quiet.reduce((a,b)=>a+b),enabled?5:0);
   if(enabled){app.hold[band]=performance.now()/1000-.28;assert(checkFrame()[300+5*band]);app.hold[band]=performance.now()/1000-2;assert(!checkFrame().some(Boolean))}
  }
  for(let j=0;j<300;j++){
   for(let i=0;i<20;i++)bins[edges[i]]=42+Math.round(((i*7+j)%15)*213/14);
   checkFrame()
  }
 }
 app.mockAudio(null);$('gain').value='1.3';$('showPeaks').checked=true;
}
// Replay every column of each sample through the simulated device.
// Compare decoded ROM/UDC output with the source, not the browser preview.
if(fps===30){
 let hits=0,changes=0,peak=0,frames=0,total=0;
 const original=$('msg').value;$('msg').value='';app.choose(2);app.scene(2,0);
 for(const msg of samples){
  $('msg').value=msg;app.choose(2);
  for(let j=0;j<5000;j++){
   global.where=['replay',profile,j];
   const frame=app.scene(2,j/16),r=app.compile(frame),before=screen.slice();
   const strip=app.crawl().strip;
   decode(r.out);
   frames++;total+=r.out.length;if(j)peak=Math.max(peak,r.out.length);
   for(let i=20;i<40;i++){
    const c=screen[i],pattern=c<246?app.romDots[c]:mem[c];
    if(c>32&&c<246){hits++;if(before[i]>=246)changes++}
    for(let x=0;x<5;x++){
     const col=strip[j-99+(i-20)*5+x]||0;
     for(let y=0;y<7;y++)assert.equal(+pattern[5*y+x],col>>y&1)
    }
   }
   if(app.crawl().done)break;
   assert(j<4999)
  }
 }
 $('msg').value=original;
 assert(hits>0&&changes>0);
 console.log({profile,hits,changes,frames,peak,bytesPerSecond:Math.round(total*16/frames)})
}
// Run a complete full-width pass, including entry and exit.
if(fps===30){
 app.choose(10);
 let edge=0,finished=false,native=0;
 for(let j=0;j<5000;j++){
  global.where=['headline',profile,j];
  const frame=app.scene(10,j/30),r=app.compile(frame);
  assert(r.n<=9);native+=r.cells.slice(20).filter(c=>c>32&&c<246).length;decode(r.out);assert.deepEqual(screen,r.cells);
  for(let x=0;x<100;x++)for(let y=0;y<7;y++){
   const c=screen[20+Math.floor(x/5)];
   const actual=c<246?+app.romDots[c][y*5+x%5]:+mem[c][y*5+x%5];
   assert.equal(actual,frame.pixels[(7+y)*100+x]);
   if(actual&&x===99)edge|=1;if(actual&&x===0)edge|=2;
  }
  if(app.crawl().done){finished=true;break}
 }
 assert(finished);assert.equal(edge,3);assert(native>0)
}
if(fps===30){
 let maxBytes=0,seen=0;
 for(let id=11;id<=55;id++){
  app.choose(id);
  const variants=new Set();let lit=0,total=0;
  for(let tick=0;tick<240;tick++){
   global.where=['pack',profile,id,tick];const frame=app.scene(id,tick/24);
   const result=app.compile(frame);assert(result.n<=8);decode(result.out);
   maxBytes=Math.max(maxBytes,result.out.length);
   assert.deepEqual(screen,result.cells);
   const image=screen.map(c=>c>=246?mem[c]:app.romDots[c]).join('');
   variants.add(image);if(image.includes('1'))lit++;
   total+=result.out.length;
   for(let i=0;i<40;i++)if(screen[i]>=246)assert.equal(mem[screen[i]],app.ram()[screen[i]-246]);
   seen++
  }
  if(lit<210||variants.size<8)console.log('inspect',id,lit,variants.size);
  assert(variants.size>=3);
 }
 for(const id of [24,41,51,52,53,54,55]){
  app.choose(id);assert.equal($('wordInput').value,'MACSBOOST');
  for(let len=1;len<=20;len++){
   const word='Ab1! Xy9+Z0123456789'.slice(0,len).trimEnd().padEnd(len,'W');
   $('wordInput').value=word;$('wordInput').oninput();
   $('depth').min=0;$('depth').max=175;$('depth').value=175;$('depth').oninput();
   const start=id===24?0:Math.floor((20-len)/2);
   for(let j=0;j<48;j++){
    global.where=['word',profile,id,len,j];
    const frame=app.scene(id,j/8);
    if(!j){
     const row=frame.cells.slice(0,20).some(c=>c!==32)?0:20;
     assert.equal(String.fromCharCode(...frame.cells.slice(row,row+20)),word.padStart(start+len).padEnd(20))
    }
    const result=app.compile(frame);assert(result.n<=8);decode(result.out);
    assert.deepEqual(screen,result.cells)
   }
  }
  $('wordInput').value='';$('wordInput').oninput();$('wordInput').onblur();
  assert.equal($('wordInput').value,'MACSBOOST');$('resetTune').onclick()
 }
 app.choose(24);
 $('wordInput').value='DAVES GARAGE';$('wordInput').oninput();
 $('secondInput').value='MACSBOOST';$('secondInput').oninput();
 for(let j=0;j<=192;j++){
  global.where=['flight',profile,j];
  const result=app.compile(app.scene(24,j/30));decode(result.out);
  assert.deepEqual(screen,result.cells);assert(screen.some(c=>c!==32));
  if(j===0||j===192)assert.equal(String.fromCharCode(...screen),'DAVES GARAGE'.padEnd(40));
  if(j===96)assert.equal(String.fromCharCode(...screen),'MACSBOOST'.padStart(40))
 }
 app.choose(51);$('tempo').max=250;$('tempo').value=150;$('tempo').oninput();
 app.choose(24);$('wordInput').value='0123456789ABCDEFGHIJK';$('wordInput').oninput();
 $('secondInput').value='Second message';$('secondInput').oninput();$('applyWord').onclick();
 for(const id of [24,51,52,53,54,55]){
  app.choose(id);assert.equal($('wordInput').value,'0123456789ABCDEFGHIJ');
  assert.equal($('secondInput').value,'Second message');
  if(id===51)assert.equal($('tempo').value,150);
  for(const flip of ['X','Second message','ABCDEFGHIJKLMNOPQRST']){
   $('secondInput').value=flip;$('secondInput').oninput();
   const held=new Set();
   for(let j=0;j<=300;j++){
    global.where=['two faces',profile,id,flip,j];
    const r=app.compile(app.scene(id,j/20));assert(r.n<=8);decode(r.out);assert.deepEqual(screen,r.cells);
    for(const row of [0,20]){
     const line=String.fromCharCode(...screen.slice(row,row+20));
     if(line.trim()===flip||line.trim()==='0123456789ABCDEFGHIJ'){
      assert.equal(line.indexOf(line.trim()),id===24?(row?20-line.trim().length:0):Math.floor((20-line.trim().length)/2));
      held.add(line.trim())
     }
    }
   }
   assert.deepEqual([...held],['0123456789ABCDEFGHIJ',flip])
  }
  $('secondInput').value='Second message';$('secondInput').oninput()
 }
 $('secondInput').value='SPECIAL';$('secondInput').oninput();
 $('wordInput').value='ONLY VORTEX';$('wordInput').oninput();
 app.choose(52);assert.equal($('wordInput').value,'0123456789ABCDEFGHIJ');
 assert.equal($('secondInput').value,'Second message');
 $('secondInput').value='';$('secondInput').oninput();$('applyWord').onclick();
 app.choose(55);assert.equal($('secondInput').value,'');
 app.choose(41);assert.equal($('wordInput').value,'MACSBOOST');
 for(const id of [24,51,52,53,54,55]){app.choose(id);$('resetTune').onclick()}
 for(const cascade of [false,true]){
  app.choose(56);$('cascade').checked=cascade;$('cascade').onchange();
  for(const [hr,min,sec] of [[12,34,56],[12,35,0],[13,0,0],[20,0,0],[0,0,0],[10,0,0],[6,0,0],[23,59,59]]){
   const at=ms=>app.scene(56,0,new Date(2026,0,1,hr,min,sec,ms));
   assert.deepEqual(at(0).pixels,at(-1).pixels);
   assert.deepEqual(at(950).pixels,at(999).pixels);
   for(let ms=0;ms<1000;ms+=20){
    global.where=['flip clock',profile,cascade,hr,min,sec,ms];
    const frame=at(ms),r=app.compile(frame);
    assert(r.n<=9);assert.equal(frame.reduced,0);decode(r.out);assert.deepEqual(screen,r.cells);
    for(let i=0;i<40;i++){
     const bits=screen[i]>=246?mem[screen[i]]:app.romDots[screen[i]];
     for(let j=0;j<35;j++)assert.equal(+bits[j],frame.pixels[(Math.floor(i/20)*7+Math.floor(j/5))*100+i%20*5+j%5])
    }
   }
  }
  app.choose(24);$('axis').value='vertical';$('axis').onchange();
  $('cascade').checked=cascade;$('cascade').onchange();
  for(const [front,rear] of [['DAVES GARAGE','MACSBOOST'],['1234567890abcdefghij','ABCDEFGHIJKLMNOPQRST'],['X','Y']]){
   $('wordInput').value=front;$('wordInput').oninput();
   $('secondInput').value=rear;$('secondInput').oninput();
   for(let j=0;j<=192;j++){
    global.where=['vertical',profile,cascade,front,j];
    const frame=app.scene(24,j/30),r=app.compile(frame);decode(r.out);assert.deepEqual(screen,r.cells);
    assert(r.n<=8);if(cascade)assert.equal(frame.reduced,0);
    if(j%96===0){
     const word=j===96?rear:front;
     assert.equal(String.fromCharCode(...screen).indexOf(word),(j===96?20:0)+Math.floor((20-word.length)/2))
    }
   }
  }
  $('resetTune').onclick()
 }
 console.log('Flip Clock and vertical flight',profile,'passed');
 console.log('Custom text',profile,'6720 frames');
 console.log('Animation pack',profile,seen,'frames, max packet',maxBytes)
}
global.test=false;for(let j=0;j<200;j++){let pixels=Uint8Array.from({length:1400},()=>Math.random()>.5?1:0);let r=app.compile({pixels,cells:Array(40).fill(32)});decode(r.out);assert.deepEqual(screen,r.cells)}
app.reset()
}
for(let minute=0;minute<1440;minute++){
 for(let ms=0;ms<960;ms+=40){
  let frame={pixels:new Uint8Array(1400),cells:Array(40).fill(32)};
  app.clock((x,y)=>{frame.pixels[100*y+x]=1},()=>{},new Date(2026,0,1,0,minute,0,ms));
  assert(app.compile(frame).n<=10);
 }
}
app.setOrigin([34,-81]);
assert.deepEqual(app.traffic([{lat:34,lon:-81,flight:' TEST1 ',alt_baro:13000,gs:190},{lat:34,lon:-81,alt_baro:'ground'}]),[{name:'TEST1',alt:13000,distance:0,kn:190}]);
$('auto').checked=true;app.choose(4);assert(!$('auto').checked);
$('auto').checked=true;app.rotate();assert.equal(app.mode(),5);
for(const [key,max] of Object.entries({tempo:250,limit:8,length:60,depth:175})){
 $(key).min=0;$(key).max=max
}
app.choose(51);
for(const [key,v] of Object.entries({tempo:150,limit:4,length:6,depth:135})){
 $(key).value=v;$(key).oninput()
}
assert.equal(app.brightness(new Date(2026,1,1,7)),4);
assert.equal(app.brightness(new Date(2026,1,1,22)),2);
$('duration').value=15;app.elapsed(7);app.rotate();assert.equal(app.mode(),52);
assert.equal($('tempo').value,100);assert.equal($('depth').value,100);
app.choose(51);assert.equal($('tempo').value,150);assert.equal($('depth').value,135);
$('resetTune').onclick();assert.equal($('length').value,0);
assert.equal(app.brightness(new Date(2026,1,1,22)),2);assert.equal(app.brightness(new Date(2026,1,1,7)),8);
(async()=>{
 $('duration').value='8';app.choose(10);app.scene(10,0);app.elapsed(9);app.rotate();assert.equal(app.mode(),10);
 for(let j=1,limit=2*(app.crawl().strip.length+100);j<limit&&!app.crawl().done;j++)app.scene(10,j/30);
 assert(app.crawl().done);app.rotate();assert.equal(app.mode(),6);
 const oldFetch=global.fetch;
 $('source').value='world';global.fetch=async url=>({ok:true,json:async()=>({items:[{title:'Sample headline'}]})});
 await app.pull(10,true);assert.equal(app.feeds[10].items[0],'SAMPLE HEADLINE');
 global.fetch=async()=>{throw Error('offline')};
 await app.pull(10,true);assert(app.feeds[10].error);assert.equal(app.feeds[10].items.length,1);
 app.feeds[10].stamp-=1800001;await app.pull(10,true);assert.equal(app.feeds[10].items,null);
 global.fetch=oldFetch;
 const packets=[];app.setWriter({write:b=>packets.push([...b])});app.reset();
 $('dim').checked=false;await app.transmit([]);await app.transmit([]);$('light').value='2';await app.transmit([]);
 assert.deepEqual(packets,[[14,25,48,255,0],[25,48,255,6]]);
 console.log('PASS • 21,600 animation frames, 84,000 scene frames, 2,000 stress frames, 34,560 clock samples, traffic, playlist, brightness and cursor');
})()
