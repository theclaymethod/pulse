// Pulse fullscreen pass. Seconds 0–3 Welch, 3–6 Blood, 6–10 Pulse signature, 10–13 code.
struct Clock { @size(16) time:f32 }
@group(0) @binding(0) var<uniform> clock:Clock;
@vertex fn fullscreen(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
  return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.,0.,1.);
}

const CREAM=vec3f(1.,.965,.89);
const GOLD=vec3f(1.,.74,.27);
const RED=vec3f(1.,.16,.22);
const NIGHT=vec3f(.032,.055,.098);
const WINE=vec3f(.048,.018,.035);

// One heartbeat drives the trace, its pen and the full stop above it.
const PERIOD=.75;
const FIRST_BEAT=3.6;
const SCROLL=.6;
const PEN_X=.4175;

fn box(p:vec2f,b:vec2f)->f32 {
  let d=abs(p)-b;return length(max(d,vec2f(0)))+min(max(d.x,d.y),0.);
}
fn rect(p:vec2f,lo:vec2f,hi:vec2f)->f32 { return box(p-.5*(lo+hi),.5*(hi-lo)); }
fn line(p:vec2f,a:vec2f,b:vec2f)->f32 {
  let h=b-a;return length(p-a-h*clamp(dot(p-a,h)/dot(h,h),0.,1.));
}
// Stroke with square ends.
fn stroke(p:vec2f,a:vec2f,b:vec2f,h:f32)->f32 {
  let l=length(b-a);let u=(b-a)/l;let q=p-.5*(a+b);
  return box(vec2f(dot(q,u),dot(q,vec2f(-u.y,u.x))),vec2f(.5*l,h));
}
// Semicircle whose legs run straight down (sign 1) or straight up (sign -1).
fn arch(q:vec2f,r:f32,h:f32,sign:f32)->f32 {
  return abs(length(vec2f(q.x,min(q.y*sign,0.)))-r)-h;
}
fn capsule(q:vec2f,b:vec2f,h:f32)->f32 {
  let r=min(b.x,b.y);return abs(box(q,b-r)-r)-h;
}
fn cubic(a:vec2f,b:vec2f,c:vec2f,d:vec2f,t:f32)->vec2f {
  let s=1.-t;return s*s*s*a+3.*s*s*t*b+3.*s*t*t*c+t*t*t*d;
}
// Six cubics form the spine. Both terminals are cut square to the stroke.
fn ess(p:vec2f,origin:vec2f,scale:vec2f,h:f32)->f32 {
  var k=array<vec2f,19>(
    vec2f(.492,.452),vec2f(.445,.388),vec2f(.375,.355),vec2f(.295,.355),
    vec2f(.185,.355),vec2f(.110,.410),vec2f(.110,.497),
    vec2f(.110,.595),vec2f(.200,.624),vec2f(.302,.647),
    vec2f(.410,.671),vec2f(.500,.703),vec2f(.500,.805),
    vec2f(.500,.893),vec2f(.415,.945),vec2f(.300,.945),
    vec2f(.205,.945),vec2f(.130,.910),vec2f(.075,.840));
  for(var i=0;i<19;i++){k[i]=origin+k[i]*scale;}
  var d=9.;
  var a=k[0];
  for(var c=0;c<18;c+=3){
    for(var j=1;j<=9;j++){
      let b=cubic(k[c],k[c+1],k[c+2],k[c+3],f32(j)/9.);
      d=min(d,line(p,a,b));a=b;
    }
  }
  let u=normalize(k[0]-k[1]);let v=normalize(k[18]-k[17]);
  let cut=min(stroke(p,k[0],k[0]+u*h*1.5,h*1.5),stroke(p,k[18],k[18]+v*h*1.5,h*1.5));
  return max(d-h,-cut);
}

