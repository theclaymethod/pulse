// seconds 6.8 layers 9 atlas film film 864x1152
// A whole untimed script on the left, and the film it makes on the right. One card per pair of lines.
// Slots 0 and 1 are the same frames in Paper and Signal. A laser crosses every card, and the sheet changes look all at once under
// its flash, so no frame sets half a word in each. The last laser stops in the middle and holds both looks.
const TYPED=.72;
const PX=vec4f(60.,136.,1030.,752.);
const ROW=64.;
const TOP=160.;
const CMD=vec2f(78.,984.);
const SWAP=.15;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn began(n:i32)->f32 { var at=array<f32,6>(0.,1.2,2.4,4.,5.2,6.8);return at[n]; }
fn part(t:f32)->i32 { var n=0;for(var i=1;i<5;i++){if t>began(i)-.001 {n=i;}}return n; }
fn wipe_at(n:i32)->f32 { var at=array<f32,6>(-9.,.8,2.,3.6,4.8,6.);return at[n]; }
fn wiped(t:f32)->i32 { var n=0;for(var i=1;i<6;i++){if t>wipe_at(i)-.001 {n=i;}}return n; }
// How far across the sheet the laser has gone. The last one stops in the middle and holds both looks.
fn front(t:f32)->f32 {
  let n=wiped(t);
  let u=lin(0.,.3,t-wipe_at(n));
  return mix(-190.,select(FW+190.,FW*.5,n==5),select(ss(0.,1.,u),settle(u),n==5));
}
fn across(p:vec2f)->f32 { return p.x+.30*(p.y-FH*.5); }
// Seconds since the laser of this card reached the middle of the sheet.
fn turned(t:f32)->f32 { return t-wipe_at(wiped(t))-SWAP; }
fn cover(n:i32,p:vec2f,t:f32)->f32 {
  // Softens the outline by a pixel.
  let rim=sat(min(min(p.x,p.y),min(FW-p.x,FH-p.y))*.7);
  if n==0 {return rim;}
  if wiped(t)==5 {return rim*sat(front(t)-across(p)+.5);}
  return rim*select(0.,1.,(wiped(t)%2==1)==(turned(t)>=0.));
}
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-(t-began(part(t)))*15.);
  let turn=exp(-(t-wipe_at(wiped(t)))*12.);
  return vec4f(0.,0.,.003*cut+.002*turn,.07*cut+.08*turn);
}
fn film_sheet(t:f32)->Sheet {
  let n=part(t);
  let age=t-began(n);
  let u=age/(began(n+1)-began(n));
  let arrive=.04*exp(-age*13.);
  return Sheet(vec2f(1516.+240.*arrive,140.),vec2f(432.,0.),.765+.008*u+arrive,mix(.12,.07,u)+arrive*2.,-.015);
}
fn place(n:i32,p:vec2f,t:f32)->vec3f { return stand(p,film_sheet(t)); }
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  var rgb=c*select(.86,1.06,n==1);
  let e=min(min(p.x,p.y),min(FW-p.x,FH-p.y));
  rgb+=HOT*.5*exp(-e/1.5);
  let d=abs(across(p)-front(t))/1.044;
  let live=select(1.-lin(.3,.42,t-wipe_at(wiped(t))),1.,wiped(t)==5)*step(1.,f32(wiped(t)));
  let flash=exp(-turned(t)*turned(t)/.0016)*step(.5,f32(wiped(t)))*step(f32(wiped(t)),4.5);
  rgb=mix(rgb,vec3f(1.,.9,.87),flash*(.8+.2*exp(-d/160.)));
  return mix(rgb,vec3f(1.,.86,.83),ink(d,2.2)*live)+(HOT*.8*exp(-d/7.)+DEEP*.4*exp(-d/38.))*live;
}
fn bg(px:vec2f,t:f32)->vec3f {
  var col=void_bg(px,t+5.,.85);
  let g=(px-vec2f(1480.,600.))/vec2f(620.,620.);
  col+=DEEP*(.14+.14*exp(-(t-began(part(t)))*7.))*exp(-dot(g,g)*1.5);
  col*=1.-.7*ss(150.,60.,px.y);
  let mid=PX.xy+PX.zw*.5;
  let d=box(px-mid,PX.zw*.5-6.)-6.;
  if d<1. {
    col=mix(col,vec3f(.030,.020,.026)+vec3f(.022,.002,.006)*exp(-(px.y-PX.y)/240.),.94*ink(d,0.));
    let n=f32(part(t));
    let y0=TOP+(1.+2.*n)*ROW+2.;let y1=TOP+(3.+2.*n)*ROW-2.;
    let inside=ss(y0-1.,y0,px.y)*ss(y1+1.,y1,px.y)*ss(TYPED*(2.+2.*n)/11.-.03,TYPED*(2.+2.*n)/11.,t);
    let flash=exp(-(t-began(part(t)))*8.);
    col+=inside*(DEEP*(.24+.5*flash)*mix(1.,.35,(px.x-PX.x)/PX.z)+HOT*ink(abs(px.x-PX.x-2.),1.6));
  }
  col+=mix(vec3f(.30,.06,.08),HOT,.25)*ink(abs(d),.6)*.6;
  return col;
}
fn over(px:vec2f,t:f32)->vec4f {
  let at=px-vec2f(PX.x+22.,TOP);
  if at.x<0. || at.y<0. || px.x>PX.x+PX.z || at.y>ROW*11. {return vec4f(0.);}
  let row=floor(at.y/ROW);
  let lit_row=step(abs(row-1.5-2.*f32(part(t))),.6);
  let cell=(at.x-8.)/16.857;
  let shown=step(row*30.+cell,t/TYPED*11.*30.);
  let a=page(T_SCRIPT,at).x*shown*mix(mix(.92,.64,step(TYPED,t)),1.,lit_row);
  // The cue word that opens each line.
  var word=array<f32,11>(7.,4.,3.,4.,3.,6.,3.,5.,3.,5.,3.);
  let cue=step(cell,word[i32(clamp(row,0.,10.))]+.2);
  return vec4f(mix(mix(CREAM,vec3f(1.),lit_row),mix(vec3f(1.,.26,.28),vec3f(1.,.55,.52),lit_row),cue),a);
}
fn layer(i:i32,t:f32)->L {
  let odd=wiped(t)%2==1;
  let hit=exp(-(t-wipe_at(wiped(t)))*7.)*step(.5,f32(wiped(t)));
  switch i {
  case 0,1:{return reel(i,1.);}
  case 2:{return screen();}
  case 3:{return punch(T_P_RUN,t,0.,9.);}
  case 4:{return source(T_S_RUN,t,0.);}
  case 5:{return txt(T_CMD,CMD.x,CMD.y,0.,CREAM,.94*ss(TYPED,TYPED+.1,t));}
  case 6:{return lit(select(T_PAPER,T_SIGNAL,odd),CMD.x+advance(T_CMD),CMD.y,0.,mix(HOT,vec3f(1.,.8,.78),hit),ss(TYPED,TYPED+.1,t),.5+1.4*hit,DEEP);}
  case 7:{return prompt(T_CMD,CMD.x,CMD.y,1.,ss(TYPED,TYPED+.1,t));}
  default:{return off();}
  }
}
