import Foundation
import Metal
import MetalPerformanceShaders
import simd

// Path-traces the brain from claymethod's website on Metal and writes raw RGBA frames to standard output.
// The site's faceted shell becomes obsidian shards that float apart, then lock on around its smooth metal core
// when the veins land. Colour is premultiplied and carries the bloom. Alpha is coverage.
// usage: brain SHELL.glb CORE.glb WIDTH HEIGHT FRAMES HOME SAMPLES [FIRST [COUNT]]

let arg = CommandLine.arguments
guard arg.count >= 8 else { FileHandle.standardError.write("usage: brain SHELL.glb CORE.glb WIDTH HEIGHT FRAMES HOME SAMPLES [FIRST [COUNT]]\n".data(using: .utf8)!); exit(2) }
let width = Int(arg[3])!, height = Int(arg[4])!, frames = Int(arg[5])!
let home = Float(arg[6])!, samples = Int(arg[7])!
let first = arg.count > 8 ? Int(arg[8])! : 0
let last = arg.count > 9 ? min(frames, first + Int(arg[9])!) : frames
let shutters = 12

func fail(_ text: String) -> Never { FileHandle.standardError.write("brain: \(text)\n".data(using: .utf8)!); exit(1) }

struct Mesh { var points: [SIMD3<Float>]; var faces: [SIMD3<Int>] }

// Reads the first primitive of a binary glTF.
func load(_ path: String) -> Mesh {
    guard let data = FileManager.default.contents(atPath: path) else { fail("cannot read \(path)") }
    func u32(_ at: Int) -> Int { Int(data.subdata(in: at..<at + 4).withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }) }
    guard u32(0) == 0x46546C67 else { fail("\(path) is not a binary glTF") }
    let jsonLength = u32(12)
    let root = try! JSONSerialization.jsonObject(with: data.subdata(in: 20..<20 + jsonLength)) as! [String: Any]
    let base = 20 + jsonLength + 8
    let accessors = root["accessors"] as! [[String: Any]], views = root["bufferViews"] as! [[String: Any]]
    let primitive = ((root["meshes"] as! [[String: Any]])[0]["primitives"] as! [[String: Any]])[0]
    func bytes(_ index: Int) -> (Data, Int, Int) {
        let a = accessors[index], v = views[a["bufferView"] as! Int]
        let start = base + (v["byteOffset"] as? Int ?? 0) + (a["byteOffset"] as? Int ?? 0)
        let end = base + (v["byteOffset"] as? Int ?? 0) + (v["byteLength"] as! Int)
        return (data.subdata(in: start..<end), a["count"] as! Int, a["componentType"] as! Int)
    }
    let (p, n, _) = bytes((primitive["attributes"] as! [String: Int])["POSITION"]!)
    let points = p.withUnsafeBytes { raw in (0..<n).map { i in
        SIMD3<Float>(raw.loadUnaligned(fromByteOffset: i * 12, as: Float.self), raw.loadUnaligned(fromByteOffset: i * 12 + 4, as: Float.self), raw.loadUnaligned(fromByteOffset: i * 12 + 8, as: Float.self))
    } }
    let (q, m, kind) = bytes(primitive["indices"] as! Int)
    let order = q.withUnsafeBytes { raw in (0..<m).map { i in
        kind == 5125 ? Int(raw.loadUnaligned(fromByteOffset: i * 4, as: UInt32.self)) : Int(raw.loadUnaligned(fromByteOffset: i * 2, as: UInt16.self))
    } }
    return Mesh(points: points, faces: stride(from: 0, to: m, by: 3).map { SIMD3(order[$0], order[$0 + 1], order[$0 + 2]) })
}

func smooth(_ mesh: Mesh) -> [SIMD3<Float>] {
    // Vertices are split at texture seams, so normals are summed by position.
    var sums: [SIMD3<Int32>: SIMD3<Float>] = [:]
    func key(_ p: SIMD3<Float>) -> SIMD3<Int32> { SIMD3(Int32((p.x * 8192).rounded()), Int32((p.y * 8192).rounded()), Int32((p.z * 8192).rounded())) }
    for f in mesh.faces {
        let a = mesh.points[f.x], b = mesh.points[f.y], c = mesh.points[f.z]
        let n = cross(b - a, c - a)
        for i in [f.x, f.y, f.z] { sums[key(mesh.points[i]), default: .zero] += n }
    }
    return mesh.points.map { p in
        let n = sums[key(p)] ?? p
        return length(n) > 1e-12 ? normalize(n) : normalize(p)
    }
}

