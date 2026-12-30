// Shared by every beat. A beat file supplies bg (backdrop colour), layer (one text layer per instance),
// xf (text placement, pixels to pixels and w), fx (post offset.xy, chroma split, exposure), fade and vig.
// A beat that plays film also supplies place (a corner of film slot n, to pixels and w), grade (its colour) and cover (its opacity).
// over is ink a beat lays across the whole frame, the only place it can read a code page: colour and coverage.
// build.sh supplies T0, the start of this chunk of the beat, and the F constants that place the film frames.
struct Clock { @size(16) time:f32 }
@group(0) @binding(0) var<uniform> clock:Clock;
@group(0) @binding(3) var atlas:texture_2d<f32>;
@group(0) @binding(4) var samp:sampler;
@group(0) @binding(5) var scene:texture_2d<f32>;

fn now()->f32 { return clock.time+T0; }

const RES=vec2f(1920.,1080.);
const CRIMSON=vec3f(.8,.067,.067);
const HOT=vec3f(1.,.11,.13);
const DEEP=vec3f(.86,.015,.045);
const CREAM=vec3f(.96,.93,.87);
const EMERALD=vec3f(.17,.88,.56);
const AMBER=vec3f(1.,.69,.22);
const INK=vec3f(.012,.008,.010);
const TAU=6.2831853;

fn ss(a:f32,b:f32,x:f32)->f32 { return smoothstep(a,b,x); }
fn sat(x:f32)->f32 { return clamp(x,0.,1.); }
fn lin(a:f32,b:f32,x:f32)->f32 { return sat((x-a)/(b-a)); }
// Fast start, soft landing.
fn settle(u:f32)->f32 { let v=1.-sat(u);return 1.-v*v*v*v; }
fn pcg(v:u32)->u32 { let s=v*747796405u+2891336453u;let w=((s>>((s>>28u)+4u))^s)*277803737u;return (w>>22u)^w; }
fn h11(n:f32)->f32 { return fract(sin(n*127.1+.7)*43758.5453); }
fn h21(p:vec2f)->f32 {
  var q=fract(vec3f(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);
}
fn vn(p:vec2f)->f32 {
  let i=floor(p);let f=fract(p);let u=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2f(1.,0.)),u.x),mix(h21(i+vec2f(0.,1.)),h21(i+vec2f(1.,1.)),u.x),u.y);
}
fn fbm(p0:vec2f)->f32 {
  var p=p0;var a=.5;var s=0.;
  for(var i=0;i<5;i++){s+=a*vn(p);p=mat2x2f(1.6,1.2,-1.2,1.6)*p+7.3;a*=.5;}
  return s;
}
fn rot(a:f32)->mat2x2f { let c=cos(a);let s=sin(a);return mat2x2f(c,s,-s,c); }
fn seg(p:vec2f,a:vec2f,b:vec2f)->f32 {
  let h=b-a;return length(p-a-h*clamp(dot(p-a,h)/dot(h,h),0.,1.));
}
fn box(p:vec2f,b:vec2f)->f32 { let d=abs(p)-b;return length(max(d,vec2f(0.)))+min(max(d.x,d.y),0.); }
// Coverage of a stroke of half-width w at distance d, in pixels.
fn ink(d:f32,w:f32)->f32 { return sat(w+.5-d); }
fn halo(d:f32,r:f32)->f32 { return r*r/(d*d+r*r); }

// Blotchy crimson smoke on matte black.
fn smoke(px:vec2f,t:f32)->f32 {
  let uv=px/1080.;
  let q=vec2f(fbm(uv*1.3+vec2f(0.,t*.07)),fbm(uv*1.3+vec2f(5.2,1.3-t*.06)));
  let n=fbm(uv*1.7+2.6*q+vec2f(t*.05,-t*.03));
  return ss(.50,.76,n);
}
fn void_bg(px:vec2f,t:f32,k:f32)->vec3f {
  let d=(px-RES*.5)/RES.y;
  let s=smoke(px,t);
  let fine=.75+.5*vn(px*.35+t*3.);
  return INK+vec3f(.40,.006,.026)*s*k*fine*(1.-.5*dot(d,d));
}

