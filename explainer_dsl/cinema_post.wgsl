// Fullscreen film passes over linear light, eye depth and screen-space velocity.
struct Settings {
  lens: vec4f,    // motion amount, focal distance, aperture radius, anamorphic ratio
  film: vec4f,    // threshold, bloom, halation, grain
  sample: vec4f,  // exposure weight, focal scale, tap rotation, unused
  frame: u32,
}
@group(0) @binding(0) var<uniform> settings: Settings;
@group(0) @binding(1) var color: texture_2d<f32>;
@group(0) @binding(2) var motion: texture_2d<f32>;
@group(0) @binding(3) var linearSampler: sampler;
@group(0) @binding(4) var bloom: texture_2d<f32>;

struct Screen {
  @builtin(position) position: vec4f,
  @location(0) uv: vec2f,
}
@vertex fn fullscreen(@builtin(vertex_index) i: u32) -> Screen {
  let uv = vec2f(f32((i << 1u) & 2u),f32(i & 2u));
  return Screen(vec4f(uv*vec2f(2,-2)+vec2f(-1,1),0,1),uv);
}
// Metal's implicit rgba16float resolve can round identical samples differently
// between seeks. Average both attachments in f32 before the single f16 store.
@group(0) @binding(5) var sceneSamples: texture_multisampled_2d<f32>;
@group(0) @binding(6) var motionSamples: texture_multisampled_2d<f32>;
struct Resolved {
  @location(0) scene: vec4f,
  @location(1) motion: vec4f,
}
fn average4(source: texture_multisampled_2d<f32>, p: vec2i) -> vec4f {
  let a = textureLoad(source,p,0) + textureLoad(source,p,1);
  let b = textureLoad(source,p,2) + textureLoad(source,p,3);
  return (a + b)*.25;
}
@fragment fn resolveSamples(f: Screen) -> Resolved {
  let p = vec2i(f.position.xy);
  return Resolved(average4(sceneSamples,p),average4(motionSamples,p));
}
fn at(uv: vec2f) -> vec3f {
  return textureSampleLevel(color,linearSampler,uv,0).rgb;
}
fn metadata(uv: vec2f) -> vec3f {
  let dims = vec2i(textureDimensions(motion));
  return textureLoad(motion,clamp(vec2i(uv*vec2f(dims)),vec2i(0),dims-1),0).xyz;
}
fn hash(value: u32) -> f32 {
  var h = value;
  h = (h ^ (h >> 16u))*0x7feb352du;
  h = (h ^ (h >> 15u))*0x846ca68bu;
  return f32((h ^ (h >> 16u)) >> 8u)/16777216.;
}
fn pixel_seed(p: vec2f) -> u32 {
  return u32(p.x)+u32(p.y)*0x9e3779b9u+settings.frame*0x85ebca6bu;
}
@fragment fn blur(f: Screen) -> @location(0) vec4f {
  let origin = metadata(f.uv);
  let velocity = origin.xy*settings.lens.x;
  let span = velocity*min(1.,.055/max(length(velocity),1.e-6));
  if length(span*vec2f(textureDimensions(color))) < .7 { return vec4f(at(f.uv),1); }
  var sum = at(f.uv);
  var weight = 1.;
  let jitter = hash(pixel_seed(f.position.xy));
  for (var i = 0; i < 10; i++) {
    let uv = f.uv + span*((f32(i)+jitter)/10.-.5);
    let tap = metadata(uv);
    let dz = abs(tap.z-origin.z);
    let dv = length(tap.xy-origin.xy);
    // Separate moving surfaces from the camera's background flow.
    let w = (1.-smoothstep(.06,.27,dz/max(origin.z,1.)))
          * (1.-smoothstep(.002,.019,dv));
    sum += at(uv)*w;
    weight += w;
  }
  return vec4f(sum/weight,1);
}
fn coc(z: f32) -> f32 {
  return min(.055,settings.lens.z*settings.sample.y*abs(1./max(.1,z)-1./settings.lens.y));
}
@fragment fn defocus(f: Screen) -> @location(0) vec4f {
  let z = metadata(f.uv).z;
  let radius = coc(z);
  let dims = vec2f(textureDimensions(color));
  let stretch = vec2f(dims.y/dims.x*settings.lens.w,1);
  // Maintain a small gather footprint near the focus plane for foreground spill.
  let kernel = max(radius,2./dims.y);
  var sum = at(f.uv);
  var weight = 1.;
  for (var i = 0; i < 20; i++) {
    let a = f32(i)*2.39996323+settings.sample.z;
    let r = sqrt((f32(i)+.5)/20.)*kernel;
    let uv = f.uv+vec2f(cos(a),sin(a))*r*stretch;
    let tapDepth = metadata(uv).z;
    let tapRadius = coc(tapDepth);
    let reach = select(min(tapRadius,radius),tapRadius,tapDepth < z-.22);
    let w = smoothstep(0.,max(r,.00001),reach);
    sum += at(uv)*w;
    weight += w;
  }
  return vec4f(sum/weight,1);
}
@fragment fn accumulate(f: Screen) -> @location(0) vec4f {
  return vec4f(at(f.uv)*settings.sample.x,settings.sample.x);
}
fn reduce(uv: vec2f) -> vec3f {
  // A normalized tent avoids losing small highlights as the raster shrinks.
  let px = 1./vec2f(textureDimensions(color));
  var sum = vec3f(0);
  for (var y = -1; y <= 1; y++) {
    for (var x = -1; x <= 1; x++) {
      sum += at(uv+vec2f(f32(x),f32(y))*px)*f32((2-abs(x))*(2-abs(y)));
    }
  }
  return sum/16.;
}
@fragment fn prefilter(f: Screen) -> @location(0) vec4f {
  // Extract each tap before averaging, so a bright subpixel source survives.
  let px = .5/vec2f(textureDimensions(color));
  var bright = vec3f(0);
  for (var y = -1; y <= 1; y += 2) {
    for (var x = -1; x <= 1; x += 2) {
      let rgb = at(f.uv+vec2f(f32(x),f32(y))*px);
      let peak = max(rgb.r,max(rgb.g,rgb.b));
      bright += rgb*smoothstep(settings.film.x,settings.film.x+.32,peak);
    }
  }
  return vec4f(bright*.25,1);
}
@fragment fn downsample(f: Screen) -> @location(0) vec4f {
  return vec4f(reduce(f.uv),1);
}
@fragment fn upsample(f: Screen) -> @location(0) vec4f {
  return vec4f(reduce(f.uv)*.62,0);
}
fn display(rgb: vec3f) -> vec3f {
  let linear = max(rgb,vec3f(0));
  return select(linear*12.92,1.055*pow(linear,vec3f(1./2.4))-.055,linear>vec3f(.0031308));
}
@fragment fn transfer(f: Screen) -> @location(0) vec4f {
  return vec4f(display(at(f.uv)),1);
}
@fragment fn finish(f: Screen) -> @location(0) vec4f {
  var light = at(f.uv);
  if settings.film.y > 0. || settings.film.z > 0. {
    let halo = textureSampleLevel(bloom,linearSampler,f.uv,0).rgb;
    light += halo*settings.film.y;
    light += dot(halo,vec3f(.36,.48,.16))*vec3f(.56,.105,.025)*settings.film.z;
  }
  // ACES fitted curve followed by sRGB transfer and per-frame triangular grain.
  let mapped = clamp((light*(2.51*light+.03))/(light*(2.43*light+.59)+.14),vec3f(0),vec3f(1));
  let ink = display(mapped);
  let seed = pixel_seed(f.position.xy);
  let grain = (hash(seed)+hash(seed ^ 0x68bc21ebu)-1.)*settings.film.w;
  let luma = dot(ink,vec3f(.2126,.7152,.0722));
  return vec4f(clamp(ink+grain*(1.-.78*luma),vec3f(1./255.),vec3f(1)),1);
}
