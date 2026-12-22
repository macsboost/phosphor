// Phosphor drawing language. Parse once into closures over strictly numeric slots.
// Scripts have no object access. Only the five drawing operations can reach the host.
const VfdScript = (() => {
 const example = `repeat 8 as i {
  let x = wrap(t * 27.5 + 32 - i * 1.7, 110) - 5
  let y = 6.5 + height * sin(x * 0.16 - t * pi / 2)
  disk(x, y, 2.1 - i * 0.2)
}`;
 const {sin,cos,sqrt,abs,floor,ceil,round,min,max} = Math;
 const math = new Map(Object.entries({
  sin,cos,sqrt,abs,floor,ceil,round,min,max,
  wrap:(x,n)=>n>0 ? ((x%n)+n)%n : NaN,
  clamp:(x,a,b)=>min(b,max(a,x))
 }));
 const ops = new Map(Object.entries({
  '+':(a,b)=>a+b, '-':(a,b)=>a-b, '*':(a,b)=>a*b, '/':(a,b)=>a/b, '%':(a,b)=>a%b
 }));
 const shapes = new Map([['pixel',2],['line',4],['rect',4],['disk',3],['text',2]]);
 const fail = (line,why)=>{throw Error('Line '+line+' · '+why)};
 function tokenize(source) {
  if(typeof source!=='string'||source.length>8192) fail(1,'Use up to 8192 characters');
  const tokens=[];
  const re=/\s+|\/\/.*|#[^\n]*|[A-Za-z_][A-Za-z_0-9]*|\d+(?:\.\d*)?|\.\d+|"[ -!#-~]{0,20}"|[(){}+*/%,=;-]/y;
  let line=0;
  for(const s of source.split(/\r\n?|\n/)){
   line++;
   for(let pos=0;pos<s.length;){
    re.lastIndex=pos;
    const m=re.exec(s);
    if(!m) fail(line,s[pos]==='"'?'Use up to 20 printable ASCII characters inside double quotes':'Unexpected character');
    pos=re.lastIndex;
    if(/^\s|^\/\/|^#/.test(m[0]))continue;
    if(tokens.length>=2048) fail(line,'Too many tokens');
    tokens.push({s:m[0],line});
   }
  }
  tokens.push({s:'',line});
  return tokens;
 }
 function compile(source){
  const tokens=tokenize(source);
  let pos=0, slots=4, work=0, calls=0, nodes=0, scale=1;
  const at=()=>tokens[pos], take=s=>at().s===s && !!(++pos);
  function need(s){ if(!take(s))fail(at().line,'Expected '+s) }
  const number=s=>/^[0-9.]/.test(s);
  let names=new Map([['t',0],['time',0],['k',1],['height',1],['pi',2],['tau',3]]);
  function bind(token){
   const {s,line}=token;
   if(!/^[A-Za-z_]/.test(s)||s.length>40||names.has(s)||math.has(s)||shapes.has(s)||['let','repeat','as'].includes(s))
    fail(line,'Choose an unused variable name');
   names.set(s,slots);
   return slots++;
  }
  function bill(line){
   work+=scale;
   if(work>4096) fail(line,'Reduce the work per frame');
  }
  function expr(depth=0,prec=0){
   const {line,s}=at();
   if(depth>20||++nodes>128) fail(line,'Simplify this expression');
   bill(line);
   let read;
   if(take('(')){read=expr(depth+1);need(')')}
   else if(take('-')||take('+')){
    const term=expr(depth+1,3);
    read=s==='-'?v=>-term(v):term;
   }else if(number(s)){
    pos++;
    const n=Number(s);
    if(!Number.isFinite(n))fail(line,'Number too large');
    read=()=>n;
   }else if(names.has(s)){
    pos++;
    const i=names.get(s);
    read=v=>v[i];
   }else if(math.has(s)){
    pos++;need('(');
    const fn=math.get(s),a=expr(depth+1);
    if(fn.length===1) read=v=>fn(a(v));
    else{
     need(',');
     const b=expr(depth+1);
     if(fn.length===2)read=v=>fn(a(v),b(v));
     else{
      need(',');
      const c=expr(depth+1);
      read=v=>fn(a(v),b(v),c(v));
     }
    }
    need(')');
   }else fail(line,'Expected a number, variable or math function');
   while(ops.has(at().s)){
    const op=at().s, rank=op==='+'||op==='-'?1:2;
    if(rank<=prec)break;
    pos++;
    const fn=ops.get(op),left=read,right=expr(depth+1,rank);
    read=v=>fn(left(v),right(v));
   }
   return read;
  }
  function value(){
   const line=at().line;
   nodes=0;
   const fn=expr();
   return v=>{
    const n=fn(v);
    if(!Number.isFinite(n))fail(line,'Calculation produced an invalid number');
    return n;
   };
  }
  function drawing({s,line}){
   calls+=scale;
   if(calls>256)fail(line,'Limit the frame to 256 drawing calls');
   need('(');
   const args=[value()];
   while(args.length<shapes.get(s)){need(',');args.push(value())}
   const [a,b,c,e]=args;
   let label,lit=()=>1;
   if(s==='text'){
    need(',');
    if(at().s[0]!=='"')fail(line,'Expected text in double quotes');
    label=tokens[pos++].s.slice(1,-1);
   }else if(take(','))lit=value();
   need(')');
   return (v,d,budget)=>{
    const x=a(v),y=b(v),m=c?c(v):0,n=e?e(v):0,z=lit(v);
    if(max(abs(x),abs(y),abs(m),abs(n))>512)fail(line,'Coordinates must stay within ±512');
    if(z!==0&&z!==1)fail(line,'Use 0 or 1 for the last drawing argument');
    if(s==='disk'&&m<0 || s==='rect'&&(m<0||n<0))fail(line,'Sizes cannot be negative');
    const cost=s==='disk'?(2*ceil(m)+1)**2:s==='line'?ceil(max(abs(x-m),abs(y-n)))+2:
     s==='rect'?(ceil(m)+1)*(ceil(n)+1):s==='text'?label.length:1;
    if((budget.left-=cost)<0)fail(line,'Reduce the number or size of shapes');
    if(s==='disk')d.disk(x,y,m,z);
    else if(s==='line')d.l(round(x),round(y),round(m),round(n),z);
    else if(s==='rect')d.rect(round(x),round(y),round(m),round(n),z);
    else if(s==='text')d.text(round(x),round(y),label);
    else d.p(round(x),round(y),z);
   };
  }
  function block(depth){
   const steps=[];
   while(at().s&&at().s!=='}'){
    const token=at(),{line,s}=token;
    bill(line);
    if(take('let')){
     const name=at();if(!name.s)fail(line,'Expected a variable name');
     pos++;need('=');
     const fn=value(),slot=bind(name);
     steps.push(v=>{v[slot]=fn(v)});
    }else if(take('repeat')){
     if(depth>=3)fail(line,'Limit repeat nesting to three levels');
     const count=Number(at().s);
     if(!Number.isInteger(count)||count<1||count>128)fail(line,'Use a repeat count from 1 to 128');
     pos++;need('as');
     const outer=names;names=new Map(names);
     const slot=bind(at());pos++;
     need('{');scale*=count;
     bill(line);
     const loop=block(depth+1);
     scale/=count;names=outer;need('}');
     steps.push((v,d,b)=>{for(let i=0;i<count;i++){v[slot]=i;loop(v,d,b)}});
    }else if(shapes.has(s)){pos++;steps.push(drawing(token))}
    else fail(line,'Expected let, repeat or a drawing command');
    take(';');
   }
   return (v,d,b)=>{for(const step of steps)step(v,d,b)};
  }
  const run=block(0);
  if(at().s)fail(at().line,'Unexpected closing brace');
  if(!calls)fail(1,'Add a drawing command');
  const values=new Float64Array(slots);
  values[2]=Math.PI;values[3]=2*Math.PI;
  return (d,t,k)=>{
   if(!Number.isFinite(t)||!Number.isFinite(k))fail(1,'Check the time and slider inputs');
   values[0]=t;values[1]=k;
   run(values,d,{left:4096});
  };
 }
 return {compile,example};
})();
