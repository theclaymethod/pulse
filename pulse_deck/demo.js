// Product demo playback. Python resolves every cue, target and pose, so this only samples them at time t.
const SPOT_PAD = 12;
const SPOT_LEAD = 34;
const OUT_SECONDS = 0.24;
const FLATTEN = 0.3;
const PERSPECTIVE = 2600;
const CURSOR_PX = 58;
const SVG_NS = 'http://www.w3.org/2000/svg';
const ENTER = {duration: 0.41, bezier: [0.17, 0.09, 0.13, 1.02]};
const LEAVE = {duration: OUT_SECONDS, bezier: [0.3, 0, 0.8, 0.15]};
const PRESS = {duration: 0.3, spring: {stiffness: 920, damping: 39, mass: 0.8}};

const mix = (a, b, p) => a + (b - a) * p;
const ease = (curve, t) => sampleMotion(curve, t)[0];
const last = (items, t) => items.findLast(item => item.at <= t + 1e-6);

function put(parent, cls, tag = 'div') {
  const el = document.createElement(tag);
  el.className = cls;
  parent.append(el);
  return el;
}

function drawing(parent, cls, box, body) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', cls);
  svg.setAttribute('viewBox', box);
  svg.innerHTML = body;
  parent.append(svg);
  return svg;
}

function buildDevice(root, d, shadow) {
  const el = put(root, `device ${d.frame} shadow-${shadow}`);
  el.style.width = d.w + 'px';
  el.style.height = d.h + 'px';
  if (d.frame === 'macbook') put(el, 'base');
  const shell = put(el, 'shell');
  shell.style.borderRadius = d.inset.radius + 'px';
  const bar = d.frame === 'browser' ? put(shell, 'bar') : null;
  if (bar) {
    for (let i = 0; i < 3; i++) put(bar, 'light');
    put(bar, 'address');
    if (!d.js) put(bar, 'nojs').textContent = 'JavaScript off';
  }
  const screen = put(shell, 'screen');
  Object.assign(screen.style, {
    left: d.inset.left + 'px', right: d.inset.right + 'px', bottom: d.inset.bottom + 'px',
    top: (d.frame === 'iphone' ? d.inset.left : d.inset.top) + 'px',
  });
  const page = put(screen, 'page');
  if (d.frame === 'iphone') {
    page.style.top = d.inset.top - d.inset.left + 'px';
    const status = put(screen, 'status');
    status.style.height = d.inset.top - d.inset.left + 'px';
    put(status, 'time').textContent = '9:41';
    put(status, 'island');
    put(status, 'battery');
  }
  const images = [0, 1].map(() => {
    const img = put(page, 'shot', 'img');
    img.decoding = 'sync';
    img.style.width = d.page[0] + 'px';
    return img;
  });
  return {el, shell, bar, screen, page, images, address: bar?.querySelector('.address')};
}

function show(img, src, waits) {
  if (img.dataset.src === src) return;
  img.dataset.src = src;
  img.src = src;
  waits.push(img.decode());
}

function drawPage(ui, d, t, waits) {
  const at = d.plays.findLastIndex(p => p.at <= t + 1e-6), now = d.plays[Math.max(0, at)], before = d.plays[Math.max(0, at - 1)];
  const seen = now.fade ? _clamp01((t - now.at) / now.fade) : 1;
  const [under, over] = ui.images;
  const state = d.states[now.state];
  show(over, state.src, waits);
  over.style.opacity = seen;
  under.style.visibility = seen < 1 ? 'visible' : 'hidden';
  if (seen < 1) show(under, d.states[before.state].src, waits);
  ui.screen.style.background = state.background;
  if (ui.address) ui.address.textContent = decodeURI(state.url).replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '');
}

const flat = ([k, x, y]) => new DOMMatrix([k, 0, 0, k, x, y]);

// The tilt belongs to the wide view. Zooming in or pointing at something turns the device to face the viewer.
function solid(pose, d, tilt, amount, region) {
  if (amount < 1e-4 || !(tilt[0] || tilt[1])) return flat(pose);
  const ox = region.w / 2, oy = region.h / 2, cx = pose[1] + pose[0] * d.w / 2, cy = pose[2] + pose[0] * d.h / 2;
  const lens = new DOMMatrix();
  lens.m34 = -1 / PERSPECTIVE;
  return new DOMMatrix().translate(ox, oy).multiply(lens).translate(cx - ox, cy - oy)
    .rotateAxisAngle(1, 0, 0, tilt[0] * amount).rotateAxisAngle(0, 1, 0, tilt[1] * amount)
    .translate(-cx, -cy).multiply(flat(pose));
}

