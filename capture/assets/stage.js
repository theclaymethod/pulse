// Deterministic stage: window.seek(t) draws time t and returns a key that changes only when pixels do.
const S = window.scene;
const COLORS = {cobalt: [0.30, 0.52, 1.0], amber: [1.0, 0.68, 0.2], emerald: [0.22, 0.86, 0.6]};
const css = c => `rgb(${(COLORS[c] || [0.8, 0.8, 0.85]).map(v => Math.round(v * 255)).join()})`;
const clamp = v => Math.min(1, Math.max(0, v));
const smooth = v => { v = clamp(v); return v * v * (3 - 2 * v); };
const el = (parent, tag, cls, text) => {
  const node = parent.appendChild(document.createElement(tag));
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const images = [];
const load = (node, url) => { node.src = url; images.push(node.decode()); return node; };
const isWelch = card => card.kind === 'pipeline_flow' || card.kind === 'tensor_cube';

const views = S.cards.map(card => {
  const root = el(document.getElementById('root'), 'section', 'card ' + card.kind);
  const view = {card, root};
  if (card.kind === 'hook') {
    el(root, 'h1', '', card.title);
    view.rule = el(root, 'i');
  } else if (card.kind === 'stamp') {
    el(root, 'h1', '', card.title);
    const list = el(root, 'ul');
    view.items = card.items.map(item => {
      const row = el(list, 'li', item.state === 'LIVE' ? 'live' : '');
      el(row, 'span', '', item.text);
      el(row, 'b', '', item.state);
      return row;
    });
  } else if (card.kind === 'proof') {
    view.img = el(root, 'img');
    if (card.clip) {
      view.frames = Array.from({length: card.clip.count}, (_, i) => `${card.clip.base}/${String(i).padStart(5, '0')}.png`);
      view.frames.forEach(url => load(new Image(), url));
    } else load(view.img, card.image);
    el(root, 'h1', '', card.title);
  } else if (card.kind === 'demo_stage') {
    el(root, 'h1', '', card.title);
    const scale = Math.min(S.w * 0.82 / card.view.w, S.h * 0.70 / card.view.h);
    const w = card.view.w * scale, h = card.view.h * scale, pad = S.w * 0.022;
    const phone = el(root, 'div', 'phone');
    Object.assign(phone.style, {width: `${w + 2 * pad}px`, height: `${h + 2 * pad}px`, left: `${(S.w - w) / 2 - pad}px`,
      top: `${S.h * 0.95 - h - 2 * pad}px`, borderRadius: card.frame === 'iphone' ? `${w * 0.11}px` : `${pad}px`});
    const screen = el(phone, 'div', 'screen');
    Object.assign(screen.style, {left: `${pad}px`, top: `${pad}px`, width: `${w}px`, height: `${h}px`,
      borderRadius: card.frame === 'iphone' ? `${w * 0.085}px` : '4px'});
    view.shots = card.states.map(url => load(new Image(), url));
    view.img = el(screen, 'img');
    view.ripple = el(screen, 'div', 'ripple');
    view.cursor = el(screen, 'div', 'cursor');
    view.scale = scale;
  } else {
    el(root, 'h1', '', card.title);
    if (card.kind === 'pipeline_flow') {
      view.nodes = card.stages.map((stage, i) => {
        const node = el(root, 'div', 'node', stage.name);
        el(node, 'small', '', stage.note);
        node.style.borderColor = css(stage.color);
        return node;
      });
      el(root, 'p', 'sub', card.subtitle);
    } else {
      view.values = card.cubes.map(cube => {
        const node = el(root, 'div', 'value', cube.value.toLocaleString('en-US'));
        el(node, 'small', '', cube.label);
        node.style.color = css(cube.color);
        return node;
      });
      el(root, 'p', 'sub', card.takeaway);
    }
  }
  return view;
});

const SHADER = `
struct U { size: vec2f, t: f32, mode: f32, yaw: f32, pitch: f32, weight: f32, seed: f32,
           a: vec4f, b: vec4f, colorA: vec4f, colorB: vec4f,
           lens: vec4f, bloom: vec4f };
@group(0) @binding(0) var<uniform> u: U;
struct V { @builtin(position) position: vec4f, @location(0) uv: vec2f, @location(1) color: vec4f,
           @location(2) halo: f32 };

fn hash(n: f32) -> f32 { return fract(sin(n * 12.9898 + u.seed) * 43758.5453); }

@vertex fn vs(@builtin(vertex_index) v: u32, @builtin(instance_index) i: u32) -> V {
  let corner = array<vec2f, 6>(vec2f(-1,-1), vec2f(1,-1), vec2f(-1,1), vec2f(-1,1), vec2f(1,-1), vec2f(1,1))[v];
  let n = f32(i);
  let r = vec3f(hash(n), hash(n + 17.0), hash(n + 41.0));
  var p: vec3f;
  var color: vec4f;
  var radius = 3.2;
  if (u.mode < 0.5) {
    // Data flowing from the first stage into the second.
    let along = fract(r.x + u.t * (0.22 + r.y * 0.16));
    let spread = (0.06 + 0.22 * sin(along * 3.14159)) * sqrt(r.z);
    let angle = hash(n + 7.0) * 6.28318 + u.t * 0.7;
    p = vec3f(spread * cos(angle), mix(u.a.y, u.b.y, along), spread * sin(angle));
    color = mix(u.colorA, u.colorB, smoothstep(0.3, 0.7, along));
  } else {
    // Two cubes whose edge grows with the cube root of each measured value.
    let second = i % 2u == 1u;
    let size = select(u.a.w, u.b.w, second);
    var q = r * 2.0 - 1.0;
    let face = i % 3u;
    if (face == 0u) { q.x = sign(q.x); } else if (face == 1u) { q.y = sign(q.y); } else { q.z = sign(q.z); }
    let s = sin(u.t * 0.5 + 0.6); let c = cos(u.t * 0.5 + 0.6);
    q = vec3f(c * q.x + s * q.z, q.y, -s * q.x + c * q.z);
    p = q * size * smoothstep(0.0, 0.45, u.t);
    color = select(u.colorA, u.colorB, second);
  }
  let sy = sin(u.yaw); let cy = cos(u.yaw); let sp = sin(u.pitch); let cp = cos(u.pitch);
  p = vec3f(cy * p.x + sy * p.z, p.y, -sy * p.x + cy * p.z);
  p = vec3f(p.x, cp * p.y - sp * p.z, sp * p.y + cp * p.z);
  // Orbit each cube in place so its center stays aligned with its DOM label.
  if (u.mode > 0.5) { p += select(u.a.xyz, u.b.xyz, i % 2u == 1u); }
  let depth = u.lens.x + p.z;
  // Scatter each luminous point at its own depth, conserving its integrated energy.
  let coc = min(18., u.size.y * u.lens.z * abs(1./depth - 1./u.lens.y));
  let spot = sqrt(vec2f(radius * radius) + vec2f(u.lens.w * u.lens.w, 1.) * coc * coc);
  let peak = max(color.r, max(color.g, color.b));
  let halo = min(.12, max(0., peak - u.bloom.x) * u.bloom.y * .16);
  let extent = select(1., 3., halo > 0.);
  let aspect = u.size.x / u.size.y;
  var out: V;
  let center = vec2f(p.x / aspect, p.y) * (3.0 / depth);
  out.position = vec4f(center + corner * extent * spot * 2.0 / u.size * (3.0 / depth), 0.0, 1.0);
  out.uv = corner * extent;
  out.halo = halo;
  out.color = vec4f(color.rgb, u.weight * radius * radius / (spot.x * spot.y));
  return out;
}

@fragment fn fs(in: V) -> @location(0) vec4f {
  let d = length(in.uv);
  let glow = smoothstep(1.0, 0.15, d) + in.halo * smoothstep(3., 0., d);
  return vec4f(in.color.rgb * glow * in.color.a * 0.62, glow * in.color.a);
}`;

let gpu;
async function prepareGpu() {
  if (!navigator.gpu) throw Error('WebGPU required: navigator.gpu is unavailable');
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) throw Error('WebGPU required: no adapter');
  const device = await adapter.requestDevice();
  const canvas = document.getElementById('gpu');
  canvas.width = S.w;
  canvas.height = S.h;
  const context = canvas.getContext('webgpu');
  const format = navigator.gpu.getPreferredCanvasFormat();
  context.configure({device, format, alphaMode: 'opaque'});
  const module = device.createShaderModule({code: SHADER});
  const problems = (await module.getCompilationInfo()).messages.filter(m => m.type === 'error');
  if (problems.length) throw Error(problems.map(m => m.message).join('; '));
  const add = {srcFactor: 'one', dstFactor: 'one', operation: 'add'};
  // Subpixel energy in defocused particles vanishes in an 8-bit blend target.
  // Keep the exposure in floating point until all taps have contributed.
  const hdr = device.createTexture({size: [S.w, S.h], format: 'rgba16float',
    usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING}).createView();
  const pipeline = await device.createRenderPipelineAsync({
    layout: 'auto',
    vertex: {module, entryPoint: 'vs'},
    fragment: {module, entryPoint: 'fs', targets: [{format: 'rgba16float', blend: {color: add, alpha: add}}]},
  });
  const display = device.createShaderModule({code: `
    @group(0) @binding(0) var image: texture_2d<f32>;
    @vertex fn cover(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
      let xy = array(vec2f(-1,-1), vec2f(3,-1), vec2f(-1,3));
      return vec4f(xy[i],0,1);
    }
    @fragment fn resolve(@builtin(position) p:vec4f) -> @location(0) vec4f {
      return vec4f(textureLoad(image,vec2i(p.xy),0).rgb,1.);
    }`});
  const resolve = await device.createRenderPipelineAsync({layout:'auto',
    vertex:{module:display,entryPoint:'cover'}, fragment:{module:display,entryPoint:'resolve',targets:[{format}]}});
  const source = device.createBindGroup({layout:resolve.getBindGroupLayout(0),entries:[{binding:0,resource:hdr}]});
  const samples = Array.from({length: Math.max(...S.cards.map(c => shutter(c).count))}, () => {
    const buffer = device.createBuffer({size: 128, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
    return {buffer, group: device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [{binding: 0, resource: {buffer}}]})};
  });
  gpu = {device, context, pipeline, samples, hdr, resolve, source};
}