// One heartbeat of an ECG, u in 0..1, peak 1.
fn ekg(u:f32)->f32 {
  let g=vec4f(u-.20,u-.335,u-.36,u-.39);
  return .11*exp(-g.x*g.x/.0012)-.15*exp(-g.y*g.y/.00012)+exp(-g.z*g.z/.00016)-.3*exp(-g.w*g.w/.00018)
    +.2*exp(-(u-.58)*(u-.58)/.0028);
}

struct L { id:i32, p:vec2f, s:f32, ax:f32, col:vec3f, a:f32, g:f32, gc:vec3f, c:vec2f, fixed:f32 }
fn off()->L { return L(0,vec2f(0.),1.,0.,vec3f(0.),0.,0.,vec3f(0.),vec2f(0.,1.),0.); }
// Baseline at y, anchored ax of the way along its advance.
fn txt(id:i32,x:f32,y:f32,ax:f32,col:vec3f,a:f32)->L { return L(id,vec2f(x,y),1.,ax,col,a,0.,vec3f(0.),vec2f(0.,1.),0.); }
fn lit(id:i32,x:f32,y:f32,ax:f32,col:vec3f,a:f32,g:f32,gc:vec3f)->L { return L(id,vec2f(x,y),1.,ax,col,a,g,gc,vec2f(0.,1.),0.); }
// The layer that draws over().
fn screen()->L { var l=off();l.id=-99;l.a=1.;return l; }
// Film slot n.
fn reel(n:i32,a:f32)->L { var l=off();l.id=-1-n;l.a=a;return l; }
// The two lines of the header. Neither moves with the scene.
fn punch(id:i32,t:f32,from_t:f32,to_t:f32)->L {
  var l=txt(id,60.,94.+9.*(1.-settle((t-from_t)/.2)),0.,CREAM,step(from_t,t)*step(t,to_t-.001)*(.35+.65*sat((t-from_t)/.1)));
  l.fixed=1.;return l;
}
fn source(id:i32,t:f32,from_t:f32)->L { var l=txt(id,1860.,86.,1.,CREAM,.72*step(from_t,t));l.fixed=1.;return l; }
fn advance(id:i32)->f32 { return item(id*4+2).w; }
fn chars(id:i32)->f32 { return item(id*4+3).x; }
// Characters shown at time t when typing starts at t0 with dt per key.
fn typed(id:i32,t:f32,t0:f32,dt:f32)->f32 { return clamp(floor((t-t0)/dt)+1.,0.,chars(id)); }
// A line of code up to n characters, and its prompt in crimson.
fn code(id:i32,x:f32,y:f32,n:f32,a:f32)->L { var l=txt(id,x,y,0.,CREAM,a);l.c=vec2f(0.,n/chars(id));return l; }
fn prompt(id:i32,x:f32,y:f32,n:f32,a:f32)->L { var l=txt(id,x,y,0.,HOT,a*step(.5,n));l.c=vec2f(0.,1./chars(id));return l; }
fn cursor(id:i32,x:f32,y:f32,n:f32,a:f32)->L { return txt(T_CURSOR,x+n*advance(id)/chars(id),y,0.,CREAM,a); }

@vertex fn fullscreen(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
  return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.,0.,1.);
}
@fragment fn backdrop(@builtin(position) pos:vec4f)->@location(0) vec4f {
  return vec4f(bg(pos.xy,now()),1.);
}

