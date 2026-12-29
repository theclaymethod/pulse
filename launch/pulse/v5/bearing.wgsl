// seconds 2.4 layers 6 atlas film film 1920x1080
// A thrust bearing rendered by Bloodshot on Metal, full bleed. The one line that inserts it types along the bottom.
const LAND=.4;
fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn vig(t:f32)->f32 { return 1.; }
fn fx(uv:vec2f,t:f32)->vec4f {
  let cut=exp(-t*15.);
  let land=exp(-max(t-LAND,0.)*13.)*step(LAND,t);
  return vec4f(0.,0.,.005*cut+.003*land,.42*cut+.16*land);
}
fn place(n:i32,p:vec2f,t:f32)->vec3f {
  let u=t/2.4;
  return vec3f(vec2f(960.,560.)+(p-vec2f(960.,540.))*(1.045+.075*mix(u,settle(u),.45)),1.);
}
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f {
  return c*vec3f(1.06,.96,.95)*(1.-.93*ss(840.,1020.,px.y))*(1.-.965*ss(235.,95.,px.y));
}
fn bg(px:vec2f,t:f32)->vec3f { return INK; }
fn layer(i:i32,t:f32)->L {
  let n=typed(T_C_RIG,t,0.,(LAND-.03)/chars(T_C_RIG));
  switch i {
  case 0:{return reel(0,1.);}
  case 1:{return punch(T_P_RIG,t,0.,9.);}
  case 2:{return source(T_S_RIG,t,0.);}
  case 3:{return code(T_C_RIG,60.,1004.,n,1.);}
  case 4:{return prompt(T_C_RIG,60.,1004.,n,1.);}
  default:{return cursor(T_C_RIG,60.,1004.,n,.9*mix(1.,step(fract(t*2.5),.6),step(LAND+.2,t)));}
  }
}
fn over(px:vec2f,t:f32)->vec4f { return vec4f(0.); }
fn cover(n:i32,p:vec2f,t:f32)->f32 { return 1.; }