// Display letters. Cap line 0, x-height .285, baseline 1, descender 1.34. Rounds overshoot by .015.
fn letter(p:vec2f,id:i32)->f32 {
  let h=.086;
  let q=p-vec2f(.37,.6425);
  let ring=abs(length(q)-.287)-h;
  switch id {
  case 0:{ // K
    let arm=normalize(vec2f(.50,-.60));
    let leg=normalize(vec2f(.36,.58));
    let a=dot(p-vec2f(.09,.66),vec2f(-arm.y,arm.x));
    let b=dot(p-vec2f(.555,1.),vec2f(-leg.y,leg.x));
    let up=max(abs(a)-h,max(.09-p.x,-p.y));
    let down=max(abs(b)-h,max(-a,p.y-1.));
    return min(rect(p,vec2f(0),vec2f(.172,1.)),min(up,down));}
  case 1:{ // e
    let mouth=max(.066-q.y,dot(q,vec2f(-.62,.785)));
    let bar=max(abs(q.y)-.066,length(q)-.33);
    return min(max(ring,-mouth),bar);}
  case 2:{ // p
    let bowl=max(abs(length(p-vec2f(.385,.6425))-.287)-h,.086-p.x);
    return min(bowl,rect(p,vec2f(0,.285),vec2f(.172,1.34)));}
  case 3:{ // u
    let cup=max(arch(p-vec2f(.335,.68),.249,h,-1.),.285-p.y);
    return min(cup,rect(p,vec2f(.498,.285),vec2f(.67,1.)));}
  case 4:{ // P
    let bowl=abs(length(vec2f(max(p.x-.335,0.),p.y-.305))-.219)-h;
    return min(rect(p,vec2f(0),vec2f(.172,1.)),max(bowl,.09-p.x));}
  case 5:{return rect(p,vec2f(0),vec2f(.172,1.));} // l
  default:{return ess(p,vec2f(0),vec2f(1.),.081);} // s
  }
}
fn settle(u:f32)->f32 { return 1.-pow(1.-clamp(u,0.,1.),4.); }

// Returns distance to the letters and distance to the accent-coloured part.
fn word(p:vec2f,logo:bool,t:f32,swell:f32)->vec2f {
  var ids=array<i32,6>(0,1,1,2,3,2);
  var xs=array<f32,6>(0.,.685,1.47,2.285,3.36,4.145);
  var count=6;var accent=4;var stop=5.09;
  if logo {
    ids=array<i32,6>(4,3,5,6,1,0);
    xs=array<f32,6>(0.,.725,1.51,1.735,2.36,0.);
    count=5;accent=5;stop=3.30;
  }
  var d=vec2f(99.);
  for(var i=0;i<count;i++){
    let rise=1.7*(1.-settle((t+.03-.045*f32(i))/.52));
    let q=p-vec2f(xs[i],rise);
    if q.x<-.1 || q.x>.86 || q.y<-.1 || q.y>1.45 {continue;}
    let g=letter(q,ids[i]);
    if i<accent {d.x=min(d.x,g);} else {d.y=min(d.y,g);}
  }
  d=max(d,vec2f(p.y-1.37));
  let land=settle((t-.46)/.3);
  if land>0. {d.y=min(d.y,length(p-vec2f(stop,.895))-.108*land*(1.+.24*swell));}
  return d;
}

