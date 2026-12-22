// Run the browser's pack importer, scene controls, live UART and standalone compiler in Node.
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {createHash, webcrypto} = require('node:crypto');
const {gzipSync, gunzipSync} = require('node:zlib');
const read = file => fs.readFileSync(__dirname + '/' + file, 'utf8');
const items = {};
const make = () => ({children:[], append(){}, getContext(){}, style:{}, checked:false, value:''});
const el = id => items[id] ??= make();
const doc = {getElementById:el, createElement:make, addEventListener(){}};
const source = read('Phosphor.html').split('<script>')[1].split('}tick()')[0] + '}';
const boot = new Function('window', 'document', 'crypto', source +
  '\nreturn {prepareVfdPack,registerVfdPack,toBoard,fromBoard,packetBuilder,freezePacks,names,order,choose,scene,compile,outputFrame,reset,A,B,romDots,renderPlaylist}');
const app = boot(
  {addEventListener(){}}, doc, webcrypto);
for (const [id,min,max] of [['tempo',25,250],['depth',0,175],['limit',1,8],['length',0,60]])
  Object.assign(el(id), {min,max});
const catalog = JSON.parse(read('packs/catalog.json'));
const slugs = ['breakbeat','midnight-run','street-duel','fan-wall','cross-breeze','seek-spin','inline-four'];
const frameSize = 215, fps = 16, seconds = 8, frames = fps * seconds;
const queue = slugs.map((_,i) => 72+i);
const raw = slugs.map(slug => read('packs/' + slug + '.vfdpack'));
const binary = raw.map(s => gunzipSync(Buffer.from(JSON.parse(s).data,'base64')));

async function checkImport() {
  assert.equal(catalog.format,'vfdcatalog');
  assert.equal(catalog.api,1);
  assert.equal(catalog.packs.length,slugs.length);
  for (const [i,slug] of slugs.entries()) {
    const item = catalog.packs[i], pack = JSON.parse(raw[i]);
    assert.equal(item.id,'macsboost.' + slug);
    assert.equal(item.file,slug + '.vfdpack');
    for (const k of ['id','version','name','description']) assert.equal(pack[k],item[k]);
    assert.equal(createHash('sha256').update(raw[i]).digest('hex'),item.sha256);
    assert.equal(binary[i].length,frameSize * frames * 5);
    const prepared = await app.prepareVfdPack(raw[i]);
    assert.equal(prepared.digest,item.sha256);
    assert(Buffer.from(prepared.bytes).equals(binary[i]));
    const id = app.registerVfdPack(prepared);
    assert.equal(id,queue[i]);
    assert.equal(app.names[id],pack.name);
    assert(app.order.includes(id));
    app.choose(id);
    assert.equal(el('depthLabel').hidden,false);
    assert.deepEqual(['min','max','step','value'].map(key => +el('depth')[key]),[0,4,1,2]);
  }

  // Mutate the *last* level and frame to catch importers that only validate previews.
  const original = JSON.parse(raw[0]);
  const invalid = patch => assert.rejects(async () => app.prepareVfdPack(JSON.stringify({...original,...patch})));
  const corrupt = bytes => invalid({data:gzipSync(bytes).toString('base64')});
  for (const code of [0,27,127,246]) {
    const bytes = Buffer.from(binary[0]);
    bytes[bytes.length-frameSize+39] = code;
    await corrupt(bytes);
  }
  const overflow = Buffer.from(binary[0]);
  const start = overflow.length - 175;
  overflow.fill(0,start);
  for (let cell=0; cell<10; cell++) {
    const dot = (cell % 7) * 100 + 5*cell + (cell % 5);
    overflow[start+(dot>>3)] |= 128 >> (dot%8);
  }
  await corrupt(overflow);
  await corrupt(binary[0].subarray(0,-1));
  await corrupt(Buffer.concat([binary[0], Buffer.alloc(1)]));
  await invalid({api:99});
  await invalid({control:{...original.control,step:0}});
  await invalid({data:'invalid!'});
  const scriptPack = { ...original, kind:'script', id:'example.draw', name:'Draw',
    fps:2, seconds:1, script:'text(0,0,"HELLO") pixel(t*2,k*4)' };
  delete scriptPack.data;
  const scripted = await app.prepareVfdPack(JSON.stringify(scriptPack));
  assert.equal(scripted.worst,1);
  assert.equal(Buffer.from(scripted.bytes.slice(0,5)).toString(), 'HELLO');
  assert.equal(scripted.bytes[40+25],128); // t = 0, first level puts a dot at x=0, y=2
  assert.equal(scripted.bytes[frameSize+40+25],64); // half a second later, x=1
  for (const script of ['pixel(1/0,2)','repeat 500 as n { pixel(n,1) }','document.write("bad")'])
    await assert.rejects(async () => app.prepareVfdPack(JSON.stringify({...scriptPack,script})));
}

