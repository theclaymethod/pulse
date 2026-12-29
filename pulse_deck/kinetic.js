// All times are pulse-local seconds. A track is a function of time, never a frame accumulator.
const FRAME = 1 / 60;
const SPLIT_LEAD = 0.06;
const STAGGER_EASE = 0.2;
const MASK_PAD = 0.16;
const DIGIT_PITCH = 118;
// At exactly 1 Chrome drops the element's effect layer, and glyph edges then depend on the previous seek.
const OPAQUE = 0.9999;

const segmenter = new Intl.Segmenter(undefined, {granularity: 'grapheme'});
const graphemes = text => Array.from(segmenter.segment(text), part => part.segment);
const smooth = u => { const x = _clamp01(u); return x * x * (3 - 2 * x); };

function oscillator(t, {stiffness, damping, mass}, x = 0, v = 0, goal = 1) {
  if (t <= 0) return [x, v];
  const a = damping / (2 * mass), k = stiffness / mass, d = k - a * a;
  const w = Math.sqrt(Math.abs(d)), y = x - goal;
  let c, s;
  if (d < 0) {
    // Real poles. Factoring the slow root avoids cancellation and cosh overflow.
    const slow = Math.exp(-k * t / (a + w)), fast = Math.exp(-(a + w) * t);
    c = (slow + fast) / 2;
    s = slow * -Math.expm1(-2 * w * t) / (2 * w);
  } else {
    const decay = Math.exp(-a * t);
    c = decay * Math.cos(w * t);
    s = decay * (w === 0 ? t : Math.sin(w * t) / w);
  }
  return [goal + y * c + (v + a * y) * s, v * c - (a * v + k * y) * s];
}

function bezier(u, [x1, y1, x2, y2]) {
  const point = (a, b, s) => ((3 * a - 3 * b + 1) * s + 3 * b - 6 * a) * s * s + 3 * a * s;
  const slope = (a, b, s) => (3 * (3 * a - 3 * b + 1) * s + 2 * (3 * b - 6 * a)) * s + 3 * a;
  let low = 0, high = 1, s = u;
  for (let i = 0; i < 48; i++) {
    const error = point(x1, x2, s) - u;
    if (Math.abs(error) < 1e-13) break;
    if (error > 0) high = s; else low = s;
    const next = s - error / slope(x1, x2, s);
    s = next > low && next < high ? next : (low + high) / 2;
  }
  return [point(y1, y2, s), slope(y1, y2, s) / slope(x1, x2, s)];
}

function sampleMotion(m, t, x = 0, v = 0, goal = 1) {
  if (m.spring) {
    const state = oscillator(t, m.spring, x, v, goal), span = Math.abs(goal - x);
    // Below a ten-thousandth of the travel the spring is at rest, so type rasterizes untransformed.
    return Math.abs(state[0] - goal) < span * 1e-4 && Math.abs(state[1]) < span * 1e-2 ? [goal, 0] : state;
  }
  if (t < 0) return [x, 0];
  if (t >= m.duration) return [goal, 0];
  const u = t / m.duration;
  let p, speed;
  if (m.bezier) [p, speed] = bezier(u, m.bezier);
  else switch (m.ease) {
    case 'linear': p = u; speed = 1; break;
    case 'sine': p = (1 - Math.cos(Math.PI * u)) / 2; speed = Math.PI * Math.sin(Math.PI * u) / 2; break;
    case 'expo': p = (1 - 2 ** (-10 * u)) / (1 - 2 ** -10); speed = Math.LN2 * 10 * (1 / (1 - 2 ** -10) - p); break;
    default: p = 1 - (1 - u) ** 3; speed = 3 * (1 - u) ** 2;
  }
  // A Hermite term absorbs incoming velocity and vanishes, with its slope, at the end.
  const carry = v * (1 - u);
  return [x + (goal - x) * p + carry * t * (1 - u), (goal - x) * speed / m.duration + carry * (1 - 3 * u)];
}

// Gaps shrink along the wave while the first-to-last span stays exactly steps * step_ms.
function staggerDelay(stagger, i, n) {
  if (!stagger || n < 2) return 0;
  const fromCenter = k => Math.floor(Math.abs(k - (n - 1) / 2));
  const rank = stagger.origin === 'end' ? n - 1 - i : stagger.origin === 'center' ? fromCenter(i) : i;
  const steps = stagger.origin === 'center' ? fromCenter(0) : n - 1;
  const u = steps ? rank / steps : 0;
  return steps * u * (1 + STAGGER_EASE * (1 - u)) * stagger.step_ms / 1000;
}