// Frame k of the strip at film pixel p. Luma tiles, then U, then V at half size, BT.709 limited range.
fn film(k:f32,p:vec2f)->vec3f {
  let size=vec2f(textureDimensions(atlas));
  let a=clamp(p,vec2f(.5),vec2f(FW,FH)-.5);
  let b=clamp(p*.5,vec2f(.5),vec2f(FW,FH)*.5-.5);
  let y=textureSampleLevel(atlas,samp,(vec2f(k%FCOLS*FW,FY+floor(k/FCOLS)*FH)+a)/size,0.).r;
  let at=vec2f(k%(2.*FCOLS)*FW*.5,floor(k/(2.*FCOLS))*FH*.5)+b;
  let u=textureSampleLevel(atlas,samp,(vec2f(0.,FU)+at)/size,0.).r-.50196;
  let v=textureSampleLevel(atlas,samp,(vec2f(0.,FV)+at)/size,0.).r-.50196;
  let l=1.16438*(y-.06275);
  return clamp(vec3f(l+1.79274*v,l-.21325*u-.53291*v,l+2.1124*u),vec3f(0.),vec3f(1.));
}
// A leaning sheet: focus point f in its own pixels lands on screen point c at scale s.
struct Sheet { c:vec2f, f:vec2f, s:f32, yaw:f32, pitch:f32 }
fn stand(p:vec2f,h:Sheet)->vec3f {
  let q=(p-h.f)*h.s;
  let w=(2600.+q.x*sin(h.yaw)+q.y*sin(h.pitch))/2600.;
  return vec3f(h.c+vec2f(q.x*cos(h.yaw),q.y*cos(h.pitch))/w,w);
}
// Ink of a code page at page pixel p, and its patch sign: 1 added, .5 removed, 0 neither.
fn page(id:i32,p:vec2f)->vec2f {
  let r=item(id*4);
  if p.x<0. || p.y<0. || p.x>=r.z || p.y>=r.w {return vec2f(0.);}
  let lead=item(id*4+3).z;
  let flag=textureLoad(atlas,vec2i(vec2f(r.x+1.,r.y+(floor(p.y/lead)+.5)*lead)),0).r;
  if p.x<6. {return vec2f(0.,flag);}
  return vec2f(textureSampleLevel(atlas,samp,(r.xy+p)/vec2f(textureDimensions(atlas)),0.).r,flag);
}

