// seconds 5.6 layers 24 atlas film film 876x584
// The architecture. Agents write Pulse, Pulse drives Bleed, Bloodshot and Blood, and their work lands in a brain.
// Each layer's panel plays something that layer really produced.
const CORE=vec2f(566.,600.);
const SIZE=vec2f(438.,292.);
const PANEL_X=880.;
const HEAD=vec2f(1630.,580.);
const TURN=3.2;

// The board leans while the camera closes in.
fn swing(t:f32)->vec4f {
  let u=lin(0.,5.6,t);
  return vec4f(mix(-.075,.045,ss(0.,1.,u)),1.+.02*u,960.,600.);
}
fn xf(p:vec2f,t:f32)->vec3f {
  let k=swing(t);
  let q=(p-k.zw)*k.y;
  let w=(2500.+q.x*sin(k.x))/2500.;
  return vec3f(vec2f(960.,606.)+vec2f(q.x*cos(k.x),q.y)/w,w);
}
fn board(px:vec2f,t:f32)->vec2f {
  let k=swing(t);
  let s=px-vec2f(960.,606.);
  let x=s.x*2500./(2500.*cos(k.x)-s.x*sin(k.x));
  return k.zw+vec2f(x,s.y*(2500.+x*sin(k.x))/2500.)/k.y;
}
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn opens(k:i32)->f32 { return .8+.4*f32(k); }
fn row(k:i32)->f32 { return 298.+302.*f32(k); }
const HOME=2.8;
// Once the work has landed, everything but the brain steps back.
fn rest(t:f32)->f32 { return 1.-.5*ss(TURN-.1,TURN+.5,t); }
fn reach(t:f32)->f32 { return 206.+30.*ss(0.,1.,lin(TURN-.1,TURN+.8,t)); }
fn fx(uv:vec2f,t:f32)->vec4f {
  var hit=exp(-t*7.);
  for(var k=0;k<3;k++){hit+=.45*exp(-max(t-opens(k),0.)*12.)*step(opens(k),t);}
  hit+=.6*exp(-max(t-HOME,0.)*7.)*step(HOME,t);
  return vec4f(0.,0.,.0035*hit,.34*hit);
}

// A vein from a to b. It grows into view over from_t..to_t, then carries a surge on every beat.
fn vein(p:vec2f,a:vec2f,b:vec2f,from_t:f32,to_t:f32,t:f32,phase:f32)->vec3f {
  let grown=lin(from_t,to_t,t);
  let out=(p.x-a.x)/(b.x-a.x);
  if grown<=0. {return vec3f(0.);}
  let end=length(p-b);
  let arrived=step(to_t,t);
  var col=(vec3f(1.,.6,.56)*ink(end,4.)+HOT*exp(-end/9.)*(.4+1.5*exp(-max(t-to_t,0.)*7.)))*arrived;
  if out<0. || out>1. {return col;}
  let y=mix(a.y,b.y,ss(0.,1.,out));
  let slope=(b.y-a.y)*6.*out*(1.-out)/(b.x-a.x);
  let d=abs(p.y-y)/sqrt(1.+slope*slope);
  let on=mix(ss(grown,grown-.09,out),1.,arrived);
  let surge=exp(-pow((fract(out*.8-t*1.7+phase)-.5)*5.,2.))*arrived;
  let tip=exp(-pow((out-grown)*7.,2.))*(1.-arrived);
  col+=(HOT*ink(d,2.2)*(.55+.45*surge+tip)+DEEP*exp(-d/(7.+6.*surge+9.*tip))*(.6+.5*surge+tip))*on;
  return col;
}

