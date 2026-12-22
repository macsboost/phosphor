// Run with node tools/script.test.cjs. No DOM, network or serial device required.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/script-runtime.js','utf8');
const {compile,example}=vm.runInNewContext(source+'\nVfdScript',{},{
 codeGeneration:{strings:false,wasm:false}
});
function trace(code,t=0,k=3){
 const calls=[];
 const d=Object.fromEntries(['p','l','disk','rect','text'].map(s=>[s,(...args)=>calls.push([s,...args])]));
 compile(code)(d,t,k);
 return calls;
}
assert.deepEqual(trace(`// a little scene
let speed = 5 + 3 * 10
let x = wrap(t * speed, 100)
repeat 2 as i {
 let y = i * height
 pixel(x, y)
 line(x, y, x + 2, y + 1)
}
disk(x, k, 2.5, 0)
rect(x, k, 4, 5)
text(0, 1, "HELLO // # !") # text comment`,3),[
 ['p',5,0,1],['l',5,0,7,1,1],['p',5,3,1],['l',5,3,7,4,1],['disk',5,3,2.5,0],
 ['rect',5,3,4,5,1],['text',0,1,'HELLO // # !']
]);
assert.deepEqual(trace(`let x=wrap(-5, 7); pixel(x, 27/3/3)
pixel(min(6, max(2,3)), clamp(15,4,7))
pixel(5-3-1, (1+2)*-2 + 9)
disk(round(abs(-.9)), ceil(.5), floor(sqrt(9)))
pixel(cos(tau), sin(pi/2))
pixel(25 % 7, +time * 2)`,2),[
 ['p',2,3,1],['p',3,7,1],['p',1,3,1],['disk',1,1,3,1],['p',1,1,1],['p',4,4,1]
]);
assert.deepEqual(trace('repeat 2 as i { repeat 2 as j { pixel(i, j) } } repeat 1 as i { pixel(i,0) }'),[
 ['p',0,0,1],['p',0,1,1],['p',1,0,1],['p',1,1,1],['p',0,0,1]
]);
for(const invalid of [
 '', 'let', 'let z=1', 'pixel()', 'pixel(1)', 'pixel(1,2,3)', 'pixel(1,2,1,0)',
 'let x = x pixel(x,2)', 'let t = 1 pixel(1,2)', 'let z = 1 let z = 2 pixel(z,z)',
 'repeat 1 as i { pixel(i,1) } pixel(i,2)', 'repeat 1 as i {pixel(i,2)', 'pixel(1,2)}',
 'repeat 0 as i {pixel(i,2)}', 'repeat k as i {pixel(i,2)}', 'repeat 129 as i {pixel(i,2)}',
 'repeat 128 as i {repeat 128 as j {pixel(i,j)}}','repeat 128 as i {pixel(i,1) pixel(i,2) pixel(i,3)}',
 'repeat 1 as i {repeat 1 as j {repeat 1 as h {repeat 1 as z {pixel(z,h)}}}}',
 'repeat 90 as i {disk(0,0,5)}', 'line(0,0,0,9999999)', 'rect(1,2,-4,5)', 'disk(1,2,-500)',
 'text(0,0,"12345678901234567890!")', 'text(0,0,"é")', 'text(0,0,"\\n\n")', 'text(1,2,3)',
 'pixel(1/0,1)', 'pixel(1,sqrt(-1))', 'pixel(1,wrap(1,0))', 'pixel(0,0.0.0)',
 'constructor("anything")', 'pixel(Math.sin(1),2)', 'pixel(window,0)', 'pixel(__proto__,0)',
 'fetch("data:,x")', 'pixel(alert(1),0)', 'pixel(x=>1,0)', 'while(1){}',
 'pixel(0,0)'+' '.repeat(8200), 'pixel('+'-'.repeat(600)+'1,0)',
 'pixel('+'1+'.repeat(200)+'1,2)', 'pixel(0,0) '.repeat(360)
])assert.throws(()=>trace(invalid),/Line \d+/,invalid);
assert.throws(()=>trace('let a=0\n\n disk(3,3,1/a)'),/Line 3/);
assert.throws(()=>trace('let a=0\n\n pixel(3,missing)'),/Line 3/);
// Check every Pulse Train pose against the 9 available dynamic tiles.
const draw=compile(example);
let max=0;
for(let height=0;height<=5;height++){
 for(let i=0;i<128;i++){
  const tiles=Array(40).fill(0);
  draw({disk(x,y,r){
   for(let u=Math.max(0,Math.ceil(x-r));u<=Math.min(99,x+r);u++){
    for(let v=Math.max(0,Math.ceil(y-r));v<=Math.min(13,y+r);v++){
     if((u-x)**2+(v-y)**2>r*r)continue;
     const idx=Math.floor(u/5)+20*Math.floor(v/7),mask=2**(v%7*5+u%5);
     if(!(Math.floor(tiles[idx]/mask)%2))tiles[idx]+=mask;
    }
   }
  }},i/16,height);
  const used=new Set(tiles.filter(Boolean)).size;
  assert.ok(used>0&&used<=9, 'height '+height+' frame '+i+' used '+used+' patterns');
  max=Math.max(max,used);
 }
}
console.log('Script expressions, scope, limits and 768 Pulse Train frames passed. Peak tiles',max);