// Cube and node placement in scene units, shared with the DOM labels.
function layout(card) {
  if (card.kind === 'pipeline_flow') {
    const n = card.stages.length;
    return card.stages.map((_, i) => [0, 0.46 - 1.0 * i / (n - 1), 0]);
  }
  const top = Math.max(1e-9, ...card.cubes.map(c => c.value));
  const aspect = S.w / S.h;
  const n = card.cubes.length;
  const radius = Math.min(0.28 * aspect, 0.39 / n);
  return card.cubes.map((cube, i) => {
    const size = radius * Math.cbrt(cube.value / top);
    // Keep a row for each comparison between the heading and the takeaway.
    return [-0.38 * aspect, 0.62 * (1 - (2 * i + 1) / n), 0, size];
  });
}

function shutter(card) {
  const amount = (card.post ?? S.welch.post)?.blur;
  const angle = S.angle ?? (amount == null ? 180 : Math.min(360, amount * 360));
  const count = angle === 0 ? 1 : S.shutter ?? (amount > 0 ? 4 : 1);
  return {count, duration: angle / (360 * S.fps)};
}

function drawGpu(card, local) {
  const places = layout(card);
  const data = card.kind === 'pipeline_flow' ? card.stages : card.cubes;
  const post = card.post ?? S.welch.post ?? {};
  const [zoom, pan, tilt] = card.dolly ?? S.welch.dolly ?? [1, 0, 0];
  const [near, far, start, end] = post.focus ?? [3, 3, 0, 1];
  const exposure = shutter(card);
  const encoder = gpu.device.createCommandEncoder();
  const pass = encoder.beginRenderPass({colorAttachments: [{view: gpu.hdr,
    clearValue: {r: 0.045, g: 0.052, b: 0.08, a: 1}, loadOp: 'clear', storeOp: 'store'}]});
  pass.setPipeline(gpu.pipeline);
  const count = Math.min(S.welch.count, 200000);
  for (let i = 0; i < exposure.count; i++) {
    const sample = gpu.samples[i];
    const offset = exposure.count === 1 ? 0 : (i + .5) * exposure.duration / exposure.count;
    const t = Math.min(card.seconds, local + offset);
    const u = t / card.seconds, travel = smooth(u);
    const yaw = ((S.welch.yaw + t * 4) * .5 + pan * travel) * Math.PI / 180;
    const pitch = (S.welch.pitch + tilt * travel) * Math.PI / 180;
    const distance = 3 / (1 + (zoom - 1) * travel);
    const focus = near + (far - near) * smooth((u - start) / (end - start));
    const first = [...places[0], 0].slice(0, 4), last = [...places[places.length - 1], 0].slice(0, 4);
    const values = new Float32Array([S.w, S.h, t, card.kind === 'pipeline_flow' ? 0 : 1, yaw, pitch, 1 / exposure.count, S.welch.seed,
      ...first, ...last, ...(COLORS[data[0].color] || [0.7, 0.7, 0.8]), 1, ...(COLORS[data[data.length - 1].color] || [0.7, 0.7, 0.8]), 1,
      distance, Math.max(.1, focus + distance - 3), post.aperture ?? 0, post.stretch ?? 1,
      post.threshold ?? .65, post.bloom ?? 0, 0, 0]);
    gpu.device.queue.writeBuffer(sample.buffer, 0, values);
    pass.setBindGroup(0, sample.group);
    pass.draw(6, count);
  }
  pass.end();
  const display = encoder.beginRenderPass({colorAttachments: [{view: gpu.context.getCurrentTexture().createView(),
    loadOp: 'clear', storeOp: 'store'}]});
  display.setPipeline(gpu.resolve);
  display.setBindGroup(0, gpu.source);
  display.draw(3);
  display.end();
  gpu.device.queue.submit([encoder.finish()]);
}

