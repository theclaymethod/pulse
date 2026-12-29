// One editable clock. All other scene data is specialized by Pulse.
struct Clock { @size(16) u_time: f32 }
struct Particle { xyzw: vec4f, ink: vec4f }
@group(0) @binding(0) var<uniform> frame: Clock;
@group(0) @binding(1) var<storage, read_write> generated: array<Particle>;
@group(0) @binding(2) var<storage, read> points: array<Particle>;
@group(0) @binding(3) var atlas: texture_2d<f32>;
@group(0) @binding(4) var filtering: sampler;
@group(0) @binding(5) var scene: texture_2d<f32>;
const size = vec2f($width, $height);
const tau = 6.28318530718;

fn spring(t: f32, stiffness: f32, damping: f32) -> f32 {
    let h = damping * 0.5;
    let disc = stiffness - h*h;
    let w = sqrt(abs(disc));
    if t <= 0.0 { return 0.0; }
    if abs(disc) < 0.00001 { return 1.0 - (1.0 + h*t) * exp(-h*t); }
    if disc > 0.0 { return 1.0 - exp(-h*t) * (cos(w*t) + h/w * sin(w*t)); }
    let slow = -stiffness / (h+w);
    let fast = -h-w;
    return 1.0 + (fast*exp(slow*t) - slow*exp(fast*t)) / (2.0*w);
}

fn rotate(p: vec2f, a: f32) -> vec2f {
    return vec2f(p.x*cos(a) - p.y*sin(a), p.x*sin(a) + p.y*cos(a));
}

fn hash(x: u32) -> f32 {
    var n = x * 747796405u + 2891336453u;
    n = ((n >> ((n >> 28u) + 4u)) ^ n) * 277803737u;
    return f32((n >> 22u) ^ n) / 4294967296.0;
}

fn quad(i: u32) -> vec2f {
    return array<vec2f,6>(vec2f(0,0), vec2f(1,0), vec2f(0,1),
                          vec2f(0,1), vec2f(1,0), vec2f(1,1))[i];
}

fn clip(p: vec2f) -> vec4f {
    return vec4f((p/size * 2.0 - 1.0) * vec2f(1,-1), 0, 1);
}

@vertex fn fullscreen(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1), vec2f(3,-1), vec2f(-1,3))[i], 0, 1);
}

fn circle(p: vec2f) -> f32 { return length(p) - 0.84; }
fn ring(p: vec2f) -> f32 { return abs(length(p) - 0.735) - 0.115; }
fn box(p: vec2f) -> f32 {
    let q = abs(p) - 0.62;
    return length(max(q, vec2f(0))) + min(max(q.x, q.y), 0.0) - 0.12;
}
fn grid(p: vec2f) -> f32 {
    let q = p - clamp(round(p*3.0), vec2f(-2), vec2f(2))/3.0;
    return length(q) - 0.115;
}
fn smooth_union(a: f32, b: f32, k: f32) -> f32 {
    let h = max(k-abs(a-b), 0.0);
    return min(a,b) - h*h / max(0.00001, 4.0*k);
}

// Contour lines trace the changing distance field. The zero set stays luminous.
fn paint(base: vec3f, p: vec2f, d: f32, t: f32, ink: vec3f, r: f32, bands: f32) -> vec3f {
    let aa = 1.0/r;
    if bands == 0.0 { return mix(base, ink, 1.0-smoothstep(-aa,aa,d)); }
    // Metal returns NaN for atan2(0,0), which would print a black pixel at the shape's center.
    let a = select(0.0, atan2(p.y,p.x), any(p != vec2f(0)));
    let phase = bands*d + t*1.8;
    let stripe = 1.0 - smoothstep(0.04, 0.04 + aa*bands, abs(fract(phase+0.5)-0.5));
    let light = 0.5 + 0.5*cos(3.0*a - t*1.4 + d*6.0);
    let tint = mix(ink, ink.zxy, 0.85 * light);
    let beam = exp(-abs(d)*48.0) + 0.45*exp(-abs(d)*10.0);
    let shell = exp(-abs(d)*3.3) * (0.15 + 0.8*stripe);
    let edge = 1.0 - smoothstep(aa, 2.5*aa, abs(d));
    return base + tint*(beam + shell) + vec3f(edge*0.95);
}

@fragment fn backdrop(@builtin(position) pixel: vec4f) -> @location(0) vec4f {
    let time = frame.u_time;
    $geometry
    return vec4f(0,0,0,1);
}

// Closed-form curl of a sum of sinusoidal vector potentials. Each mode's
// velocity is perpendicular to its wave vector, hence divergence-free.
fn curl_noise(p: vec3f, t: f32) -> vec3f {
    let k0 = vec3f(1.7,-2.3,0.8);
    let k1 = vec3f(-2.8,0.9,3.1);
    let k2 = vec3f(4.1,3.4,-1.4);
    return cross(k0,vec3f(0,1,0)) * cos(dot(k0,p)+t)
         + cross(k1,vec3f(1,0,0)) * cos(dot(k1,p)-t*0.81) * 0.7
         + cross(k2,vec3f(0,0,1)) * sin(dot(k2,p)+t*0.57) * 0.4;
}