function project(m, x, y) {
  const p = m.transformPoint(new DOMPoint(x, y));
  return [p.x / p.w, p.y / p.w];
}

function onStage(view, d, [x, y, w, h]) {
  const corners = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]]
    .map(([px, py]) => project(view, px + d.inset.left, py + d.inset.top));
  const xs = corners.map(c => c[0]), ys = corners.map(c => c[1]);
  const left = Math.min(...xs), top = Math.min(...ys);
  return {x: left, y: top, w: Math.max(...xs) - left, h: Math.max(...ys) - top};
}

function boxAt(item, t) {
  return (item.rects.findLast(r => r[0] <= t + 1e-6) || item.rects[0]).slice(1);
}

function alongArc(points, p) {
  const q = 1 - p, weights = [q * q * q, 3 * q * q * p, 3 * q * p * p, p * p * p];
  return [0, 1].map(axis => weights.reduce((sum, weight, i) => sum + weight * points[i][axis], 0));
}

function keyLabel(key) {
  const names = {Meta: 'Cmd', Control: 'Ctrl', ' ': 'Space', ArrowLeft: '←', ArrowRight: '→', ArrowUp: '↑', ArrowDown: '↓'};
  return key.split('+').map(part => names[part] || (key.includes('+') && part.length === 1 ? part.toUpperCase() : part)).join('+');
}

// Derive the visible keys from the shot clock, including after a backwards seek.
function keyHud(region, keys) {
  if (!keys.length) return () => {};
  const head = region.parentElement.querySelector('.demo-head');
  const hud = put(head || region, 'demo-keys');
  const pills = Array.from({length: 4}, () => put(hud, 'key', 'kbd'));
  const width = (head || region).clientWidth;
  const available = head ? width - head.querySelector('h1').offsetWidth - 30 : width - 96;
  if (head) {
    // Reserve space for the widest single shortcut, even before its first press.
    const [sample] = pills;
    sample.classList.add('current');
    const fits = [...new Set(keys.map(k => keyLabel(k.key)))].every(label => {
      sample.textContent = label;
      return sample.offsetWidth <= available;
    });
    sample.textContent = '';
    if (!fits) region.append(hud);
  }
  return (t, live) => {
    const recent = keys.filter(k => live(k.device) && t >= k.at && t < k.at + 1.15).slice(-4);
    pills.forEach((pill, i) => {
      const key = recent[i];
      pill.hidden = !key;
      if (!key) return;
      const age = t - key.at;
      pill.textContent = keyLabel(key.key);
      pill.classList.toggle('current', i === recent.length - 1);
      pill.style.opacity = 1 - smooth((age - 0.88) / 0.27);
      pill.style.transform = `scale(${mix(0.78, 1, ease(PRESS, age))})`;
    });
    const limit = hud.parentElement === head ? available : width - 96;
    for (let i = 0; i < recent.length - 1 && hud.offsetWidth > limit; i++) pills[i].hidden = true;
  };
}

// Mirrors demo.pin_box, with the measured label width in place of the estimate.
function pinBox(r, w, side, f, spec) {
  const h = spec.height, reach = spec.gap + spec.leader, cx = r.x + r.w / 2, cy = r.y + r.h / 2;
  let x = side === 'left' ? r.x - reach - w : side === 'right' ? r.x + r.w + reach : cx - w / 2;
  let y = side === 'top' ? r.y - reach - h : side === 'bottom' ? r.y + r.h + reach : cy - h / 2;
  if (side === 'top' || side === 'bottom') x = Math.min(Math.max(x, f.x), f.x + f.w - w);
  else y = Math.min(Math.max(y, f.y), f.y + f.h - h);
  return {x, y, w, h};
}