let shell = load(arg[1]), core = load(arg[2])
let shellNormals = smooth(shell), coreNormals = smooth(core)

struct Vertex { var p: SIMD4<Float>; var n: SIMD4<Float>; var home: SIMD4<Float> }
struct Face { var n: SIMD4<Float>; var info: SIMD4<Float> }
struct Frame {
    var turn: SIMD4<Float>      // cos, sin of the yaw, seconds, awake
    var size: SIMD4<Float>      // width, height, samples a pass, pass
    var lens: SIMD4<Float>
    var entry: SIMD4<Float>
}

func hash(_ n: Float) -> Float { let x = sin(n * 127.1 + 0.7) * 43758.547; return x - x.rounded(.down) }
func step(_ a: Float, _ b: Float, _ x: Float) -> Float { let u = min(max((x - a) / (b - a), 0), 1); return u * u * (3 - 2 * u) }
func spin(_ v: SIMD3<Float>, _ axis: SIMD3<Float>, _ angle: Float) -> SIMD3<Float> {
    v * cos(angle) + cross(axis, v) * sin(angle) + axis * dot(axis, v) * (1 - cos(angle))
}
// The site turns at 0.14 radians a second. The film has seven seconds, so it turns a little faster.
func yaw(_ t: Float) -> Float { 1.62 - 0.17 * (t - home) }
func turned(_ p: SIMD3<Float>, _ a: Float) -> SIMD3<Float> { SIMD3(p.x * cos(a) + p.z * sin(a), p.y, -p.x * sin(a) + p.z * cos(a)) }
// The site's rotateY of a quarter turn, so the forehead faces right.
func site(_ p: SIMD3<Float>) -> SIMD3<Float> { SIMD3(p.z, p.y, -p.x) }

let shellHome = shell.points.map(site), coreHome = core.points.map(site)
let shellSide = shellNormals.map(site), coreSide = coreNormals.map(site)

// Where the veins enter, in the brain's own space.
let entry = turned(SIMD3(-0.98, 0.02, 0.2), -yaw(home))

