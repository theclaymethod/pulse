// seconds 2.0 layers 3 atlas text
// Title slam. 0–0.4 crimson card, then the wordmark over smoke with a live pulse under it.
const CUT=.4;
const WORD_Y=585.;
const TRACE_Y=722.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn fx(uv:vec2f,t:f32)->vec4f {
  let hit=exp(-max(t-CUT,0.)*7.)*step(CUT,t);
  return vec4f(0.,0.,.004*hit,.55*hit);
}
fn card(px:vec2f,t:f32)->vec3f {
  let d=(px-RES*.5)/RES.y;
  return CRIMSON*(1.03-.16*dot(d,d))+(vn(px*.8)-.5)*.018;
}
// The trace scrolls left from a pen at its right end. One beat every 0.8 s.
fn trace(px:vec2f,t:f32)->vec3f {
  let x0=560.;let x1=1360.;
  if px.x<x0-40. || px.x>x1+40. || abs(px.y-TRACE_Y)>110. {return vec3f(0.);}
  var d=999.;
  var prev=vec2f(0.);
  for(var k=-7;k<=7;k++){
    let x=px.x+f32(k)*2.;
    let age=(x1-x)/(x1-x0)*1.6;
    let y=TRACE_Y-74.*ekg(fract((t-CUT-age)/.8+.36))*step(x,x1);
    let q=vec2f(x,y);
    if k>-7 {d=min(d,seg(px,prev,q));}
    prev=q;
  }
  let u=lin(x0,x1,px.x);
  let live=ss(0.,.25,u)*step(px.x,x1+1.);
  let pen=vec2f(x1,TRACE_Y-74.*ekg(fract((t-CUT)/.8+.36)));
  let dot=length(px-pen);
  return HOT*(ink(d,1.3)+.5*halo(d,7.))*live*(.35+.65*u)+vec3f(1.,.5,.45)*ink(dot,3.5)+DEEP*.8*halo(dot,16.);
}
fn bg(px:vec2f,t:f32)->vec3f {
  if t<CUT {return card(px,t);}
  return void_bg(px,t+3.,1.)+trace(px,t);
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0:{
    var l=txt(T_WATCH,960.,655.,.5,INK,1.-step(CUT,t));
    l.s=1.045-.045*settle(t/.3);
    return l;}
  case 1:{
    let beat=exp(-fract((t-CUT)/.8)*5.);
    var l=lit(T_PULSE,960.,WORD_Y,.5,HOT,step(CUT,t),1.+.25*beat+1.2*exp(-(t-CUT)*6.),DEEP);
    l.s=1.+.012*(t-CUT);
    return l;}
  case 2:{
    return txt(T_SUB,960.,884.,.5,CREAM,.96*ss(.6,.75,t));}
  default:{return off();}
  }
}
fn vig(t:f32)->f32 { return mix(.3,1.,step(CUT,t)); }
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