function checkBoardMapping() {
  const state = {queue:[5,...queue],settings:{5:{tempo:125},72:{depth:1},78:{depth:4}}};
  const board = app.toBoard(state);
  assert.deepEqual(board.queue,[5,...queue.map((_,i)=>i+128)]);
  assert.deepEqual(board.settings,{5:{tempo:125},128:{depth:1},134:{depth:4}});
  for (const [i,p] of catalog.packs.entries())
    assert.deepEqual(board.packs[128+i],{id:p.id,version:p.version,digest:p.sha256});
  // A board written when a different pack was first in the library.
  const remapped = {queue:[5,128], settings:{128:{depth:0}}, packs:{128:board.packs[134]}};
  assert.deepEqual(app.fromBoard(remapped).queue,[5,78]);
  assert.deepEqual(app.fromBoard(remapped).settings,{78:{depth:0}});
  assert.throws(()=>app.fromBoard({...board,packs:{}}));
  assert.throws(()=>app.fromBoard({...board,queue:[128,128]}));
  assert.throws(()=>app.fromBoard({...remapped,packs:{128:{...board.packs[134],digest:'0'.repeat(64)}}}));
}

// The ROM code is the fallback for each completely blank 5x7 tile.
// Build the expected VFD dots independently from the downloaded bytes.
function expected(i,level,frame) {
  const off = (level*frames + frame) * frameSize;
  const cells = [...binary[i].subarray(off,off+40)];
  const pixels = Uint8Array.from({length:1400}, (_,n) =>
    (binary[i][off+40+(n>>3)] >> (7-(n%8))) & 1);
  const tiles = cells.map((code,j) => {
    let mask = '';
    const origin = Math.floor(j/20)*700 + (j%20)*5;
    for (let row=0;row<7;row++)
      mask += pixels.subarray(origin+100*row,origin+100*row+5).join('');
    return mask.includes('1') ? mask : app.romDots[code];
  });
  return {cells,pixels,tiles};
}

// Decode every physical tile update and reject a redefinition of a visible slot.
function decoder(map) {
  const screen = Array(40).fill(255), memory = {...app.romDots};
  return bytes => {
    assert(bytes.length<=512);
    let at=-1;
    for (let i=0;i<bytes.length;) {
      const code = bytes[i++];
      if (code===14 || code===15) continue;
      if (code===22) {at=0; continue}
      if (code===27) {at=bytes[i++]; continue}
      if (code===24) {
        const slot = bytes[i++];
        assert(slot>=246 && slot<=255 && !screen.includes(slot),'visible glyph redefinition');
        assert(i+5<=bytes.length);
        memory[slot] = Array.from({length:35},(_,j) => {
          const k = map.indexOf(j+1);
          return (bytes[i+(k>>3)] >> (7-(k%8))) & 1;
        }).join('');
        i+=5;
      } else {
        assert(memory[code] && at>=0 && at<40);
        screen[at++] = code;
      }
    }
    assert(new Set(screen.filter(code => code>=246)).size<=9);
    return {screen,tiles:screen.map(code => memory[code])};
  };
}