func build(_ t: Float) -> ([Vertex], [Face]) {
    var vertices: [Vertex] = [], faces: [Face] = []
    vertices.reserveCapacity(shell.faces.count * 24 + core.faces.count * 3)
    faces.reserveCapacity(shell.faces.count * 8 + core.faces.count)
    for f in core.faces {
        for i in [f.x, f.y, f.z] { vertices.append(Vertex(p: SIMD4(coreHome[i] * 0.965, 1), n: SIMD4(coreSide[i], 0), home: SIMD4(coreHome[i], 0))) }
        let n = cross(coreHome[f.y] - coreHome[f.x], coreHome[f.z] - coreHome[f.x])
        faces.append(Face(n: SIMD4(length(n) > 0 ? normalize(n) : SIMD3(0, 1, 0), 0), info: SIMD4(2, 0, 0, 0)))
    }
    for (k, f) in shell.faces.enumerated() {
        let a = shellHome[f.x], b = shellHome[f.y], c = shellHome[f.z]
        var n = cross(b - a, c - a)
        if length(n) < 1e-9 { continue }
        n = normalize(n)
        let middle = (a + b + c) / 3
        let r = hash(Float(k)), r2 = hash(Float(k) + 4096.5), r3 = hash(Float(k) + 9001.25)
        // Shards nearest the veins land first.
        let far = min(distance(middle, entry) / 2.1, 1)
        let start = home - 0.12 + 0.62 * far + 0.08 * r
        let u = min(max((t - start) / 0.34, 0), 1)
        let landed = 1 - pow(1 - u, 3)
        let loose = 1 - landed
        let reach = 0.10 + 0.50 * pow(r, 1.8) + 0.03 * sin(t * (0.9 + r2) + r3 * 6.28)
        // As on the site, loose shards part across the picture plane, so the core stays in view.
        let seen = turned(middle, yaw(t)), spread = max(length(SIMD2(seen.x, seen.y)), 0.02)
        let ring = seen.z > -0.1 ? max(0, 1.02 - spread) * (0.80 + 0.2 * r2) : 0
        let part = turned(SIMD3(seen.x, seen.y * 0.86, 0) / spread, -yaw(t)) * (ring + reach)
        // Each heartbeat lifts the shell slightly as it passes.
        let wave = t > home ? exp(-pow((fract((t - home) / 0.8) * 2.6 - far * 2.1) * 3.4, 2)) * step(home + 0.9, home + 1.2, t) : 0
        let away = part * loose + normalize(middle) * 0.022 * wave
        let aside = normalize(cross(normalize(middle), SIMD3(r2 - 0.5, r3 - 0.5, r - 0.5) + 0.001)) * loose * 0.16 * (r2 + 0.3)
        let axis = normalize(SIMD3(r - 0.5, r2 - 0.5, r3 - 0.5) + 0.001)
        let angle = loose * ((r2 - 0.5) * 3.2 + 0.5 * t * (r3 - 0.5))
        let flash = t >= start + 0.2 ? exp(-(t - start - 0.2) * 7) : 0
        func out(_ p: SIMD3<Float>) -> SIMD3<Float> { middle + spin(middle + (p - middle) * 0.945 - middle, axis, angle) + away + aside }
        let thick = n * 0.03
        let top = [out(a), out(b), out(c)], low = [out(a - thick), out(b - thick), out(c - thick)]
        let sides = [f.x, f.y, f.z].map { spin(shellSide[$0], axis, angle) }
        let at = [a, b, c]
        let flat = spin(n, axis, angle)
        func add(_ p: [SIMD3<Float>], _ s: [SIMD3<Float>], _ h: [SIMD3<Float>], _ n: SIMD3<Float>, _ kind: Float) {
            for i in 0..<3 { vertices.append(Vertex(p: SIMD4(p[i], 1), n: SIMD4(s[i], 0), home: SIMD4(h[i], 0))) }
            faces.append(Face(n: SIMD4(n, 0), info: SIMD4(kind, flash, loose, r)))
        }
        add(top, sides, at, flat, 0)
        add([low[2], low[1], low[0]], [-flat, -flat, -flat], [at[2], at[1], at[0]], -flat, 1)
        for i in 0..<3 {
            let j = (i + 1) % 3
            let edge = cross(low[i] - top[i], top[j] - top[i])
            let m = length(edge) > 0 ? normalize(edge) : flat
            add([top[i], low[i], low[j]], [m, m, m], [at[i], at[i], at[j]], m, 1)
            add([top[i], low[j], top[j]], [m, m, m], [at[i], at[j], at[j]], m, 1)
        }
    }
    return (vertices, faces)
}
func fract(_ x: Float) -> Float { x - x.rounded(.down) }

