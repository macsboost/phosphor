// Exercise the same standalone compiler shipped in the controller.
const fs=require('node:fs'),assert=require('node:assert/strict');
const items={};
const el=id=>items[id]??={children:[],append(){},getContext(){},style:{},checked:false,value:''};
const doc={getElementById:el,createElement:()=>({style:{},append(){},getContext(){}}),addEventListener(){}};
const source=fs.readFileSync(__dirname+'/Phosphor.html','utf8').split('<script>')[1].split('}tick()')[0]+'}';
const app=new Function('window','document',source+'\nreturn {renderPlaylist,order,families}')({addEventListener(){}},doc);
for(const [id,lo,hi] of [['tempo',25,250],['depth',0,175],['limit',1,8],['length',0,60]]){
 el(id).min=lo;el(id).max=hi
}
const settings={12:{tempo:150,length:1},24:{word:'DAVES GARAGE',second:'MACSBOOST',vertical:true,cascade:true}};
const prefs={duration:2,cuts:false,rate:30,speed:16,gain:1.3,showPeaks:true,msg:'A LONG SCROLL'};
const base={family:'iee',profile:'A',geometry:'20x2',baud:19200,framing:'8N1',rowOrder:'normal'};
async function compile(queue,overrides={}){
 const config={queue,settings,prefs,output:base,...overrides},records=[],progress=[];
 const info=await app.renderPlaylist(config,(ms,data,clock=0,scene=null)=>{
  assert(Number.isInteger(ms)&&ms>=0&&ms<=65535);
  if(scene!==null)assert(ms===0&&data.length===0);
  else if(clock)assert([5,9,10,56].includes(clock)&&ms>0&&!data.length);
  else{
   assert(ms>0&&data.length<=512);
   assert(ms>=Math.ceil(1000*data.length*(config.output.framing==='8N1'?10:11)/config.output.baud))
  }
  records.push({ms,data,clock,scene})
 },(i,n,id)=>{assert(i>=1&&i<=n);progress[i-1]=id});
 const markers=records.filter(r=>r.scene!==null).map(r=>r.scene);
 assert.deepEqual(markers,progress);
 assert.equal(records.reduce((sum,r)=>sum+r.ms,0),info.durationMs);
 return {info,records,markers}
}
// Replay two loops into the IEE command decoder. Redefining any pattern
// that is still on screen would be visible as a flash on the physical VFD.
function verifyIEE(records){
 let screen=Array(40).fill(246),needReset=true;
 for(let loop=0;loop<2;loop++)for(const {data,clock} of records){
  if(clock){screen.fill(248);needReset=true;continue}
  if(!data.length)continue;
  if(needReset){
   assert([14,15].includes(data[0]));assert.equal(data[1],22);needReset=false
  }
  let pos=-1;
  for(let i=0;i<data.length;){
   const code=data[i++];
   if(code===14||code===15)continue;
   if(code===22){pos=0;continue}
   if(code===27){pos=data[i++];continue}
   if(code===24){
    const index=data[i++];assert(index>=246&&!screen.includes(index));
    assert(i+5<=data.length);i+=5;continue
   }
   assert(code>=32&&pos>=0&&pos<40);screen[pos++]=code
  }
 }
}
(async()=>{
 const live=await compile([12,5,56,24]);
 assert.deepEqual(live.markers,[12,5,56,24]);
 assert.deepEqual(live.records.filter(r=>r.clock).map(r=>[r.clock,r.ms]),[[5,2000],[56,2000]]);
 assert(live.info.durationMs>=7000&&live.info.durationMs<7100);verifyIEE(live.records);
 const cuts=await compile([5,9,10,6],{prefs:{...prefs,cuts:true}});
 assert.deepEqual(cuts.markers,[5,50,9,43,10,47,6,45]);
 assert(cuts.records.some(r=>Buffer.from(r.data).includes('WEATHER FEED OFF')));
 const ticker=await compile([9,10,2],{prefs:{...prefs,online:true}});
 assert.deepEqual(ticker.records.filter(r=>r.clock).map(r=>[r.clock,r.ms]),[[9,2000],[10,2000]]);
 assert(ticker.info.durationMs>6000);verifyIEE(ticker.records);
 const standard=await compile([12],{fps:24});
 const reduced=await compile([12],{fps:5});
 assert(reduced.records.length<standard.records.length);
 const all=await compile(app.order,{fps:12,output:{...base,profile:'B',rowOrder:'reverse'}});
 verifyIEE(all.records);
 for(const d of app.families.slice(1))for(const geometry of d.layouts){
  const output={family:d.id,geometry,baud:d.bauds[0],framing:d.formats[0]};
  const text=await compile([12,56,9],{output});
  assert(text.records.filter(r=>r.data.length).length>=2)
 }
 await assert.rejects(compile([]));await assert.rejects(compile([4]));
 await assert.rejects(compile([12],{output:{...base,profile:''}}));
 console.log('PASS standalone timing, transitions, clocks, ticker completion, IEE glyph safety and text drivers')
})().catch(e=>{console.error(e);process.exitCode=1});
