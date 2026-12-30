// A wheel rolling inside a fixed ring of radius 1, raymarched. The beat supplies wst(s) = (angle, ratio).
// Plane coordinates follow Pulse: x right, y up. In the scene y is height and plane y runs away from the camera.
const PEN_H=.165;
const TRAIL=30;

struct Cam { ro:vec3f, f:vec3f, r:vec3f, u:vec3f, zoom:f32, c:vec2f }
fn look(ro:vec3f,ta:vec3f,zoom:f32,c:vec2f)->Cam {
  let f=normalize(ta-ro);let r=normalize(cross(f,vec3f(0.,1.,0.)));
  return Cam(ro,f,r,cross(r,f),zoom,c);
}
fn ray(c:Cam,px:vec2f)->vec3f { let p=(px-c.c)/540.;return normalize(c.f*c.zoom+c.r*p.x-c.u*p.y); }
fn project(c:Cam,w:vec3f)->vec2f {
  let d=w-c.ro;return c.c+540.*c.zoom*vec2f(dot(d,c.r),-dot(d,c.u))/dot(d,c.f);
}

var<private> W_c:vec2f;
var<private> W_r:f32;
var<private> W_a:f32;
var<private> W_pen:vec3f;

fn pen2(w:vec2f)->vec2f {
  let r=1./w.y;
  return (1.-r)*vec2f(cos(w.x),sin(w.x))+r*vec2f(cos((w.y-1.)*w.x),-sin((w.y-1.)*w.x));
}
fn lift(p:vec2f,h:f32)->vec3f { return vec3f(p.x,h,-p.y); }
fn set_wheel(w:vec2f) {
  let r=1./w.y;
  W_c=(1.-r)*vec2f(cos(w.x),-sin(w.x));
  W_r=r;
  W_a=(w.y-1.)*w.x;
  W_pen=lift(pen2(w),PEN_H);
}