let shader = """
#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;

struct Vertex { float4 p, n, home; };
struct Face { float4 n, info; };
struct Frame { float4 turn, size, lens, entry; };

static uint pcg(thread uint& s) { s = s*747796405u+2891336453u; uint w=((s>>((s>>28u)+4u))^s)*277803737u; return (w>>22u)^w; }
static float rnd(thread uint& s) { return float(pcg(s)>>8)/16777216.; }
static float h31(float3 p) { p=fract(p*.1031); p+=dot(p,p.zyx+31.32); return fract((p.x+p.y)*p.z); }
static float vn(float3 p) {
  float3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+float3(1,0,0)),f.x),mix(h31(i+float3(0,1,0)),h31(i+float3(1,1,0)),f.x),f.y),
             mix(mix(h31(i+float3(0,0,1)),h31(i+float3(1,0,1)),f.x),mix(h31(i+float3(0,1,1)),h31(i+float3(1,1,1)),f.x),f.y),f.z);
}
static float3 onb(float3 n, float3 v) {
  float s=n.z>=0.?1.:-1.; float a=-1./(s+n.z), b=n.x*n.y*a;
  return v.x*float3(1.+s*n.x*n.x*a,s*b,-s*n.x)+v.y*float3(b,s+n.y*n.y*a,-n.y)+v.z*n;
}
constant float3 CRIMSON=float3(1.,.020,.034);
constant float3 AMBER=float3(1.,.34,.055);

// Heat of the network at a point of the resting brain: thin branching lines that fire outward from the entry.
static float2 fire(float3 p, constant Frame& f) {
  float t=f.turn.z, since=f.turn.w;
  float d=distance(p,f.entry.xyz)/2.1;
  float awake=since<0.?0.:smoothstep(d-.10,d+.16,since/1.05);
  float front=since<0.?0.:exp(-pow((d-since/1.05)*7.,2.));
  float3 q=p*3.1+2.*(float3(vn(p*2.3),vn(p*2.3+7.7),vn(p*2.3+13.1))-.5);
  float a=1.-abs(vn(q)*2.-1.), b=1.-abs(vn(q*2.3+5.)*2.-1.);
  float line=pow(a,14.)+.55*pow(b,12.);
  float beat=since<0.?0.:fract(since/.8)*1.5;
  float pulse=exp(-pow((d-beat+.1)*5.,2.))*smoothstep(.8,1.2,since);
  float idle=.035+.02*sin(t*2.+d*9.);
  float heat=line*(idle*2.+awake*(.85+3.4*pulse)+4.5*front)+awake*(.02+.10*pulse)+.22*front+idle*.2;
  return float2(heat,awake);
}
static float3 glow(float heat) { return CRIMSON*heat+AMBER*.34*max(heat-1.3,0.)+float3(1.,.75,.5)*.10*max(heat-3.5,0.); }

static float card(float3 d, float3 c, float2 wide, float soft) {
  float3 u=normalize(cross(float3(0,1,.01),c)), v=cross(c,u);
  float z=dot(d,c); if(z<=0.) return 0.;
  float2 q=abs(float2(dot(d,u),dot(d,v))/z)-wide;
  return smoothstep(soft,-soft,max(q.x,q.y));
}
// The studio: one cool strip above, crimson from the veins' side, amber low behind.
static float3 studio(float3 d, float awake) {
  float3 c=float3(.012,.008,.011)+float3(.03,.012,.016)*max(d.y,0.);
  c+=float3(1.,.93,.90)*4.4*card(d,normalize(float3(.30,.86,.42)),float2(.62,.16),.05);
  c+=float3(1.,.90,.86)*1.5*card(d,normalize(float3(.75,.22,.62)),float2(.10,.50),.05);
  c+=float3(1.,.05,.07)*(1.5+.4*awake)*card(d,normalize(float3(-.94,.12,.18)),float2(.34,.80),.12);
  c+=float3(1.,.30,.08)*(.8+.35*awake)*card(d,normalize(float3(.86,-.10,-.50)),float2(.30,.70),.12);
  return c;
}

kernel void trace(texture2d<float,access::read_write> sum [[texture(0)]],
                  primitive_acceleration_structure world [[buffer(0)]],
                  device const Vertex* verts [[buffer(1)]], device const Face* faces [[buffer(2)]],
                  constant Frame& f [[buffer(3)]], uint2 id [[thread_position_in_grid]]) {
  uint seed=id.x+id.y*7919u+uint(f.size.w)*104729u+uint(f.turn.z*3000.)*15485863u; pcg(seed); pcg(seed);
  float c=f.turn.x, s=f.turn.y;
  auto into=[&](float3 v){ return float3(v.x*c-v.z*s,v.y,v.x*s+v.z*c); };
  auto outof=[&](float3 v){ return float3(v.x*c+v.z*s,v.y,-v.x*s+v.z*c); };
  intersector<triangle_data> hitter; hitter.assume_geometry_type(geometry_type::triangle);
  float4 total=0.;
  float awakeAll=f.turn.w<0.?0.:smoothstep(0.,1.,f.turn.w);
  for(int k=0;k<int(f.size.z);k++){
    float2 px=(float2(id)+float2(rnd(seed),rnd(seed)))-f.size.xy*.5;
    float3 eye=float3(0.,.34,6.6), look=float3(f.lens.y,f.lens.z,0.);
    float3 fw=normalize(look-eye), rt=normalize(cross(fw,float3(0,1,0))), up=cross(rt,fw);
    float3 dir=normalize(fw+(rt*px.x-up*px.y)*f.lens.x);
    // A little depth of field, focused on the near face of the brain.
    float3 focus=eye+dir*5.9/dot(dir,fw);
    float ang=6.2831853*rnd(seed), rad=sqrt(rnd(seed))*.026;
    float3 org=eye+(rt*cos(ang)+up*sin(ang))*rad; dir=normalize(focus-org);
    ray r(into(org),into(dir),.001,100.);
    float3 through=1., light=0.; float cover=0.;
    for(int bounce=0;bounce<4;bounce++){
      auto hit=hitter.intersect(r,world);
      if(hit.type==intersection_type::none){ if(bounce>0) light+=through*min(studio(outof(r.direction),awakeAll),float3(6.)); break; }
      if(bounce==0) cover=1.;
      device const Face& face=faces[hit.primitive_id];
      device const Vertex* v=verts+hit.primitive_id*3;
      float2 b=hit.triangle_barycentric_coord; float3 w=float3(1.-b.x-b.y,b.x,b.y);
      float3 at=r.origin+r.direction*hit.distance;
      float3 rest=v[0].home.xyz*w.x+v[1].home.xyz*w.y+v[2].home.xyz*w.z;
      float3 round=normalize(v[0].n.xyz*w.x+v[1].n.xyz*w.y+v[2].n.xyz*w.z);
      float3 flat=face.n.xyz; if(dot(flat,r.direction)>0.) flat=-flat;
      if(dot(round,flat)<0.) round=-round;
      bool inner=face.info.x>1.5;
      float3 n=inner?normalize(mix(flat,round,.72)):flat;
      if(dot(n,-r.direction)<.02) n=normalize(n-r.direction*(.03+dot(n,r.direction)));
      float2 heat=fire(rest,f);
      float facing=saturate(dot(round,-r.direction));
      float3 f0; float rough;
      if(inner){
        light+=through*glow(heat.x)*(bounce==0?1.:.8);
        f0=float3(.20,.085,.075); rough=.30;
      } else {
        f0=face.info.x<.5?float3(.15,.128,.135):float3(.09,.065,.07); rough=.13+.12*face.info.w;
        // X-ray rim: what the silhouette carries once the work has arrived.
        float rim=pow(1.-facing,4.);
        if(bounce==0) light+=through*(CRIMSON*rim*(.07+.52*heat.y)+AMBER*.20*pow(rim,2.4)*heat.y);
        float seam=face.info.x<.5?exp(-min(w.x,min(w.y,w.z))*26.):.6;
        float beat=saturate(heat.x*.45);
        light+=through*((CRIMSON*1.1+AMBER*.30)*face.info.y*(.05+1.5*seam)+CRIMSON*seam*heat.y*(.05+1.0*beat));
        // Obsidian is glass: some of the network shows through the shard.
        if(bounce==0 && face.info.x<.5) light+=through*glow(heat.x)*(.10+.10*heat.y)*(1.-face.info.z)*pow(facing,1.3);
      }
      float a=rough*rough; float u1=rnd(seed), u2=rnd(seed);
      float ct=sqrt((1.-u1)/(1.+(a*a-1.)*u1)), st=sqrt(max(0.,1.-ct*ct));
      float3 h=onb(n,float3(st*cos(6.2831853*u2),st*sin(6.2831853*u2),ct));
      float3 o=reflect(r.direction,h);
      if(dot(o,flat)<=0.) { o=reflect(r.direction,flat); }
      float vh=saturate(dot(-r.direction,h));
      through*=f0+(1.-f0)*pow(1.-vh,5.)*(1.-rough*.6);
      if(max3(through.x,through.y,through.z)<.004) break;
      r=ray(at+flat*.0006,normalize(o),.0005,100.);
    }
    total+=float4(min(light,float3(9.)),cover);
  }
  float4 before=f.size.w<.5?float4(0.):sum.read(id);
  sum.write(before+total,id);
}

// Adds the bloom, tone-maps, and fades what drifts off the edge of the frame.
kernel void develop(texture2d<float,access::read> sum [[texture(0)]], texture2d<float,access::read> near [[texture(1)]],
                    texture2d<float,access::read> wide [[texture(2)]], device uchar4* out [[buffer(0)]],
                    constant float4& k [[buffer(1)]], uint2 id [[thread_position_in_grid]]) {
  float4 c=sum.read(id)/k.x;
  float3 halo=max(near.read(id).rgb/k.x-.02,0.)*.12+max(wide.read(id).rgb/k.x-.01,0.)*.22;
  float3 x=c.rgb*1.15+halo;
  float peak=max3(x.x,x.y,x.z);
  // Hue-keeping shoulder that lets the hottest lines run toward white.
  float3 y=x*(1.-exp(-peak))/max(peak,1e-5);
  y=mix(y,float3(1.-exp(-peak*.8)),.20*smoothstep(2.,8.,peak));
  y=pow(max(y,0.),1./2.2);
  float2 e=min(float2(id),k.yz-1.-float2(id));
  float edge=smoothstep(0.,90.,min(e.x,e.y));
  out[id.x+id.y*uint(k.y)]=uchar4(float4(saturate(y)*edge,c.a*edge)*255.+.5);
}
"""

