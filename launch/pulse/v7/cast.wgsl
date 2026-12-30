// seconds 4.8 layers 17 atlas film film 588x784
// Three films, each one card with characters acting on it. A sheet lands on each of the first three heartbeats and plays from there.
// Under each stand the two lines of script that put them on stage.
const TOP=152.;
const STEP=.8;
const GAP=606.;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn left(n:i32)->f32 { return 60.+GAP*f32(n); }
fn age(n:i32,t:f32)->f32 { return t-STEP*f32(n); }
fn heart(t:f32)->f32 { return exp(-fract(t/STEP)*5.); }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-t*15.);
  let land=exp(-(t-STEP*min(floor(t/STEP),2.))*12.);
  return vec4f(0.,0.,.004*cut+.002*land,.3*cut+.1*land);
}
fn place(n:i32,p:vec2f,t:f32)->vec3f {
  let drop=1.-settle(age(n,t)/.3);
  let half=vec2f(FW,FH)*.5;
  return vec3f(vec2f(left(n),TOP+34.*drop)+half+(p-half)*(1.+.03*drop),1.);
}
fn cover(n:i32,p:vec2f,t:f32)->f32 {
  let rim=sat(min(min(p.x,p.y),min(FW-p.x,FH-p.y))*.7);
  return rim*lin(0.,.1,age(n,t));
}
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  let e=min(min(p.x,p.y),min(FW-p.x,FH-p.y));
  let a=age(n,t);
  return c*select(1.04,.86,n==0)+HOT*(.5+1.6*exp(-a*6.)+.3*heart(t))*exp(-e/1.5)+HOT*.22*exp(-a*5.)*exp(-e/26.);
}
fn bg(px:vec2f,t:f32)->vec3f {
  var col=void_bg(px,t+12.,.8);
  col*=1.-.7*ss(150.,60.,px.y);
  for(var n=0;n<3;n++){
    let a=age(n,t);
    if a<0. {continue;}
    let g=(px-vec2f(left(n)+FW*.5,TOP+FH*.5))/vec2f(430.,540.);
    col+=DEEP*(.10+.5*exp(-a*6.)+.07*heart(t))*exp(-dot(g,g)*1.5);
  }
  return col;
}
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
// Script line k under sheet n, typed as the sheet lands, the second after the first. cue is how many of its letters are the cue word, in crimson.
fn line(n:i32,k:i32,t:f32,cue:f32)->L {
  let id=T_K1+n+3*k;
  let shown=typed(id,t,STEP*f32(n)+.08+.5*f32(k),.01);
  var l=txt(id,left(n)+2.,TOP+FH+44.+32.*f32(k),0.,select(CREAM,HOT,cue>0.),.94*step(0.,age(n,t)));
  l.c=vec2f(0.,select(shown,min(shown,cue),cue>0.)/chars(id));
  return l;
}
fn layer(i:i32,t:f32)->L {
  switch i {
  case 0,1,2:{return reel(i,1.);}
  case 3:{return punch(T_P_CAST,t,0.,9.);}
  case 4:{return source(T_S_CAST,t,0.);}
  case 5,6,7,8,9,10:{return line((i-5)%3,(i-5)/3,t,0.);}
  case 11,12,13,14,15,16:{return line((i-11)%3,(i-11)/3,t,5.);}
  default:{return off();}
  }
}