fn oval(p:vec2f,c:vec2f,r:vec2f)->f32 { let q=(p-c)/r;return (length(q)-1.)*min(r.x,r.y); }
fn blend(a:f32,b:f32,k:f32)->f32 { let h=sat(.5+.5*(b-a)/k);return mix(b,a,h)-k*h*(1.-h); }
// Distance to a brain seen from its left side, in units of its half length.
fn lobe(q:vec2f)->f32 {
  var d=oval(q,vec2f(.02,-.14),vec2f(.98,.66));
  d=blend(d,oval(q,vec2f(-.52,.06),vec2f(.46,.42)),.12);
  d=blend(d,oval(q,vec2f(-.10,.36),vec2f(.56,.25)),.05);
  return d;
}
fn rear(q:vec2f)->f32 {
  let cereb=oval(q,vec2f(.58,.46),vec2f(.36,.24));
  let h=vec2f(.10,.52);let a=q-vec2f(.24,.42);
  let stem=length(a-h*clamp(dot(a,h)/dot(h,h),0.,1.))-.095;
  return min(cereb,stem);
}
fn fold(q:vec2f)->f32 {
  let w=vec2f(vn(q*2.1+3.1),vn(q*2.1+11.7))-.5;
  return (vn(q*2.7+w*2.6+5.)+.35*vn(q*5.3+w*2.+1.))*3.3;
}
fn brain(p:vec2f,t:f32)->vec3f {
  let beat=exp(-fract((t-HOME)/.8)*4.)*step(HOME,t);
  let q=(p-HEAD)/(reach(t)*(1.+.022*beat));
  if dot(q,q)>4. {return vec3f(0.);}
  let main=lobe(q);
  let back=rear(q);
  let d=min(main,back);
  // What has arrived spreads from the front lobe to the back.
  let front=lin(HOME,HOME+1.1,t)*2.6-1.25;
  let awake=ss(front+.25,front-.25,q.x+.25*q.y)*step(HOME,t);
  let wave=exp(-pow((q.x+.25*q.y-front)*3.2,2.))*step(HOME,t)*step(t,HOME+1.2);
  let e=.004;
  let px_unit=1./reach(t);
  let on_main=step(main,0.);
  let on_back=step(back,0.)*(1.-on_main);
  let f=fold(q);
  let g=length(vec2f(fold(q+vec2f(e,0.))-f,fold(q+vec2f(0.,e))-f))/e;
  let groove=abs(fract(f)-.5)/max(g,.8);
  let leaf=abs(fract((q.y+.35*q.x*q.x)*15.)-.5)/15.;
  let line_d=mix(leaf,groove,on_main)/px_unit;
  let body=on_main+on_back;
  let depth=sat(-d*3.2);
  var col=vec3f(.085,.006,.014)*body*(.5+.9*depth);
  let surge=.55+.45*sin(q.x*4.-t*7.8);
  let power=.16+awake*(.62+.35*surge+.5*beat)+1.5*wave;
  col+=body*(HOT*ink(line_d,1.5)*power+DEEP*exp(-line_d/6.)*power*.8);
  let rim=min(abs(main)+step(0.,-back)*step(0.,main)*9.,select(9.,abs(back),main>0.))/px_unit;
  col+=(HOT*ink(rim,1.7)+DEEP*.9*halo(rim,9.))*(.35+.75*awake+1.2*wave+.3*beat);
  col+=DEEP*exp(-max(d,0.)*5.)*(1.-body)*(.10+.42*awake+.35*beat)*.8;
  return col;
}