// Code letters on a .6-wide cell. x-height .44, baseline 1, ascender .18, descender 1.22.
fn mono(p:vec2f,ch:u32)->f32 {
  let h=.047;let q=p-vec2f(.3,.72);let bowl=capsule(q,vec2f(.178,.235),h);
  switch ch {
  case 97u:{ // a
    let top=max(arch(p-vec2f(.303,.655),.17,h,1.),p.y-select(.68,.590,p.x<.3));
    let low=capsule(p-vec2f(.298,.817),vec2f(.175,.138),h);
    return min(min(top,low),rect(p,vec2f(.426,.65),vec2f(.52,1.)));}
  case 101u:{ // e
    let open=max(bowl,-rect(p,vec2f(.33,.763),vec2f(.60,.850)));
    return min(open,rect(p,vec2f(.13,.673),vec2f(.525,.763)));}
  case 102u:{ // f
    let hook=max(max(abs(length(p-vec2f(.415,.372))-.147)-h,p.x-.428),p.y-.395);
    let stem=min(rect(p,vec2f(.221,.372),vec2f(.315,1.)),rect(p,vec2f(.41,.178),vec2f(.53,.272)));
    return min(min(hook,stem),rect(p,vec2f(.09,.44),vec2f(.50,.53)));}
  case 107u:{ // k
    let arm=max(stroke(p,vec2f(.10,.834),vec2f(.60,.334),h),max(.44-p.y,.14-p.x));
    let leg=max(stroke(p,vec2f(.24,.62),vec2f(.545,1.09),h),p.y-1.);
    return min(rect(p,vec2f(.09,.18),vec2f(.184,1.)),min(arm,max(leg,.934-p.x-p.y)));}
  case 108u:{ // l
    let hook=max(max(abs(length(p-vec2f(.415,.806))-.147)-h,p.x-.428),.783-p.y);
    let stem=min(rect(p,vec2f(.221,.18),vec2f(.315,.806)),rect(p,vec2f(.41,.906),vec2f(.53,1.)));
    return min(min(hook,stem),rect(p,vec2f(.09,.18),vec2f(.3,.27)));}
  case 109u:{ // m
    let two=vec2f(abs(p.x-.3)-.115,p.y-.594);
    let humps=max(arch(two,.115,.041,1.),p.y-1.);
    return min(humps,rect(p,vec2f(.029,.44),vec2f(.111,1.)));}
  case 110u:{ // n
    let hump=max(arch(p-vec2f(.3,.663),.178,h,1.),p.y-1.);
    return min(hump,rect(p,vec2f(.075,.44),vec2f(.169,1.)));}
  case 111u:{return bowl;}
  case 112u:{return min(bowl,rect(p,vec2f(.075,.44),vec2f(.169,1.22)));}
  case 114u:{ // r
    let c=p-vec2f(.365,.675);
    let shoulder=max(arch(c,.19,h,1.),max(c.y,dot(c,vec2f(.75,.66))));
    return min(shoulder,rect(p,vec2f(.128,.44),vec2f(.222,1.)));}
  case 115u:{return ess(p,vec2f(.018,.203),vec2f(.93,.794),h);}
  case 116u:{ // t
    let hook=max(max(abs(length(p-vec2f(.395,.806))-.147)-h,p.x-.408),.783-p.y);
    let stem=min(rect(p,vec2f(.201,.27),vec2f(.295,.806)),rect(p,vec2f(.39,.906),vec2f(.515,1.)));
    return min(min(hook,stem),rect(p,vec2f(.07,.44),vec2f(.505,.53)));}
  case 118u:{ // v
    let a=stroke(vec2f(abs(p.x-.3),p.y),vec2f(-.022,1.),vec2f(.215,.37),h);
    return max(a,max(.44-p.y,p.y-1.));}
  case 119u:{ // w
    let s=vec2f(abs(p.x-.3),p.y);
    let a=min(stroke(s,vec2f(.128,1.05),vec2f(.253,.37),.042),stroke(s,vec2f(.160,1.05),vec2f(-.012,.52),.042));
    return max(a,max(.44-p.y,p.y-1.));}
  case 121u:{ // y
    let long=stroke(p,vec2f(.523,.37),vec2f(.170,1.30),h);
    let short=max(stroke(p,vec2f(.077,.37),vec2f(.322,1.01),h),dot(p-vec2f(.31,.93),vec2f(.935,.355)));
    return max(min(long,short),max(.44-p.y,p.y-1.22));}
  case 46u:{return length(p-vec2f(.3,.925))-.078;}
  case 49u:{ // 1
    let flag=max(stroke(p,vec2f(.35,.215),vec2f(.12,.375),h),p.x-.33);
    let stem=min(rect(p,vec2f(.265,.18),vec2f(.359,1.)),rect(p,vec2f(.11,.91),vec2f(.51,1.)));
    return min(max(flag,.18-p.y),stem);}
  case 52u:{ // 4
    let slant=max(stroke(p,vec2f(.42,.13),vec2f(.075,.80),h),max(.18-p.y,p.y-.84));
    let frame=min(rect(p,vec2f(.345,.18),vec2f(.439,1.)),rect(p,vec2f(.055,.75),vec2f(.545,.84)));
    return min(max(slant,p.x-.42),frame);}
  default:{return 9.;}
  }
}
fn cover(d:f32,px:f32)->f32 { return clamp(.5-d*px,0.,1.); }

