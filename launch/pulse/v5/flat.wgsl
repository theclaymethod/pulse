// Stands in for the film frames in beats that play none.
const FW=2.;const FH=2.;const FN=1.;const FCOLS=1.;const FY=0.;const FU=0.;const FV=0.;
fn place(n:i32,p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn grade(n:i32,c:vec3f,p:vec2f,px:vec2f,t:f32)->vec3f { return c; }
fn cover(n:i32,p:vec2f,t:f32)->f32 { return 1.; }
