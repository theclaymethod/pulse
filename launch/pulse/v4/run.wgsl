// seconds 5.6 layers 4 atlas film film 864x1152
// The benchmark's Pulse arm. Its whole script stands on the left; the film it rendered plays on the right in five cuts.
// The lit rows are the cues that fire at the film frame on screen.
const TYPED=.72;
const CUT0=.8;
const STEP=1.2;
const PX=vec4f(60.,136.,1050.,908.);
const ROW=29.;
const TOP=152.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn part(t:f32)->i32 { return select(1+i32(min(floor((t-CUT0+.001)/STEP),3.)),0,t<CUT0-.001); }
fn began(n:i32)->f32 { return select(CUT0+STEP*f32(n-1),0.,n==0); }
// The benchmark film's own frame number.
fn frame(t:f32)->f32 {
  var from_f=array<f32,5>(0.,230.,306.,396.,502.);
  let n=part(t);
  return from_f[n]+round((t-began(n))*30.);
}
// First and last script rows whose cue is the newest at film frame f, and the frame it fired.
fn cue(f:f32)->vec3f {
  var rows=array<vec3f,10>(vec3f(3.,4.,0.),vec3f(5.,5.,55.),vec3f(6.,6.,110.),vec3f(7.,10.,210.),vec3f(11.,12.,235.),
    vec3f(13.,14.,260.),vec3f(15.,18.,300.),vec3f(19.,22.,390.),vec3f(23.,23.,420.),vec3f(25.,28.,495.));
  var now_on=rows[0];
  for(var i=1;i<10;i++){if f>=rows[i].z {now_on=rows[i];}}
  return now_on;
}
fn struck(t:f32)->f32 { return max(frame(t)-cue(frame(t)).z,0.)/30.; }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-(t-began(part(t)))*15.);
  let land=exp(-struck(t)*13.);
  return vec4f(0.,0.,.004*cut+.0015*land,.30*cut+.10*land);
}
fn film_sheet(t:f32)->Sheet {
  let n=part(t);
  let age=t-began(n);
  let u=age/STEP;
  let arrive=.05*exp(-age*13.);
  return Sheet(vec2f(1500.+240.*arrive,136.),vec2f(432.,0.),.805+.010*u+arrive,mix(.17,.10,u)+arrive*2.,-.02);
}
fn place(n:i32,p:vec2f,t:f32)->vec3f { return stand(p,film_sheet(t)); }
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  var rgb=c*1.12+vec3f(.020,.013,.018)+vec3f(.050,.004,.012)*exp(-p.x/220.);
  rgb+=HOT*(.95*exp(-p.x/1.6)+.16*exp(-p.x/20.))+CREAM*.18*exp(-(FW-p.x)/1.6)+CREAM*.10*exp(-p.y/1.6);
  let sweep=p.x-(t-began(part(t)))*3400.+500.+.35*p.y;
  rgb+=vec3f(.12,.05,.06)*exp(-sweep*sweep/26000.);
  return rgb*(1.-.85*ss(1030.,1090.,px.y));
}
fn bg(px:vec2f,t:f32)->vec3f {
  var col=void_bg(px,t+5.,.85);
  let g=(px-vec2f(1430.,560.))/vec2f(620.,620.);
  col+=DEEP*(.12+.12*exp(-struck(t)*7.))*exp(-dot(g,g)*1.5);
  col*=1.-.7*ss(150.,60.,px.y);
  // The script's own sheet.
  let mid=PX.xy+PX.zw*.5;
  let d=box(px-mid,PX.zw*.5-6.)-6.;
  if d<1. {
    col=mix(col,vec3f(.030,.020,.026)+vec3f(.022,.002,.006)*exp(-(px.y-PX.y)/240.),.94*ink(d,0.));
    let c=cue(frame(t));
    let live=step(TYPED,t);
    let y0=TOP+c.x*ROW-3.;let y1=TOP+(c.y+1.)*ROW+1.;
    let inside=ss(y0-1.,y0,px.y)*ss(y1+1.,y1,px.y);
    let flash=exp(-struck(t)*8.);
    col+=live*inside*(DEEP*(.24+.5*flash)*mix(1.,.35,(px.x-PX.x)/PX.z)+HOT*ink(abs(px.x-PX.x-2.),1.6));
  }
  col+=mix(vec3f(.30,.06,.08),HOT,.25)*ink(abs(d),.6)*.6;
  return col;
}
fn over(px:vec2f,t:f32)->vec4f {
  let at=px-vec2f(PX.x+18.,TOP);
  if at.x<0. || at.y<0. || px.x>PX.x+PX.z {return vec4f(0.);}
  let c=cue(frame(t));
  let live=step(TYPED,t);
  let row=floor(at.y/ROW);
  let lit_row=live*step(c.x,row)*step(row,c.y);
  let shown=step(row*24.+at.x/11.44,t/TYPED*30.*24.);
  let a=page(T_SCRIPT,at).x*shown*ss(PX.x+PX.z-8.,PX.x+PX.z-90.,px.x)*mix(mix(.92,.52,live),1.,lit_row);
  let digits=select(select(select(0.,1.,row<4.5),2.,row==5.),3.,row>5.5 && row<28.5)*step(2.5,row);
  let number=step(at.x,8.+11.44*digits);
  return vec4f(mix(mix(CREAM,vec3f(1.),lit_row),mix(HOT,vec3f(1.,.62,.58),lit_row),number),a);
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0:{return reel(0,1.);}
  case 1:{return punch(T_P_RUN,t,0.,9.);}
  case 2:{return screen();}
  case 3:{return source(T_S_RUN,t,0.);}
  default:{return off();}
  }
}
