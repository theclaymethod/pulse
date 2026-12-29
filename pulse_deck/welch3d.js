// All transforms, light cues, bus positions and surface pixels use the same
// shot-local clock. Seeking never advances a simulation or samples wall time.
window.setupWelch = async function (output = document.querySelector('[data-welch]')) {
  const card = JSON.parse(output.dataset.welch);
  const { rows, camera: dolly, poster, ratio, focus, framing, cutaway, plane, cinema, particles,
    geometry_clock: geometryClock = 1, particle_clock: particleClock = 1 } = card.studio;
  const samples = card.shutter_samples ?? 1;
  const face = card.font ?? 'Inter';
  const fps = 60;
  const { ivory, amber } = card.palette,
    steel = '#B9C5D6',
    obsidian = '#0B0E14';
  const accent = { cobalt: '#96BAFF', emerald: '#6EE3A8', vermilion: '#FF9179', amber, ivory };
  const clamp = (x) => Math.max(0, Math.min(1, x));
  const spring = (x) => 1 - (1 + Math.max(0, x)) * Math.exp(-Math.max(0, x));
  const mix = (a, b, u) => a + (b - a) * u;
  const ease = (x) => {
    x = clamp(x);
    return x * x * x * (10 + x * (6 * x - 15));
  };
  const V = (a, b, t) => a.map((v, i) => mix(v, b[i], t));
  const add = (a, b) => a.map((v, i) => v + b[i]);
  const sub = (a, b) => a.map((v, i) => v - b[i]);
  const dot = (a, b) => a.reduce((v, x, i) => v + x * b[i], 0);
  const mul = (a, t) => a.map((v) => v * t);
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  await Promise.all([document.fonts.load('680 90px Inter'), document.fonts.load('500 36px Plex')]);
  function write(
    c,
    str,
    x,
    y,
    px,
    color = ivory,
    align = 'left',
    weight = 550,
    max = Infinity,
    mono = false,
  ) {
    c.save();
    c.textAlign = align;
    c.textBaseline = 'alphabetic';
    c.fillStyle = color;
    c.font = weight + ' ' + px + 'px ' + (mono ? 'Plex' : face);
    c.letterSpacing = (mono ? 0 : -px * 0.026) + 'px';
    c.fillText(str, x, y, Math.min(10000, max));
    c.restore();
  }
  function lead(c, [x0, y0], x, y, col, w = 1) {
    c.save();
    c.beginPath();
    c.moveTo(x0, y0);
    c.lineTo(x0 + (x - x0) * 0.47, y);
    c.lineTo(x, y);
    c.strokeStyle = col;
    c.lineWidth = w;
    const alpha = c.globalAlpha;
    c.globalAlpha *= 0.8;
    c.stroke();
    c.globalAlpha = alpha;
    c.fillStyle = col;
    c.beginPath();
    c.arc(x0, y0, 2.8 * w, 0, Math.PI * 2);
    c.fill();
    c.restore();
  }

  // A board's face is a texture in world space. No screen-space substitution
  // when the camera moves or the layers fold together.
  function engrave(ctx, color, symbol) {
    const W = 768,
      H = 512;
    ctx.fillStyle = '#101726';
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#3A4C64';
    for (let i = 0; i < 26; ++i) for (let j = 0; j < 17; ++j) ctx.fillRect(8 + i * 30, 14 + j * 30, 3, 3);
    ctx.strokeStyle = color;
    ctx.lineWidth = 6;
    ctx.strokeRect(9, 9, W - 18, H - 18);
    ctx.lineWidth = 2;
    ctx.strokeRect(24, 24, W - 48, H - 48);
    ctx.fillStyle = color;
    for (let i = 0; i < 18; ++i) for (const y of [33, 460]) ctx.fillRect(73 + 36 * i, y, 5, 19);
    function dot(x, y, r) {
      ctx.fillStyle = ivory;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    }
    function stroke(path, ink, width) {
      ctx.beginPath();
      path.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.lineWidth = width;
      ctx.strokeStyle = ink;
      ctx.stroke();
    }
    // Schematic faces are generated from geometry and four-tone ramps.
    // A byte indexes a 2x2 quad in reading order, two bits per quadrant.
    const shades = (ink) => [
      ivory,
      ink,
      'rgb(' +
        rgb(ink)
          .map((v) => Math.round(v * 145))
          .join(',') +
        ')',
      '#182236',
    ];
    const ramp = shades(color);
    function quad(code, x, y, size, gap) {
      for (let i = 0; i < 4; ++i) {
        ctx.fillStyle = ramp[(code >> (6 - 2 * i)) & 3];
        ctx.fillRect(x + (i % 2) * size, y + Math.floor(i / 2) * size, size - gap, size - gap);
      }
    }
    if (symbol === 'quad') {
      ctx.fillStyle = color;
      ctx.fillRect(212, 84, 344, 344);
      quad(0x1b, 216, 88, 170, 4);
    } else if (symbol === 'atlas') {
      // Show all 256 quad patterns exactly once.
      for (let k = 0; k < 256; k++) {
        quad(k, 66 + (k % 32) * 20, 96 + Math.floor(k / 32) * 42, 10, 0);
        // Separate rows of tiles without stretching the individual pixels.
        ctx.fillStyle = color;
        ctx.fillRect(66 + (k % 32) * 20, 119 + Math.floor(k / 32) * 42, 19, 2);
      }
    } else if (symbol === 'swatches') {
      [card.palette.emerald, steel, card.palette.vermilion].forEach((hue, y) => {
        shades(hue).forEach((fill, x) => {
          ctx.fillStyle = fill;
          ctx.fillRect(90 + 150 * x, 91 + 114 * y, 138, 100);
          ctx.strokeStyle = hue;
          ctx.strokeRect(90 + 150 * x, 91 + 114 * y, 138, 100);
        });
      });
    } else if (symbol === 'bits') {
      // 00 01 10 11, the four shades of the illustrative quad above.
      for (let i = 0; i < 8; i++) {
        ctx.fillStyle = (0x1b >> (7 - i)) & 1 ? ivory : color;
        ctx.fillRect(86 + i * 76, 129, 62, 206);
        if (i % 2 === 0) ctx.fillRect(86 + i * 76, 358, 138, 13);
      }
    } else if (symbol === 'banks') {
      for (let i = 0; i < 64; i++) {
        ctx.fillStyle = i === 0 ? ivory : color;
        const x = 80 + (i % 8) * 77,
          y = 77 + Math.floor(i / 8) * 46;
        ctx.fillRect(x, y, 67, 36);
        ctx.fillStyle = '#101726';
        ctx.fillRect(x + 7, y + 8, 53, 6);
      }
    } else if (symbol === 'raster') {
      // Abstract contour lines, sampled on a 160 by 144 grid.
      for (let y = 0; y < 144; ++y)
        for (let x = 0; x < 160; ++x) {
          const wave = 18 * Math.sin(x / 20 + y / 22) + 9 * Math.cos(x / 11 - y / 25);
          ctx.fillStyle = ramp[Math.floor((y + wave + 36) / 9) % 4];
          ctx.fillRect(144 + x * 3, 76 + y * 2.5, 2.85, 2.45);
        }
    } else if (symbol === 'matrix') {
      for (let x = 0; x < 14; x++)
        for (let y = 0; y < 8; y++) {
          ctx.fillStyle = (x * 7 + y * 11) % 13 === 1 ? ivory : color;
          ctx.globalAlpha = 0.25 + (0.75 * ((x * 107 + y * 173 + x * y * 31) % 43)) / 42;
          ctx.fillRect(80 + x * 44, 82 + y * 44, 38, 38);
        }
    } else if (symbol === 'sliders') {
      for (let i = 0; i < 5; i++) {
        const x = 125 + i * 130;
        stroke(
          [
            [x, 94],
            [x, 418],
          ],
          color,
          11,
        );
        dot(x, [310, 175, 256, 350, 150][i], 32);
      }
    } else if (symbol === 'route') {
      for (let i = 0; i < 4; ++i) {
        const x = 116 + 178 * i;
        stroke(
          [
            [384, 400],
            [384, 302],
            [x, 197],
            [x, 128],
          ],
          i === 2 ? ivory : color,
          i === 2 ? 12 : 6,
        );
        dot(x, 126, 24);
      }
      dot(384, 400, 27);
    } else {
      const curve = Array.from({ length: 121 }, (_, i) => {
        const x = i / 120;
        const y =
          symbol === 'bell'
            ? Math.exp(-Math.pow((x - 0.5) * 5, 2))
            : 0.15 + 0.59 * x + 0.15 * Math.sin(15 * x) + 0.11 * Math.cos(31 * x);
        return [76 + x * 616, 397 - y * 284];
      });
      stroke(
        [
          [72, 90],
          [72, 403],
          [695, 403],
        ],
        '#65738A',
        5,
      );
      stroke(curve, color, 13);
      curve.forEach(([x, y], i) => {
        if (i % 15 === 0) dot(x, y, 14);
      });
    }
  }
  const W = 1080,
    H = 900,
    pad = 60,
    count = rows.length;
  const c = output.getContext('2d', { alpha: false });
  const scale = Math.min(output.width / W, output.height / 1440);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(W * scale);
  canvas.height = Math.round(H * scale);
  const tint = (i) => card.palette[rows[i].color],
    ink = (i) => accent[rows[i].color];
  const flow = card.type === 'pipeline_flow';
  const boards = flow || card.type === 'exploded_stack';
  const surfaces = boards
    ? rows.map((row, i) => {
        const surface = document.createElement('canvas');
        surface.width = 1536;
        surface.height = 1024;
        const ctx = surface.getContext('2d', { alpha: false });
        ctx.scale(2, 2);
        const symbols = flow
          ? ['matrix', 'route', 'wave', 'sliders', 'bell']
          : ['wave', 'bell', 'matrix', 'sliders', 'route', 'wave'];
        if (!row.subframe) engrave(ctx, tint(i), row.symbol || symbols[i]);
        else surface.draw = window.welchSubframe(ctx, row.subframe, ink(i));
        return surface;
      })
    : [];
  const gpu = await window.welchGPU(canvas, surfaces, document.getElementById('welchShader').textContent,
    { cinema, particles, samples });
  const solids = [],
    lights = [];
  // Instance layout shared with welch3d.wgsl. The Y axis can follow any bus segment.
  function box(kind, center, size, color, power = 1, bevel = 0, a = 0, b = 0, axis = [0, 1, 0]) {
    (kind >= 6 ? lights : solids).push(
      ...center,
      kind,
      ...size,
      bevel,
      ...axis,
      0,
      ...rgb(color),
      power,
      a,
      b,
      0,
      0,
    );
  }
  function rod(a, b, width, color, kind = 3, power = 1) {
    const v = sub(b, a),
      length = Math.hypot(...v);
    if (length > 0.00001)
      box(
        kind,
        V(a, b, 0.5),
        [width, length, width],
        color,
        power,
        Math.min(width * 0.29, length * 0.4),
        0,
        0,
        mul(v, 1 / length),
      );
  }
  function pool(x, z, w, d, color, opacity) {
    box(6, [x, 0.012, z], [w, 0, d], color, opacity);
  }
  function pulse(p, r, color, opacity) {
    box(7, p, [r, 0, r], color, opacity);
  }
  const rad = Math.PI / 180,
    focal = 0.5 / Math.tan(11 * rad);
  let view, project, simTime, simProgress, uploadFaces;
  function camera(span, az, el, pivot, t) {
    const right = [Math.cos(az), 0, -Math.sin(az)],
      forward = [-Math.sin(az) * Math.cos(el), -Math.sin(el), -Math.cos(az) * Math.cos(el)];
    const up = [-Math.sin(az) * Math.sin(el), Math.cos(el), -Math.cos(az) * Math.sin(el)];
    const eye = add(pivot, mul(forward, -span * focal));
    view = [...eye, 0, ...right, (2 * focal * H) / W, ...up, 2 * focal, ...forward, 0, t, canvas.width, canvas.height, 0];
    project = (p) => {
      const d = sub(p, eye),
        k = (H * focal) / dot(d, forward);
      return [W / 2 + k * dot(d, right), H / 2 - k * dot(d, up)];
    };
  }
  function cubes(t, u, orbit, tilt, zoom) {
    const sides = rows.map((r) => r.scale * 4.22),
      width = 1.4 * (sides[0] + sides[1]) + 1.08;
    camera(
      Math.max(ratio ? 9.4 : 8.6, ((width + 1.65) * H) / W) / zoom,
      0.48 + orbit,
      0.365 + tilt,
      [0, 2.1, 0],
      t,
    );
    const anchors = sides.map((s, i) => {
      const cells = Math.max(3, Math.round(33 * rows[i].scale));
      const center = (i === 0 ? -1 : 1) * (width / 2 - 0.7 * s),
        x = center * Math.cos(0.48),
        z = -center * Math.sin(0.48);
      const p = [x, s / 2 + 0.027, z];
      pool(x, z, s * 2.3 + 0.6, s * 2.3 + 0.6, tint(i), 0.43);
      pool(x, z, s * 2.05, s * 2.05, '#03060b', 0.98);
      const depth = cutaway
        ? plane === null
          ? Math.sin(Math.PI * u) ** 2
          : clamp(window.welchValue(plane, t, u))
        : 0;
      // Remove a real section from the front of the volume. The uncut
      // backing, exposed laminations and perimeter rails share its bounds.
      const slice = s * 0.65 * depth,
        remain = s - slice;
      box(1, [x, p[1], z - slice / 2], [s, s, remain], tint(i), 1, 0, cells, cells);
      if (cutaway && depth > 0.015) {
        for (let j = 0; j <= 9; j++) {
          const y = p[1] + s * (j / 9 - 0.5) * 0.982;
          box(
            1,
            [x, y, z + remain / 2],
            [s, 0.017 * s, slice],
            tint(i),
            0.92,
            0.002 * s,
            cells,
            Math.max(1, (cells * slice) / s),
          );
          box(
            5,
            [x, y, z + s * 0.501],
            [s, 0.006 * s, 0.005 * s],
            j === Math.floor(depth * 9) ? amber : ink(i),
            0.92,
          );
          for (let k = -2; k <= 2; k++)
            box(
              5,
              [x + s * k * 0.19, y + 0.01 * s, z + remain / 2],
              [0.004 * s, 0.003 * s, slice],
              ink(i),
              0.85,
            );
        }
        for (const sign of [-1, 1])
          box(5, [x + sign * s * 0.5, p[1], z + s * 0.5], [0.004 * s, s, 0.004 * s], ink(i));
      }
      pulse(p, s < 0.8 ? 1.6 : 2, tint(i), s < 0.8 ? 0.92 : 0.17);
      return project(add(p, [0, s / 2 + 0.02, 0]));
    });
    return () => {
      anchors.forEach((anchor, i) => {
        const x = i ? W - pad : pad,
          align = i ? 'right' : 'left';
        const y = rows[i].scale < 0.18 ? 66 : Math.max(66, Math.min(336, anchor[1] - 165));
        lead(c, anchor, x + (i ? -9 : 9), y + 73, ink(i), 2);
        write(c, rows[i].label, x, y, 36, ink(i), align, 620, 432);
        write(c, rows[i].display, x, y + 56, 47, ivory, align, 655, 430);
      });
      if (ratio) write(c, ratio, W / 2, 846, 49, ivory, 'center', 660, 670);
    };
  }
  function bars(t, u, orbit, tilt, zoom) {
    camera((count === 4 ? 8.8 : 7.38) / zoom, 0.14 + orbit, 0.23 + tilt, [0, 2.4, 0], t);
    const xys = rows.map((row, i) => {
      const x = (i - (count - 1) / 2) * (count === 2 ? 2.67 : 2.18),
        w = count === 2 ? 1.39 : 1.05;
      const h = 4.42 * row.scale * (poster ? 1 : 0.022 + 0.978 * spring(6.8 * (t - 0.115 * i)));
      pool(x, 0, 2.7, 2.45, tint(i), 0.47);
      box(2, [x, h / 2 + 0.025, 0], [w, h, 1.12], tint(i), 1, 0, 4, 10);
      return [project([x, h + 0.075, 0]), project([x, 0.025, 0])];
    });
    return () =>
      xys.forEach(([[x, y], [base]], i) => {
        const max = count === 2 ? 294 : 196;
        write(c, rows[i].display, x, y - 44, count === 2 ? 68 : 50, ink(i), 'center', 690, max);
        write(c, rows[i].label, base, H * 0.948, 34, ink(i), 'center', 590, max);
      });
  }
  function bus(a, b, i, lane, t, brightness) {
    const mid = add(V(a, b, 0.5), [(i % 2 ? 1 : -1) * 0.56, 0, 0.55]);
    const at = (v) => V(V(a, mid, v), V(mid, b, v), v);
    for (let j = 0; j < 20; j++) rod(at(j / 20), at((j + 1) / 20), 0.018, ink(i), 5, 0.69 * brightness);
    const phase = (j) => {
      const spec = rows[j].subframe?.options;
      return t * (spec?.rate ?? 2) + (spec?.phase ?? 0);
    };
    // Each lane follows the adjacent slab's activity clock. The endpoint
    // flares are synchronized to read and write events even for unequal rates.
    const clock = phase(lane < 0 ? i : i + 1);
    pulse(lane < 0 ? a : b, 0.55, ink(lane < 0 ? i : i + 1), brightness * (1 - (clock % 1)) ** 2);
    for (let j = 0; j < 3; j++) {
      const v = ((clock + j) % 3) / 3;
      const p = at(v);
      box(5, p, [0.086, 0.086, 0.086], ivory, brightness, 0.032);
      pulse(p, 0.57, amber, 0.96 * brightness);
    }
  }
  function stack(t, u, orbit, tilt, zoom) {
    const w = flow ? 3.05 : 3.85,
      d = w * 0.67,
      h = w * 0.064;
    const full = flow ? 5.35 : 4.95;
    const flying = focus != null;
    const enter = framing === 'stay' || framing === 'depart' ? 1 : ease(u / 0.245);
    const leave = framing === 'stay' || framing === 'arrive' ? 1 : ease((1 - u) / 0.215);
    const f = flying ? enter * leave : 0;
    const spread = flow || poster || flying ? 1 : spring(t * 6.5);
    const spacing = mix(h + 0.09, full / (count - 1), spread);
    const cue = clamp((u - (flow || poster ? 0.08 : 0.24)) / (flow || poster ? 0.82 : 0.65)) * (count - 1);
    const positions = rows.map((row, i) => {
      const base = [
        flow ? (i / (count - 1) - 0.5) * 1.6 : 0,
        0.43 + full / 2 + ((count - 1) / 2 - i) * spacing,
        0,
      ];
      return i === focus ? V(base, [0, 3.1, 2.8], f) : add(base, [0, -0.31 * f, -5 * f]);
    });
    const pivot = V([flow ? 1.91 : 1.58, 0.43 + full / 2, 0.2], [0, 3.1 + h * 0.5, 2.8], f);
    camera(
      mix((flow ? 9.05 : 8.7) / zoom, w * 1.035, f),
      mix(-0.52 + orbit, -0.065 + 0.13 * u, f),
      mix((flow ? 0.48 : 0.41) + tilt, 1.21 + 0.045 * Math.sin(u * Math.PI), f),
      pivot,
      t,
    );
    pool(0, 0, 7, 4, '#030409', 1);
    pool(0, 0, 6, 3.85, tint(count - 1), 0.49);
    positions.forEach((p, i) => {
      const lit = Math.max(
        poster ? 1 - spring(t * 6) : 0,
        0.5 - 0.5 * Math.cos(Math.PI * (1 - clamp(Math.abs(i - cue)))),
      );
      const power = mix(0.66 + 0.34 * lit, i === focus ? 1 : 0.095, f);
      const local = (x, y, z) => add(p, [x, y, z]);
      const face = surfaces[i];
      if (face.draw && uploadFaces) {
        face.draw(simTime, simProgress);
        gpu.upload(i);
      }
      box(3, p, [w, h, d], tint(i), power, h * 0.22);
      box(5, p, [w + 0.006, h * 0.09, d + 0.006], ink(i), power, 0.006);
      box(3, local(0, h * 0.43, 0), [w * 0.958, 0.062, d * 0.94], '#111722', power, 0.021);
      box(4, local(0, h * 0.43 + 0.037, 0), [w * 0.916, 0.006, d * 0.91], tint(i), power, 0, i);
      for (const sign of [-1, 1]) {
        // Recessed side channels and socket pins.
        box(3, local(sign * w * 0.478, h * 0.495, 0), [0.045, 0.007, d * 0.79], '#080E17', 0.43);
        for (let k = -5; k <= 5; k++) {
          box(5, local(sign * w * 0.478, h * 0.505, k * d * 0.072), [0.022, 0.005, d * 0.035], ink(i), power);
        }
        for (const z of [-1, 1])
          box(3, local(sign * w * 0.473, h * 0.5, z * d * 0.444), [0.095, 0.036, 0.095], ivory, power, 0.016);
      }
      pulse(local(0.35 * w, 0, 0.5 * d), 1.45, tint(i), power * 0.48 * (i === focus ? 1 : 1 - f));
      if (i === count - 1 || f >= 0.42) return;
      for (const side of [-1, 1]) {
        const start = [side * w * 0.46, 0, -d * 0.414];
        const end = [side * w * 0.4, 0, d * 0.433];
        const strength = 1 - ease(f / 0.42);
        rod(add(p, start), add(positions[i + 1], start), 0.096, tint(i), 3, strength);
        bus(add(p, end), add(positions[i + 1], end), i, side, simTime, strength);
      }
    });
    return () => {
      if (f > 0.42) return;
      const x = 675;
      c.save();
      c.globalAlpha = 1 - ease(f / 0.42);
      positions.forEach((p, i) => {
        const anchor = project(add(p, [w / 2, 0, d / 2]));
        const y = H * (0.14 + (0.72 * i) / (count - 1)),
          active = Math.abs(i - cue) <= 0.5;
        lead(c, anchor, x - 18, y, ink(i), 2);
        write(c, rows[i].label, x, y - 7, 36, active ? ink(i) : steel, 'left', 550, W - x - pad, true);
        write(c, rows[i].description, x, y + 36, 31, active ? ivory : steel, 'left', 500, W - x - pad);
      });
      c.restore();
    };
  }
  const matte = c.createLinearGradient(0, 0, 0, H);
  for (const [at, a] of [
    [0, 1],
    [0.15, 0],
    [0.83, 0],
    [1, 1],
  ])
    matte.addColorStop(at, 'rgba(11,14,20,' + a + ')');
  function heading(text, y, px, color, weight) {
    c.save();
    c.font = weight + ' ' + px + 'px ' + face;
    c.letterSpacing = -px * 0.045 + 'px';
    const fit = Math.min(1, 960 / c.measureText(text).width);
    c.font = weight + ' ' + px * fit + 'px ' + face;
    c.letterSpacing = -px * fit * 0.045 + 'px';
    c.fillStyle = color;
    c.fillText(text, pad, y, 960);
    c.restore();
  }
  const pose = boards ? stack : card.type === 'tensor_cube' ? cubes : bars;
  const time = (sec) => Math.max(0, Math.min(card.seconds, sec));
  function scene(sec, upload) {
    const t = time(sec * geometryClock), u = t / card.seconds;
    simTime = sec * particleClock;
    simProgress = simTime / card.seconds;
    uploadFaces = upload;
    const progress = spring(4.25 * u) / spring(4.25);
    const orbit = rad * dolly.yaw * (progress - (Math.abs(dolly.yaw) > 18 ? 0.5 : 0));
    solids.length = lights.length = 0;
    box(0, [0, -0.05, 0], [180, 0.1, 180], obsidian);
    return pose(t, u, orbit, rad * dolly.pitch * progress, mix(1, dolly.zoom, progress));
  }
  function focusAt(sec) {
    const lens = cinema?.dof?.focus;
    if (!lens) return 20;
    const u = sec / card.seconds;
    if (lens.rack) {
      const { from, to, start, end } = lens.rack;
      const x = clamp((u - start) / (end - start));
      return mix(from, to, x * x * (3 - 2 * x));
    }
    const distance = window.welchValue(lens.signal, sec, u);
    return Number.isNaN(distance) ? 20 : Math.max(.1, Math.min(1000, distance));
  }
  return function draw(sec) {
    const t = time(sec);
    const velocity = (cinema?.motion_blur?.amount ?? 0) > 0;
    let labels;
    for (let i = 0; i < samples; i++) {
      const moment = time(t + ((i + .5) / samples - .5) / (2 * fps));
      const oldMoment = time(moment - 1 / fps);
      let oldView, oldSolids;
      if (velocity && moment !== oldMoment) {
        scene(oldMoment, false);
        oldView = view;
        oldSolids = solids.slice();
      }
      labels = scene(moment, true);
      // Topology can change across a cutaway. Fall back to camera motion at that boundary.
      if (!oldSolids || oldSolids.length !== solids.length) oldSolids = solids;
      else for (let k = 0; k < solids.length; k += 20) {
        // Discontinuous emitter wraps must not create a streak across the scene.
        if (solids[k + 3] !== oldSolids[k + 3] ||
            Math.hypot(solids[k] - oldSolids[k], solids[k + 1] - oldSolids[k + 1], solids[k + 2] - oldSolids[k + 2]) > 2) {
          for (let j = 0; j < 20; j++) oldSolids[k + j] = solids[k + j];
        }
      }
      gpu.draw(view, solids, lights, {
        index: i, frame: Math.round(t * fps), focalScale: view[11] * .5, focus: focusAt(moment),
        oldView: oldView ?? view, oldSolids, particleTime: moment * particleClock,
        oldParticleTime: oldMoment * particleClock,
      });
    }
    if (samples > 1) labels = scene(t, false);
    c.fillStyle = obsidian;
    c.fillRect(0, 0, output.width, output.height);
    c.save();
    c.translate((output.width - W * scale) / 2, (output.height - 1440 * scale) / 2);
    c.scale(scale, scale);
    c.save();
    c.translate(0, poster ? 302 : 254);
    c.drawImage(canvas, 0, 0, W, H);
    c.fillStyle = matte;
    c.fillRect(0, 0, W, H);
    c.shadowColor = '#05080e';
    c.shadowBlur = 9;
    labels();
    c.restore();
    // A poster has no entrance phase. Text and geometry are present on the first sample.
    const rise = poster ? 0 : 26 * (1 - spring(12 * t));
    heading(card.title, 154 + rise, poster ? 104 : 90, ivory, 710);
    if (card.subtitle) {
      if (poster) heading(card.subtitle, 259, 99, accent.emerald, 710);
      else write(c, card.subtitle, pad, 223 + rise, 42, steel, 'left', 510, 960);
    }
    if (card.takeaway) heading(card.takeaway, 1261, 64, ivory, 655);
    if (card.detail) write(c, card.detail, pad, 1335, 44, steel, 'left', 500, 960);
    if (card.proof_caption) write(c, card.proof_caption, pad, 1399, 31, steel, 'left', 500, 960);
    c.restore();
  };
};
