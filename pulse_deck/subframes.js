// Closed arithmetic over the checked JSON expression tree. No code generation.
window.welchValue = function value(expr, t, u) {
  if (typeof expr === 'number') return expr;
  if (expr === 't') return t;
  if (expr === 'u') return u;
  const [op, left, right] = expr;
  const a = value(left, t, u),
    b = right === undefined ? 0 : value(right, t, u);
  switch (op) {
    case '+':
      return a + b;
    case '-':
      return a - b;
    case '*':
      return a * b;
    case '/':
      return a / b;
    case 'sin':
      return Math.sin(a);
    case 'cos':
      return Math.cos(a);
    case 'abs':
      return Math.abs(a);
    case 'fract':
      return a - Math.floor(a);
    default:
      throw Error('Unknown subframe operator');
  }
};
window.welchSubframe = function (c, { kind, options: o }, ink) {
  const paper = '#F4EFE6',
    muted = '#BACADC',
    base = '#0B1220',
    steel = '#31425A',
    amber = '#F2A93B',
    mint = '#6EE3A8';
  const clamp = (x) => Math.max(0, Math.min(1, x)),
    mix = (a, b, f) => a + (b - a) * f;
  const smooth = (x) => {
    x = clamp(x);
    return x * x * (3 - 2 * x);
  };
  const text = (s, x, y, size, color = paper, max = 700, align = 'center') => {
    c.font = '500 ' + size + 'px Plex';
    c.textAlign = align;
    c.textBaseline = 'middle';
    c.fillStyle = color;
    c.fillText(s, x, y, max);
  };
  function rect(x, y, w, h, color) {
    c.fillStyle = color;
    c.fillRect(x, y, w, h);
  }
  function outline(x, y, w, h, color, width = 3) {
    c.strokeStyle = color;
    c.lineWidth = width;
    c.strokeRect(x, y, w, h);
  }
  function stroke(points, color, width = 4) {
    c.beginPath();
    points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.strokeStyle = color;
    c.lineWidth = width;
    c.stroke();
  }
  function dot(x, y, r, color) {
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fillStyle = color;
    c.fill();
  }
  const range = (n, fn) => Array.from({ length: n }, (_, i) => fn(i));
  const bin = (k, n) => k.toString(2).padStart(n, '0');
  const hex = (k) => k.toString(16).toUpperCase().padStart(2, '0');
  const pace = o.rate ?? 2;
  const phase = (t) => t * pace + (o.phase ?? 0);
  const grid = (n = 12) => {
    for (let j = 0; j <= n; j++)
      stroke(
        [
          [48, 56 + (j * 400) / n],
          [720, 56 + (j * 400) / n],
        ],
        steel,
        1.8,
      );
    for (let i = 0; i <= n; i++)
      stroke(
        [
          [48 + (i * 672) / n, 56],
          [48 + (i * 672) / n, 456],
        ],
        steel,
        1.8,
      );
  };
  function matrix(q) {
    const n = o.size ?? 6,
      step = Math.floor(q) % (n * n),
      row = Math.floor(step / n),
      col = step % n;
    const slice = kind === 'tensor_slice';
    const A = (i, k) => ((i + 2 * k + 1) % 5) - 2,
      B = (k, j) => ((k + 3 * j + 2) % 5) - 2;
    const channel = (i, j) => ((i * 13 + j * 33 + Math.floor(q / (n * n)) * 17) % 256) - 128;
    const cells = (x, index) => {
      const size = 208 / n;
      for (let i = 0; i < n; i++)
        for (let j = 0; j < n; j++) {
          const active = index === 0 ? i === row : index === 1 ? j === col : i === row && j === col;
          const value =
            index === 0
              ? slice
                ? channel(i, j)
                : A(i, j)
              : index === 1
                ? B(i, j)
                : slice
                  ? channel(i, j) * B(i, j)
                  : range(n, (k) => A(i, k) * B(k, j)).reduce((a, b) => a + b, 0);
          const px = x + j * size,
            py = 133 + i * size;
          rect(px, py, size - 2, size - 2, active ? (index === 1 ? amber : ink) : steel);
          text(
            String(value),
            px + size * 0.48,
            py + size * 0.5,
            Math.min(30, size * 0.72),
            active ? base : muted,
            size - 4,
          );
        }
    };
    cells(25, 0);
    cells(280, 1);
    cells(535, 2);
    text('×', 256, 240, 42);
    text('=', 512, 240, 42);
    text(
      slice ? 'INT8 · ' + ['R', 'G', 'B', 'A'][Math.floor(q / (n * n)) % 4] : 'Row × column',
      384,
      66,
      40,
      ink,
    );
    const terms = slice
      ? [channel(row, col) + ' × ' + B(row, col)]
      : range(n, (k) => '(' + A(row, k) + '×' + B(k, col) + ')');
    text(terms.join(' + '), 384, 425, 33, paper, 690);
  }
  function memory(q) {
    const banks = o.banks ?? 64,
      bytes = o.bank_bytes ?? 16384,
      side = Math.ceil(Math.sqrt(banks)),
      size = 424 / side;
    const bank = (k) => (((k * 17 + Math.floor(k / 17)) % banks) + banks) % banks;
    const pos = (k) => [42 + ((k % side) + 0.5) * size, 44 + (Math.floor(k / side) + 0.5) * size];
    const now = bank(Math.floor(q)),
      last = bank(Math.floor(q) - 1),
      v = q % 1;
    for (let i = 0; i < banks; i++) {
      const [x, y] = pos(i);
      rect(
        x - size * 0.45,
        y - size * 0.45,
        size * 0.89,
        size * 0.89,
        i === now ? amber : i === last ? ink : steel,
      );
      text(i, x, y, Math.min(36, size * 0.52), i === now || i === last ? base : paper);
    }
    const [x, y] = pos(last),
      [tx, ty] = pos(now),
      mx = (x + tx) / 2 + 45,
      my = Math.max(25, (y + ty) / 2 - 74);
    const at = (f) => [
      (1 - f) ** 2 * x + 2 * f * (1 - f) * mx + f * f * tx,
      (1 - f) ** 2 * y + 2 * f * (1 - f) * my + f * f * ty,
    ];
    stroke(
      range(33, (i) => at(i / 32)),
      amber,
      4,
    );
    dot(...at(v), 10, paper);
    outline(
      tx - size * 0.49,
      ty - size * 0.49,
      size * 0.98,
      size * 0.98,
      paper,
      2 + 3 * Math.sin(v * Math.PI),
    );
    text('Bank', 606, 100, 36, muted);
    text(now, 606, 182, 78, amber);
    text('Offset', 606, 295, 34, muted);
    text(Math.floor(bytes * v).toLocaleString('en-US') + ' B', 606, 358, 40, ink, 232);
    rect(508, 410, 196, 8, steel);
    rect(508, 410, 196 * v, 8, ink);
  }
  function stream(q) {
    const header = o.header ?? 'SFNT',
      binary = kind === 'bitstream';
    const body = range(64, (i) => (i < header.length ? header.charCodeAt(i) % 256 : (i * 29 + 11) % 256));
    const sum = body.reduce((a, b) => a + b, 0) % 256;
    text(header + '  →  header', 40, 61, 36, ink, 330, 'left');
    text('Σ mod 256 = ' + hex(sum), 725, 61, 31, amber, 303, 'right');
    c.save();
    c.beginPath();
    c.rect(30, 109, 708, 361);
    c.clip();
    const cols = binary ? 3 : 8;
    for (let j = 0; j < 8; j++)
      for (let i = 0; i < cols; i++) {
        const index = ((Math.floor(q) + j) * cols + i) % 64;
        const v = body[index],
          x = 40 + ((i + 0.5) * 688) / cols,
          y = 138 + (j - (q % 1)) * 58;
        text(binary ? bin(v, 8) : hex(v), x, y, 38, index < header.length ? amber : j === 2 ? ink : muted);
      }
    c.restore();
    outline(32, 225 - (q % 1) * 58, 704, 58, ink);
  }
  function trace(q) {
    const lines = o.lines ?? ['read index', 'match rule', 'emit glyph'];
    const h = 408 / lines.length;
    lines.forEach((line, i) => {
      const active = Math.floor(q) % lines.length === i,
        y = 52 + (i + 0.5) * h;
      if (active) {
        rect(40, y - h * 0.42, 688, h * 0.84, ink);
        text('→', 87, y, 42, base);
      }
      text(line, 135, y, Math.min(50, h * 0.61), active ? base : paper, 563, 'left');
      if (active) rect(40, y + h * 0.42 - 5, 688 * (q % 1), 5, paper);
    });
  }
  function telemetry(q) {
    const shader = kind === 'shader_graph';
    const metric = o.metric ?? 'wave';
    grid();
    const wave = (x) => Math.sin(x * 14 - q * 2);
    if (metric === 'latency') {
      for (let i = 0; i < 30; i++) {
        const h = 38 + 270 * Math.exp(-(((i - 14 - Math.sin(q) * 3) / 5) ** 2));
        rect(52 + i * 22, 450 - h, 17, h, ink);
      }
      text('Latency (ms)', 384, 107, 39);
      return;
    }
    const passes = o.passes ?? ['feImage', 'feColorMatrix', 'Transfer'];
    const stage = Math.floor(q) % passes.length;
    if (shader)
      passes.forEach((v, i) =>
        text(
          v,
          48 + (672 * (i + 0.5)) / passes.length,
          106,
          34,
          stage === i ? amber : paper,
          642 / passes.length,
        ),
      );
    if (metric === 'tokens') text(Math.round(130 + 34 * wave(0.7)) + ' tokens/s', 384, 126, 48, ink);
    const points = range(180, (i) => {
      const x = i / 179;
      return [48 + x * 672, 292 - 103 * wave(x) - 35 * Math.cos(65 * x - q)];
    });
    stroke(points, shader ? steel : ink, 6);
    if (shader)
      stroke(
        range(180, (i) => [
          points[i][0],
          292 - 103 * wave(i / 179) - 35 * Math.cos((65 * i) / 179 - q) * (1 - stage / (passes.length - 1)),
        ]),
        ink,
        7,
      );
    dot(...points[Math.floor((q % 1) * 179)], 9, amber);
  }
  function custom(t, u) {
    const value = (x) => clamp(window.welchValue(x, t, u));
    if (o.grid) grid(o.grid);
    o.bars?.forEach((expr, i) => {
      const w = 672 / o.bars.length,
        h = 400 * value(expr);
      rect(48 + w * (i + 0.09), 456 - h, w * 0.82, h, ink);
    });
    if (o.nodes) {
      const points = o.nodes.map(([x, y]) => [48 + 672 * value(x), 456 - 400 * value(y)]);
      stroke(points, paper, 6);
      points.forEach((p) => {
        dot(...p, 16, base);
        dot(...p, 11, amber);
      });
    }
  }
  // A single row-major byte controls every magnification, lookup and color pass.
  const palettes = [
    ['#9BBC0F', '#8BAC0F', '#306230', '#0F380F'],
    ['#E0E8D8', '#9AA894', '#4A5648', '#161A16'],
    ['#F8E8C8', '#E89050', '#A83828', '#281818'],
  ];
  const tile = o.tile ?? 27,
    positions = ['TL', 'TR', 'BL', 'BR'];
  const shade = (code, i) => (code >> (6 - 2 * i)) & 3;
  const bits = (i) => bin(shade(tile, i), 2);
  const at = (x, y, w, i) => [x + (i % 2) * w, y + (i >> 1) * w];
  function quad(code, x, y, w, pal, gap = 0) {
    for (let i = 0; i < 4; i++) rect(...at(x, y, w, i), w - gap, w - gap, pal[shade(code, i)]);
  }
  // Procedural lighthouse, mountain silhouettes, sun and water. This is an
  // original four-shade indexed image, independent of the host file system.
  function landscape() {
    const lcd = document.createElement('canvas');
    lcd.width = 160;
    lcd.height = 144;
    const ctx = lcd.getContext('2d', { alpha: false }),
      pal = palettes[0];
    const paint = (x, y, w, h, v) => {
      ctx.fillStyle = pal[v];
      ctx.fillRect(x, y, w, h);
    };
    const disc = (x, y, r, v) => {
      for (let j = -r; j <= r; j++) {
        const w = Math.floor(Math.sqrt(r * r - j * j));
        paint(x - w, y + j, w * 2 + 1, 1, v);
      }
    };
    paint(0, 0, 160, 144, 1);
    disc(115, 40, 20, 0);
    for (const [x, y] of [
      [16, 19],
      [64, 30],
      [124, 17],
    ]) {
      paint(x - 8, y, 31, 3, 0);
      paint(x, y - 3, 14, 3, 0);
      paint(x + 3, y - 5, 6, 2, 0);
    }
    for (let x = 0; x < 160; x++) {
      const y = Math.floor(75 - 14 * Math.sin(x * 0.062) - 7 * Math.cos(x * 0.135) - 3 * Math.sin(x * 0.2));
      paint(x, y, 1, 100, 2);
      paint(x, Math.floor(87 - 13 * Math.cos(x * 0.09)), 1, 80, 3);
    }
    paint(0, 91, 160, 53, 1);
    for (let j = 0; j < 210; j++) {
      const x = (j * 47 + j * j * 3) % 163,
        y = 92 + ((j * 29 + Math.floor(j / 11)) % 52);
      paint(x, y, 2 + (j % 12), 1, Math.abs(x - 112) < 19 ? 0 : 2);
    }
    for (let y = 0; y < 41; y++) {
      const w = 8 + Math.floor(y / 8);
      paint(76 - w, y + 44, 2 * w + 1, 1, 3);
      paint(78 - w, y + 44, 2 * w - 5, 1, y % 20 > 11 ? 2 : 0);
    }
    paint(65, 42, 23, 4, 3);
    paint(69, 30, 15, 13, 3);
    paint(71, 32, 11, 9, 0);
    paint(76, 32, 1, 9, 3);
    for (let j = 0; j < 9; j++) paint(76 - j, 22 + j, j * 2 + 1, 1, 3);
    paint(76, 17, 1, 6, 3);
    for (let j = 0; j < 3; j++) paint(73, 51 + 10 * j, 4, 6, 3);
    for (let j = 0; j < 11; j++) paint(56 - j * 2, 82 + j, 40 + j * 3, 3, 3);
    for (const [x, y, h] of [
      [11, 66, 49],
      [27, 84, 28],
      [41, 95, 24],
      [149, 91, 35],
      [134, 102, 24],
    ]) {
      for (let j = 0; j < h; j++) {
        const w = Math.floor(j * 0.29 + (j % 9) * 0.65);
        paint(x - w, y + j, 1 + 2 * w, 1, 3);
      }
      paint(x - 2, y + h, 5, 20, 3);
    }
    for (let x = 0; x < 160; x++) paint(x, Math.floor(134 - 17 * Math.cos(x * 0.045)), 1, 45, 3);
    for (let i = 0; i < 4; i++) paint(80 + (i % 2), 72 + (i >> 1), 1, 1, shade(tile, i));
    // Encode and draw the LCD through the very same atlas as the close-up.
    const shades = ctx.getImageData(0, 0, 160, 144).data;
    const index = new Map(pal.map((hex, i) => [parseInt(hex.slice(1, 3), 16), i]));
    const atlas = document.createElement('canvas');
    atlas.width = atlas.height = 32;
    const glyphs = atlas.getContext('2d', { alpha: false });
    for (let k = 0; k < 256; k++)
      for (let i = 0; i < 4; i++) {
        glyphs.fillStyle = pal[shade(k, i)];
        glyphs.fillRect((k % 16) * 2 + (i % 2), (k >> 4) * 2 + (i >> 1), 1, 1);
      }
    for (let y = 0; y < 144; y += 2)
      for (let x = 0; x < 160; x += 2) {
        const at = (y * 160 + x) * 4;
        const byte = [0, 4, 640, 644].reduce((n, offset) => (n << 2) | index.get(shades[at + offset]), 0);
        ctx.drawImage(atlas, (byte % 16) * 2, (byte >> 4) * 2, 2, 2, x, y, 2, 2);
      }
    return lcd;
  }
  const mode = o.mode ?? 'scan';
  const lcd = kind === 'glyph_tiles' && ['patch', 'frame', 'scan'].includes(mode) ? landscape() : null;
  function screen(t, u) {
    const scan = mode === 'scan',
      patch = mode === 'patch';
    const zoom = patch ? smooth((u - 0.37) / 0.43) : scan ? 1 - smooth((u - 0.055) / 0.455) : 0;
    const pixel = 3 * Math.pow(68, zoom);
    const x = 274 - 81 * pixel,
      y = 256 - 73 * pixel;
    const filled = scan ? Math.floor(5760 * smooth((u - 0.48) / 0.42)) : 5760;
    c.save();
    c.beginPath();
    c.rect(34, 40, 480, 432);
    c.clip();
    c.imageSmoothingEnabled = false;
    if (scan && filled < 5760) {
      // The selected patch stays visible as its neighbors come into view.
      // Paint complete rows plus precisely the filled prefix of the next row.
      c.globalAlpha = 0.21 + 0.79 * (1 - smooth((u - 0.19) / 0.31));
      c.drawImage(lcd, x, y, 160 * pixel, 144 * pixel);
      c.globalAlpha = 1;
      const row = Math.floor(filled / 80),
        col = filled % 80;
      c.save();
      c.beginPath();
      c.rect(x, y, 160 * pixel, row * 2 * pixel);
      c.rect(x, y + row * 2 * pixel, col * 2 * pixel, 2 * pixel);
      c.rect(274 - pixel, 256 - pixel, 2 * pixel, 2 * pixel);
      c.clip();
      c.drawImage(lcd, x, y, 160 * pixel, 144 * pixel);
      c.restore();
      rect(x, y + row * pixel * 2, col * pixel * 2, 3, amber);
      dot(x + col * pixel * 2, y + row * pixel * 2, 6, paper);
    } else c.drawImage(lcd, x, y, 160 * pixel, 144 * pixel);
    if (mode === 'frame') {
      const step = Math.floor(t * 7);
      for (let j = 0; j < 15; j++)
        rect(329 + ((j * 37 + step) % 85), 328 + ((j * 29) % 56), 6 + (j % 4) * 3, 3, palettes[0][0]);
    }
    if ((patch || (scan && filled < 5760)) && zoom < 0.95) {
      const s = Math.max(pixel, 9 + 4 * Math.sin(7 * t));
      outline(274 - s, 256 - s, 2 * s, 2 * s, base, 7);
      outline(274 - s, 256 - s, 2 * s, 2 * s, amber, 4);
    }
    c.restore();
    if (patch) {
      if (zoom > 0.96) {
        c.save();
        c.globalAlpha = clamp((zoom - 0.96) * 25);
        for (let i = 0; i < 4; i++) {
          const [px, py] = at(70, 52, 204, i),
            color = shade(tile, i) < 2 ? base : paper;
          outline(px, py, 204, 204, base, 4);
          text(positions[i], px + 102, py + 49, 35, color);
          text(shade(tile, i), px + 102, py + 130, 80, color);
        }
        c.restore();
      }
      text('Shade', 641, 77, 37, muted);
      palettes[0].forEach((col, i) => {
        rect(558, 128 + i * 85, 72, 68, col);
        text(i, 684, 162 + i * 85, 49);
      });
    } else {
      text(scan ? 'Glyphs' : 'Pixels', 637, 108, 36, muted);
      text(scan ? filled.toLocaleString('en-US') : '160', 637, 205, 54, paper, 215);
      text(scan ? 'of' : '×', 637, 279, 35, muted);
      text(scan ? '5,760' : '144', 637, 355, 54, mint, 211);
    }
  }
  function packing(u) {
    const p = palettes[0];
    quad(tile, 38, 35, 154, p, 4);
    for (let i = 0; i < 4; i++) {
      const [x, y] = at(38, 35, 154, i),
        code = shade(tile, i);
      const fade = smooth((u - 0.045 - i * 0.1) / 0.1),
        move = smooth((u - 0.46 - 0.068 * i) / 0.18);
      const color = code < 2 ? base : paper;
      text(positions[i], x + 75, y + 37, 29, color);
      text(code, x + 75, y + 99, 63, color);
      const cy = 71 + i * 76;
      text(code + '  →', 464, cy, 38, muted);

      c.save();
      c.globalAlpha = fade;
      if (fade > 0 && fade < 1) outline(x + 2, y + 2, 146, 146, paper, 6);
      text(bits(i), 634, cy, 46, move === 1 ? ink : i % 2 ? paper : amber);
      if (move > 0) {
        c.globalAlpha = move;
        text(bits(i), 108 + i * 126, mix(478, 423, move), mix(46, 64, move), i % 2 ? paper : amber);
      }
      c.restore();
    }
    stroke(
      [
        [40, 365],
        [724, 365],
      ],
      steel,
      3,
    );
    if (u > 0.83) {
      c.save();
      c.globalAlpha = smooth((u - 0.83) / 0.09);
      text('= ' + tile, 636, 423, 55, mint, 154);
      c.restore();
    }
  }
  function atlas(u, t) {
    const pal = palettes[0],
      x = 291,
      y = 33,
      s = 28;
    for (let k = 0; k < 256; k++) quad(k, x + (k % 16) * s, y + (k >> 4) * s, 13, pal);
    const loc = (k) => [x + (k % 16) * s - 2, y + (k >> 4) * s - 2];
    const v = smooth((u - 0.12) / 0.36),
      sample = Math.round(tile * v);
    const [tx, ty] = loc(sample);
    outline(tx, ty, 30, 30, base, 9);
    outline(tx, ty, 30, 30, amber, 4);
    text(bin(tile, 8), 140, 72, 38, paper, 251);
    text('= ' + tile, 140, 133, 53, amber);
    quad(tile, 39, 195, 102, pal, 2);
    if (v === 1) {
      const top = ty < 257 ? ty - 9 : ty + 40;
      stroke(
        [
          [245, 299],
          [269, 299],
          [269, top],
          [tx + 15, top],
          [tx + 15, ty < 257 ? ty : ty + 30],
        ],
        amber,
        3,
      );
      dot(tx + 15, top, 4 + Math.sin(t * 7), paper);
    }
    text('Glyph ' + tile, 140, 451, 37, ink, 250);
  }
  function assemble(u) {
    const pal = palettes[0];
    for (let i = 0; i < 4; i++) {
      const [x, y] = at(267, 56, 202, i),
        startY = 43 + i * 114;
      const q = smooth((u - 0.18 - 0.134 * i) / 0.19);
      const col = pal[shade(tile, i)];
      outline(52, startY, 89, 89, muted);
      text(positions[i], 96, startY + 45, 35);
      text('→', 194, startY + 45, 40, q > 0 ? ink : steel);
      outline(x, y, 197, 197, steel);
      if (q > 0) {
        const px = mix(52, x, q),
          py = mix(startY, y, q),
          s = mix(89, 197, q);
        rect(px, py, s, s, col);
        text(positions[i], px + s / 2, py + s / 2, 38, shade(tile, i) < 2 ? base : paper);
      }
    }
  }
  function palette(u) {
    const index = Math.min(2, Math.floor(clamp((u - 0.18) / 0.78) * 3));
    quad(tile, 34, 75, 184, palettes[index], 3);
    for (let i = 0; i < 4; i++) {
      const [x, y] = at(34, 75, 184, i);
      text(shade(tile, i), x + 90, y + 90, 66, shade(tile, i) < 2 ? base : paper);
    }
    ['DMG Green', 'Pocket Gray', 'Warm Amber'].forEach((name, j) => {
      const y = 59 + 142 * j;
      text(name, 577, y + 21, 34, index === j ? paper : muted, 306);
      palettes[j].forEach((col, i) => rect(439 + 70 * i, y + 54, 68, 57, col));
      if (index === j) outline(432, y + 47, 290, 71, amber, 4);
    });
  }
  return (t, u) => {
    c.save();
    rect(0, 0, 768, 512, base);
    const q = phase(t);
    switch (kind) {
      case 'matrix_mul':
      case 'tensor_slice':
        matrix(q);
        break;
      case 'memory_banks':
        memory(q);
        break;
      case 'glyph_tiles': {
        const clock = (u * pace) / 2 + (o.phase ?? 0),
          progress = clock > 1 ? clock % 1 : clock;
        if (mode === 'pack') packing(progress);
        else if (mode === 'atlas') atlas(progress, t);
        else if (mode === 'assemble') assemble(progress);
        else if (mode === 'palette') palette(progress);
        else screen(t, progress);
        break;
      }
      case 'bitstream':
      case 'hex_stream':
        stream(q);
        break;
      case 'shader_graph':
      case 'spark_telemetry':
        telemetry(q);
        break;
      case 'code_trace':
        trace(q);
        break;
      case 'custom_canvas':
        custom(q / 2, u);
        break;
    }
    c.restore();
  };
};