function checkLive(profile) {
  el('profile').value=profile;
  app.reset();
  const decode = decoder(app[profile]);
  for (const [i,id] of queue.entries()) {
    app.choose(id);
    for (let level=0;level<5;level++) {
      el('depth').value=level;
      el('depth').oninput();
      for (let j=0;j<frames;j++) {
        const t=j/fps, want=expected(i,level,j);
        if (profile==='A') {
          const direct=app.scene(id,t,undefined,true);
          assert.deepEqual([...direct.cells],want.cells);
          assert.deepEqual(direct.pixels,want.pixels);
        }
        const packet = profile==='A' ? app.compile(app.scene(id,t)) : app.outputFrame(id,t);
        const shown=decode(packet.out);
        assert.deepEqual(shown.screen,packet.cells);
        assert.deepEqual(shown.tiles,want.tiles,slugs[i]+' level '+level+' frame '+j);
      }
    }
    assert.deepEqual(app.scene(id,seconds,undefined,true).pixels,expected(i,4,0).pixels);
    el('resetTune').onclick();
    assert.equal(+el('depth').value,2);
  }
  app.choose(61);
  assert.equal(+el('depth').max,175);
}

async function checkStandalone() {
  const settings = Object.fromEntries(queue.map((id,i)=>[id,{depth:i%5}]));
  const output = {family:'iee',profile:'A',geometry:'20x2',baud:19200,framing:'8N1',rowOrder:'normal'};
  const prefs = {duration:seconds,rate:fps,cuts:false};
  const markers = [], records = [];
  // Standalone rendering uses a fresh copy of the controller, with no shared DOM.
  const nodes = {};
  const renderer = boot({addEventListener(){}}, {...doc,getElementById:id=>nodes[id]??=make()}, webcrypto);
  for (const id of ['tempo','depth','limit','length']) {
    const {min,max} = el(id);
    Object.assign(nodes[id],{min,max});
  }
  for (const pack of structuredClone(app.freezePacks())) renderer.registerVfdPack(pack);
  const config = {v:1,queue,output,prefs,settings,baud:output.baud,format:output.framing};
  const builder = app.packetBuilder(256 * 1024);
  const info = await renderer.renderPlaylist(config,(ms,data,clock,id) => {
    builder.emit(ms,data,clock,id);
    if (id!=null) {
      assert(!ms && !data.length && !clock);
      markers.push(id);
    } else {
      assert(!clock && ms>0 && ms>=Math.ceil(data.length*1000/1920));
    }
    records.push({data,ms,id});
  });
  assert.deepEqual(markers,queue);
  const total = records.reduce((sum,r)=>sum+r.ms,0);
  assert.equal(info.durationMs,total);
  assert(total>=queue.length*seconds*1000 && total<queue.length*(seconds*1000+100));
  // The uploader maps runtime IDs to reserved PFP1 markers. Check the actual file
  // rather than trusting callback IDs to survive serialization.
  const compiled = Buffer.from(builder.finish({...config,render:info}));
  assert.equal(compiled.subarray(0,4).toString(),'PFP1');
  let offset = 8 + compiled.readUInt32LE(4);
  assert(offset <= 8+32768);
  const header = JSON.parse(compiled.subarray(8,offset));
  assert.deepEqual(header.queue,slugs.map((_,i)=>128+i));
  assert.deepEqual(app.fromBoard(header).settings,settings);
  for (const {ms,id,data} of records) {
    assert.equal(compiled.readUInt16LE(offset),ms);
    const count = compiled.readUInt16LE(offset+2);
    offset+=4;
    if (id!=null) {
      assert.equal(count,65534);
      assert.equal(compiled[offset++],128+queue.indexOf(id));
    } else {
      assert.equal(count,data.length);
      assert(compiled.subarray(offset,offset+count).equals(Buffer.from(data)));
      offset+=count;
    }
  }
  assert.equal(offset,compiled.length);
  const decode = decoder(app.A);
  for (let loop=0;loop<2;loop++) {
    let index=-1, first=false;
    for (const {data,id} of records) {
      if (id!=null) {assert(!first);index++;first=true;continue}
      const shown=decode(data);
      if (first) {
        assert([14,15].includes(data[0]) && data[1]===22);
        assert.deepEqual(shown.tiles,expected(index,index%5,0).tiles);
        first=false;
      }
    }
    assert(!first);
  }
}

(async()=>{
  await checkImport();
  checkBoardMapping();
  checkLive('A');
  checkLive('B');
  await checkStandalone();
  console.log('PASS seven downloads, 4,480 frames in both IEE profiles, import validation and standalone replay');
})().catch(e=>{console.error(e);process.exitCode=1});