const toScreen = ([x, y]) => [S.w / 2 + x * S.h / 2, S.h / 2 - y * S.h / 2];

window.seek = async t => {
  let index = 0;
  S.cards.forEach((card, i) => { if (t + 1e-6 >= card.start) index = i; });
  const view = views[index], card = view.card, local = Math.max(0, t - card.start);
  views.forEach(v => v.root.classList.toggle('on', v === view));
  const canvas = document.getElementById('gpu');
  canvas.style.visibility = isWelch(card) ? 'visible' : 'hidden';
  let key = `${index}`;
  if (card.kind === 'hook') {
    const p = smooth(local / 0.6);
    view.rule.style.width = `${(20 + 64 * clamp(local / card.seconds)) * S.w / 100}px`;
    view.root.firstChild.style.transform = `translateY(${(1 - p) * 4}vmin)`;
    key = `${index}:${p}:${view.rule.style.width}`;
  } else if (card.kind === 'stamp') {
    const shown = view.items.map((row, i) => {
      const p = smooth((local - 0.12 * i) / 0.3);
      row.style.opacity = 0.15 + 0.85 * p;
      row.style.transform = `translateX(${(1 - p) * 6}vmin)`;
      return p.toFixed(3);
    });
    key = `${index}:${shown}`;
  } else if (card.kind === 'proof') {
    if (view.frames) {
      const frame = Math.min(view.frames.length - 1, Math.round(local * 60));
      if (view.img.src !== view.frames[frame]) { view.img.src = view.frames[frame]; await view.img.decode(); }
      key = `${index}:${frame}`;
    }
  } else if (card.kind === 'demo_stage') {
    let state = 0, cursor = null, ripple = null, previous = [card.view.w * 0.82, card.view.h * 0.9];
    for (const event of card.events) {
      if (local + 1e-6 < event.at) continue;
      if (event.kind === 'play') state = Math.round(event.from + (event.to - event.from) * clamp((local - event.at) / Math.max(event.duration, 1e-3)));
      if (event.kind === 'cursor') {
        const p = smooth((local - event.at) / 0.7);
        cursor = [previous[0] + (event.x - previous[0]) * p, previous[1] + (event.y - previous[1]) * p];
        previous = [event.x, event.y];
      }
      if (event.kind === 'ripple' && local - event.at < 0.55) ripple = [event.x, event.y, (local - event.at) / 0.55];
    }
    const shot = view.shots[state];
    if (view.img.src !== shot.src) { view.img.src = shot.src; await view.img.decode(); }
    view.cursor.style.display = cursor ? 'block' : 'none';
    if (cursor) Object.assign(view.cursor.style, {left: `${cursor[0] * view.scale}px`, top: `${cursor[1] * view.scale}px`});
    view.ripple.style.display = ripple ? 'block' : 'none';
    if (ripple) {
      const size = (20 + 90 * ripple[2]) * view.scale;
      Object.assign(view.ripple.style, {width: `${size}px`, height: `${size}px`, left: `${ripple[0] * view.scale - size / 2}px`,
        top: `${ripple[1] * view.scale - size / 2}px`, opacity: 1 - ripple[2]});
    }
    key = `${index}:${state}:${cursor}:${ripple}`;
  } else {
    drawGpu(card, local);
    layout(card).forEach((place, i) => {
      const [x, y] = toScreen(place);
      if (view.nodes) Object.assign(view.nodes[i].style, {left: `${x}px`, top: `${y}px`, opacity: smooth((local - 0.2 * i) / 0.35)});
      else Object.assign(view.values[i].style, {top: `${y}px`, opacity: smooth((local - 0.2) / 0.35)});
    });
    await gpu.device.queue.onSubmittedWorkDone();
    key = '';
  }
  await new Promise(done => requestAnimationFrame(done));
  return key;
};

window.initialized = (async () => {
  try {
    if (S.cards.some(isWelch)) await prepareGpu();
    await Promise.all(images);
    await document.fonts.ready;
    window.ready = 1;
  } catch (error) {
    window.studioError = String(error.message || error);
  }
})();
