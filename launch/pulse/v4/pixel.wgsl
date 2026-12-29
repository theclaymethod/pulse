// seconds 2.4 layers 6 atlas text
// uses contour
// One rig line, full bleed. The deck's own shader runs at its 960 by 960 pixel centres while the camera dives
// to the pixel Metal could not draw. The shader fix from ed8cbaa switches on at FIX and the pixel fills.
const LAND=.4;
const DIVE=.42;
const DOWN=1.28;
const FIX=1.6;
const CODE_X=96.;
const CODE_Y=972.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn dive(t:f32)->f32 { return ss(0.,1.,lin(DIVE,DOWN,t)); }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-t*15.);
  let rush=dive(t)*(1.-dive(t))*4.;
  let fixed=exp(-max(t-FIX,0.)*7.)*step(FIX,t);
  return vec4f(0.,0.,.005*cut+.0025*rush+.004*fixed,.42*cut+.35*fixed);
}
fn bg(px:vec2f,t:f32)->vec3f {
  let zoom=2.*pow(46.,dive(t))*(1.+.05*t);
  let middle=vec2f(960.,mix(500.,470.,dive(t)));
  let at=(px-middle)/zoom+480.5;
  let cell=floor(at);
  let edge=max(abs(at.x-cell.x-.5),abs(at.y-cell.y-.5));
  let rule=ss(.5-1.5/zoom,.5-.6/zoom,edge)*ss(14.,40.,zoom);
  // The deck slows as the camera lands, so the pixel holds still to be read.
  let clock=.30+min(t,1.)*.62+.03*max(t-1.,0.);
  var c=clamp(px_deck(vec4f(cell+.5,0.,1.),clock,t>=FIX).rgb,vec3f(0.),vec3f(1.));
  c*=1.-.55*rule;
  let mark=max(abs(at.x-480.5),abs(at.y-480.5));
  let found=ss(DOWN-.05,DOWN+.08,t);
  let d=abs(mark-.5-.12)*zoom;
  let tone=mix(HOT,EMERALD,step(FIX,t));
  c=mix(c,c*.62,found*ss(.5,.7,mark));
  c=mix(c,tone,sat(ink(d,3.)+.55*halo(d,14.))*found);
  c+=vec3f(.7,1.,.86)*exp(-max(t-FIX,0.)*8.)*step(FIX,t)*exp(-mark*mark*.5);
  return c*(1.-.9*ss(800.,1010.,px.y))*(1.-.93*ss(215.,60.,px.y));
}
fn layer(i:i32,t:f32)->L {
  let n=typed(T_C_PIXEL,t,0.,(LAND-.03)/chars(T_C_PIXEL));
  switch i {
  case 0:{return punch(T_P_PIXEL,t,0.,9.);}
  case 1:{return source(T_S_PIXEL,t,0.);}
  case 2:{return code(T_C_PIXEL,CODE_X,CODE_Y,n,1.);}
  case 3:{return prompt(T_C_PIXEL,CODE_X,CODE_Y,n,1.);}
  default:{return cursor(T_C_PIXEL,CODE_X,CODE_Y,n,.9*mix(1.,step(fract(t*2.5),.6),step(LAND+.2,t)));}
  }
}
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
