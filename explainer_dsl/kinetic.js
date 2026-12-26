// All times are beat-local seconds. A track is a function of time, never a frame accumulator.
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

function sampleMotion(m, t, x = 0, v = 0, goal = 1) {
  if (m.spring) return oscillator(t, m.spring, x, v, goal);
  if (t < 0) return [x, 0];
  if (t >= m.duration) return [goal, 0];
  const u = t / m.duration;
  let p, speed;
  switch (m.ease) {
    case 'linear': p = u; speed = 1; break;
    case 'sine': p = (1 - Math.cos(Math.PI * u)) / 2; speed = Math.PI * Math.sin(Math.PI * u) / 2; break;
    case 'expo': p = (1 - 2 ** (-10 * u)) / (1 - 2 ** -10); speed = Math.LN2 * 10 * (1 / (1 - 2 ** -10) - p); break;
    default: p = 1 - (1 - u) ** 3; speed = 3 * (1 - u) ** 2;
  }
  return [x + (goal - x) * p, (goal - x) * speed / m.duration];
}

function staggerDelay(stagger, i, n) {
  if (!stagger) return 0;
  const rank = stagger.origin === 'end' ? n - 1 - i :
    stagger.origin === 'center' ? Math.floor(Math.abs(i - (n - 1) / 2)) : i;
  return rank * stagger.step_ms / 1000;
}

function cueStart(m, seconds, n = 1) {
  if (m.cue !== 'exit') return m.at;
  const last = Math.max(staggerDelay(m.stagger, 0, n), staggerDelay(m.stagger, n - 1, n));
  return Math.max(0, seconds - m.duration - last);
}

// Sample each previous segment at its interruption, carrying velocity into the next spring.
function cameraTrack(moves, seconds) {
  const keys = moves.map(m => ({m, at: cueStart(m, seconds)})).sort((a, b) => a.at - b.at);
  const rest = [[1, 0], [0, 0], [0, 0]];
  const evaluate = (key, t) => key ? key.initial.map(([x, v], i) =>
    sampleMotion(key.m, t - key.at, x, v, key.m.dolly[i])) : rest;
  keys.forEach((key, i) => { key.initial = evaluate(keys[i - 1], key.at); });
  return t => evaluate(keys.findLast(k => k.at <= t), t);
}

function motionUnits(title, splitChars) {
  // Preserve emphasis, space nodes and word wrapping. A grapheme may span multiple code points.
  const words = [], letters = [];
  const segmenter = new Intl.Segmenter(undefined, {granularity: 'grapheme'});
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
        const chars = Array.from(segmenter.segment(text), part => unit(part.segment));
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
    });
  }
  return t => {
    for (const [el, actions] of tracks) {
      let transform = '', opacity = 1, bottom = 0, top = 0, split = 0;
      for (const {m, at} of actions) {
        const [p] = sampleMotion(m, t - at);
        const exit = m.cue === 'exit', q = exit ? p : 1 - p;
        const visible = _clamp01(1 - q);
        switch (m.kind) {
          case 'word_slam':
            transform += ' translateY(' + (-0.42 * q) + 'em) scale(' + (1 + 0.9 * q) + ')';
            opacity *= _clamp01(visible * 2);
            break;
          case 'mask_rise':
            transform += ' translateY(' + ((exit ? -1 : 1) * q * 100) + '%)';
            if (exit) top = (1 - visible) * 100;
            else bottom = (1 - visible) * 100;
            break;
          case 'char_cascade':
            transform += ' translateY(' + (q * 0.93) + 'em) rotate(' + (q * 19) + 'deg)';
            opacity *= _clamp01(visible * 1.5);
            break;
          case 'track_expand':
            transform += ' translateX(' + (el.center * (0.1 - q * 0.13)) + 'em)';
            break;
          case 'split_reveal':
            split = Math.max(split, (1 - visible) * 50);
            transform += ' scaleY(' + (1 + q * 0.65) + ')';
            break;
        }
      }
      el.style.transform = transform || 'none';
      el.style.opacity = opacity;
      el.style.clipPath = top || bottom || split ?
        'inset(' + (split + top) + '% -100% ' + (split + bottom) + '% -100%) fill-box' : 'none';
    }
  };
}

function setupKinetic() {
  const stage = document.querySelector('[data-beat-motion]');
  if (!stage) return () => {};
  const {actions, seconds} = JSON.parse(stage.dataset.beatMotion);
  document.body.style.backgroundColor = getComputedStyle(stage).backgroundColor;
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
      el.style.fontSize = Math.min(cap, 100 * pad * w / el.offsetWidth) + 'px';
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
  const progress = (moves, t) => moves.reduce((v, m) => {
    const [p] = sampleMotion(m, t - cueStart(m, seconds));
    return v * (m.cue === 'exit' ? 1 - p : p);
  }, 1);
  const counters = byKind('morph_num');
  if (counters.length && number) {
    number.removeAttribute('data-anim-num');
    const d = number.dataset, from = Number(d.from), to = Number(d.to);
    updates.push(t => {
      const p = progress(counters, t);
      number.textContent = p === 1 ? d.final : _fmtNum(from + (to - from) * p,
        Number(d.dec), d.prefix, d.suffix, false);
    });
  }
  const strokes = byKind('path_draw');
  if (strokes.length) {
    const paths = stage.querySelectorAll(stage.querySelector('.beat-stroke') ? '.beat-stroke path' : 'svg path[stroke]');
    for (const el of paths) {
      el.style.animation = 'none';
      el.setAttribute('pathLength', '1');
      el.style.strokeDasharray = '1 1';
    }
    updates.push(t => {
      const p = _clamp01(progress(strokes, t));
      for (const el of paths) {
        el.style.strokeDashoffset = 1 - p;
        el.style.visibility = p === 0 ? 'hidden' : 'visible';
      }
    });
  }
  return t => { for (const update of updates) update(t); };
}