// An exit finishes on the pulse's last frame, so nothing is left on screen at the cut.
function cueStart(m, seconds, n = 1) {
  if (m.cue !== 'exit') return m.at;
  const last = Math.max(staggerDelay(m.stagger, 0, n), staggerDelay(m.stagger, n - 1, n));
  const lead = m.kind === 'split_reveal' ? SPLIT_LEAD : 0;
  return Math.max(0, seconds - FRAME - m.duration - last - lead);
}

// Sample each previous segment at its interruption, carrying velocity into the next spring.
function cameraTrack(moves, seconds, rest = [[1, 0], [0, 0], [0, 0]]) {
  const keys = moves.map(m => ({m, at: cueStart(m, seconds)})).sort((a, b) => a.at - b.at);
  const evaluate = (key, t) => key ? key.initial.map(([x, v], i) =>
    sampleMotion(key.m, t - key.at, x, v, key.m.dolly[i])) : rest;
  keys.forEach((key, i) => { key.initial = evaluate(keys[i - 1], key.at); });
  return t => evaluate(keys.findLast(k => k.at <= t), t);
}

function motionUnits(title, splitChars) {
  // Preserve emphasis, space nodes and word wrapping. A grapheme may span multiple code points.
  const words = [], letters = [];
  const walker = document.createTreeWalker(title, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  const svg = title instanceof SVGElement;
  function unit(text) {
    const span = svg ? document.createElementNS(title.namespaceURI, 'tspan') : document.createElement('span');
    span.textContent = text;
    span.style.display = 'inline-block';
    span.style.whiteSpace = 'nowrap';
    return span;
  }
  for (const node of nodes) {
    const fragments = node.data.split(/(\s+)/u).map(text => {
      if (!text.trim()) return text;
      const word = unit(splitChars ? '' : text);
      words.push(word);
      if (splitChars) {
        const chars = graphemes(text).map(unit);
        word.append(...chars);
        chars.forEach((ch, i) => {
          ch.center = i - (chars.length - 1) / 2;
          letters.push(ch);
        });
      }
      return word;
    });
    node.replaceWith(...fragments);
  }
  if (svg) {
    // SVG tspans ignore CSS transforms. Use positioned text groups with the original advances.
    const items = splitChars ? letters : words;
    const boxes = items.map(el => el.getStartPositionOfChar(0));
    const group = document.createElementNS(title.namespaceURI, 'g');
    group.style.transformBox = 'fill-box';
    group.style.transformOrigin = 'center';
    const parents = new Map();
    if (splitChars) {
      for (const word of words) {
        const row = group.cloneNode(false);
        parents.set(word, row);
        group.append(row);
      }
    }
    for (const [i, el] of items.entries()) {
      const piece = title.cloneNode(false);
      piece.textContent = el.textContent;
      piece.removeAttribute('textLength');
      piece.setAttribute('x', boxes[i].x);
      piece.setAttribute('y', boxes[i].y);
      piece.setAttribute('text-anchor', 'start');
      piece.style.transformBox = 'fill-box';
      piece.style.transformOrigin = 'center';
      piece.center = el.center;
      (parents.get(el.parentNode) || group).append(piece);
      items[i] = piece;
    }
    title.replaceWith(group);
    return {words: splitChars ? [...parents.values()] : words, letters, title: group};
  }
  return {words, letters, title};
}

const ORIGIN = {word_slam: '50% 85%', char_cascade: '0% 85%'};

// q is the signed distance left to travel: 1 is offstage, 0 is set type, below 0 is overshoot.
const POSE = {
  word_slam(pose, q, exit) {
    pose.move.push(`translateY(${(exit ? -0.24 : -0.38) * q}em) scale(${1 + 0.06 * q})`);
    pose.opacity *= exit ? smooth(1 - q) : smooth((1 - q) / 0.3);
  },
  mask_rise(pose, q, exit, el) {
    pose.move.push(`translateY(calc(${(exit ? -100 : 100) * q}% + ${(exit ? -MASK_PAD : MASK_PAD) * q}em))`);
    (exit ? pose.top : pose.bottom).push(`calc(${100 * q}% + ${MASK_PAD * (q - 1)}em)`);
    if (!exit) {
      pose.tracking -= 0.025 * q;
      pose.move.push(`translateX(${0.0125 * q * el.graphemes}em)`);
    }
  },
  char_cascade(pose, q, exit) {
    pose.move.push(`translateY(${(exit ? -0.3 : 0.5) * q}em) rotate(${(exit ? -3 : 6) * q}deg)`);
    pose.opacity *= exit ? smooth(1 - q) : smooth((1 - q) / 0.45);
  },
  track_expand(pose, q, exit, el) {
    pose.move.push(`translate(${el.center * (0.09 - 0.1 * q)}em, ${(exit ? -0.08 : 0.12) * q}em)`);
    const lag = 0.12 * Math.abs(el.center) / el.reach;
    pose.opacity *= exit ? smooth(1 - q) : smooth((1 - q - lag) / 0.28);
  },
  split_reveal(pose, q) {
    const edge = `calc(${50 * q}% + ${MASK_PAD * (q - 1)}em)`;
    pose.top.push(edge);
    pose.bottom.push(edge);
    pose.open = Math.min(pose.open, 1 - q);
  },
};

// Two hairlines start as one rule at the middle, then ride the edges of the opening.
function divider(title) {
  const svg = title instanceof SVGElement;
  const size = parseFloat(getComputedStyle(svg ? title.querySelector('text') || title : title).fontSize);
  const weight = Math.max(2, size * 0.014);
  const box = svg ? title.getBBox() : {
    x: title.offsetLeft, y: title.offsetTop, width: title.offsetWidth, height: title.offsetHeight,
  };
  const top = box.y + (box.height - weight) / 2, travel = box.height / 2 + MASK_PAD * size;
  const edges = [-1, 1].map(side => {
    let rule;
    if (svg) {
      rule = document.createElementNS(title.namespaceURI, 'rect');
      for (const [k, v] of Object.entries({x: box.x, y: top, width: box.width, height: weight})) rule.setAttribute(k, v);
      const paint = title.querySelector('text') || title;
      rule.setAttribute('fill', getComputedStyle(paint).fill);
      rule.style.transformBox = 'fill-box';
    } else {
      rule = document.createElement('div');
      rule.style.cssText = `position:absolute;left:${box.x}px;top:${top}px;width:${box.width}px;height:${weight}px`;
      rule.style.background = getComputedStyle(title).color;
    }
    rule.dataset.pulseDivider = '';
    rule.style.transformOrigin = 'center';
    title.after(rule);
    return {rule, side};
  });
  return (drawn, open) => {
    for (const {rule, side} of edges) {
      rule.style.transform = `translateY(${side * travel * open}px) scaleX(${drawn})`;
      rule.style.opacity = 1 - smooth((open - 0.35) / 0.5);
    }
  };
}

function headlineTrack(title, moves, seconds) {
  title.style.animation = 'none';
  const isLetter = m => m.kind === 'char_cascade' || m.kind === 'track_expand';
  const units = motionUnits(title, moves.some(isLetter));
  const tracks = new Map();
  for (const m of moves) {
    const elements = m.kind === 'split_reveal' ? [units.title] : isLetter(m) ? units.letters : units.words;
    elements.forEach((el, i) => {
      const at = cueStart(m, seconds, elements.length) + staggerDelay(m.stagger, i, elements.length);
      if (!tracks.has(el)) tracks.set(el, []);
      tracks.get(el).push({m, at});
      if (ORIGIN[m.kind]) el.style.transformOrigin = ORIGIN[m.kind];
    });
  }
  const reach = Math.max(1, ...units.letters.map(el => Math.abs(el.center)));
  for (const el of units.letters) el.reach = reach;
  for (const [el, actions] of tracks) {
    if (!actions.some(({m}) => m.kind === 'mask_rise')) continue;
    const css = getComputedStyle(el);
    el.graphemes = graphemes(el.textContent).length;
    el.em = parseFloat(css.fontSize);
    el.spacing = parseFloat(css.letterSpacing) || 0;
    // The word keeps its set width, so tightening its tracking never reflows the line.
    // Measure layout before the parent band’s scaleX(0) entrance transform.
    if (!(el instanceof SVGElement)) el.style.width = css.width;
  }
  const splits = moves.filter(m => m.kind === 'split_reveal').map(m => ({m, at: cueStart(m, seconds)}));
  const rule = splits.length ? divider(units.title) : null;
  return t => {
    for (const [el, actions] of tracks) {
      const pose = {move: [], opacity: 1, top: [], bottom: [], tracking: 0, open: 1};
      for (const {m, at} of actions) {
        const exit = m.cue === 'exit', lead = m.kind === 'split_reveal' && !exit ? SPLIT_LEAD : 0;
        const [p] = sampleMotion(m, t - at - lead);
        const q = exit ? p : 1 - p;
        if (q !== 0 || m.kind === 'track_expand') POSE[m.kind](pose, q, exit, el);
      }
      const inset = side => side.length ? 'max(-100%, ' + side.join(', ') + ')' : '-100%';
      el.style.transform = pose.move.join(' ') || 'none';
      el.style.opacity = Math.min(pose.opacity, OPAQUE);
      el.style.clipPath = pose.top.length || pose.bottom.length ?
        `inset(${inset(pose.top)} -100% ${inset(pose.bottom)} -100%) fill-box` : 'none';
      if (el.em) el.style.letterSpacing = el.spacing + pose.tracking * el.em + 'px';
      if (rule && el === units.title) {
        const drawn = splits.reduce((width, {m, at}) => {
          // The rule moves at twice the pace: drawn ahead of the opening, withdrawn once it has closed.
          const exit = m.cue === 'exit';
          const [p] = sampleMotion(m, 2 * (exit ? t - at - SPLIT_LEAD - m.duration / 2 : t - at));
          return width * (exit ? 1 - p : p);
        }, 1);
        rule(_clamp01(drawn), _clamp01(pose.open));
      }
    }
  };
}

// The text nodes always spell the current reading. Neighbouring digits are generated content.
function odometer(number, from, to) {
  const d = number.dataset, dec = Number(d.dec), unit = 10 ** dec;
  const grouped = /\d,\d{3}/.test(d.final);
  const spell = value => {
    const body = Math.abs(value).toFixed(dec);
    return grouped ? body.replace(/\B(?=(\d{3})+(?!\d))/, ',') : body;
  };
  const digits = value => Math.max(dec + 1, String(Math.round(Math.abs(value) * unit)).length);
  const settled = digits(to), count = Math.max(settled, digits(from));
  const reading = value => d.prefix + (value < 0 ? '-' : '') + spell(value) + d.suffix;
  if (from * to < 0 || dec > 6 || !Number.isSafeInteger(Math.round(to * unit)) || (grouped && Math.max(from, to) >= 1e6) ||
      reading(to) !== d.final) return null;

  const node = (text, cls) => {
    const el = document.createElement('span');
    el.textContent = text;
    if (cls) el.className = cls;
    number.append(el);
    return el;
  };
  number.textContent = '';
  const probe = node('0000000000');
  probe.style.whiteSpace = 'nowrap';
  const advance = probe.offsetWidth / 10;
  probe.remove();
  node(d.prefix + (from < 0 || to < 0 ? '-' : ''));
  const columns = [];
  for (let k = count - 1; k >= 0; k--) {
    const cell = node('', 'pulse-digit'), face = document.createElement('span');
    cell.append(face);
    columns.push({k, cell, face, mark: grouped && k === dec + 3 ? node('') : null});
    if (dec && k === dec) node('.');
  }
  node(d.suffix);

  return (value, velocity) => {
    const position = Math.abs(value) * unit, ticks = Math.round(position);
    // Cubing the offset dwells on each figure and snaps between them. Past 30 figures a second it only flickers.
    const legible = 1 - smooth((Math.abs(velocity) * unit - 12) / 18);
    const shown = k => k <= dec || ticks >= 10 ** k;
    for (const {k, cell, face, mark} of columns) {
      const place = 10 ** k, digit = Math.floor(ticks / place) % 10;
      // Higher columns turn only while the ones below pass from nine to zero.
      const turned = k ? Math.floor(position / place) + Math.max(0, position % place - place + 1) : position;
      const off = turned - Math.floor(ticks / place);
      const roll = 4 * off ** 3 * legible;
      face.textContent = shown(k) ? digit : '';
      face.dataset.above = roll < 0 && shown(k) && (k <= dec || ticks - place >= place) ? (digit + 9) % 10 : '';
      face.dataset.below = roll > 0 ? (digit + 1) % 10 : '';
      face.style.transform = roll ? `translateY(${-DIGIT_PITCH * roll}%)` : 'none';
      cell.style.width = advance * (k < settled ? 1 : smooth(turned)) + 'px';
      if (mark) mark.textContent = shown(k) ? ',' : '';
    }
  };
}

function setupKinetic() {
  const stage = document.querySelector('[data-pulse-motion]');
  if (!stage) return () => {};
  const {actions, seconds} = JSON.parse(stage.dataset.pulseMotion);
  document.body.style.backgroundColor = getComputedStyle(stage).backgroundColor;
  // Skia snaps an axis-aligned baseline to whole pixels, so slow moves judder. This imperceptible tilt opts out.
  if (!stage.querySelector('.plate, .demo-region')) stage.style.rotate = '0.03deg';
  const byKind = kind => actions.filter(m => m.kind === kind);
  const updates = [];
  const title = stage.querySelector('.hero,h1,.edubox svg text,.card .mid,.card .tag.plain');
  const type = actions.filter(m => !['morph_num', 'camera_dolly', 'path_draw'].includes(m.kind));
  const number = stage.querySelector('[data-anim-num]');
  if (stage.classList.contains('type-poster')) {
    // Size once, before any transforms. Digit changes never reflow the headline.
    for (const el of [title, number, ...stage.querySelectorAll('.choice')].filter(Boolean)) {
      el.style.fontSize = '100px';
      const w = stage.querySelector('.hookwrap').clientWidth;
      const pad = el === title && byKind('track_expand').length ? 0.75 : 0.91;
      const cap = stage.clientHeight * (el === number ? 0.55 : number || el !== title ? 0.19 : 0.36);
      const titleCap = parseFloat(getComputedStyle(stage).getPropertyValue('--title-cap')) * innerWidth;
      el.style.fontSize = Math.min(cap, el === title && titleCap ? titleCap : Infinity, 100 * pad * w / el.offsetWidth) + 'px';
    }
  }
  if (type.length && title) updates.push(headlineTrack(title, type, seconds));
  if (byKind('camera_dolly').length) {
    const camera = cameraTrack(byKind('camera_dolly'), seconds);
    updates.push(t => {
      const [[scale], [x], [y]] = camera(t);
      stage.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
    });
  }
  const progress = (moves, t) => moves.reduce(([value, speed], m) => {
    const [p, v] = sampleMotion(m, t - cueStart(m, seconds));
    const [next, rate] = m.cue === 'exit' ? [1 - p, -v] : [p, v];
    return [value * next, speed * next + value * rate];
  }, [1, 0]);
  const counters = byKind('morph_num');
  if (counters.length && number) {
    number.removeAttribute('data-anim-num');
    const d = number.dataset, from = Number(d.from), to = Number(d.to);
    const wheel = number instanceof SVGElement ? null : odometer(number, from, to);
    updates.push(t => {
      const [raw, speed] = progress(counters, t);
      // An overshooting curve must not print a figure the evidence never reached.
      const p = _clamp01(raw), value = from + (to - from) * p;
      if (wheel) wheel(value, p === raw ? (to - from) * speed : 0);
      else number.textContent = p === 1 ? d.final : _fmtNum(value, Number(d.dec), d.prefix, d.suffix, false);
    });
  }
  const strokes = byKind('path_draw');
  if (strokes.length) {
    const paths = stage.querySelectorAll(stage.querySelector('.pulse-stroke') ? '.pulse-stroke path' : 'svg path[stroke]');
    for (const el of paths) {
      el.style.animation = 'none';
      el.setAttribute('pathLength', '1');
      el.style.strokeDasharray = '1 1';
    }
    updates.push(t => {
      const p = _clamp01(progress(strokes, t)[0]);
      for (const el of paths) {
        el.style.strokeDashoffset = 1 - p;
        el.style.visibility = p === 0 ? 'hidden' : 'visible';
      }
    });
  }
  return t => { for (const update of updates) update(t); };
}
