// Port of the PORTFOLIO-300 studio. All poses are functions of the local seek
// time. There is no physics integrator, ambient clock, or requestAnimationFrame.
window.setupWelch = async function () {
  const T = window.BeatThree;
  const output = document.querySelector('[data-welch]');
  const card = JSON.parse(output.dataset.welch);
  const { rows, camera: dolly, poster, ratio } = card.studio;
  const { ivory, amber } = card.palette;
  const steel = '#B9C5D6',
    obsidian = '#0B0E14';
  const accent = { cobalt: '#96BAFF', emerald: '#6EE3A8', vermilion: '#FF9179', amber, ivory };
  const clamp = (x) => Math.max(0, Math.min(1, x));
  function spring(x) {
    const d = Math.max(x, 0);
    return 1 - (1 + d) * Math.exp(-d);
  }
  await Promise.all([document.fonts.load('680 90px Inter'), document.fonts.load('500 36px Plex')]);

  const V = (...p) => new T.Vector3(...p);
  const group = (parent) => {
    const g = new T.Group();
    parent.add(g);
    return g;
  };
  const place = (p, o, x = 0, y = 0, z = 0) => {
    p.add(o);
    o.position.set(x, y, z);
    return o;
  };
  function texture(draw, w = 768, h = 512) {
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    draw(canvas.getContext('2d'), w, h);
    const map = new T.CanvasTexture(canvas);
    map.colorSpace = T.SRGBColorSpace;
    map.anisotropy = 4;
    return map;
  }
  const halo = texture(
    (c, w, h) => {
      const g = c.createRadialGradient(128, 128, 0, 128, 128, 128);
      for (const [pos, op] of [
        [0, 1],
        [0.14, 0.6],
        [0.42, 0.21],
        [1, 0],
      ])
        g.addColorStop(pos, 'rgba(255,255,255,' + op + ')');
      c.fillStyle = g;
      c.fillRect(0, 0, w, h);
    },
    256,
    256,
  );
  function glow(p, color, r, x = 0, y = 0, z = 0, opacity = 0.5) {
    const m = new T.SpriteMaterial({
      map: halo,
      color,
      opacity,
      transparent: true,
      blending: T.AdditiveBlending,
      depthWrite: false,
    });
    const s = place(p, new T.Sprite(m), x, y, z);
    s.scale.setScalar(r);
    return s;
  }
  function pool(p, x, z, w, d, color, opacity = 0.9) {
    const m = new T.MeshBasicMaterial({ color, map: halo, transparent: true, opacity, depthWrite: false });
    const o = place(p, new T.Mesh(new T.PlaneGeometry(w, d), m), x, 0.012, z);
    o.rotation.x = -Math.PI / 2;
    return o;
  }
  function line(p, pts, color, opacity = 1) {
    const g = new T.BufferGeometry().setFromPoints(pts.map((a) => V(...a)));
    return place(
      p,
      new T.Line(g, new T.LineBasicMaterial({ color, transparent: true, opacity, depthWrite: false })),
    );
  }
  const vertex = `
  varying vec2 vUv;
  varying vec3 p, n;
  void main(){
    vUv=uv; p=(modelMatrix*vec4(position,1.)).xyz; n=normal;
    gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
  }`;
  const floorShader = `
  varying vec3 p;
  float grid(vec2 v){
    vec2 edge=abs(fract(v-.5)-.5)/max(fwidth(v),vec2(.001));
    return 1.-min(min(edge.x,edge.y),1.);
  }
  void main(){
    float rad=length(p.xz);
    float a=(.22*grid(p.xz/.65)+.14*grid(p.xz/3.25))*exp(-rad*.142);
    vec3 col=vec3(.043,.055,.078)+vec3(.053,.068,.096)*exp(-rad*.19);
    gl_FragColor=vec4(col+a*vec3(.57,.66,.8),1.);
  }`;
  // Analytic antialiasing keeps subpixel cells from sparkling during an orbit.
  const glassShader = `
  varying vec2 vUv; varying vec3 n,p;
  uniform vec3 ink;
  uniform vec2 cells;
  uniform float power, t, kind;
  float hash(vec2 q){
    vec3 a=fract(q.xyx*vec3(.1031,.103,.0973));
    a+=dot(a,a.yzx+33.33);return fract((a.x+a.y)*a.z);
  }
  void main(){
    vec2 uv=vUv, v=uv*cells;
    vec2 q=fract(v), tile=floor(v), f=max(fwidth(v),vec2(.0001));
    vec2 dist=min(q,1.-q)/f;
    float edge=1.-smoothstep(.08,1.16,min(dist.x,dist.y));
    vec2 rim=min(vUv,1.-vUv)/max(fwidth(vUv),vec2(.00001));
    float thin=1.-smoothstep(.2,1.65,min(rim.x,rim.y));
    float shade=.64+.19*n.y-.19*n.x+.085*n.z;
    float noise=hash(tile+cos(n.xy*3.)*91.);
    float sweep=pow(max(0.,cos(3.25*p.y-1.16*t+.85*p.x)),16.);
    float fleck=step(.94,noise)*(.35+.6*sweep);
    float light=.41+.38*noise+.14*uv.y+fleck+.15*sweep;
    float spec=pow(max(0.,1.-abs(uv.x+.45*uv.y-.42)),8.);
    float cell=1.-smoothstep(.18,.45,length(q-.5));
    vec3 c=ink*(light*shade+.04)+vec3(.025,.044,.075);
    c=mix(c,c*.44+ink*.07,edge*.86);
    c+=cell*vec3(.14,.16,.18)*step(.70,noise);
    c+=vec3(.14,.145,.17)*spec;
    if(kind>.5) c=ink*(.29+.48*uv.y+.15*n.y-.21*n.x)+vec3(.028,.04,.068)+.06*spec-.05*edge;
    if(kind>1.5) c=ink*(.18+.19*uv.y-.085*n.x+.09*noise)+.06*spec+.07*edge;
    float border=exp(-min(rim.x,rim.y)*.074);
    c+=ink*border*.18;
    c=mix(c,ink*.52+vec3(.62,.64,.67),thin*.86);
    gl_FragColor=vec4(c*power,min(1.,(.82+.12*noise+.14*thin)*power));
  }`;
  function block(parent, sz, tint, cells, kind = 0) {
    const g = group(parent);
    const mat = new T.ShaderMaterial({
      vertexShader: vertex,
      fragmentShader: glassShader,
      transparent: true,
      depthWrite: true,
      uniforms: {
        ink: { value: new T.Color(tint).convertLinearToSRGB() },
        cells: { value: new T.Vector2(...cells) },
        power: { value: 1 },
        t: { value: 0 },
        kind: { value: kind },
      },
    });
    const geom = new T.BoxGeometry(...sz);
    const mesh = place(g, new T.Mesh(geom, mat));
    const wire = place(
      g,
      new T.LineSegments(
        new T.EdgesGeometry(geom),
        new T.LineBasicMaterial({
          color: new T.Color(tint).lerp(new T.Color(ivory), 0.62),
          transparent: true,
          opacity: 0.82,
        }),
      ),
    );
    g.uniforms = mat.uniforms;
    g.mesh = mesh;
    g.wire = wire;
    return g;
  }
  function packet(parent) {
    const p = group(parent);
    place(p, new T.Mesh(new T.SphereGeometry(0.055, 12, 8), new T.MeshBasicMaterial({ color: '#fff6da' })));
    glow(p, amber, 0.56, 0, 0, 0, 1);
    return p;
  }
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
    c.font = weight + ' ' + px + 'px ' + (mono ? 'Plex' : 'Inter');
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
    c.globalAlpha = 0.8;
    c.stroke();
    c.globalAlpha = 1;
    c.fillStyle = col;
    c.beginPath();
    c.arc(x0, y0, 2.8 * w, 0, Math.PI * 2);
    c.fill();
    c.restore();
  }

  // A board's face is a texture in world space. No screen-space substitution
  // when the camera moves or the layers fold together.
  function engrave(parent, w, h, depth, color, symbol) {
    const map = texture((ctx, W, H) => {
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
      const shades = (ink) => [ivory, ink, new T.Color(ink).multiplyScalar(0.32).getStyle(), '#182236'];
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
    });
    const face = place(
      parent,
      new T.Mesh(new T.PlaneGeometry(w - 0.035, depth - 0.035), new T.MeshBasicMaterial({ map })),
      0,
      h / 2 + 0.003,
      0,
    );
    face.rotation.x = -Math.PI / 2;
    return face;
  }

  const canvas = document.createElement('canvas');
  const renderer = new T.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
  });
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(22, 1, 0.1, 200);
  scene.background = new T.Color(0x0b0e14);
  const floor = place(
    scene,
    new T.Mesh(
      new T.PlaneGeometry(180, 180),
      new T.ShaderMaterial({ vertexShader: vertex, fragmentShader: floorShader }),
    ),
  );
  floor.rotation.x = -Math.PI / 2;
  const c = output.getContext('2d', { alpha: false });
  const W = 1080,
    H = 900;
  const count = rows.length;
  const project = (point) => {
    const v = point.clone().project(camera);
    return [((v.x + 1) * W) / 2, ((1 - v.y) * H) / 2];
  };
  const tint = (i) => card.palette[rows[i].color];
  const ink = (i) => accent[rows[i].color];
  const pad = 60;
  function cubes() {
    // Fronts share a baseline. A fixed unit cube gets the checked cbrt scale
    // in all three axes, never a minimum-size clamp for small measurements.
    const az = 0.48;
    const sides = rows.map((row) => row.scale * 4.22);
    const gap = 1.08;
    const width = 1.4 * (sides[0] + sides[1]) + gap;
    const blocks = rows.map((row, i) => {
      const side = sides[i],
        cells = Math.max(3, Math.round(33 * row.scale));
      const g = block(scene, [1, 1, 1], tint(i), [cells, cells]);
      if (cells > 10)
        for (let k = 1; k < 10; k++) {
          const z = k / 10 - 0.5;
          line(
            g,
            [
              [-0.5, -0.5, z],
              [-0.5, 0.5, z],
              [0.5, 0.5, z],
              [0.5, -0.5, z],
            ],
            '#d1dbff',
            0.15,
          );
        }
      const center = (i === 0 ? -1 : 1) * (width / 2 - 0.7 * side);
      g.position.set(center * Math.cos(az), side / 2 + 0.027, -center * Math.sin(az));
      g.scale.setScalar(side);
      const { x, z } = g.position;
      pool(scene, x, z, side * 2.3 + 0.6, side * 2.3 + 0.6, tint(i), 0.43);
      pool(scene, x, z, side * 2.05, side * 2.05, '#03060b', 0.98);
      glow(g, tint(i), row.scale < 0.18 ? 6 : 1.7, 0, 0, 0, row.scale < 0.18 ? 0.88 : 0.15);
      return g;
    });
    return {
      az,
      el: 0.365,
      span: Math.max(ratio ? 9.4 : 8.6, ((width + 1.65) * H) / W),
      pivot: V(0, 2.1, 0),
      pose(t) {
        blocks.forEach((g) => {
          g.uniforms.t.value = t;
        });
      },
      labels() {
        blocks.forEach((g, i) => {
          const anchor = project(g.position.clone().add(V(0, sides[i] / 2 + 0.02, 0)));
          const x = i ? W - pad : pad,
            align = i ? 'right' : 'left';
          // A tiny cube sits beside the broad face of the larger one. Keep
          // its label above that face as the camera orbits.
          const y = rows[i].scale < 0.18 ? 66 : Math.max(66, Math.min(336, anchor[1] - 165));
          lead(c, anchor, x + (i ? -9 : 9), y + 73, ink(i), 2);
          write(c, rows[i].label, x, y, 36, ink(i), align, 620, 432);
          write(c, rows[i].display, x, y + 56, 47, ivory, align, 655, 430);
        });
        if (ratio) write(c, ratio, W / 2, 846, 49, ivory, 'center', 660, 670);
      },
    };
  }

  function boards(flow) {
    const w = flow ? 2.95 : 3.85,
      d = flow ? 1.94 : 2.42,
      h = flow ? 0.19 : 0.135;
    const height = flow ? 5.35 : 4.95;
    const symbols = flow
      ? ['matrix', 'route', 'wave', 'sliders', 'bell']
      : ['wave', 'bell', 'matrix', 'sliders', 'route', 'wave'];
    const plates = rows.map((row, i) => {
      const g = block(scene, [w, h, d], tint(i), [32, 3], 2);
      g.face = engrave(g, w, h, d, tint(i), row.symbol || symbols[i]);
      g.light = glow(g, tint(i), 1.5, w * 0.35, 0, d * 0.51, 0.35);
      return g;
    });
    pool(scene, 0, 0, 7, 4, '#030409');
    pool(scene, 0, 0, 5, 2.8, tint(count - 1), 0.38);
    const path = (i) => V(flow ? (i / (count - 1) - 0.5) * 1.6 : 0, 0.43 + height * (1 - i / (count - 1)), 0);
    const rails = [];
    if (flow)
      for (let lane = -1; lane <= 1; ++lane) {
        const nodes = [];
        for (let i = 0; i < count; ++i) {
          nodes.push(path(i).add(V(0.29 * lane, 0.03, 0.42)));
          if (i + 1 < count) nodes.push(path(i + 0.5).add(V(0.62 * (i % 2 ? 1 : -1) + 0.38 * lane, 0, 1.24)));
        }
        const curve = new T.CatmullRomCurve3(nodes);
        line(
          scene,
          curve.getPoints(120).map((p) => p.toArray()),
          amber,
          0.56,
        );
        rails.push({ curve, lane, packets: Array.from({ length: 5 }, () => packet(scene)) });
      }
    let focus;
    return {
      az: -0.52,
      el: flow ? 0.48 : 0.41,
      span: flow ? 9.05 : 8.7,
      pivot: V(flow ? 1.93 : 1.53, 0.43 + height / 2, 0.2),
      pose(t, u) {
        const spread = flow || poster ? 1 : spring(t * 6.5);
        const spacing = 0.21 + (height / (count - 1) - 0.21) * spread;
        focus = clamp((u - (flow || poster ? 0.08 : 0.24)) / (flow || poster ? 0.82 : 0.65)) * (count - 1);
        plates.forEach((g, i) => {
          const power = 1 - clamp(Math.abs(i - focus));
          const lit = Math.max(poster ? 1 - spring(t * 6) : 0, 0.5 - 0.5 * Math.cos(Math.PI * power));
          g.position.copy(path(i));
          g.position.y = 0.43 + height / 2 + ((count - 1) / 2 - i) * spacing;
          g.uniforms.power.value = 0.71 + 0.29 * lit;
          g.face.material.color.setScalar(0.49 + 0.51 * lit);
          g.light.material.opacity = 0.24 + 0.62 * lit;
        });
        rails.forEach(({ curve, lane, packets }) =>
          packets.forEach((g, i) => {
            g.position.copy(curve.getPointAt((i / packets.length + t * 0.26 + lane * 0.018 + 1) % 1));
          }),
        );
      },
      labels() {
        const x = 675;
        plates.forEach((g, i) => {
          const p = project(g.position.clone().add(V(w / 2, 0, d / 2)));
          const y = H * (0.14 + (0.72 * i) / (count - 1)),
            active = Math.abs(i - focus) <= 0.5;
          lead(c, p, x - 18, y, ink(i), 2);
          write(c, rows[i].label, x, y - 7, 36, active ? ink(i) : steel, 'left', 550, W - x - pad, true);
          write(c, rows[i].description, x, y + 36, 31, active ? ivory : steel, 'left', 500, W - x - pad);
        });
      },
    };
  }

  function bars() {
    const spacing = count === 2 ? 2.67 : 2.18;
    const bars = rows.map((row, i) => {
      const x = (i - (count - 1) / 2) * spacing,
        width = count === 2 ? 1.39 : 1.05;
      const g = block(scene, [width, 1, 1.12], tint(i), [4, 10], 1);
      g.position.x = x;
      pool(scene, x, 0, 2.7, 2.45, tint(i), 0.47);
      return g;
    });
    return {
      az: 0.14,
      el: 0.23,
      span: count === 4 ? 8.8 : 7.38,
      pivot: V(0, 2.4, 0),
      pose(t) {
        bars.forEach((g, i) => {
          const lift = poster ? 1 : 0.022 + 0.978 * spring(6.8 * (t - 0.115 * i));
          const height = 4.42 * rows[i].scale * lift;
          g.scale.y = height;
          g.position.y = height / 2 + 0.025;
          g.uniforms.t.value = t;
        });
      },
      labels() {
        bars.forEach((g, i) => {
          const [x, y] = project(V(g.position.x, g.scale.y + 0.05, 0));
          const [base] = project(V(g.position.x, 0, 0));
          const max = count === 2 ? 294 : 196;
          write(c, rows[i].display, x, y - 44, count === 2 ? 68 : 50, ink(i), 'center', 690, max);
          write(c, rows[i].label, base, H * 0.948, 34, ink(i), 'center', 590, max);
        });
      },
    };
  }

  const shot = {
    tensor_cube: cubes,
    exploded_stack: () => boards(false),
    pipeline_flow: () => boards(true),
    bar_risers: bars,
  }[card.type]();
  // The portrait master uses the film's 1080 × 900 projection. Fit the studio
  // between the two text regions for alternate delivery targets.
  const scale = Math.min(output.width / W, output.height / 1440);

  renderer.setSize(Math.round(W * scale), Math.round(H * scale), false);
  camera.aspect = W / H;
  camera.updateProjectionMatrix();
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
    c.font = weight + ' ' + px + 'px Inter';
    c.letterSpacing = -px * 0.045 + 'px';
    const fit = Math.min(1, 960 / c.measureText(text).width);
    c.font = weight + ' ' + px * fit + 'px Inter';
    c.letterSpacing = -px * fit * 0.045 + 'px';
    c.fillStyle = color;
    c.fillText(text, pad, y, 960);
    c.restore();
  }
  return function draw(sec) {
    const t = Math.max(0, Math.min(card.seconds, sec)),
      u = t / card.seconds;
    const progress = spring(4.25 * u) / spring(4.25);
    const az = shot.az + (dolly.yaw * progress * Math.PI) / 180;
    const el = shot.el + (dolly.pitch * progress * Math.PI) / 180;
    const distance =
      shot.span / (1 + (dolly.zoom - 1) * progress) / 2 / Math.tan((camera.fov * Math.PI) / 360);
    camera.position
      .set(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el))
      .multiplyScalar(distance)
      .add(shot.pivot);
    camera.lookAt(shot.pivot);
    camera.updateMatrixWorld();
    shot.pose(t, u);
    renderer.render(scene, camera);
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
    shot.labels();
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
    c.restore();
  };
};
