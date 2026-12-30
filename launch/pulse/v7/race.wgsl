// seconds 3.6 layers 24 atlas film film 576x768
// Both benchmark films drawn at the speed they were measured to render: 2.5 s for Pulse, 21 s for HTML in Chrome.
// Beside each film stands all of its source, both at one scale, under its size in tokens. When Pulse finishes, the room its source
// leaves is used to say how much smaller it is.
const GO=.3;
const PULSE_S=2.5;
const HTML_S=21.;
const TOP=196.;
fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn left(n:i32)->f32 { return select(60.,990.,n==1); }
fn done(t:f32)->f32 { return max(t-GO-PULSE_S,0.); }
fn ran(n:i32,t:f32)->f32 { return clamp(t-GO,0.,select(PULSE_S,HTML_S,n==1)); }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-t*15.);
  let won=exp(-done(t)*8.)*step(GO+PULSE_S,t+.001);
  return vec4f(0.,0.,.005*cut+.002*won,.42*cut+.16*won);
}
fn place(n:i32,p:vec2f,t:f32)->vec3f { return vec3f(vec2f(left(n),TOP)+p,1.); }
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  var rgb=c*1.1+vec3f(.018,.012,.016);
  let e=min(min(p.x,p.y),min(FW-p.x,FH-p.y));
  let won=step(GO+PULSE_S,t+.001);
  let tone=select(HOT*(.55+.6*won+1.5*won*exp(-done(t)*6.)),vec3f(.30,.28,.28),n==1);
  rgb+=tone*(exp(-e/1.5)+select(.10*won,0.,n==1)*exp(-e/16.));
  return rgb;
}
fn bg(px:vec2f,t:f32)->vec3f {
  let won=step(GO+PULSE_S,t+.001);
  var col=void_bg(px,t+27.,.55+.2*won)*(1.-.75*ss(960.,1130.,px.x));
  col*=1.-.7*ss(150.,60.,px.y);
  let g=(px-vec2f(350.,580.))/vec2f(520.,560.);
  col+=DEEP*(.10+.5*won*exp(-done(t)*5.)+.08*won)*exp(-dot(g,g)*1.4);
  for(var n=0;n<2;n++){
    // How much of the film exists.
    let w=870.;
    let bar=px-vec2f(left(n),990.);
    if bar.x>=0. && bar.x<=w {
      let got=ran(n,t)/select(PULSE_S,HTML_S,n==1)*w;
      let d=abs(bar.y);
      let tone=select(HOT,vec3f(.70,.67,.66),n==1);
      col+=vec3f(.17,.12,.13)*ink(d,2.)+tone*(ink(d,2.5)+select(.45,.12,n==1)*halo(d,7.))*step(bar.x,got);
    }
  }
  return col;
}
fn over(px:vec2f,t:f32)->vec4f {
  let n=i32(step(990.,px.x));
  let src=min(page(T_MINIP+n,px-vec2f(left(n)+594.,TOP)).x*2.3,1.);
  return vec4f(select(vec3f(1.,.50,.48),vec3f(.66,.63,.62),n==1),src);
}
// The clock under film n: tens, units, point, tenths.
fn digit(n:i32,j:i32,t:f32)->L {
  let v=floor(ran(n,t)*10.+.05);
  let wide=advance(T_G0);
  let x=left(n)+wide*f32(j);
  let tone=select(mix(CREAM,HOT,step(GO+PULSE_S,t+.001)),CREAM*.86,n==1);
  switch j {
  case 0:{return txt(T_G0+i32(v/10.),x,1046.,0.,tone,1.);}
  case 1:{return txt(T_GDOT,x,1046.,0.,tone,1.);}
  default:{return txt(T_G0+i32(v)%10,x,1046.,0.,tone,1.);}
  }
}
fn layer(i:i32,t:f32)->L {
  let won=step(GO+PULSE_S,t+.001);
  switch i {
  case 0:{return reel(0,1.);}
  case 1:{return reel(1,1.);}
  case 2:{return punch(T_P_BEAT,t,0.,9.);}
  case 3:{return source(T_S_RACE,t,0.);}
  case 4:{return txt(T_RP,left(0),176.,0.,HOT,1.);}
  case 5:{return txt(T_RH,left(1),176.,0.,CREAM,.9);}
  case 6:{return txt(T_LP,left(0)+602.,176.,0.,HOT,1.);}
  case 7:{return txt(T_LH,left(1)+602.,176.,0.,CREAM,.9);}
  case 8,9,10:{return digit(0,i-8,t);}
  case 11,12,13:{return digit(1,i-11,t);}
  case 14:{return txt(T_DONE,left(0)+3.*advance(T_G0)+38.,1046.,0.,HOT,won);}
  case 15:{return txt(T_OF21,left(1)+3.*advance(T_G0)+38.,1046.,0.,CREAM,.8);}
  case 17,18:{return txt(T_SEC,left(i-17)+3.*advance(T_G0)+8.,1046.,0.,select(mix(CREAM,HOT,won),CREAM*.86,i==18),1.);}
  case 16:{return screen();}
  case 19:{
    var l=lit(T_WIN,left(0)+598.,650.,0.,HOT,won,1.+1.8*exp(-done(t)*6.),DEEP);
    l.s=1.+.12*(1.-settle(done(t)/.22));
    return l;}
  case 20:{return txt(T_WIN1,left(0)+602.,704.,0.,CREAM,.94*ss(.08,.2,done(t)));}
  case 21:{return txt(T_WIN2,left(0)+602.,744.,0.,CREAM,.94*ss(.2,.32,done(t)));}
  case 22:{var l=source(T_S_FPS,t,GO+PULSE_S+.3);l.p.y=118.;return l;}
  default:{return off();}
  }
}
fn cover(n:i32,p:vec2f,t:f32)->f32 { return 1.; }
