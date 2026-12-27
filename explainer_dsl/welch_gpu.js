// A single instanced mesh with flat faces, twelve chamfers and eight corners.
// Instance data selects a world-space transform, a material and a texture layer.
window.welchGPU = async function (canvas, sources, shader, options) {
  const gpu = navigator.gpu;
  const adapter = await gpu?.requestAdapter({ powerPreference: 'high-performance' });
  if (!adapter || adapter.info.isFallbackAdapter)
    throw Error('Welch needs a native WebGPU adapter. Check hardware acceleration in Chromium.');
  const device = await adapter.requestDevice();
  const context = canvas.getContext('webgpu');
  const format = gpu.getPreferredCanvasFormat();
  context.configure({ device, format, alphaMode: 'opaque' });
  const { vendor, architecture, isFallbackAdapter } = adapter.info;
  window.welchAdapter = { vendor, architecture, isFallbackAdapter };
  const fail = (error) => (window.studioError = error.message);
  device.onuncapturederror = (e) => fail(e.error);
  device.lost.then(fail);
  device.pushErrorScope('validation');
  const module = device.createShaderModule({ code: shader });
  const errors = (await module.getCompilationInfo()).messages.filter((m) => m.type === 'error');
  if (errors.length) throw Error(errors.map((m) => m.lineNum + ' ' + m.message).join('\n'));
  const vertices = [];
  const axis = (i, d) => [0, 1, 2].map((j) => (i === j ? d : 0));
  function quad(a, b, c, d) {
    vertices.push(...a, ...b, ...c, ...b, ...d, ...c);
  }
  for (let i = 0; i < 3; i++) {
    const j = (i + 1) % 3,
      k = (i + 2) % 3;
    for (const a of [-1, 1]) {
      const point = (b, c, n = i) => {
        const v = [];
        v[i] = a;
        v[j] = b;
        v[k] = c;
        return [...v, ...axis(n, v[n])];
      };
      quad(point(-1, -1), point(-1, 1), point(1, -1), point(1, 1));
      for (const b of [-1, 1]) quad(point(b, -1), point(b, 1), point(b, -1, j), point(b, 1, j));
    }
  }
  for (const x of [-1, 1])
    for (const y of [-1, 1])
      for (const z of [-1, 1]) [x, y, z].forEach((v, i) => vertices.push(x, y, z, ...axis(i, v)));
  function buffer(usage, size) {
    return device.createBuffer({ size, usage: usage | GPUBufferUsage.COPY_DST });
  }
  const geometry = buffer(GPUBufferUsage.VERTEX, vertices.length * 4);
  device.queue.writeBuffer(geometry, 0, new Float32Array(vertices));
  const instances = buffer(GPUBufferUsage.VERTEX, 20 * 4 * 2048);
  const uniforms = buffer(GPUBufferUsage.UNIFORM, 80);
  const augmented = options.cinema || options.particles || options.samples > 1;
  const previous = augmented ? buffer(GPUBufferUsage.UNIFORM, 80) : null;
  const oldInstances = augmented ? buffer(GPUBufferUsage.VERTEX, instances.size) : null;
  const cinema = augmented ? await window.welchCinema(device, canvas, format, options, uniforms, previous) : null;
  const sceneFormat = cinema?.format ?? format;
  const texture = device.createTexture({
    size: [sources[0]?.width || 1, sources[0]?.height || 1, sources.length || 1],
    format: 'rgba8unorm',
    usage: GPUTextureUsage.COPY_DST | GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.RENDER_ATTACHMENT,
  });
  const upload = (i) =>
    device.queue.copyExternalImageToTexture({ source: sources[i] }, { texture, origin: [0, 0, i] }, [
      sources[i].width,
      sources[i].height,
    ]);
  sources.forEach((_, i) => upload(i));
  const layout = device.createBindGroupLayout({
    entries: [
      { binding: 0, visibility: GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT, buffer: {} },
      { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: { viewDimension: '2d-array' } },
      { binding: 2, visibility: GPUShaderStage.FRAGMENT, sampler: {} },
      ...(cinema ? [{ binding: 3, visibility: GPUShaderStage.VERTEX, buffer: {} }] : []),
    ],
  });
  const bindings = device.createBindGroup({
    layout,
    entries: [
      { binding: 0, resource: { buffer: uniforms } },
      { binding: 1, resource: texture.createView({ dimension: '2d-array' }) },
      { binding: 2, resource: device.createSampler({ magFilter: 'linear', minFilter: 'linear' }) },
      ...(cinema ? [{ binding: 3, resource: { buffer: previous } }] : []),
    ],
  });
  const pipelineLayout = device.createPipelineLayout({ bindGroupLayouts: [layout] });
  function pipeline(blended) {
    return device.createRenderPipelineAsync({
      layout: pipelineLayout,
      vertex: {
        module,
        entryPoint: cinema ? 'vertex_cinema' : 'vertex',
        buffers: [
          {
            arrayStride: 24,
            attributes: [0, 1].map((i) => ({ shaderLocation: i, offset: i * 12, format: 'float32x3' })),
          },
          {
            arrayStride: 80,
            stepMode: 'instance',
            attributes: [0, 1, 2, 3, 4].map((i) => ({
              shaderLocation: i + 2,
              offset: i * 16,
              format: 'float32x4',
            })),
          },
          ...(cinema ? [{
            arrayStride: 80,
            stepMode: 'instance',
            attributes: [0, 1, 2].map((i) => ({ shaderLocation: 7 + i, offset: i * 16, format: 'float32x4' })),
          }] : []),
        ],
      },
      fragment: {
        module,
        entryPoint: cinema ? 'fragment_cinema' : 'fragment',
        targets: [
          {
            format: sceneFormat,
            blend: blended
              ? { color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' }, alpha: {} }
              : undefined,
          },
          ...(cinema ? [{ format: sceneFormat, writeMask: blended ? 0 : GPUColorWrite.ALL }] : []),
        ],
      },
      depthStencil: { format: 'depth24plus', depthWriteEnabled: !blended, depthCompare: 'less' },
      multisample: { count: 4 },
    });
  }
  const [opaque, glow] = await Promise.all([pipeline(false), pipeline(true)]);
  const target = (format) =>
    device
      .createTexture({
        size: [canvas.width, canvas.height],
        format,
        sampleCount: 4,
        usage: GPUTextureUsage.RENDER_ATTACHMENT,
      })
      .createView();
  const color = target(sceneFormat),
    depth = target('depth24plus');
  const error = await device.popErrorScope();
  if (error) throw error;
  return {
    upload,
    draw(view, solids, lights, sample) {
      if (window.studioError) throw Error(window.studioError);
      const data = new Float32Array(solids.concat(lights));
      if (data.byteLength > instances.size) throw Error('Too many studio objects');
      device.queue.writeBuffer(uniforms, 0, new Float32Array(view));
      device.queue.writeBuffer(instances, 0, data);
      const encoder = device.createCommandEncoder();
      if (cinema) {
        device.queue.writeBuffer(previous, 0, new Float32Array(sample.oldView));
        device.queue.writeBuffer(oldInstances, 0, new Float32Array(sample.oldSolids.concat(lights)));
        cinema.prepare(encoder, sample);
      }
      const attachments = {
        colorAttachments: [
          {
            view: color,

            loadOp: 'clear',
            storeOp: 'discard',
            ...(cinema?.attachments.scene ?? {
              resolveTarget: context.getCurrentTexture().createView(),
              clearValue: [11 / 255, 14 / 255, 20 / 255, 1],
            }),
          },
          ...(cinema ? [cinema.attachments.motion] : []),
        ],
        depthStencilAttachment: {
          view: depth,
          depthLoadOp: 'clear',
          depthClearValue: 1,
          depthStoreOp: 'discard',
        },
      };
      // Heavy particle overdraw can force a tile store partway through a pass.
      // Store geometry at a fixed boundary so blended HDR samples have the
      // same precision on a fresh seek and under sequential playback.
      const pass = encoder.beginRenderPass(options.particles ? {
        colorAttachments: attachments.colorAttachments.map(({ view, clearValue }) => ({
          view, clearValue, loadOp: 'clear', storeOp: 'store',
        })),
        depthStencilAttachment: { ...attachments.depthStencilAttachment, depthStoreOp: 'store' },
      } : attachments);
      pass.setBindGroup(0, bindings);
      pass.setVertexBuffer(0, geometry);
      pass.setVertexBuffer(1, instances);
      if (cinema) pass.setVertexBuffer(2, oldInstances);
      pass.setPipeline(opaque);
      pass.draw(vertices.length / 6, solids.length / 20);
      if (lights.length) {
        pass.setPipeline(glow);
        pass.draw(vertices.length / 6, lights.length / 20, 0, solids.length / 20);
      }
      pass.end();
      if (options.particles) {
        const overlay = encoder.beginRenderPass({
          colorAttachments: attachments.colorAttachments.map(a => ({ ...a, loadOp: 'load' })),
          depthStencilAttachment: { ...attachments.depthStencilAttachment, depthLoadOp: 'load' },
        });
        cinema.drawParticles(overlay);
        overlay.end();
      }
      if (cinema) {
        cinema.expose(encoder, sample.index);
        if (sample.index === options.samples - 1) cinema.finish(encoder, context.getCurrentTexture().createView());
      }
      device.queue.submit([encoder.finish()]);
    },
  };
};
