// seconds 4.8 layers 4 atlas text
// Close. Black, one pulse line crosses, the wordmark blooms out of it, then a slow fade.
const SWEEP=.25;
const BLOOM=.8;
const WORD_Y=470.;
const LINE_Y=572.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.-ss(4.4,4.75,t); }
fn fx(uv:vec2f,t:f32)->vec4f {
  let hit=exp(-max(t-BLOOM,0.)*5.)*step(BLOOM,t);
  return vec4f(0.,0.,.003*hit,.4*hit);
}
fn bg(px:vec2f,t:f32)->vec3f {
  var col=INK*ss(0.,SWEEP,t)+void_bg(px,t+31.,.85*ss(BLOOM-.05,BLOOM+.9,t))-INK;
  col=max(col,vec3f(0.));
  if t<SWEEP {return col;}
  // The line crosses the frame, then draws in to rule the wordmark.
  let head=1920.*lin(SWEEP,BLOOM,t);
  let pull=settle((t-BLOOM)/.5)*step(BLOOM,t);
  let x0=mix(0.,646.,pull);let x1=mix(1920.,1274.,pull);
  let beat=fract((t-BLOOM)/1.4);
  var d=999.;
  var prev=vec2f(0.);
  for(var k=-7;k<=7;k++){
    let x=px.x+f32(k)*2.;
    let kick=mix(120.,34.*exp(-beat*3.)*step(BLOOM,t),pull);
    let centre=mix(head-70.,960.,step(BLOOM,t));
    let q=vec2f(x,LINE_Y-kick*ekg((x-centre)/mix(900.,560.,pull)+.36));
    if k>-7 {d=min(d,seg(px,prev,q));}
    prev=q;
  }
  let on=step(x0,px.x)*step(px.x,min(head,x1));
  let lead=exp(-pow((px.x-head)/200.,2.))*step(t,BLOOM);
  col+=(HOT*ink(d,1.3+lead)+DEEP*halo(d,8.+10.*lead)*.75)*on;
  return col;
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0:{
    let age=t-BLOOM;
    var l=lit(T_PULSE,960.,WORD_Y,.5,mix(vec3f(1.,.72,.68),HOT,sat(age/.3)),ss(0.,.1,age),1.+2.2*exp(-max(age,0.)*4.),DEEP);
    l.s=.94+.012*age+.02*settle(age/.4);
    return l;}
  case 1:{return txt(T_FREE,960.,706.,.5,CREAM,.97*ss(1.2,1.4,t));}
  case 2:{return txt(T_URL,960.,800.,.5,CREAM,.97*ss(1.6,1.8,t));}
  case 3:{return txt(T_FOOT,960.,1006.,.5,CREAM,.78*ss(2.,2.2,t));}
  default:{return off();}
  }
}
fn vig(t:f32)->f32 { return 1.; }
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