fn corner(k:i32)->vec2f { return vec2f(PANEL_X,row(k)-SIZE.y*.5); }
fn place(n:i32,p:vec2f,t:f32)->vec3f {
  let pop=1.-.09*exp(-max(t-opens(n),0.)*13.);
  let mid=vec2f(PANEL_X,row(n))+vec2f(SIZE.x*.5,0.);
  return xf(mid+(p/vec2f(FW,FH)-.5)*SIZE*pop,t);
}
fn edge(p:vec2f,size:vec2f,age:f32)->vec3f {
  let e=min(min(p.x,p.y),min(size.x-p.x,size.y-p.y));
  return HOT*(exp(-e/1.3)*.9+.14*exp(-e/12.))+vec3f(1.,.5,.45)*exp(-age*9.)*.5;
}
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  let q=p*SIZE/vec2f(FW,FH);
  return (c*vec3f(1.06,.98,.97)*(1.-.94*ss(SIZE.y-108.,SIZE.y-52.,q.y))+edge(q,SIZE,t-opens(n)))*rest(t);
}
fn bg(px:vec2f,t:f32)->vec3f {
  let p=board(px,t);
  let beat=fract(t/.4);
  var col=void_bg(p,t+23.,.75);
  col*=1.-.7*ss(160.,60.,px.y);
  let q=(p-CORE)/vec2f(1.,.62);
  let r=length(q);
  col+=DEEP*(.22+.2*exp(-beat*5.))*exp(-r*r/36000.);
  for(var j=0;j<2;j++){
    let age=beat+f32(j);
    let ring=abs(r-(150.+70.*age));
    col+=(HOT*ink(ring,1.)*.5+DEEP*.25*halo(ring,9.))*exp(-age*1.9);
  }
  for(var k=0;k<4;k++){
    let y=528.+58.*f32(k);
    col+=vein(p,vec2f(262.,y),vec2f(CORE.x-136.,CORE.y+8.*(f32(k)-1.5)),.05+.08*f32(k),.42+.08*f32(k),t,f32(k)*.37);
  }
  for(var k=0;k<3;k++){
    col+=vein(p,vec2f(CORE.x+136.,CORE.y+9.*f32(k-1)),vec2f(PANEL_X-4.,row(k)),opens(k)-.3,opens(k),t,f32(k)*.31);
    col+=vein(p,vec2f(PANEL_X+SIZE.x+4.,row(k)),HEAD+vec2f(-206.,-24.+30.*f32(k-1)),2.35,HOME,t,f32(k)*.29+.5);
  }
  col*=rest(t);
  col+=brain(p,t);
  return col;
}
// Blood's panel is a terminal: the renderer is a native program, and this is what it prints.
fn over(px:vec2f,t:f32)->vec4f {
  let at=board(px,t)-corner(2);
  let since=t-opens(2);
  if since<0. || any(at<vec2f(0.)) || any(at>SIZE) {return vec4f(0.);}
  let line=floor((at.y-18.)/(46./1.5));
  let src=page(T_NATIVE,(at-vec2f(16.,18.))*1.5).x*step(line*.12+.05,since);
  let reply=step(abs(line-1.),.1)+step(abs(line-3.),.1);
  let col=mix(vec3f(.034,.022,.028),mix(CREAM*.96,vec3f(1.,.52,.48),reply),src);
  return vec4f((col*(1.-.6*ss(SIZE.y-108.,SIZE.y-52.,at.y))+edge(at,SIZE,since))*rest(t),1.);
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0,1:{return reel(i,step(opens(i),t+.001));}
  case 2:{return screen();}
  case 19:{return punch(T_P_STACK,t,0.,TURN);}
  case 3:{return punch(T_P_BRAIN,t,TURN,9.);}
  case 4:{return source(T_S_STACK,t,opens(0));}
  case 5:{
    let beat=exp(-fract(t/.4)*6.);
    var l=lit(T_CORE,CORE.x,CORE.y+34.,.5,vec3f(1.,.88,.84),mix(1.,rest(t),.6),1.+.5*beat+1.5*exp(-t*6.),HOT);
    l.s=1.+.03*beat;
    return l;}
  case 6:{return txt(T_DSL,CORE.x,CORE.y+82.,.5,CREAM,.95*rest(t));}
  case 7:{return txt(T_AGENTS,56.,452.,0.,CREAM,rest(t));}
  case 8,9,10,11:{return txt(T_A1+i-8,244.,537.+58.*f32(i-8),1.,CREAM,.9*rest(t)*ss(.0,.1,t-.05*f32(i-8)));}
  case 12,13,14:{
    let k=i-12;let age=t-opens(k);
    return lit(T_N1+k,PANEL_X+18.,row(k)+SIZE.y*.5-22.,0.,HOT,step(0.,age+.001)*mix(1.,rest(t),.7),.8+1.6*exp(-max(age,0.)*6.),DEEP);}
  case 15,16,17:{
    let k=i-15;
    return txt(T_R1+k,PANEL_X+SIZE.x-18.,row(k)+SIZE.y*.5-24.,1.,CREAM,.92*rest(t)*ss(.06,.16,t-opens(k)));}
  case 18:{return txt(T_BRAIN,HEAD.x-20.,HEAD.y+338.,.5,CREAM,mix(.45,1.,ss(HOME,HOME+.2,t)));}
  default:{return off();}
  }
}
