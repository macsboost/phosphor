"""Refresh the marked assets inside the single-file controller."""
from pathlib import Path
import json,hashlib
root=Path(__file__).resolve().parents[1]
tools=root/'tools'
source=root/'Phosphor.html'
s=source.read_text()
def read(name):
 return (tools/name).read_text()
def put(a,b,content):
 global s
 assert s.count(a)==s.count(b)==1
 s=s[:s.index(a)+len(a)]+'\n'+content+'\n'+s[s.index(b):]
def literal(x):
 return json.dumps(x,ensure_ascii=False).replace('<',r'\u003c')
packs=[]
for item in json.loads((root/'packs/catalog.json').read_text())['packs']:
 raw=(root/'packs'/item['file']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=item['sha256']: raise Exception(item['file'])
 packs.append(raw.decode())
vendor='const shaPack=(()=>{const module={exports:{}},window={JS_SHA256_NO_NODE_JS:true};\n/*'+read('vendor/sha256.LICENSE')+'*/\n'+read('vendor/sha256.min.js')+'\nreturn module.exports})();'
runtime=read('pack-runtime.js')
language=read('script-runtime.js')
# Reuse the same parser and rasterizer in a disposable browser worker.
script=language+'\n'+runtime[runtime.index('function bakeScript('):runtime.index('// The worker code')]+"""
self.onmessage=({data:{p,levels,count}})=>{
 try{const bytes=bakeScript(p,levels,count,VfdScript.compile);postMessage({bytes},[bytes.buffer])}
 catch(e){postMessage({error:e.message})}
};"""
put('// BEGIN PACK RUNTIME','// END PACK RUNTIME','\n'.join([vendor,runtime,language,'const scriptWorkerSource='+literal(script)+';', 'const bundledPacks='+literal(packs)+';']))
put('/* BEGIN STUDIO */','/* END STUDIO */',read('studio.css')+'\n'+read('packs.css'))
put('<!-- BEGIN PACKS -->','<!-- END PACKS -->',read('packs.html'))
put('// BEGIN STUDIO UI','// END STUDIO UI',read('studio.js')+'\n'+read('pack-ui.js'))
source.write_text(s)
