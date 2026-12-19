// Host integration tests for the actual single-page controller.
const fs=require('node:fs'),assert=require('node:assert/strict');
const items={},writes=[];
const el=id=>items[id]??={children:[],append(){},getContext(){},style:{},checked:false,value:''};
const dom={getElementById:el,createElement:()=>({append(){},getContext(){},style:{}}),addEventListener(){}};
let socket;
class FakeSocket{
 constructor(url){socket=this;this.url=url;this.sent=[];this.readyState=1}
 send(data){this.sent.push(data)}
 reply(obj){this.onmessage({data:JSON.stringify(obj)})}
 close(){this.readyState=3}
}
const source=fs.readFileSync(__dirname+'/Phosphor.html','utf8').split('<script>')[1].split('}tick()')[0]+'}';
const app=new Function('window','document','WebSocket',source+`
 writer={write:bytes=>window.capture(Array.from(bytes))};
 return {families,outputFrame,choose,transmit,wireRate,bridgePort,reset,
  set(d,geometry,rate,format,order){
   $('family').value=d.id;$('geometry').value=geometry;$('baud').value=rate;
   $('framing').value=format;$('rowOrder').value=order;applyDisplay()
  }
 }`)({addEventListener(){},capture:data=>writes.push(data)},dom,FakeSocket);
el('light').value='8';el('speed').value='16';el('gain').value='1.3';el('msg').value='TEST';el('profile').value='A';
el('boardText').value='FIRST\nSECOND\nTHIRD\nFOURTH';
(async()=>{
 let frames=0;
 for(const d of app.families)for(const layout of d.layouts)for(const order of ['normal','reverse']){
  const [cols,rows]=layout.split('x').map(Number);
  app.set(d,layout,d.baud,d.formats[0],order);
  assert.equal(app.wireRate(),d.baud/(d.formats[0]==='8N1'?10:11));
  const board=app.outputFrame(57,0);
  const expected=order==='normal'?'FIRST':['FIRST','SECOND','THIRD','FOURTH'][rows-1];
  assert.equal(String.fromCharCode(...board.cells.slice(0,cols)).trim(),expected);
  const raw=board.out.slice();await app.transmit(board.out);
  assert.deepEqual(writes.at(-1),d.id==='iee'?[14,25,48,255,0,...raw]:raw);
  assert.equal(app.outputFrame(57,0).out.length,0);
  for(let m=0;m<58;m++){
   app.choose(m);
   for(const time of [0,.4,1.75,3.32]){
    const r=app.outputFrame(m,time);
    assert.equal(r.cells.length,rows*cols);assert(r.out.length<=512);
    if(d.id!=='iee')assert(r.cells.every(c=>c>=32&&c<=126));
    frames++
   }
  }
 }
 console.log('PASS',frames,'rendered frames across display profiles, layouts and row orders');
 const token='a'.repeat(32),url='ws://192.168.1.42:81/';
 const bridge=app.bridgePort(url,token,19200,'8N1',()=>{});
 const pairing=bridge.open();
 assert.deepEqual(JSON.parse(socket.sent[0]),{v:1,token,baud:19200,format:'8N1'});
 socket.reply({v:1,ok:true,baud:19200,format:'8N1'});await pairing;
 const client=bridge.writable.getWriter();
 const payload=Uint8Array.from({length:513},(_,i)=>i);
 const done=client.write(payload);assert.equal(socket.sent.length,2);assert.equal(socket.sent[1].length,512);
 socket.reply({ack:512});await Promise.resolve();
 assert.equal(socket.sent[2].length,1);socket.reply({ack:1});await done;
 const wrong=client.write(payload);socket.reply({ack:511});await assert.rejects(wrong);
 assert.equal(socket.readyState,3);assert.equal(socket.sent.length,4);
 const bad=app.bridgePort(url,token,19200,'8E1',()=>{}).open();
 socket.reply({v:1,ok:true,baud:19200,format:'8N1'});await assert.rejects(bad);
 console.log('PASS VFD/IP pairing, pacing, packet limits and error handling')
})().catch(err=>{console.error(err);process.exitCode=1});
