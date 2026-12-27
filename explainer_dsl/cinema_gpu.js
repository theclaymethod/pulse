// Deterministic linear-light exposure and film passes. All textures stay on WebGPU.
window.welchCinema = async function (device, canvas, format, options, camera, previousCamera) {
  const { cinema, particles, samples } = options;
  const hdr = 'rgba16float';
  const texture = (width, height) => device.createTexture({
    size: [width, height],
    format: hdr,
    usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING,
  }).createView();
  const multisample = () => device.createTexture({
    size: [canvas.width, canvas.height], format: hdr, sampleCount: 4,
    usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING,
  }).createView();
  const sceneSamples = multisample(), motionSamples = multisample();
  const scene = texture(canvas.width, canvas.height);
  const metadata = texture(canvas.width, canvas.height);
  const exposure = texture(canvas.width, canvas.height);
  const motionBlur = cinema?.motion_blur?.amount ?? 0;
  const aperture = cinema?.dof?.aperture ?? 0;
  const blur = motionBlur ? texture(canvas.width, canvas.height) : null;
  const dof = aperture ? texture(canvas.width, canvas.height) : null;
  const bloom = cinema?.bloom?.intensity ?? 0;
  const halation = cinema?.halation?.amount ?? 0;
  const levels = [];
  if (bloom || halation) {
    let { width, height } = canvas;
    for (let i = 0; i < 5; i++) {
      width = Math.max(1, width >> 1);
      height = Math.max(1, height >> 1);
      levels.push(texture(width, height));
      if (width === 1 && height === 1) break;
    }
  }

  const ref = (id) => document.getElementById(id).textContent;
  async function shader(label, code) {
    const module = device.createShaderModule({ label, code });
    const { messages } = await module.getCompilationInfo();
    const errors = messages.filter((m) => m.type === 'error');
    if (errors.length) throw Error(label + ': ' + errors.map((m) => m.lineNum + ' ' + m.message).join('\n'));
    return module;
  }
  const [film, particleShader] = await Promise.all([
    shader('Cinema optics', ref('cinemaShader')),
    particles && shader('Particle field', ref('particleShader')),
  ]);
  const additive = {
    color: { srcFactor: 'one', dstFactor: 'one' },
    alpha: { srcFactor: 'one', dstFactor: 'one' },
  };
  const alpha = {
    color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' },
    alpha: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' },
  };
  const sampler = device.createSampler({ minFilter: 'linear', magFilter: 'linear' });
  const uniform = (size) => device.createBuffer({ size, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
  const settings = uniform(64);
  const settingsData = new ArrayBuffer(64);
  const floats = new Float32Array(settingsData);
  const ints = new Uint32Array(settingsData);
  const bind = (pipeline, entries) => device.createBindGroup({
    layout: pipeline.getBindGroupLayout(0),
    entries: entries.map(([binding, resource]) => ({
      binding,
      resource: resource instanceof GPUBuffer ? { buffer: resource } : resource,
    })),
  });
  const tasks = [];
  const resolve = device.createRenderPipelineAsync({
    label: 'Resolve cinema samples',
    layout: 'auto',
    vertex: { module: film, entryPoint: 'fullscreen' },
    fragment: { module: film, entryPoint: 'resolve', targets: [{ format: hdr }, { format: hdr }] },
  });
  tasks.push(resolve);
  function pass(name, source, target, resources = [], { blend, format: outputFormat = hdr } = {}) {
    const setup = device.createRenderPipelineAsync({
      label: name,
      layout: 'auto',
      vertex: { module: film, entryPoint: 'fullscreen' },
      fragment: { module: film, entryPoint: name, targets: [{ format: outputFormat, blend }] },
    }).then((pipeline) => {
      const group = bind(pipeline, [[1, source], [3, sampler], ...resources]);
      return (encoder, loadOp = 'clear', destination = target) => {
        const render = encoder.beginRenderPass({
          label: name,
          colorAttachments: [{ view: destination, loadOp, storeOp: 'store', clearValue: [0, 0, 0, 0] }],
        });
        render.setPipeline(pipeline);
        render.setBindGroup(0, group);
        render.draw(3);
        render.end();
      };
    });
    tasks.push(setup);
    return setup;
  }
  const lens = [[0, settings], [2, metadata]];
  const applyBlur = blur && pass('blur', scene, blur, lens);
  const applyDof = dof && pass('defocus', blur ?? scene, dof, lens);
  const accumulate = pass('accumulate', dof ?? blur ?? scene, exposure, [[0, settings]], { blend: additive });
  const down = levels.map((mip, i) => i
    ? pass('downsample', levels[i - 1], mip)
    : pass('prefilter', exposure, mip, [[0, settings]]));
  const up = levels.slice(1).map((mip, i) => pass('upsample', mip, levels[i], [], { blend: additive }));
  const display = cinema
    ? pass('finish', exposure, null, [[0, settings], [4, levels[0] ?? scene]], { format })
    : pass('transfer', exposure, null, [], { format });

  let field, advance, computeGroup, billboard, particleGroup;
  if (particles) {
    field = uniform(32);
    const points = device.createBuffer({ size: particles.count * 32, usage: GPUBufferUsage.STORAGE });
    [advance, billboard] = await Promise.all([
      device.createComputePipelineAsync({ layout: 'auto', compute: { module: particleShader, entryPoint: 'advance' } }),
      device.createRenderPipelineAsync({
        layout: 'auto',
        vertex: { module: particleShader, entryPoint: 'billboard' },
        fragment: {
          module: particleShader, entryPoint: 'illuminate',
          targets: [{ format: hdr, blend: alpha }, { format: hdr, blend: alpha }],
        },
        primitive: { topology: 'triangle-strip' },
        depthStencil: { format: 'depth24plus', depthWriteEnabled: false, depthCompare: 'less' },
        multisample: { count: 4 },
      }),
    ]);
    computeGroup = bind(advance, [[0, field], [1, points]]);
    particleGroup = bind(billboard, [[0, field], [2, points], [3, camera], [4, previousCamera]]);
  }
  // Await every pipeline before exposing synchronous frame capture.
  await Promise.all(tasks);
  const resolvePipeline = await resolve;
  const resolveGroup = bind(resolvePipeline, [[5, sceneSamples], [6, motionSamples]]);
  const resolveTargets = [scene, metadata].map(view => ({
    view, loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 0],
  }));
  const drawBlur = await applyBlur, drawDof = await applyDof, drawExposure = await accumulate;
  const drawDown = await Promise.all(down), drawUp = await Promise.all(up), drawDisplay = await display;
  const fieldData = new ArrayBuffer(32);
  const fieldFlags = new Uint32Array(fieldData, 0, 4);
  const fieldValues = new Float32Array(fieldData, 16);
  if (particles) {
    fieldFlags.set([particles.count, ['chalk_wake', 'data_flow', 'dust_drift'].indexOf(particles.mode), particles.seed]);
  }
  const linear = (v) => ((v / 255 + .055) / 1.055) ** 2.4;
  return {
    format: hdr,
    attachments: {
      scene: { view: sceneSamples, loadOp: 'clear', storeOp: 'store', clearValue: [linear(11), linear(14), linear(20), 1] },
      motion: { view: motionSamples, loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 1000, 0] },
    },
    prepare(encoder, sample) {
      floats.set([
        motionBlur / samples, sample.focus, aperture, cinema?.dof?.anamorphic ?? 1,
        cinema?.bloom?.threshold ?? .65, bloom, halation, cinema?.grain?.amount ?? 0,
        1 / samples, sample.focalScale, sample.index * 1.7, 0,
      ]);
      ints[12] = sample.frame;
      device.queue.writeBuffer(settings, 0, settingsData);
      if (!particles) return;
      fieldValues.set([sample.particleTime, sample.oldParticleTime, particles.size, particles.intensity]);
      device.queue.writeBuffer(field, 0, fieldData);
      const compute = encoder.beginComputePass({ label: 'Advance particle field' });
      compute.setPipeline(advance);
      compute.setBindGroup(0, computeGroup);
      compute.dispatchWorkgroups(Math.ceil(particles.count / 128));
      compute.end();
    },
    drawParticles(pass) {
      if (!particles) return;
      pass.setPipeline(billboard);
      pass.setBindGroup(0, particleGroup);
      pass.draw(4, particles.count);
    },
    expose(encoder, index) {
      const pass = encoder.beginRenderPass({ colorAttachments: resolveTargets });
      pass.setPipeline(resolvePipeline);
      pass.setBindGroup(0, resolveGroup);
      pass.draw(3);
      pass.end();
      drawBlur?.(encoder);
      drawDof?.(encoder);
      drawExposure(encoder, index ? 'load' : 'clear');
    },
    finish(encoder, destination) {
      drawDown.forEach((draw) => draw(encoder));
      for (let i = drawUp.length - 1; i >= 0; i--) drawUp[i](encoder, 'load');
      drawDisplay(encoder, 'clear', destination);
    },
  };
};