const CELL=vec2f(.0405,.118);
const EM=.0675;
const TYPE_RATE=.025;
fn cue(p:vec2f,t:f32)->vec3f {
  // transform steps.reflow / after key over 1.4s
  var text=array<u32,44>(
    116,114,97,110,115,102,111,114,109,32,115,116,101,112,115,46,114,101,102,108,111,119,
    97,102,116,101,114,32,107,101,121,32,111,118,101,114,32,49,46,52,115,32,32,32);
  var rgb=WINE;
  let q=p+vec2f(.4455,.112);
  let r=i32(floor(q.y/CELL.y));
  let column=i32(floor(q.x/CELL.x));
  if r>=0 && r<2 && column>=0 && column<22 {
    let index=22*r+column;
    let cell=(q-vec2f(f32(column),f32(r))*CELL)/EM;
    let accent=index<9 || index>=37;
    let ink=select(CREAM,vec3f(1.,.33,.36),accent);
    let shown=smoothstep(0.,.034,t-TYPE_RATE*f32(index));
    rgb=mix(rgb,ink,cover(mono(cell,text[index]),EM*1080.)*shown);
  }
  // The caret leads the typing, then keeps the heartbeat.
  let head=clamp(i32(floor(t/TYPE_RATE))+1,0,41);
  let at=vec2f(f32(select(head,head-22,head>=22)),f32(select(0,1,head>=22)));
  let caret=rect((q-at*CELL)/EM,vec2f(.06,.18),vec2f(.15,1.12));
  let idle=max(t-41.*TYPE_RATE,0.);
  let blink=.5+.5*cos(6.2831853*idle/PERIOD);
  return mix(rgb,RED,cover(caret,EM*1080.)*smoothstep(.15,.6,blink));
}

fn ecg(u:f32)->f32 {
  let wave=.026*exp(-700.*pow(u+.145,2.))-.045*exp(-2300.*pow(u+.043,2.))+
    .225*exp(-2400.*u*u)-.095*exp(-1700.*pow(u-.040,2.))+.040*exp(-520.*pow(u-.145,2.));
  return wave*(1.-smoothstep(.17,.225,abs(u)));
}
// Height of the trace recorded at time s. It is flat until the first beat.
fn signal(s:f32)->f32 {
  let phase=(s-FIRST_BEAT)/PERIOD;
  return ecg((fract(phase+.5)-.5)*PERIOD*SCROLL)*step(-.5,phase);
}
fn swell(t:f32)->f32 {
  let s=t-FIRST_BEAT;
  let since=fract(s/PERIOD)*PERIOD;
  return step(0.,s)*smoothstep(0.,.05,since)*exp(-6.5*max(since-.05,0.));
}
fn sheet(x:f32,f:f32,t:f32)->f32 {
  let open=settle(t/1.5);
  let z=x*(1.+.45*f*open);
  return .315+.25*open*(f-.5)-.165*sin(z*7.+f*4.*open-t*2.1-.4)*exp(-5.*z*z);
}
// Compresses stacked highlights without shifting their hue to white.
fn soften(c:vec3f)->vec3f { return c/(1.+.42*max(c.r,max(c.g,c.b))); }

