// seconds 4.8 layers 17 atlas film film 348x464
// Five films, one shader each, every one rendered with the score that is playing as its music. clips.sh makes them.
// The last is knitted, and its one cut lands on a heartbeat. The trace under them beats with the same heart, once every 0.6 s,
// and each beat lights the five frames.
const TOP=196.;
const BEAT=.6;
const GAP=363.;
const TRACE_Y=910.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn left(n:i32)->f32 { return 60.+GAP*f32(n); }
fn age(n:i32,t:f32)->f32 { return t-.12*f32(n); }
fn heart(t:f32)->f32 { return exp(-fract(t/BEAT)*6.); }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-t*15.);
  return vec4f(0.,0.,.004*cut+.0012*heart(t),.3*cut+.07*heart(t));
}
fn place(n:i32,p:vec2f,t:f32)->vec3f {
  let drop=1.-settle(age(n,t)/.3);
  let half=vec2f(FW,FH)*.5;
  return vec3f(vec2f(left(n),TOP+30.*drop)+half+(p-half)*(1.+.03*drop+.006*heart(t)),1.);
}
fn cover(n:i32,p:vec2f,t:f32)->f32 {
  let rim=sat(min(min(p.x,p.y),min(FW-p.x,FH-p.y))*.7);
  return rim*lin(0.,.1,age(n,t));
}
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  let e=min(min(p.x,p.y),min(FW-p.x,FH-p.y));
  let a=age(n,t);
  return c*select(1.05,.88,n==3)+HOT*(.45+1.4*exp(-a*6.)+1.1*heart(t))*exp(-e/1.5)+HOT*.2*heart(t)*exp(-e/18.);
}
// The trace scrolls left from a pen at its right end, three seconds across the frame.
fn trace(px:vec2f,t:f32)->vec3f {
  let x0=60.;let x1=1860.;
  if px.x<x0-40. || px.x>x1+40. || abs(px.y-TRACE_Y)>100. {return vec3f(0.);}
  var d=999.;
  var prev=vec2f(0.);
  for(var k=-7;k<=7;k++){
    let x=px.x+f32(k)*2.;
    let ago=(x1-x)/(x1-x0)*3.;
    let y=TRACE_Y-70.*ekg(fract((t-ago)/BEAT+.36))*step(x,x1)*step(0.,t-ago);
    let q=vec2f(x,y);
    if k>-7 {d=min(d,seg(px,prev,q));}
    prev=q;
  }
  let u=lin(x0,x1,px.x);
  let live=ss(0.,.2,u)*step(px.x,x1+1.);
  let pen=vec2f(x1,TRACE_Y-70.*ekg(fract(t/BEAT+.36)));
  let dot=length(px-pen);
  return HOT*(ink(d,1.3)+.5*halo(d,7.))*live*(.3+.7*u)+vec3f(1.,.5,.45)*ink(dot,3.5)+DEEP*.8*halo(dot,16.);
}
fn bg(px:vec2f,t:f32)->vec3f {
  var col=void_bg(px,t+26.,.8);
  col*=1.-.7*ss(150.,60.,px.y);
  for(var n=0;n<5;n++){
    let a=age(n,t);
    if a<0. {continue;}
    let g=(px-vec2f(left(n)+FW*.5,TOP+FH*.5))/vec2f(270.,350.);
    col+=DEEP*(.08+.4*exp(-a*6.)+.22*heart(t))*exp(-dot(g,g)*1.5);
  }
  return col+trace(px,t);
}
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
// The cue under sheet n. Its first word is crimson and the shader's name brightens on each beat.
fn name(n:i32,t:f32,cue:f32)->L {
  let id=T_H1+n;
  var l=txt(id,left(n)+2.,TOP+FH+52.,0.,select(mix(CREAM,vec3f(1.),heart(t)),HOT,cue>0.),.96*lin(0.,.1,age(n,t)));
  l.c=vec2f(0.,select(1.,cue/chars(id),cue>0.));
  return l;
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0,1,2,3,4:{return reel(i,1.);}
  case 5:{return punch(T_P_SOUND,t,0.,9.);}
  case 6:{return source(T_S_SOUND,t,0.);}
  case 7,8,9,10,11:{return name(i-7,t,0.);}
  case 12,13,14,15,16:{return name(i-12,t,6.);}
  default:{return off();}
  }
}
