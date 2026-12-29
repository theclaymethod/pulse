// seconds 4.8 layers 11 atlas text
// uses wheel
// Compiled motion. A crimson card, then the wheel runs true until one typed digit breaks its constraint.
// The frame freezes on the diagnostic, the digit is fixed and the motion resumes.
const CUT=.4;
const TYPE=.8;
const TAP=.022;
const LAND=1.4;
const FREEZE=1.8;
const BACK=3.0;
const FIX=3.2;
const GO=3.4;
const DONE=3.8;
const OMEGA=4.712389;
const CODE_X=96.;
const CODE_Y=972.;

// The scene clock stops for the freeze.
fn sclock(t:f32)->f32 { return min(t,FREEZE)+max(t-GO,0.); }
fn wst(s:f32)->vec2f {
  return vec2f(OMEGA*(s-LAND),2.+ss(LAND,LAND+.22,s)-ss(FREEZE,FREEZE+.3,s));
}
fn camera(s:f32)->Cam {
  let az=-.30+.085*s;
  return look(vec3f(3.*sin(az),1.95,3.*cos(az)),vec3f(0.,0.,.05),3.55,vec2f(960.,520.));
}
fn frozen(t:f32)->f32 { return step(FREEZE,t)*step(t,GO); }
fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn fx(uv:vec2f,t:f32)->vec4f {
  let jolt=exp(-max(t-FREEZE,0.)*16.)*step(FREEZE,t);
  let band=floor(uv.y*26.);
  let tear=(h11(band+floor(t*30.)*7.)-.5)*step(.55,h11(band*3.+floor(t*30.)));
  let free=exp(-max(t-GO,0.)*9.)*step(GO,t);
  let slam=exp(-max(t-CUT,0.)*8.)*step(CUT,t)*step(t,TYPE);
  return vec4f(tear*.07*jolt,0.,.012*jolt+.003*free,.3*jolt+.22*free+.3*slam);
}
fn card(px:vec2f)->vec3f {
  let d=(px-RES*.5)/RES.y;
  return CRIMSON*(1.03-.16*dot(d,d))+(vn(px*.8)-.5)*.018;
}
fn sig(s:f32)->f32 { let p=pen2(wst(s));return .62*p.x+1.25*p.y; }
fn scope(px:vec2f,t:f32)->vec3f {
  let x0=1420.;let x1=1820.;let y0=958.;
  if px.x<x0-10. || px.x>x1+10. || abs(px.y-y0)>80. {return vec3f(0.);}
  var d=999.;
  var prev=vec2f(0.);
  let s=sclock(t);
  for(var k=-6;k<=6;k++){
    let x=px.x+f32(k)*2.;
    let q=vec2f(x,y0-34.*sig(s-(x1-x)/(x1-x0)*2.));
    if k>-6 {d=min(d,seg(px,prev,q));}
    prev=q;
  }
  var tone=mix(CREAM,HOT,frozen(t));
  tone=mix(tone,EMERALD,ss(DONE,DONE+.1,t));
  return tone*(ink(d,1.1)+.22*halo(d,6.))*ss(0.,.3,lin(x0,x1,px.x))*step(px.x,x1);
}
fn bg(px:vec2f,t:f32)->vec3f {
  if t<CUT {return card(px);}
  let s=sclock(t);
  set_wheel(wst(s));
  let cam=camera(s);
  let back=void_bg(px,s+14.,.55);
  let shot=shoot(cam,px,back);
  var col=shot.rgb;
  let hold=frozen(t);
  col=mix(col,vec3f(dot(col,vec3f(.4,.4,.2)))*vec3f(1.,.62,.62),.55*hold)*(1.-.3*hold);
  let cleared=exp(-max(t-GO,0.)*5.)*step(GO,t);
  col+=overlay(cam,px,shot.w,s,hold-cleared);

  // The laser box snaps onto the pen and names the failure.
  if t>=FREEZE && t<GO+.3 {
    let at=project(cam,W_pen);
    let half=mix(210.,64.,settle((t-FREEZE)/.11))+90.*settle((t-GO)/.3)*step(GO,t);
    let q=abs(px-at);
    let d=abs(box(px-at,vec2f(half)));
    let corner=step(half-24.,q.x)*step(half-24.,q.y);
    let life=mix(1.,1.-lin(GO,GO+.3,t),step(GO,t))*(.75+.25*step(.5,fract(t*14.))*step(t,FREEZE+.3)+.25*step(FREEZE+.3,t));
    let tone=mix(vec3f(1.,.2,.18),EMERALD,step(GO,t));
    col+=tone*(ink(d,.9)*.8+ink(d,2.4)*corner+.55*halo(d,9.))*life;
    let lead=seg(px,at+vec2f(half,-half),at+vec2f(half+34.,-half));
    col+=tone*ink(lead,.9)*life*step(t,GO);
  }
  col*=1.-.55*ss(760.,1080.,px.y);
  col+=scope(px,t);
  return col;
}
fn layer(i:i32,t:f32)->L {
  let n=typed(T_C5,t,TYPE,TAP);
  let last=chars(T_C5)-1.;
  switch i {
  case 0:{
    var l=txt(T_CHECKED,960.,655.,.5,INK,1.-step(CUT,t));
    l.s=1.045-.045*settle(t/.3);
    return l;}
  case 1:{return code(T_C5,CODE_X,CODE_Y,select(n,min(n,last),t>=BACK),step(CUT,t)*(1.-step(FIX,t)));}
  case 2:{return code(T_C5B,CODE_X,CODE_Y,last+1.,step(FIX,t));}
  case 3:{return prompt(T_C5,CODE_X,CODE_Y,n,step(CUT,t));}
  case 4:{
    var l=txt(T_C5,CODE_X,CODE_Y,0.,HOT,step(FREEZE,t)*(1.-step(BACK,t)));
    l.c=vec2f(last/(last+1.),1.);
    return l;}
  case 5:{
    var l=txt(T_C5B,CODE_X,CODE_Y,0.,EMERALD,step(FIX,t));
    l.c=vec2f(last/(last+1.),1.);
    return l;}
  case 6:{
    var at=n;
    if t>=BACK {at=last;}
    if t>=FIX {at=last+1.;}
    let idle=step(last+1.,n)*step(t,BACK)+step(FIX+.1,t);
    return cursor(T_C5,CODE_X,CODE_Y,at,mix(1.,step(fract(t*2.5),.55),sat(idle))*.9*step(TYPE,t));}
  case 7:{
    if t<FREEZE+.06 || t>GO {return off();}
    set_wheel(wst(FREEZE));
    let at=project(camera(FREEZE),W_pen);
    return lit(T_T12,at.x+64.+46.,at.y-64.+12.,0.,vec3f(1.,.34,.32),1.,.7+1.4*exp(-(t-FREEZE)*8.),DEEP);}
  case 8:{return lit(T_OK,1820.,884.,1.,EMERALD,ss(DONE,DONE+.08,t),.5+1.5*exp(-max(t-DONE,0.)*5.),EMERALD*.6);}
  case 9:{return punch(T_P_CHECK,t,CUT,9.);}
  case 10:{return source(T_S_CHECK,t,CUT);}
  default:{return off();}
  }
}
fn vig(t:f32)->f32 { return mix(.3,1.,step(CUT,t)); }
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