fn field(id: u32, mode: u32, t: f32, center: vec2f, radius: f32,
         color: vec3f, gain: f32, focus: f32) -> Particle {
    let u = hash(id*5u);
    let v = hash(id*5u+1u);
    let w = hash(id*5u+2u);
    let a = u*tau + 0.27*t;
    let b = v*tau + 0.6*t;
    var pos: vec3f;
    if mode == 0u {
        let q = 3.0*a + t*0.54;
        let rad = 0.81 + 0.28*cos(q) + (0.06 + 0.12*w)*cos(b);
        let knot = vec3f(rad*cos(2.0*a), rad*sin(2.0*a), 0.39*sin(q)+0.18*sin(b));
        pos = knot + 0.068*curl_noise(knot, t*1.3);
        pos += 0.019*curl_noise(pos*2.4, -t*0.53);
        pos += (w*w*w*w)*0.14*curl_noise(pos*1.3+vec3f(v), t);
    } else if mode == 1u {
        pos = vec3f(cos(a),sin(a),0.0) * (0.58+0.5*v);
        pos = vec3f(pos.x, rotate(pos.yz, floor(5.0*w)*0.62+t*0.4));
    } else {
        let theta = a*0.08 + floor(7.0*w)*tau/7.0 + 5.0*v + t/(0.25+v);
        pos = vec3f(rotate(vec2f(0.15+v,0), theta), v - 0.5 + 0.2*sin(b));
    }
    pos = vec3f(pos.x, rotate(pos.yz, 0.55*cos(t*0.81)));
    let xy = rotate(pos.xy, t*0.28) / (1.0-pos.z*0.21);
    let blur = focus * abs(pos.z-0.17) * 4.2;
    let spark = pow(hash(id*5u+3u), 28.0);
    let width = 1.05+1.1*w + spark*2.6;
    let hue = smoothstep(-0.3, 0.66, pos.z + 0.28*sin(3.0*a));
    let tint = mix(color.zxy, color, hue) + vec3f(spark*0.6);
    let energy = gain*(0.17+0.34*hue+0.6*spark) * pow(width/(width+blur),2.0);
    return Particle(vec4f(center + xy*radius, width + blur, 0), vec4f(tint*energy,1));
}

@compute @workgroup_size(64)
fn particles(@builtin(global_invocation_id) gid: vec3u) {
    let time = frame.u_time;
    let id = gid.x;
    if id >= $count { return; }
    $fields
    generated[id] = Particle(vec4f(0), vec4f(0));
}

struct Sprite {
    @builtin(position) position: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) blur: f32,
}

@vertex fn point_vertex(@builtin(vertex_index) i: u32, @builtin(instance_index) j: u32) -> Sprite {
    let p = points[j];
    let q = quad(i)*2.0 - 1.0;
    return Sprite(clip(p.xyzw.xy + q*p.xyzw.z), q, p.ink, 0.0);
}
@fragment fn point_fragment(in: Sprite) -> @location(0) vec4f {
    return vec4f(in.color.rgb * max(exp(-4.0*dot(in.uv,in.uv))-0.019,0.0),0);
}

@vertex fn text_vertex(@builtin(vertex_index) i: u32, @builtin(instance_index) j: u32) -> Sprite {
    let q = quad(i);
    let time = frame.u_time;
    switch j {
        $letters
        default: {}
    }
    return Sprite(vec4f(0,0,0,1),vec2f(0),vec4f(0),0);
}
@fragment fn text_fragment(in: Sprite) -> @location(0) vec4f {
    let step = vec2f(0,in.blur);
    var mask = textureSampleLevel(atlas,filtering,in.uv,0).r;
    if in.blur > 0.00001 {
        for (var k=1; k<=4; k++) {
            mask += textureSampleLevel(atlas,filtering,in.uv-step*f32(k),0).r;
        }
        mask *= 0.2;
    }
    return vec4f(in.color.rgb,in.color.a*mask);
}

fn sample_scene(uv: vec2f) -> vec3f { return textureSampleLevel(scene,filtering,uv,0).rgb; }

@fragment fn finish(@builtin(position) pixel: vec4f) -> @location(0) vec4f {
    let time = frame.u_time;
    var fx = vec4f(0);
    var zoom = 1.0;
    $post
    let p = (pixel.xy / size - 0.5) / zoom;
    let uv = p + 0.5;
    var rgb = sample_scene(uv);
    if fx.y > 0.0 {
        let delta = p * fx.y * 0.018;
        rgb = vec3f(sample_scene(uv+delta).r, rgb.g, sample_scene(uv-delta).b);
    }
    if fx.x > 0.0 {
        var glow = vec3f(0);
        for (var k=0; k<18; k++) {
            let off = rotate(vec2f(2.0+f32(k)*0.86,0), f32(k)*2.39996);
            let tap = sample_scene(uv + off/size);
            glow += tap * smoothstep(0.16,0.8,max(tap.r,max(tap.g,tap.b)));
        }
        rgb += fx.x*glow/12.0;
    }
    let noise = hash(u32(pixel.x) + u32(pixel.y)*u32(size.x) + u32(time*6000.0)) - 0.5;
    rgb *= 1.0 - fx.w * smoothstep(0.04,0.53,dot(p,p));
    return vec4f(rgb+noise*fx.z*0.12,1);
}
