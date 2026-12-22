'use strict';
// Offline build inputs only. Downloads contain data and no executable JavaScript.
// The 100 × 14 mask overlays a 20 × 2 ROM character background, one 5 × 7 tile at a time.
const {sin,cos,PI,round,abs,min,max,floor,sqrt,hypot,atan2}=Math, tau=2*PI;
const sat=x=>min(1,max(x,0)), ease=x=>sat(x)**2*(3-2*sat(x)),lerp=(a,b,u)=>a+(b-a)*u;
function surface(){
 const pixels=new Uint8Array(1400),cells=Array(40).fill(32);
 function p(x,y,v=1){x=round(x);y=round(y);if(x>=0&&x<100&&y>=0&&y<14)pixels[y*100+x]=v}
 function l(x,y,X,Y,v=1){x=round(x);y=round(y);X=round(X);Y=round(Y);const n=max(abs(x-X),abs(y-Y),1);
  for(let i=0;i<=n;i++)p(lerp(x,X,i/n),lerp(y,Y,i/n),v)}
 function rect(x,y,w,h,v=1){for(let i=0;i<w;i++)for(let j=0;j<h;j++)p(x+i,y+j,v)}
 function disk(cx,cy,r,v=1){for(let i=Math.ceil(cx-r);i<=cx+r;i++)for(let j=Math.ceil(cy-r);j<=cy+r;j++)if((i-cx)**2+(j-cy)**2<=r*r)p(i,j,v)}
 function text(col,row,str){Array.from(str,(c,i)=>{if(col+i>=0&&col+i<20)cells[20*row+col+i]=c.charCodeAt(0)})}
 return {pixels,cells,p,l,disk,rect,text}
}
function breakbeat(d,t,k){
 dance(d,t,k);
 // Two reflected banks of equalizer lights share one custom tile.
 for(let i=0;i<7;i++){
  const val=sin(t*tau*2-i*.86)+.58*sin(t*tau*4+i*1.75)+.32*cos(i*2.8-t*tau);
  for(const x of [i,19-i]){
   if(val>0.43)d.rect(5*x+1,1,2,6);
   if(val>-.64)d.rect(5*x+1,8,2,6);else d.text(x,1,'_');
  }
 }
}
function fighters(d,t,k){
 duel(d,t,k);
 const right=t<4.75?6:t<7.5?3:min(6,3+floor((t-7.5)*8));
 for(let j=0;j<6;j++){
  d.rect(j*5,2,4,3);
  if(j<right)d.rect(95-j*5,2,4,3);else d.text(19-j,0,'-');
 }
 d.text(0,1,'P1');d.text(18,1,'P2');
 if(t>=4.76&&t<5.7)d.text(14,1,'HIT');
 else if((t>.8&&t<1.2)||(t>1.4&&t<1.85))d.text(13,1,'GRD');
 else if(t>=2.72&&t<3.3)d.text(3,1,'LOW');
}
function ninja(d,t,k){
 // One traversal, mirrored on the second pass. The throwing star uses a ROM asterisk.
 const u=t%4,returning=t>=4;
 const X=f=>returning?99-f:f;
 const x=u<1.08?9+30*ease(u/1.08):u<2.06?39+28*sat((u-1.08)/.98):u<2.46?67+5*ease((u-2.06)/.4):u<3.14?72:72+18*ease((u-3.14)/.86);
 const air=sat((u-1.08)/.98),arc=sin(PI*air);
 const crouch=u<.24?1-ease(u/.24):u<1.08?ease((u-.83)/.25):u<2.06?0:u<2.42?1-ease((u-2.06)/.36):u<3.5?0:ease((u-3.5)/.5);
 const stride=sin(tau*(u<1.08?2*u:2.3*(u-3.14))),running=u<1.08||u>3.14;
 let flip=tau*ease((u-1.06)/1.02);
 const y=7+2*crouch-1.45*arc,contract=1-.30*arc;
 const pt=(a,b)=>[X(round(x+contract*(a*cos(flip)-b*sin(flip)))),round(y+contract*(a*sin(flip)+b*cos(flip)))];
 const limb=(...arr)=>{for(let i=2;i<arr.length;i+=2)d.l(...pt(arr[i-2],arr[i-1]),...pt(arr[i],arr[i+1]))};
 const tuck=arc**2,kick=running?stride:.65;
 limb(0,1,2+2*kick,3-3*tuck-crouch,4*kick,6-2*crouch-3*tuck-(running?1.5*max(-stride,0):0));
 limb(0,1,1-2*kick,3-3*tuck-crouch,-5*kick,6-2*crouch-4*tuck-(running?1.5*max(stride,0):0));
 limb(0,1,1,-2,1,-4);limb(-1,0,0,-2);
 limb(1,-2,-2,-1,-4,-3);
 const toss=ease((u-2.37)/.19)-ease((u-2.78)/.3);
 limb(1,-2,3,-1-toss,3+3*toss,-3+toss);
 const [hx,hy]=pt(1,-4);
 d.rect(hx-1,hy-1,3,3);d.p(hx+(returning?-1:1),hy,0);
 const sw=(.8+.45*sin(tau*3*u))*k;limb(0,-4,-2,-5,-3-2*k,-5+cos(u*tau*3));
 limb(0,-4,-3,-4+sw,-3-2*k,-4+sw+sin(u*tau*3-2)*k);
 if(u>=2.55&&u<3.13){
  const pos=round(16+3*sat((u-2.55)/.58));d.text(returning?19-pos:pos,0,'*');
 }
 if(u>=3.13&&u<3.32)d.text(returning?0:19,0,'#');
 if(u<.85||u>3.35){
  for(let j=1;j<=3;j++){
   let c=floor(x/5)-2-j;if(c>=0)d.text(returning?19-c:c,1,j===1?'=':'-')
  }
 }
 for(let c=0;c<20;c++)if(d.cells[20+c]===32&&c%4!==1)d.text(c,1,'_')
}
function rotor(d,cx,cy,r,a,n,lean=1){
 for(let y=0;y<14;y++)for(let x=Math.ceil(cx-7);x<=cx+7;x++){
  const dx=(x-cx)/lean,dy=y-cy,h=hypot(dx,dy),theta=atan2(dy,dx);
  const w=(theta-a-.65*h/r)*n;
  if(abs(h-r)<.52||(h<r-1.05&&h>1.4&&cos(w)>.02+.18*h/r)||(h<1.65&&h>.3))d.p(x,y);
 }
}
function fans(d,t,k){
 const n=round(1+3*k), a=tau*(2.5*t-2.15*sin(t*tau/8))/n;
 for(let i=0;i<5;i++)rotor(d,12+i*20,6.5,6.4,a,n);
}
function breeze(d,t,k){
 const spin=tau*(.875*t-.35*sin(t*tau/8)),yaw=sin(t*tau/8);
 const cx=47+round(2*yaw);
 rotor(d,cx,5,5,spin,3,1-.33*abs(yaw));
 d.rect(46,10,3,3);d.rect(42,13,11,1);
 for(const side of [-1,1]){
  const power=(1+side*yaw)*.5;
  for(let i=0;i<7;i++){
   const phase=(i+16-(t*3)%8)%8, col=side>0?13+i:6-i;
   if(phase>1.1&&phase<3.15)continue;
   const len=power*k*7;
   if(i===0||i<len){
    const style=(floor(phase)+16)%3;
    for(let dx=0;dx<5;dx++){
     const wave=round(1.5*sin(tau*(style*5+dx)/15));
     d.p(col*5+dx,3+wave);
     d.p(col*5+dx,10+wave)
    }
   }
  }
 }
}
function drive(d,t,k){
 const {p,l,rect}=d;
 const spin=tau*(1.25*t-.75*sin(t*tau/8));
 const seek=sat(.45+.27*k*sin(t*tau*1.5)+.22*k*sin(t*tau*2.75));
 const arm=t<2?ease(t/2)*.42:t<4?lerp(.42,seek,ease((t-2)*2)):t<6?lerp(seek,.65,ease((t-4)*2)):.65*(1-ease((t-6)/1.5));
 // A fixed spindle, concentric tracks and a moving pair of reflections.
 for(let x=40;x<54;x++)for(let y=0;y<14;y++){
  const r=hypot(x-46.5,y-6.5),a=atan2(y-6.5,x-46.5);
  if(abs(r-6.42)<.47||abs(r-4.4)<.4&&cos(a*3-spin*2)>.05||r<1.6||r<5.8&&r>2.35&&cos(2*(a-spin)+r*.26)>.76)p(x,y)
 }
 const theta=-1.54-.98*arm;
 const pivot=[57,11],tip=[57+10.4*cos(theta),11+10.4*sin(theta)];
 l(...pivot,...tip);l(58,10,tip[0]+1,tip[1]);rect(56,10,3,3);p(57,11,0);
 rect(round(tip[0])-1,round(tip[1]),3,2);
 const flag=['SPIN','SEEK','READ','PARK'][floor(t/2)];
 d.text(0,0,'HDD 01');d.text(0,1,flag);
 d.text(14,0,t>1&&t<6.1?'LBA':t<1?'START':'IDLE');
 if(t>1&&t<6.1)d.text(14,1,('000000'+(4096+floor(arm*32768)+floor(54*t))).slice(-6));
 else d.text(14,1,'---');
}
function engine(d,t,k){
 // Two crank phases share their patterns across the cylinder bank.
 const phi=tau*(t-0.45*sin(t*tau/8));
 const cycle=phi/(tau*2),firing=[0,2,3,1][floor((cycle%1)*4)];
 const flash=(cycle*4)%1<.31;
 for(let j=0;j<4;j++){
  const x=15+j*20,phase=phi+(j===1||j===2?PI:0);
  const r=1.45+.65*k,rod=5.6;
  const dx=r*sin(phase),pin=10.5-r*cos(phase);
  const crown=round(pin-sqrt(rod*rod-dx*dx));
  d.l(x,0,x+9,0);d.l(x,0,x,8);d.l(x+9,0,x+9,8);
  d.rect(x+1,crown,8,2);d.rect(x+3,crown+2,4,1);
  const ex=x+4.5+round(dx*10000)/10000,ey=round(pin*10000)/10000;
  d.l(x+4,crown+2,ex,ey);d.l(ex,ey,x+4.5,10.5);d.p(x+4,11);d.p(x+5,11);
  d.rect(round(ex-.5),round(ey-.5),2,2);
  if(flash&&j===firing)d.text(x/5-1,0,'*');
  if(j<3)d.text(x/5+2,1,'--')
 }
 d.text(0,0,'I4');d.text(0,1,'4T');
 d.text(18,0,'#'+(firing+1));d.text(18,1,flash?'**':'--')
}
function dance(d,t,k=1){
 // Key joints, in pairs: head, shoulder, hip, elbows & hands, knees & feet.
 const rock=[9,1,9,4,9,8,6,5,3,3,12,5,15,3,6,10,5,13,12,10,13,13];
 const lift=[8,2,8,5,8,8,5,5,3,7,11,4,12,1,6,10,5,13,11,8,13,11];
 const kick=[6,1,6,4,8,7,3,4,1,2,9,3,11,1,6,10,5,13,11,6,15,5];
 const cross=[7,1,7,4,8,8,5,6,3,4,10,5,12,7,6,10,5,13,11,9,9,12];
 const squat=[9,4,9,7,9,10,6,7,3,9,12,7,15,9,6,9,5,13,12,9,13,13];
 const plant=[6,4,6,7,9,10,4,10,3,13,9,6,11,4,11,8,12,13,13,10,16,12];
 const sweep=[6,4,6,7,10,9,4,10,3,13,9,6,10,3,11,12,14,13,13,8,17,7];
 const tuck=[9,4,9,7,9,10,6,10,5,13,12,10,13,13,7,9,8,12,11,9,10,12];
 const low=[7,9,9,10,12,8,6,12,4,13,11,12,14,13,11,5,9,3,15,9,18,10];
 const invert=[9,12,9,9,9,6,6,10,5,13,12,10,13,13,6,4,3,2,12,4,15,2];
 const freeze=[6,6,8,8,12,7,7,10,6,13,9,5,7,3,12,4,14,1,15,8,18,7];
 const arch=[6,7,8,8,11,7,7,10,6,13,9,5,11,4,12,4,15,3,14,9,15,13];
 const flip=a=>[0,2,4,10,12,6,8,18,20,14,16].flatMap(i=>[18-a[i],a[i+1]]);
 const mix=(a,b,u)=>a.map((x,i)=>x+(b[i]-x)*u);
 const frames=[[0,rock],[.2,lift],[.39,kick],[.5,kick],[.7,cross],[.96,rock],
  [1.18,flip(lift)],[1.37,flip(kick)],[1.47,flip(kick)],[1.68,flip(cross)],
  [1.85,squat],[2,plant],[2.19,sweep],[2.34,plant],[2.5,tuck],
  [2.69,flip(sweep)],[2.84,flip(plant)],[3,tuck],[3.18,sweep],[3.36,plant],
  [3.57,low],[3.8,invert],[4,invert],[6,invert],[6.26,freeze],[7,freeze],
  [7.24,arch],[7.46,plant],[7.62,squat],[7.88,rock],[8,rock]];
 const j=frames.findIndex(([when])=>when>t%8);
 const [t0,a]=frames[j-1],[t1,b]=frames[j];
 const u=(t%8-t0)/(t1-t0),p=mix(a,b,u*(.4+.6*u*(3-2*u)));
 if(t>=4&&t<6){
  // Two and a half revolutions with the near leg tucked towards the viewer.
  const w=(t-4)*.5,phase=5*Math.PI*w*w*(3-2*w),c=Math.cos(phase),s=Math.sin(phase);
  for(const side of [-1,1]){
   const knee=side===-1?14:18;
   p[knee]=9+3*c*side;p[knee+1]=4+s*side;
   p[knee+2]=9+6*c*side+1.7*s*side;p[knee+3]=2+2*s*side;
  }
  // Rotate the hips and let each hand lift for a moment.
  p[4]+=s;p[2]+=.65*s;
  p[9]-=Math.max(0,2*s);p[13]-=Math.max(0,-2*s);
 }
 // Widen only free legs, leaving weight-bearing joints on the floor.
 for(const n of [14,18]){
  const f=(k-1)*.8*Math.min(1,(13-p[n+3])/4);
  p[n]+=(p[n]-p[4])*f*.72;p[n+2]+=(p[n+2]-p[4])*f;
 }
 const X=i=>40+Math.max(0,Math.min(19,Math.round(p[i*2]))),Y=i=>Math.max(0,Math.min(13,Math.round(p[i*2+1])));
 for(const [a,b] of [[0,1],[1,2],[1,3],[3,4],[1,5],[5,6],[2,7],[7,8],[2,9],[9,10]])d.l(X(a),Y(a),X(b),Y(b));
 d.disk(X(0),Y(0),1.45);
}
function duel(d,t,k=1){
  // Each pose faces inwards. Head, shoulders, hips, rear arm, lead arm,
  // rear leg and lead leg, with planted toes throughout each transfer.
  const guard=[5,2, 5,4, 4,8, 2,6,2,4, 7,6,8,3, 2,11,0,13, 7,10,8,13],
        bounce=[5,3, 5,5, 4,9, 2,7,2,5, 7,7,8,4, 2,11,0,13, 7,10,8,13],
        load=[4,3, 4,5, 3,9, 1,7,1,5, 6,7,7,4, 1,11,0,13, 6,10,8,13],
        jab=[6,2, 6,4, 5,8, 3,6,3,4, 9,4,11,4, 3,11,1,13, 8,10,8,13],
        block=[5,3, 5,5, 4,9, 2,7,2,4, 8,6,8,2, 2,11,0,13, 7,10,8,13],
        flinch=[4,3, 4,5, 4,9, 1,7,1,5, 7,6,7,2, 2,11,0,13, 7,10,8,13],
        squat=[5,6, 5,8, 3,11, 2,8,2,6, 7,10,8,7, 1,11,0,13, 6,11,7,13],
        coil=[5,5, 5,7, 4,10, 2,9,2,6, 8,10,8,8, 1,11,0,13, 7,11,8,13],
        wind=[4,2, 4,4, 5,8, 1,6,1,4, 7,5,7,3, 5,11,4,13, 8,6,8,10],
        kick=[3,3, 4,5, 6,8, 2,7,0,6, 7,6,8,3, 5,11,4,13, 10,5,14,2],
        rush=[7,4, 7,6, 6,9, 4,8,4,6, 9,9,10,7, 3,10,1,13, 9,10,9,13],
        rise=[8,2, 8,4, 7,8, 5,6,4,4, 11,5,12,2, 5,11,3,13, 9,10,9,13],
        struck=[4,2, 5,4, 5,8, 2,5,1,3, 8,6,9,4, 3,10,1,12, 8,10,8,13],
        down=[2,6, 3,8, 5,12, 1,10,0,13, 6,8,7,6, 4,10,3,13, 8,10,10,13],
        brace=[3,5, 3,7, 4,11, 1,9,0,12, 6,9,7,7, 2,11,1,13, 7,10,8,13];
  function sample(keys){
    let i=1;
    while(i<keys.length-1&&t>keys[i][0])i++;
    const [a,A]=keys[i-1],[b,B]=keys[i],u=(t-a)/(b-a);
    return A.map((v,j)=>v+(B[j]-v)*u*u*(3-2*u));
  }
  const left=sample([[0,guard],[.34,bounce],[.62,load],[.8,jab],[.92,jab],[1.14,guard],
    [1.23,load],[1.4,jab],[1.55,jab],[1.8,guard],[2,bounce],[2.24,guard],[2.62,squat],
    [3.12,squat],[3.48,coil],[3.82,bounce],[4,guard],[4.28,coil],[4.55,rush],
    [4.75,rise],[5.02,rise],[5.38,rush],[5.8,guard],[6,bounce],[6.34,guard],[6.7,bounce],
    [7,guard],[7.28,load],[7.63,bounce],[8,guard]]);
  const right=sample([[0,bounce],[.38,guard],[.68,block],[.8,block],[.91,flinch],[1.16,block],
    [1.4,block],[1.53,flinch],[1.87,guard],[2,guard],[2.23,load],[2.57,wind],[2.8,kick],
    [3.03,kick],[3.38,wind],[3.7,bounce],[4,guard],[4.36,bounce],[4.64,guard],[4.75,guard],
    [4.88,struck],[5.19,struck],[5.65,down],[6.02,down],[6.33,brace],[6.78,bounce],[7,guard],
    [7.4,bounce],[7.72,guard],[8,bounce]]);
  // Lift both feet along a short arc while the shoulders recoil.
  if(t>=4.75&&t<5.65){
    const u=(t-4.75)/.9, a=Math.sin(Math.PI*u),force=a*k;
    for(let j=0;j<right.length;j+=2){
      right[j]-=force*(j<6?1.65:.92);
      right[j+1]-=force*(j===0?.9:1.5);
    }
  }
  function draw(p,mirror){
    const X=i=>40+Math.max(0,Math.min(19,Math.round(mirror?19-p[2*i]:p[2*i]))),
          Y=i=>Math.max(0,Math.min(13,Math.round(p[2*i+1])));
    for(const [a,b] of [[0,1],[1,2],[1,3],[3,4],[1,5],[5,6],[2,7],[7,8],[2,9],[9,10]])
      d.l(X(a),Y(a),X(b),Y(b));
    const x=Math.max(41,Math.min(58,X(0))),y=Math.max(1,Y(0));
    d.rect(x-1,y-1,3,3);
    if(mirror)d.p(x,y,0);
  }
  draw(right,true);draw(left,false);
  // Short impact rays stay clear of the faces at contact.
  for(const [at,x,y] of [[.8,51,4],[1.4,51,4],[4.75,52,2]]){
    const u=(t-at)/.17;
    if(u>=0&&u<1){
      for(const [a,b] of [[0,-1],[0,1],[-1,-1],[1,1],[1,-1],[-1,1]]){
        const r=Math.round(1.3+1.7*u*k), xx=x+r*a,yy=y+r*b;
        if(xx>=40&&xx<60&&yy>=0&&yy<14)d.p(xx,yy);
      }
    }
  }
  if(t>=2.68&&t<3.04)d.l(46,0,49,0);
  if(t>=5.65&&t<5.84){d.p(48,12);d.p(49,11);d.p(57,12);d.p(59,11)}
}

module.exports = {surface, breakbeat, ninja, fighters, fans, breeze, drive, engine};