struct Glyphs {
  @builtin(position) pos:vec4f,
  @location(0) uv:vec2f,
  @location(1) col:vec4f,
  @location(2) glow:vec4f,
  @location(3) @interpolate(flat) sharp:vec4f,
  @location(4) @interpolate(flat) soft:vec4f,
  @location(5) @interpolate(flat) clip:vec3f,
  @location(6) @interpolate(flat) kind:i32,
}
@vertex fn text_vertex(@builtin(vertex_index) v:u32,@builtin(instance_index) i:u32)->Glyphs {
  let t=now();
  let l=layer(i32(i),t);
  var o:Glyphs;
  if l.a<=0. {o.pos=vec4f(0.,0.,0.,1.);return o;}
  if l.id<0 {
    let c=vec2f(f32(v==1u||v==4u||v==5u),f32(v==2u||v==3u||v==5u));
    if l.id==-99 {o.pos=vec4f(c.x*2.-1.,1.-c.y*2.,0.,1.);o.kind=l.id;return o;}
    let at=place(-1-l.id,c*vec2f(FW,FH),t);
    o.pos=vec4f((at.x/RES.x*2.-1.)*at.z,(1.-at.y/RES.y*2.)*at.z,0.,at.z);
    o.uv=c*vec2f(FW,FH);o.kind=l.id;o.col=vec4f(l.col,l.a);
    return o;
  }
  let r=item(l.id*4);let m=item(l.id*4+2);
  let corner=vec2f(f32(v==1u||v==4u||v==5u),f32(v==2u||v==3u||v==5u));
  let local=mix(vec2f(-m.y),r.zw+m.y,corner);
  let px=l.p+(local-vec2f(m.z+l.ax*m.w,m.x))*l.s;
  let at=select(xf(px,t),vec3f(px,1.),l.fixed>.5);
  o.pos=vec4f((at.x/RES.x*2.-1.)*at.z,(1.-at.y/RES.y*2.)*at.z,0.,at.z);
  o.uv=local/r.zw;
  o.col=vec4f(l.col,l.a);
  o.glow=vec4f(l.gc,l.g);
  o.sharp=r;
  o.soft=item(l.id*4+1);
  // Clip range in uv, measured from the pen origin.
  o.clip=vec3f(select((m.z+l.c.x*m.w)/r.z,-9.,l.c.x<=0.),select((m.z+l.c.y*m.w)/r.z,9.,l.c.y>=1.),m.y);
  return o;
}
@fragment fn text_fragment(v:Glyphs)->@location(0) vec4f {
  let gx=dpdx(v.uv);let gy=dpdy(v.uv);
  if v.kind==-99 {return over(v.pos.xy,now());}
  if v.kind<0 {
    let k=clamp(round((now()-T0)*30.),0.,FN-1.)+f32(-1-v.kind)*FN;
    let rgb=(film(k,v.uv+gx*.125+gy*.375)+film(k,v.uv-gx*.375+gy*.125)+film(k,v.uv+gx*.375-gy*.125)+film(k,v.uv-gx*.125-gy*.375))*.25;
    return vec4f(grade(-1-v.kind,rgb,v.uv,v.pos.xy,now()),v.col.a*cover(-1-v.kind,v.uv,now()));
  }
  let size=vec2f(textureDimensions(atlas));
  let inside=step(0.,v.uv.x)*step(v.uv.x,1.)*step(0.,v.uv.y)*step(v.uv.y,1.);
  let shown=step(v.clip.x,v.uv.x)*step(v.uv.x,v.clip.y);
  let sharp=textureSampleLevel(atlas,samp,(v.sharp.xy+clamp(v.uv,vec2f(0.),vec2f(1.))*v.sharp.zw)/size,0.).r*inside*shown;
  let at=(v.uv*v.sharp.zw+v.clip.z)/(v.sharp.zw+2.*v.clip.z);
  let soft=min(textureSampleLevel(atlas,samp,(v.soft.xy+at*v.soft.zw)/size,0.).r*v.glow.a,1.)*step(.5,v.soft.z);
  let a=sharp+(1.-sharp)*soft;
  let rgb=(v.col.rgb*sharp+v.glow.rgb*soft*(1.-sharp))/max(a,.0001);
  return vec4f(rgb,a*v.col.a);
}

fn tap(uv:vec2f)->vec3f { return textureSampleLevel(scene,samp,uv,0.).rgb; }
// Lens pass: beat warp, chroma fringe, halation, vignette, grain.
@fragment fn finish(@builtin(position) pos:vec4f)->@location(0) vec4f {
  let t=now();
  let w=fx(pos.xy/RES,t);
  let uv=pos.xy/RES+w.xy;
  let d=uv-.5;
  let fringe=d*(.0011+w.z);
  var rgb=vec3f(tap(uv+fringe).r,tap(uv).g,tap(uv-fringe).b);
  var bloom=vec3f(0.);
  for(var k=0;k<20;k++){
    let off=rot(f32(k)*2.39996)*vec2f(2.5+f32(k)*1.15,0.);
    let c=tap(uv+off/RES);
    bloom+=max(c-rgb,vec3f(0.))*(1.-f32(k)/26.);
  }
  rgb+=bloom*(.05+.05*w.w)*vec3f(1.,.6,.55);
  rgb*=1.+w.w;
  rgb*=1.-.42*vig(t)*ss(.25,1.05,dot(d,d)*2.2);
  let cell=u32(pos.x)+u32(pos.y)*1920u+u32(t*30.+.5)*2073601u;
  let n=(f32(pcg(cell))+f32(pcg(cell+977u)))/4294967295.-1.;
  rgb+=n*(.014+.02*dot(rgb,vec3f(.3,.5,.2)));
  return vec4f(max(rgb,vec3f(0.))*fade(t),1.);
}