guard let gpu = MTLCreateSystemDefaultDevice(), gpu.supportsRaytracing, let queue = gpu.makeCommandQueue() else { fail("Metal ray tracing is not available") }
let library: MTLLibrary
do { library = try gpu.makeLibrary(source: shader, options: nil) } catch { fail("\(error)") }
let trace = try! gpu.makeComputePipelineState(function: library.makeFunction(name: "trace")!)
let develop = try! gpu.makeComputePipelineState(function: library.makeFunction(name: "develop")!)

func texture() -> MTLTexture {
    let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba32Float, width: width, height: height, mipmapped: false)
    d.usage = [.shaderRead, .shaderWrite]; d.storageMode = .private
    return gpu.makeTexture(descriptor: d)!
}
let sum = texture(), near = texture(), wide = texture()
let blurNear = MPSImageGaussianBlur(device: gpu, sigma: 7), blurWide = MPSImageGaussianBlur(device: gpu, sigma: 34)
let pixels = gpu.makeBuffer(length: width * height * 4, options: .storageModeShared)!
let groups = MTLSize(width: 8, height: 8, depth: 1), grid = MTLSize(width: width, height: height, depth: 1)

for frame in first..<last {
    autoreleasepool {
        let commands = queue.makeCommandBuffer()!
        // Twelve moments across a half-open shutter blur whatever is moving.
        for shot in 0..<shutters {
            let t = (Float(frame) + 0.5 * Float(shot) / Float(shutters)) / 30
            let (vertices, faces) = build(t)
            let points = gpu.makeBuffer(bytes: vertices, length: vertices.count * MemoryLayout<Vertex>.stride)!
            let sides = gpu.makeBuffer(bytes: faces, length: faces.count * MemoryLayout<Face>.stride)!
            let shape = MTLAccelerationStructureTriangleGeometryDescriptor()
            shape.vertexBuffer = points; shape.vertexStride = MemoryLayout<Vertex>.stride; shape.vertexFormat = .float3
            shape.triangleCount = faces.count; shape.opaque = true
            let plan = MTLPrimitiveAccelerationStructureDescriptor(); plan.geometryDescriptors = [shape]
            let size = gpu.accelerationStructureSizes(descriptor: plan)
            let world = gpu.makeAccelerationStructure(size: size.accelerationStructureSize)!
            let scratch = gpu.makeBuffer(length: size.buildScratchBufferSize, options: .storageModePrivate)!
            let builder = commands.makeAccelerationStructureCommandEncoder()!
            builder.build(accelerationStructure: world, descriptor: plan, scratchBuffer: scratch, scratchBufferOffset: 0)
            builder.endEncoding()
            // Pixel scale: the brain's two-unit length spans about 860 pixels at the focus.
            var setup = Frame(turn: SIMD4(cos(yaw(t)), sin(yaw(t)), t, t - home),
                              size: SIMD4(Float(width), Float(height), Float(samples / shutters), Float(shot)),
                              lens: SIMD4(1 / (430 * 6.6), 0, -0.02, 0), entry: SIMD4(entry, 0))
            let e = commands.makeComputeCommandEncoder()!
            e.setComputePipelineState(trace)
            e.setTexture(sum, index: 0)
            e.setAccelerationStructure(world, bufferIndex: 0)
            e.setBuffer(points, offset: 0, index: 1); e.setBuffer(sides, offset: 0, index: 2)
            e.setBytes(&setup, length: MemoryLayout<Frame>.stride, index: 3)
            e.dispatchThreads(grid, threadsPerThreadgroup: groups)
            e.endEncoding()
        }
        blurNear.encode(commandBuffer: commands, sourceTexture: sum, destinationTexture: near)
        blurWide.encode(commandBuffer: commands, sourceTexture: sum, destinationTexture: wide)
        var k = SIMD4<Float>(Float(samples / shutters * shutters), Float(width), Float(height), 0)
        let e = commands.makeComputeCommandEncoder()!
        e.setComputePipelineState(develop)
        e.setTexture(sum, index: 0); e.setTexture(near, index: 1); e.setTexture(wide, index: 2)
        e.setBuffer(pixels, offset: 0, index: 0); e.setBytes(&k, length: 16, index: 1)
        e.dispatchThreads(grid, threadsPerThreadgroup: groups)
        e.endEncoding()
        commands.commit(); commands.waitUntilCompleted()
        if let error = commands.error { fail("\(error)") }
        FileHandle.standardOutput.write(Data(bytesNoCopy: pixels.contents(), count: width * height * 4, deallocator: .none))
    }
}
