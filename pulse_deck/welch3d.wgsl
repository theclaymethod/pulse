// World units. Forward depth is positive, with the WebGPU 0..1 clip range.
struct View {
  eye: vec4f,
  right: vec4f,
  up: vec4f,
  forward: vec4f,
  clock: vec4f,
}
@group(0) @binding(0) var<uniform> view: View;
@group(0) @binding(1) var faces: texture_2d_array<f32>;
@group(0) @binding(2) var linearSampler: sampler;
@group(0) @binding(3) var<uniform> previous: View;
struct Fragment {
  @builtin(position) clip: vec4f,
  @location(0) p: vec3f,
  @location(1) normal: vec3f,
  @location(2) uv: vec2f,
  @location(3) color: vec4f,
  @location(4) params: vec4f,
  @location(5) @interpolate(flat) kind: u32,
  @location(6) previousClip: vec4f,
}
fn model_basis(camera: View, kind: u32, y: vec3f) -> mat3x3f {
  if kind == 7u { return mat3x3f(camera.right.xyz,-camera.forward.xyz,-camera.up.xyz); }
  let x = normalize(cross(y,select(vec3f(0,0,1),vec3f(1,0,0),abs(y.z)>.98)));
  return mat3x3f(x,y,cross(x,y));
}
fn project(camera: View, p: vec3f) -> vec4f {
  let v = p-camera.eye.xyz;
  let z = dot(v,camera.forward.xyz);
  return vec4f(dot(v,camera.right.xyz)*camera.right.w,dot(v,camera.up.xyz)*camera.up.w,z-.1,z);
}
@vertex fn vertex(
  @location(0) corner: vec3f, @location(1) normal: vec3f,
  @location(2) center: vec4f, @location(3) size: vec4f,
  @location(4) axis: vec4f, @location(5) color: vec4f, @location(6) params: vec4f
) -> Fragment {
  return mesh_vertex(corner,normal,center,size,axis,color,params);
}
fn mesh_vertex(corner: vec3f, normal: vec3f, center: vec4f, size: vec4f,
               axis: vec4f, color: vec4f, params: vec4f) -> Fragment {
  let kind = u32(center.w);
  let basis = model_basis(view,kind,axis.xyz);
  let offset = corner*(size.xyz*.5-size.w)+normal*size.w;
  let p = center.xyz + basis * offset;
  let clip = project(view,p);
  var uv = corner.xy;
  if abs(normal.y)>.5 { uv = corner.xz; }
  if abs(normal.x)>.5 { uv = corner.zy; }
  return Fragment(clip,p,basis*normal,uv*.5+.5,color,params,kind,clip);
}
@vertex fn vertex_cinema(
  @location(0) corner: vec3f, @location(1) normal: vec3f,
  @location(2) center: vec4f, @location(3) size: vec4f,
  @location(4) axis: vec4f, @location(5) color: vec4f, @location(6) params: vec4f,
  @location(7) oldCenter: vec4f, @location(8) oldSize: vec4f, @location(9) oldAxis: vec4f
) -> Fragment {
  var f = mesh_vertex(corner,normal,center,size,axis,color,params);
  let offset = corner*(oldSize.xyz*.5-oldSize.w)+normal*oldSize.w;
  let oldP = oldCenter.xyz+model_basis(previous,f.kind,oldAxis.xyz)*offset;
  f.previousClip = project(previous,oldP);
  return f;
}
fn grid(v:vec2f) -> f32 {
  let dist=abs(fract(v-.5)-.5)/max(fwidth(v),vec2f(.0001));
  return 1.-min(min(dist.x,dist.y),1.);
}
fn hash(q:vec2f) -> f32 {
  var a=fract(q.xyx*vec3f(.1031,.103,.0973));
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z);
}
fn shade(f: Fragment) -> vec4f {
  let p=f.p;
  let n=normalize(f.normal);
  let uv=f.uv;
  let ink=f.color.rgb;
  let power=f.color.a;
  let eye=normalize(view.eye.xyz-p);
  let t=view.clock.x;
  let cool=normalize(vec3f(-.54,.86,-.42));
  let warm=normalize(vec3f(.85,.45,.26));
  let rim=pow(1.-clamp(abs(dot(n,eye)),0.,1.),3.);
  let edge=min(uv,1.-uv)/max(fwidth(uv),vec2f(.0001));
  let border=min(edge.x,edge.y);
  let thin=1.-smoothstep(.18,1.45,border);
  let floorGrid=.22*grid(p.xz/.65)+.14*grid(p.xz/3.25);
  let cellGrid=grid(uv*f.params.xy);
  if f.kind == 0u {
    let rad=length(p.xz);
    let a=floorGrid*exp(-rad*.142);
    let base=vec3f(.043,.055,.078)+vec3f(.053,.068,.096)*exp(-rad*.19);
    return vec4f(base+a*vec3f(.57,.66,.8),1);
  }
  if f.kind == 1u || f.kind == 2u {
    let v=uv*f.params.xy;
    let q=fract(v);
    let fleck=hash(floor(v)+cos(n.xy*3.)*91.);
    let sweep=pow(max(0.,cos(3.25*p.y-1.16*t+.85*p.x)),16.);
    let light=.41+.38*fleck+.14*uv.y+step(.94,fleck)*(.35+.6*sweep)+.15*sweep;
    let shade=.64+.19*n.y-.19*n.x+.085*n.z;
    let spec=pow(max(0.,1.-abs(uv.x+.45*uv.y-.42)),8.);
    var col=ink*(light*shade+.04)+vec3f(.025,.044,.075);
    col=mix(col,col*.44+ink*.07,cellGrid*.86);
    col+=.14*spec+(1.-smoothstep(.18,.45,length(q-.5)))*.16*step(.70,fleck);
    if f.kind == 2u { col=ink*(.29+.48*uv.y+.15*n.y-.21*n.x)+vec3f(.028,.04,.068)+.06*spec-.05*cellGrid; }
    col+=ink*exp(-border*.074)*.18;
    return vec4f(mix(col,ink*.52+vec3f(.62,.64,.67),thin*.86)*power,1.);
  }
  if f.kind == 3u {
    let highlight=pow(max(dot(n,normalize(cool+eye)),0.),18.);
    let key=vec3f(.54,.74,1)*max(dot(n,cool),0.)+vec3f(1.,.73,.42)*max(dot(n,warm),0.);
    let col=ink*(.19+key*.68+rim*.48)+.28*key+highlight*.65;
    return vec4f(col*power,1.);
  }
  if f.kind == 4u {
    // Canvas pixels are sRGB code values, matching the unorm output surface.
    let data=textureSampleLevel(faces,linearSampler,uv,i32(f.params.x),0.).rgb;
    return vec4f((data+.025*rim+ink*thin*.45)*power,1.);
  }
  if f.kind == 6u || f.kind == 7u {
    let r=length(uv-.5);
    let alpha=pow(max(0.,1.-2.*r),3.)*power;
    return vec4f(ink,alpha);
  }
  return vec4f(ink*power,1.);
}


@fragment fn fragment(f: Fragment) -> @location(0) vec4f {
  return shade(f);
}

struct CinemaFragment {
  @location(0) color: vec4f,
  @location(1) motion: vec4f,
}
@fragment fn fragment_cinema(f: Fragment) -> CinemaFragment {
  let ink = shade(f);
  let rgb = max(ink.rgb,vec3f(0));
  let linear = select(rgb/12.92,pow((rgb+.055)/1.055,vec3f(2.4)),rgb>vec3f(.04045));
  let currentUV = f.clip.xy/view.clock.yz;
  let oldUV = f.previousClip.xy/max(f.previousClip.w,.1)*vec2f(.5,-.5)+.5;
  return CinemaFragment(vec4f(linear,ink.a),vec4f(currentUV-oldUV,1./max(f.clip.w,.001),1));
}
