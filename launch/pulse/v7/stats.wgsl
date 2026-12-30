// seconds 4.4 layers 12 atlas text
// The three figures in stats.tsv. A crimson card, then one figure lands on each beat.
const CUT=.4;
const STEP=.8;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn hit(k:i32)->f32 { return CUT+STEP*f32(k); }
fn since(t:f32)->f32 { return (t-CUT)-STEP*clamp(floor((t-CUT)/STEP),0.,2.); }
fn fx(uv:vec2f,t:f32)->vec4f {
  if t<CUT {return vec4f(0.);}
  let p=exp(-since(t)*11.);
  return vec4f(0.,sin(t*150.)*.005*p,.005*p,.36*p);
}
fn card(px:vec2f)->vec3f {
  let d=(px-RES*.5)/RES.y;
  return CRIMSON*(1.03-.16*dot(d,d))+(vn(px*.8)-.5)*.018;
}
// One scale for all three figures, set by the widest.
fn fit()->f32 { return min(1.,490./max(advance(T_M1N),max(advance(T_M1N+3),advance(T_M1N+6)))); }
fn centre(k:i32)->f32 { return 344.+616.*f32(k); }
fn bg(px:vec2f,t:f32)->vec3f {
  if t<CUT {return card(px);}
  var col=void_bg(px,t+20.,.78);
  for(var k=1;k<3;k++){
    let grow=settle((t-hit(k))/.4)*step(hit(k),t);
    col+=vec3f(.56,.09,.1)*ink(abs(px.x-(centre(k)-308.)),.6)*step(abs(px.y-590.),320.*grow);
  }
  for(var k=0;k<3;k++){
    let age=t-hit(k);
    if age<0. {continue;}
    let d=(px-vec2f(centre(k),550.))/vec2f(340.,420.);
    col+=DEEP*(.62*exp(-age*6.)+.09)*exp(-dot(d,d)*1.6);
  }
  return col;
}
fn layer(i:i32,t:f32)->L {
  if i==0 {
    var l=txt(T_WRITTEN,960.,625.,.5,INK,1.-step(CUT,t));
    l.s=1.045-.045*settle(t/.3);
    return l;
  }
  if i==10 {return punch(T_P_BEAT,t,CUT,9.);}
  if i==11 {return source(T_S_STATS,t,CUT);}
  let k=(i-1)/3;let part=(i-1)%3;
  let age=t-hit(k);
  if age<0. {return off();}
  let x=centre(k);
  let num=T_M1N+3*k;
  switch part {
  case 0:{
    var l=lit(num,x,606.,.5,mix(vec3f(1.,.7,.66),HOT,sat(age/.18)),1.,1.+1.9*exp(-age*6.),DEEP);
    l.s=fit()*(1.+.18*(1.-settle(age/.22)));
    return l;}
  case 1:{return lit(num+1,x,748.,.5,HOT,ss(.02,.1,age),.8+1.*exp(-age*7.),DEEP);}
  default:{return txt(num+2,x,836.,.5,CREAM,.9*ss(.1,.24,age));}
  }
}
fn vig(t:f32)->f32 { return mix(.3,1.,step(CUT,t)); }
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