fn welch_scene(p:vec2f,t:f32)->vec3f {
  let grid=abs(fract(p*16.+.5)-.5)/16.*1080.;
  var rgb=NIGHT+vec3f(.022,.034,.045)*(1.-smoothstep(.4,1.4,min(grid.x,grid.y)));
  let front=mix(-.42,.75,settle(t/1.1));
  let drawn=1.-smoothstep(front-.10,front,p.x);
  var light=vec3f(0);
  for(var i=0;i<34;i++){
    let f=f32(i)/33.;
    let y=sheet(p.x,f,t);
    let slope=(sheet(p.x+.002,f,t)-y)/.002;
    let d=abs(p.y-y)/sqrt(1.+slope*slope);
    light+=mix(vec3f(.08,.52,.88),GOLD,f)*(.72-.34*f)*exp(-620.*d);
  }
  rgb+=soften(light)*drawn;
  // A tangent slides along the leading curve.
  let x=mix(-.37,.37,smoothstep(.1,2.95,t));
  let at=vec2f(x,sheet(x,0.,t));
  let along=normalize(vec2f(.004,sheet(x+.002,0.,t)-sheet(x-.002,0.,t)));
  let shown=settle((t-.3)/.5);
  if shown>0. {
    let reach=.105*shown;
    rgb=mix(rgb,GOLD,cover(stroke(p,at-along*reach,at+along*reach,.0021),1080.));
    rgb=mix(rgb,NIGHT,cover(length(p-at)-.0150*shown,1080.));
    rgb=mix(rgb,CREAM,cover(length(p-at)-.0105*shown,1080.));
  }
  return rgb;
}
fn blood_scene(p:vec2f,t:f32,kick:f32)->vec3f {
  let y0=.315;
  let s=t-(PEN_X-p.x)/SCROLL;
  let behind=PEN_X-p.x;
  var light=vec3f(0);
  for(var j=23;j>0;j--){
    let f=f32(j)/23.;
    let gain=1.-.62*f;
    let lag=s-.085*f;
    let drift=.016*f*sin(p.x*11.+f*3.+t*2.4);
    let v=signal(lag)*gain;
    let slope=(signal(lag+.002)*gain-v)/(.002*SCROLL);
    let d=abs(p.y-y0+.115*f+v+drift)/sqrt(1.+slope*slope);
    let trail=smoothstep(0.,.002+.30*f,behind)*mix(1.,.42,smoothstep(0.,.95,behind));
    light+=mix(RED,vec3f(1.,.58,.42),f*f)*trail*(.20+.34*f)*exp(-680.*d);
  }
  // Nearest point on the leading trace, so its glow follows the spikes evenly.
  var d=9.;
  var a=vec2f(p.x-.09,y0-signal(s-.09/SCROLL));
  for(var i=1;i<=60;i++){
    let x=min(p.x-.09+.003*f32(i),PEN_X);
    let b=vec2f(x,y0-signal(t-(PEN_X-x)/SCROLL));
    if b.x>a.x {d=min(d,line(p,a,b));}
    a=b;
  }
  light+=vec3f(1.,.36,.34)*mix(1.,.42,smoothstep(0.,.95,behind))*
    (1.15*(1.-smoothstep(.0012,.0034,d))+.35*exp(-150.*d)+.17*exp(-30.*d));
  var rgb=WINE+soften(light);
  let tip=length(p-vec2f(PEN_X,y0-signal(t)));
  rgb+=RED*(.30+.45*kick)*exp(-24.*tip);
  return mix(rgb,vec3f(1.,.90,.82),cover(tip-.0085*(1.+.5*kick),1080.));
}
@fragment fn backdrop(@builtin(position) pos:vec4f)->@location(0) vec4f {
  let p=(pos.xy-vec2f(540,720))/1080.;
  let t=clock.time;
  let grain=(fract(52.9829189*fract(dot(pos.xy,vec2f(.06711056,.00583715))))-.5)/255.;
  if t>=10. {return vec4f(cue(p,t-10.)+grain,1.);}
  let welch=t<3.;let logo=t>=6.;
  let age=select(select(t-3.,t,welch),t-6.,logo);
  let kick=select(swell(t),0.,welch);
  var rgb:vec3f;
  if welch {rgb=welch_scene(p,t);} else {rgb=blood_scene(p,t,kick);}
  let scale=select(.1665,.2568,logo);
  let origin=vec2f(-.43,select(-.232,-.262,logo));
  let q=(p-origin)/scale;
  let d=word(q,logo,age,kick);
  let ink=select(RED,GOLD,welch);
  rgb=mix(rgb,CREAM,cover(d.x,scale*1080.));
  rgb=mix(rgb,ink,cover(d.y,scale*1080.));
  return vec4f(rgb+grain,1.);
}