fn cyl(p:vec3f,r:f32,y0:f32,y1:f32,round:f32)->f32 {
  let d=vec2f(length(p.xz)-r+round,abs(p.y-.5*(y0+y1))-.5*(y1-y0)+round);
  return min(max(d.x,d.y),0.)+length(max(d,vec2f(0.)))-round;
}
// Distance and material: 0 floor, 1 ring, 2 wheel, 3 hub and arm, 4 pen.
fn map(p:vec3f)->vec2f {
  var best=vec2f(p.y,0.);
  let rr=length(p.xz);
  let q=abs(vec2f(rr-1.1,p.y-.06))-vec2f(.088,.048);
  var ring=length(max(q,vec2f(0.)))+min(max(q.x,q.y),0.)-.012;
  ring=max(ring,.02-length(vec2f(rr-1.1,p.y-.12)));
  let pitch=TAU/120.;
  let along=(fract(atan2(p.z,p.x)/pitch)-.5)*pitch*rr;
  ring=max(ring,-max(max(abs(rr-1.2)-.024,abs(along)-.009),abs(p.y-.12)-.03));
  if ring<best.x {best=vec2f(ring,1.);}

  let d=p.xz-W_c;let cb=cos(W_a);let sb=sin(W_a);
  let wl=vec2f(cb*d.x+sb*d.y,-sb*d.x+cb*d.y);
  let lp=vec3f(wl.x,p.y,wl.y);
  var disc=cyl(lp,W_r-.004,.028,.085,.008);
  let fifth=TAU/5.;
  let turn=(fract(atan2(wl.y,wl.x)/fifth)-.5)*fifth;
  disc=max(disc,W_r*.2-length(vec2f(cos(turn),sin(turn))*length(wl)-vec2f(W_r*.56,0.)));
  disc=max(disc,.008-length(vec2f(length(wl)-W_r*.88,p.y-.085)));
  if disc<best.x {best=vec2f(disc,2.);}
  let bar=abs(vec3f(lp.x-W_r*.5,lp.y-.098,lp.z))-vec3f(W_r*.5,.012,.024);
  let arm=min(cyl(lp,.062,.028,.128,.01),length(max(bar,vec3f(0.)))+min(max(bar.x,max(bar.y,bar.z)),0.)-.006);
  if arm<best.x {best=vec2f(arm,3.);}
  let pp=lp-vec3f(W_r,0.,0.);
  let pen=min(cyl(pp,.02,.085,PEN_H,.004),length(pp-vec3f(0.,PEN_H,0.))-.034);
  if pen<best.x {best=vec2f(pen,4.);}
  return best;
}
fn march(ro:vec3f,rd:vec3f,steps:i32,far:f32)->vec2f {
  var t=.02;
  for(var i=0;i<steps;i++){
    let h=map(ro+rd*t);
    if h.x<.0006*t {return vec2f(t,h.y);}
    t+=h.x*.9;
    if t>far {break;}
  }
  return vec2f(far,-1.);
}
fn normal(p:vec3f)->vec3f {
  let e=vec2f(.0007,-.0007);
  return normalize(e.xyy*map(p+e.xyy).x+e.yyx*map(p+e.yyx).x+e.yxy*map(p+e.yxy).x+e.xxx*map(p+e.xxx).x);
}
fn shadow(ro:vec3f,rd:vec3f)->f32 {
  var res=1.;var t=.02;
  for(var i=0;i<22;i++){
    let h=map(ro+rd*t).x;
    res=min(res,9.*h/t);
    t+=clamp(h,.012,.14);
    if res<.02 || t>2.6 {break;}
  }
  return sat(res);
}
const KEY=vec3f(.2274,.9097,.3184);
const WASH=vec3f(-.8619,.3042,-.4056);
// A soft box overhead, a crimson wash from behind on the left, a cool kicker, haze at the horizon.
fn env(r:vec3f)->vec3f {
  var c=vec3f(.010,.005,.007)+vec3f(.30,.012,.03)*exp(-abs(r.y)*5.)+vec3f(.16,.14,.15)*sat(r.y);
  c+=vec3f(1.,.93,.88)*2.4*ss(.80,.975,dot(r,KEY));
  c+=vec3f(1.,.06,.09)*2.4*pow(sat(dot(r,WASH)),4.);
  c+=vec3f(.86,.9,1.)*.7*ss(.955,.995,dot(r,vec3f(.891,.347,.297)));
  return c;
}
fn surface(p:vec3f,n:vec3f,rd:vec3f,m:f32)->vec3f {
  if m>3.5 {return vec3f(1.,.24,.2)*2.4;}
  var alb=vec3f(.011);var f0=.05;var gloss=0.;
  if m>2.5 {alb=vec3f(.52,.026,.045);f0=.1;gloss=.9;}
  else if m>1.5 {alb=vec3f(.105,.094,.10);f0=.22;gloss=.8;}
  else if m>.5 {alb=vec3f(.052,.045,.05);f0=.13;gloss=1.;}
  let sh=shadow(p+n*.004,KEY);
  var c=alb*(vec3f(1.,.95,.9)*1.7*sat(dot(n,KEY))*sh+vec3f(1.,.08,.1)*2.4*sat(dot(n,WASH))+vec3f(1.,.1,.12)*.7*sat(dot(n,vec3f(.6,.35,.72)))+vec3f(.06,.025,.035));
  let lv=W_pen-p;let ld=length(lv);
  c+=(alb*1.1+.012)*vec3f(1.,.09,.1)*sat(dot(n,lv/ld))/(.16+ld*ld*6.);
  let fr=f0+(1.-f0)*pow(1.-sat(dot(n,-rd)),5.);
  c+=env(reflect(rd,n))*fr*gloss*mix(.3,1.,sh);
  c+=vec3f(1.,.15,.13)*pow(sat(dot(n,normalize(lv/ld-rd))),70.)*1.3/(.05+ld*ld*4.);
  return c;
}
// Colour and depth along one camera ray. The floor mirrors the machine.
fn render(c:Cam,px:vec2f,back:vec3f)->vec4f {
  let rd=ray(c,px);
  let h=march(c.ro,rd,120,14.);
  if h.y<0. {return vec4f(back,99.);}
  let p=c.ro+rd*h.x;let n=normal(p);
  var col=surface(p,n,rd,h.y);
  if h.y<.5 {
    let r=reflect(rd,n);
    let h2=march(p+n*.003,r,60,5.);
    var seen=env(r)*.5;
    if h2.y>=0. {let p2=p+n*.003+r*h2.x;seen=surface(p2,normal(p2),r,h2.y);}
    col+=seen*(.06+.94*pow(1.-sat(dot(n,-rd)),5.))*.85;
    let rim=length(p.xz);
    col*=.55+.45*ss(3.6,1.3,rim);
  }
  return vec4f(mix(col,back,1.-exp(-max(h.x-2.6,0.)*.2)),h.x);
}
// Light drawn in the pen's plane: the path behind the pen and the box it must stay in.
// alert 0 is calm, 1 is a violation, -1 is cleared.
fn overlay(c:Cam,px:vec2f,depth:f32,s:f32,alert:f32)->vec3f {
  let rd=ray(c,px);
  var col=vec3f(0.);
  let near=length(cross(W_pen-c.ro,rd));
  col+=DEEP*.0032/(near*near+.0018);
  if rd.y>=0. {return col;}
  let tp=(PEN_H-c.ro.y)/rd.y;
  if tp>depth+.03 {return col;}
  let hit=c.ro+rd*tp;
  let pl=vec2f(hit.x,-hit.z);
  let scale=540.*c.zoom/tp;
  let track=abs(box(pl,vec2f(1.001,.03)))*scale;
  var tone=mix(vec3f(.5,.04,.06),HOT,sat(alert));
  tone=mix(tone,EMERALD,sat(-alert));
  col+=tone*(ink(track,.8+.8*abs(alert))*(.55+.45*abs(alert))+.5*abs(alert)*halo(track,7.));
  var prev=pen2(wst(s));
  var d=99.;var age=0.;
  for(var j=1;j<=TRAIL;j++){
    let q=pen2(wst(s-f32(j)*.022));
    let e=seg(pl,prev,q);
    if e<d {d=e;age=f32(j)/f32(TRAIL);}
    prev=q;
  }
  let live=(1.-age)*(1.-age);
  col+=(vec3f(1.,.42,.38)*ink(d*scale,1.5)+HOT*.9*halo(d*scale,5.)+DEEP*.5*halo(d*scale,16.))*live;
  return col;
}
// Four rays per pixel. Depth comes from the pixel centre.
fn shoot(c:Cam,px:vec2f,back:vec3f)->vec4f {
  let mid=render(c,px,back);
  let rgb=render(c,px+vec2f(.125,.375),back).rgb+render(c,px+vec2f(-.375,.125),back).rgb
    +render(c,px+vec2f(.375,-.125),back).rgb+render(c,px+vec2f(-.125,-.375),back).rgb;
  return vec4f(rgb*.25,mid.w);
}
