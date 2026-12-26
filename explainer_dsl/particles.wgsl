struct View {
  eye: vec4f,
  right: vec4f,
  up: vec4f,
  forward: vec4f,
  clock: vec4f,
}
struct Field {
  count: u32,
  mode: u32,
  seed: u32,
  _pad: u32,
  time: f32,
  previousTime: f32,
  size: f32,
  intensity: f32,
}
struct Particle {
  point: vec4f,
  previous: vec4f,
}
@group(0) @binding(0) var<uniform> field: Field;
@group(0) @binding(1) var<storage, read_write> output: array<Particle>;
@group(0) @binding(2) var<storage, read> points: array<Particle>;
@group(0) @binding(3) var<uniform> camera: View;
@group(0) @binding(4) var<uniform> previousCamera: View;

fn random(value: u32) -> f32 {
  var h = value;
  h = (h ^ (h >> 16u))*0x7feb352du;
  h = (h ^ (h >> 15u))*0x846ca68bu;
  return f32((h ^ (h >> 16u)) >> 8u)/16777216.;
}
fn trajectory(seed: u32, t: f32) -> vec4f {
  let a = random(seed);
  let b = random(seed+1u);
  let c = random(seed+2u);
  let d = random(seed+3u);
  let phase = fract(a+t*mix(.12,.34,d));
  let theta = 6.2831853*b;
  let fade = smoothstep(0.,.07,phase)*(1.-smoothstep(.77,1.,phase));
  if field.mode == 0u {
    // Chalk disperses from a curving wake and falls under gravity.
    let x = mix(-3.8,3.8,phase);
    let spread = c*(.16+1.45*phase);
    return vec4f(x, max(.027,.61+1.8*phase-2.2*phase*phase+spread*cos(theta)),
                 .9*sin(.71*x)+spread*sin(theta), fade);
  }
  if field.mode == 1u {
    // Analytic advection in an axial flow with curl around each stream.
    let lane = f32(u32(c*3.));
    let radius = .075+.32*b*b;
    let angle = theta+phase*8.4;
    return vec4f((lane-1.)*1.21+radius*cos(angle),.25+phase*5.7,
                 .77+.51*sin(phase*6.283)+radius*sin(angle),fade);
  }
  // Closed-form integral of a rotating, divergence-free horizontal wind.
  let angle = theta+t*(.20+.55*d);
  let radius = 1.2+4.9*b;
  return vec4f(radius*cos(angle),.025+4.75*c*c+(.145+.31*b)*sin(angle*2.+a*9.),
               radius*sin(angle),.44+.56*a);
}
@compute @workgroup_size(128)
fn advance(@builtin(global_invocation_id) at: vec3u) {
  if at.x >= field.count { return; }
  let seed = at.x*7u+field.seed*0x9e3779b9u;
  output[at.x] = Particle(trajectory(seed,field.time),trajectory(seed,field.previousTime));
}
fn project(p: vec3f,v: View) -> vec4f {
  let q = p-v.eye.xyz;
  let z = dot(q,v.forward.xyz);
  return vec4f(dot(q,v.right.xyz)*v.right.w,dot(q,v.up.xyz)*v.up.w,z-.1,z);
}
struct Sprite {
  @builtin(position) position: vec4f,
  @location(0) corner: vec2f,
  @location(1) light: vec2f,
  @location(2) velocity: vec2f,
}
@vertex fn billboard(@builtin(vertex_index) i: u32, @builtin(instance_index) index: u32) -> Sprite {
  let corner = vec2f(f32(i & 1u),f32(i >> 1u))*2.-1.;
  let particle = points[index];
  let p = particle.point.xyz;
  let radius = field.size*mix(.36,2.25,pow(random(index+field.seed),4.));
  let offset = (camera.right.xyz*corner.x+camera.up.xyz*corner.y)*radius;
  let center = project(p,camera);
  let old = project(particle.previous.xyz,previousCamera);
  let continuous = abs(particle.point.w-particle.previous.w)<.7
                && distance(p,particle.previous.xyz)<2.;
  let velocity = select(vec2f(0),(center.xy/max(center.w,.1)-old.xy/max(old.w,.1))*vec2f(.5,-.5),continuous);
  // Light transmitted through the core of the wake is weaker below and inside thick lanes.
  let density = exp(-max(p.y,0.)*.63)*exp(-.26*dot(p.xz,p.xz));
  let transmission = exp(-1.9*density);
  return Sprite(project(p+offset,camera),corner,vec2f(transmission,particle.point.w),velocity);
}
struct ParticlePixel {
  @location(0) color: vec4f,
  @location(1) motion: vec4f,
}
@fragment fn illuminate(f: Sprite) -> ParticlePixel {
  let r2 = dot(f.corner,f.corner);
  if r2 >= 1. { discard; }
  let normal = vec3f(f.corner,sqrt(1.-r2));
  let diffuse = max(0.,dot(normal,normalize(vec3f(-.55,.65,.53))));
  let rim = pow(1.-normal.z,2.)*(.55+.45*normal.y);
  let warm = vec3f(1.4,.55,.17);
  let cool = vec3f(.26,.63,1.35);
  let tint = select(warm,cool,field.mode==1u);
  let alpha = (1.-r2)*(1.-r2)*f.light.y;
  let light = tint*(.26+.58*diffuse+1.55*rim)*f.light.x*field.intensity;
  return ParticlePixel(vec4f(light,alpha*.52),vec4f(f.velocity,1./max(.001,f.position.w),alpha*.52));
}
