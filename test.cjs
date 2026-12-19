const fs=require('fs'),assert=require('assert');
const items={},window={addEventListener(){}},document={addEventListener(){},getElementById:id=>items[id]??={children:[],append(){},style:{},getContext(){},checked:false,value:'TEST'},createElement:()=>({append(){},getContext(){}})};
function load(file){return new Function('window','document',fs.readFileSync(file,'utf8').replace('const victim=', 'if(global.test)throw Error(global.where);const victim=').split('<script>')[1].split('}tick()')[0]+'}\nreturn {compile,scene,reset,A,B,ram:()=>ram,clock,transmit,brightness,choose,rotate,mode:()=>mode,setWriter:w=>writer=w,setOrigin:v=>origin=v,traffic}') (window,document)}
let app=load('Phosphor.html');
const $=document.getElementById;
$('gain').value='1.3';$('light').value='8';$('night').value='2';$('from').value='22:00';$('until').value='07:00';$('dim').checked=true;
for(let fps of [10,20,30,45,60])for(let profile of ['A','B']){
items.profile??=document.getElementById('profile');items.profile.value=profile;
let map=app[profile],screen=Array(40).fill(255),mem=[],pos=0;
function decode(data){
 for(let i=0;i<data.length;){let v=data[i++];if(v===24){let k=data[i++];assert(!screen.includes(k));mem[k]=Array.from({length:35},(_,j)=>{let l=map.indexOf(j+1);return +(!!(data[i+(l>>3)]&(128>>(l%8))))}).join('');i+=5}
 else if(v===22)pos=0;else if(v===27)pos=data[i++];else {assert(pos<40&&v>=32);screen[pos++]=v}}
}
 global.test=true;for(let m of [0,1,2,3,4,5,6,7,8,7,3,6]){
let n=0;
for(let j=0;j<600;j++){
 global.where=[fps,m,j];let t=j/fps,frame=app.scene(m,t),before=screen.slice(),{cells,out}=app.compile(frame);
 decode(out);assert.deepEqual(screen,cells);
 for(let i=0;i<40;i++)if(cells[i]>=246){assert.equal(mem[cells[i]],app.ram()[cells[i]-246]);for(let j=0;j<35;j++)assert.equal(mem[cells[i]][j],frame.pixels[(Math.floor(i/20)*7+Math.floor(j/5))*100+i%20*5+j%5])}
 if(j)n+=out.length;
}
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
assert.equal(app.brightness(new Date(2026,1,1,22)),2);assert.equal(app.brightness(new Date(2026,1,1,7)),8);
(async()=>{
 const packets=[];app.setWriter({write:b=>packets.push([...b])});app.reset();
 $('dim').checked=false;await app.transmit([]);await app.transmit([]);$('light').value='2';await app.transmit([]);
 assert.deepEqual(packets,[[14,25,48,255,0],[25,48,255,6]]);
 console.log('PASS • 72,000 scene frames, 2,000 stress frames, 34,560 clock samples, traffic, playlist, brightness and cursor');
})()