function setupDemo() {
  const region = document.querySelector('[data-pulse-demo]');
  if (!region) return () => [];
  const data = JSON.parse(region.dataset.pulseDemo), {offset} = data;
  const area = data.region, focus = {...data.focus, y: data.focus.y - area.y};
  // Python works in stage coordinates. The region clips the scene, so its own top is zero here.
  const local = ([k, x, y]) => [k, x, y - area.y];
  const order = Object.entries(data.devices);
  const devices = new Map(order.map(([name, d]) => {
    const moves = d.moves.map(m => ({...m, dolly: local(m.dolly)}));
    return [name, {...d, name, ui: buildDevice(region, d, data.shadow), camera: cameraTrack(moves, 0, local(d.rest).map(v => [v, 0]))}];
  }));
  const spots = data.spots.map(s => ({...s, el: put(region, 'spot')}));
  const presses = data.clicks.map(c => {
    const el = c.style === 'press' ? put(region, 'pressed') : null;
    const img = el && put(put(el, 'cut'), 'shot', 'img');
    if (img) {
      img.decoding = 'sync';
      img.src = devices.get(c.device).states[c.state].src;
      img.style.width = devices.get(c.device).page[0] + 'px';
    }
    return {...c, el, img, ring: drawing(region, 'ring', '-100 -100 200 200', "<circle r='1'/><circle r='1'/>")};
  });
  const spec = data.pin;
  const pins = data.pins.map(p => {
    const tone = p.ink ? ' ink' : '', el = put(region, 'pin' + tone), leader = put(region, 'leader' + tone), dot = put(region, 'pin-dot');
    const text = put(el, 'pin-text', 'span');
    text.textContent = p.label;
    const width = el.offsetWidth;
    const words = [
      {kind: 'mask_rise', cue: 'at', at: p.at + 0.16, duration: 0.5, bezier: [0.16, 1, 0.3, 1], stagger: {step_ms: 45, origin: 'start'}},
    ];
    return {...p, el, leader, dot, width, type: headlineTrack(text, words, data.seconds)};
  });
  const halo = put(region, 'cursor-halo');
  const drawKeys = keyHud(region, data.keys);
  const cursor = drawing(region, 'cursor', '0 0 32 32',
    "<path d='M5 3 L5 25.4 L10.9 20.1 L14.5 28.6 L18.7 26.8 L15.1 18.5 L23 18.1 Z' fill='#161613' stroke='#fff' stroke-width='2' stroke-linejoin='round'/>");
  const finger = put(region, 'finger');
  const swap = data.switch;
  if (swap) {
    const ghost = put(devices.get(swap.to).ui.page, 'shot ghost', 'img');
    ghost.decoding = 'sync';
    devices.get(swap.to).ghost = ghost;
  }

  const attention = t => Math.max(0, ...spots.map(s => lifetime(s, t)));

  function lifetime(item, t) {
    if (t < item.at) return 0;
    return Math.min(_clamp01(ease(ENTER, t - item.at)), 1 - ease(LEAVE, t - (item.out - OUT_SECONDS)));
  }

  function viewOf(d, t) {
    const pose = d.camera(t).map(([value]) => value);
    const zoomed = (pose[0] / d.fit - 1) / FLATTEN, away = swap ? ease(swap, t - swap.at) : 0;
    const amount = (1 - smooth(Math.max(zoomed, away))) * (1 - attention(t));
    return {pose, matrix: solid(pose, d, d.touch ? [0, 0] : data.tilt, amount, area)};
  }

  // The second device starts exactly over the first, then narrows into its own shape while the page reflows.
  function morph(d, t, waits) {
    const p = ease(swap, t - swap.at), {ui, ghost, inset} = d, done = p >= 1;
    const from = devices.get(swap.from), start = from.camera(swap.at).map(([v]) => v), [k, x, y] = d.camera(t).map(([v]) => v);
    const ratio = start[0] / k, q = _clamp01(p);
    const w = mix(from.w * ratio, d.w, p), h = mix(from.h * ratio, d.h, p);
    ui.el.style.transform = `translate(${mix(start[1], x, p)}px,${mix(start[2], y, p)}px) scale(${k})`;
    ui.el.style.width = w + 'px';
    ui.el.style.height = h + 'px';
    ui.el.style.opacity = smooth(q / 0.08);
    ui.shell.style.borderRadius = mix(from.inset.radius * ratio, inset.radius, q) + 'px';
    const top = d.frame === 'iphone' ? inset.left : inset.top;
    ui.screen.style.top = mix(0, top, q) + 'px';
    for (const side of ['left', 'right', 'bottom']) ui.screen.style[side] = mix(0, inset[side], q) + 'px';
    ui.screen.style.borderRadius = Math.max(0, mix(from.inset.radius * ratio, inset.radius - inset.left, q)) + 'px';
    ui.page.style.top = mix(from.inset.top * ratio, inset.top - top, q) + 'px';
    const wide = mix(from.w * ratio, d.page[0], q);
    for (const img of ui.images) img.style.width = wide + 'px';
    const revealed = smooth((q - 0.38) / 0.42);
    ui.images[1].style.opacity = revealed;
    if (revealed < 1) ui.images[0].style.visibility = 'hidden';
    const status = ui.screen.querySelector('.status');
    if (status) status.style.opacity = smooth((q - 0.7) / 0.3);
    ghost.style.visibility = done ? 'hidden' : 'visible';
    show(ghost, from.states[(last(from.plays, swap.at) || from.plays[0]).state].src, waits);
    ghost.style.width = from.page[0] * ratio + 'px';
    ghost.style.left = (wide - from.page[0] * ratio) / 2 + 'px';
  }

  return local => {
    const t = offset + local, waits = [], views = new Map();
    for (const d of devices.values()) {
      const waiting = swap && d.name === swap.to && t < swap.at;
      d.ui.el.style.visibility = waiting ? 'hidden' : 'visible';
      if (waiting) continue;
      const view = viewOf(d, t);
      views.set(d.name, view);
      drawPage(d.ui, d, t, waits);
      if (d.ghost) morph(d, t, waits);
      else d.ui.el.style.transform = view.matrix.toString();
    }
    const live = name => !swap || (name === swap.from ? t < swap.at : t >= swap.at + swap.duration);
    drawKeys(t, live);

    for (const s of spots) {
      const on = live(s.device) ? lifetime(s, t) : 0;
      s.el.style.visibility = on > 0.001 ? 'visible' : 'hidden';
      if (!on) continue;
      const d = devices.get(s.device), r = onStage(views.get(s.device).matrix, d, boxAt(s, t));
      const pad = SPOT_PAD + SPOT_LEAD * (1 - _clamp01(ease(ENTER, t - s.at)));
      Object.assign(s.el.style, {
        left: r.x - pad + 'px', top: r.y - pad + 'px', width: r.w + 2 * pad + 'px', height: r.h + 2 * pad + 'px',
        borderRadius: s.radius + 'px', boxShadow: `0 0 0 4000px rgba(24,23,19,${s.dim * on})`, outlineColor: `rgba(255,255,255,${0.95 * on})`,
      });
    }

    for (const c of presses) {
      const age = t - c.at, d = devices.get(c.device), view = views.get(c.device);
      const seen = age >= 0 && age < 0.62 && view && live(c.device);
      c.ring.style.visibility = seen ? 'visible' : 'hidden';
      if (c.el) c.el.style.visibility = seen && age < 0.16 ? 'visible' : 'hidden';
      if (!seen) continue;
      const [x, y] = project(view.matrix, c.point[0] + d.inset.left, c.point[1] + d.inset.top);
      c.ring.style.transform = `translate(${x - 100}px,${y - 100}px)`;
      [...c.ring.children].forEach((circle, i) => {
        const u = _clamp01((age - i * 0.07) / 0.5), grown = _easeOutCubic(u);
        circle.setAttribute('r', mix(6, c.style === 'press' ? 34 : i ? 52 : 74, grown));
        circle.setAttribute('stroke-width', mix(7, 1.5, grown));
        circle.setAttribute('opacity', u <= 0 ? 0 : (1 - u) ** 1.4 * (i ? 0.5 : 1));
      });
      if (c.el) {
        const [px, py, w, h] = c.rect, r = onStage(view.matrix, d, c.rect), k = r.w / w;
        const down = 1 - 0.07 * Math.sin(Math.PI * _clamp01(age / 0.16));
        Object.assign(c.el.style, {left: r.x + 'px', top: r.y + 'px', width: r.w + 'px', height: r.h + 'px'});
        c.el.firstChild.style.transform = `scale(${down})`;
        c.img.style.transformOrigin = '0 0';
        c.img.style.transform = `translate(${-px * k}px,${-py * k}px) scale(${k})`;
      }
    }

    for (const p of pins) {
      const shown = t >= p.at && t < p.out && live(p.device);
      for (const el of [p.el, p.leader, p.dot]) el.style.visibility = shown ? 'visible' : 'hidden';
      if (!shown) continue;
      const r = onStage(views.get(p.device).matrix, devices.get(p.device), boxAt(p, t));
      const box = pinBox(r, p.width, p.side, focus, spec), out = 1 - ease(LEAVE, t - (p.out - OUT_SECONDS));
      const drawn = _clamp01(ease(ENTER, t - p.at)) * out, open = _clamp01(ease(ENTER, t - p.at - 0.1)) * out;
      const across = p.side === 'left' || p.side === 'right', back = p.side === 'left' || p.side === 'top';
      // The leader starts on the control and the label opens from the end it reaches.
      const root = across ? [back ? r.x - spec.gap : r.x + r.w + spec.gap, Math.min(Math.max(r.y + r.h / 2, box.y + 8), box.y + box.h - 8)]
        : [Math.min(Math.max(r.x + r.w / 2, box.x + 8), box.x + box.w - 8), back ? r.y - spec.gap : r.y + r.h + spec.gap];
      Object.assign(p.leader.style, {
        left: root[0] - 1.5 + 'px', top: root[1] - 1.5 + 'px', width: (across ? spec.leader : 3) + 'px', height: (across ? 3 : spec.leader) + 'px',
        transform: `${back ? `translate${across ? 'X' : 'Y'}(-100%) ` : ''}scale${across ? 'X' : 'Y'}(${drawn})`,
        transformOrigin: across ? (back ? '100% 50%' : '0 50%') : (back ? '50% 100%' : '50% 0'),
      });
      p.dot.style.transform = `translate(${root[0]}px,${root[1]}px) scale(${drawn})`;
      Object.assign(p.el.style, {left: box.x + 'px', top: box.y + 'px'});
      const hidden = 100 * (1 - open) + '%';
      p.el.style.clipPath = `inset(${p.side === 'top' ? hidden : 0} ${p.side === 'right' ? hidden : 0} ${p.side === 'bottom' ? hidden : 0} ${p.side === 'left' ? hidden : 0})`;
      p.type(t);
    }

    const path = last(data.paths, t), click = last(data.clicks, t);
    const touch = [...data.clicks].reverse().find(c => devices.get(c.device).touch && Math.abs(t - c.at) < 0.3);
    finger.style.visibility = touch && live(touch.device) ? 'visible' : 'hidden';
    if (touch && live(touch.device)) {
      const d = devices.get(touch.device), [x, y] = project(views.get(touch.device).matrix, touch.point[0] + d.inset.left, touch.point[1] + d.inset.top);
      const age = t - touch.at;
      finger.style.opacity = age < 0 ? smooth((age + 0.3) / 0.2) : 1 - smooth(age / 0.3);
      finger.style.transform = `translate(${x}px,${y}px) scale(${mix(1.25, 0.9, smooth((age + 0.2) / 0.2))})`;
    }
    const holder = path && devices.get(path.device);
    // The system hides the pointer while someone types, until it moves again.
    const typed = path && data.typing.find(at => at > path.at);
    const typing = typed == null ? 1 : 1 - smooth((t - typed) / 0.2);
    const leaving = swap ? 1 - smooth((t - swap.at) / 0.2) : 1;
    const previous = path && data.paths.findLast(p => p.at < path.at);
    const entering = previous && !data.typing.some(at => at > previous.at && at <= path.at) ? data.paths[0].at : path?.at;
    const seen = path && !holder.touch ? smooth((t - entering) / 0.12) * typing * leaving : 0;
    halo.style.visibility = cursor.style.visibility = seen > 0.001 ? 'visible' : 'hidden';
    if (seen) {
      const [px, py] = alongArc(path.points, _clamp01(ease(path, t - path.at)));
      const [x, y] = project(views.get(path.device).matrix, px + holder.inset.left, py + holder.inset.top);
      const age = click ? t - click.at : 9;
      const down = age < 0 ? 0 : age < 0.07 ? smooth(age / 0.07) : 1 - ease(PRESS, age - 0.07);
      halo.style.opacity = seen;
      halo.style.transform = `translate(${x - 66}px,${y - 66}px) scale(${1 - 0.24 * down})`;
      cursor.style.opacity = seen;
      cursor.style.transform = `translate(${x - CURSOR_PX * 5 / 32}px,${y - CURSOR_PX * 3 / 32}px) scale(${1 - 0.16 * down})`;
    }
    return waits;
  };
}
