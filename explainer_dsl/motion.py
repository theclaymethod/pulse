"""Deterministic 60fps motion primitives, animated numbers, and transition choreography for Beat v2.2."""
from __future__ import annotations

import html
import math
import re
from pathlib import Path

from .poster import COVER_JS

TRANSITIONS: tuple[str, ...] = (
    "cut",
    "wipe",
    "wipeleft",
    "wiperight",
    "slideup",
    "slidedown",
    "slideleft",
    "slideright",
    "smoothleft",
    "smoothright",
    "fade",
    "fadeblack",
    "circleopen",
)

TRANSITION_ALIASES: dict[str, str] = {
    "none": "cut",
    "wipe": "wipeleft",
}

DEFAULT_TRANSITION_S = 8 / 60  # eight frames, preserving the next spoken onset
MIN_TRANSITION_S = 0.10
MAX_TRANSITION_S = 0.24

OUT_EASE = "cubic-bezier(0.16,1,0.3,1)"
KINETIC_EASE = "cubic-bezier(0.22,1,0.36,1)"
SPRING_BAR_EASE = "cubic-bezier(0.22,1.18,0.36,1)"
SPRING_POP_EASE = "cubic-bezier(0.2,1.38,0.4,1)"

_NUM_RE = re.compile(r"^([^\d+\-]*?)([+\-]?\d+(?:,\d{3})*(?:\.\d+)?)(.*)$")


def clamp01(p: float) -> float:
    return 0.0 if p <= 0.0 else 1.0 if p >= 1.0 else float(p)


def ease_out_cubic(p: float) -> float:
    q = 1.0 - clamp01(p)
    return 1.0 - q * q * q


def ease_out_expo(p: float) -> float:
    u = clamp01(p)
    return 1.0 if u >= 1.0 else 1.0 - math.pow(2.0, -10.0 * u)


def ease_out_back(p: float, overshoot: float = 1.15) -> float:
    u = clamp01(p) - 1.0
    return 1.0 + (overshoot + 1.0) * u * u * u + overshoot * u * u


def ease_in_out_sine(p: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * clamp01(p))


def parse_numeric_display(text: str) -> tuple[float, int, str, str] | None:
    """Parse a formatted numeral string into (value, decimals, prefix, suffix)."""
    raw = str(text)
    match = _NUM_RE.match(raw)
    if not match:
        return None
    prefix, num_str, suffix = match.groups()
    clean = num_str.replace(",", "")
    try:
        value = float(clean)
    except ValueError:
        return None
    decimals = len(clean.split(".")[1]) if "." in clean else 0
    return value, decimals, prefix, suffix


def format_interpolated(
    value: float,
    decimals: int,
    prefix: str = "",
    suffix: str = "",
    *,
    show_plus: bool = False,
) -> str:
    sign = "+" if show_plus and value > 0 else ""
    if decimals <= 0:
        num = f"{int(round(value))}"
    else:
        num = f"{value:.{decimals}f}"
    return f"{prefix}{sign}{num}{suffix}"


def interpolate_number(
    start: float,
    end: float,
    t: float,
    *,
    dur: float = 0.48,
    delay: float = 0.0,
    decimals: int | None = None,
    prefix: str = "",
    suffix: str = "",
    final_text: str | None = None,
    easing: str = "cubic",
) -> str:
    """Deterministically interpolate a number from `start` to `end` at time `t` seconds."""
    if dur <= 0.0 or t >= delay + dur:
        if final_text is not None:
            return final_text
        dec = decimals if decimals is not None else 0
        return format_interpolated(end, dec, prefix, suffix)
    raw_p = clamp01((t - delay) / dur)
    eased = ease_out_expo(raw_p) if easing == "expo" else ease_out_cubic(raw_p)
    val = start + (end - start) * eased
    if decimals is None:
        if float(end).is_integer() and float(start).is_integer():
            decimals = 0
        else:
            decimals = 1
    show_plus = prefix == "" and final_text is not None and final_text.startswith("+")
    return format_interpolated(val, decimals, prefix, suffix, show_plus=show_plus)


def anim_num_attrs(
    final_text: str,
    *,
    start: float | None = None,
    dur: float = 0.48,
    delay: float = 0.06,
    decimals: int | None = None,
    easing: str = "cubic",
) -> str:
    """Build deterministic data-* attributes consumed by `window.seek(sec)`."""
    parsed = parse_numeric_display(final_text)
    if parsed is None:
        return ""
    end_val, parsed_dec, prefix, suffix = parsed
    dec = parsed_dec if decimals is None else decimals
    # Preserve leading "+" in prefix for signed deltas like "+62.6%"
    if final_text.startswith("+") and not prefix.endswith("+"):
        prefix = prefix + "+"
        if end_val < 0:
            prefix = prefix[:-1]
    from_val = 0.0 if start is None else float(start)
    esc = html.escape
    return (
        f" data-anim-num='1'"
        f" data-from='{from_val:.6g}'"
        f" data-to='{end_val:.6g}'"
        f" data-dur='{dur:.3f}'"
        f" data-delay='{delay:.3f}'"
        f" data-dec='{dec}'"
        f" data-prefix='{esc(prefix)}'"
        f" data-suffix='{esc(suffix)}'"
        f" data-final='{esc(final_text)}'"
        f" data-ease='{easing}'"
    )


def animated_num_span(
    final_text: str,
    *,
    start: float | None = None,
    dur: float = 0.48,
    delay: float = 0.06,
    decimals: int | None = None,
    cls: str = "",
    style: str = "",
    easing: str = "cubic",
) -> str:
    """Wrap a numeric readout in a tabular-nums animated span locking onto `final_text`."""
    attrs = anim_num_attrs(final_text, start=start, dur=dur, delay=delay, decimals=decimals, easing=easing)
    cls_attr = f" class='{('anim-num ' + cls).strip()}'"
    base_style = "font-variant-numeric:tabular-nums;" + style
    return f"<span{cls_attr} style='{base_style}'{attrs}>{html.escape(final_text)}</span>"


def normalize_transition(name: str | None) -> str | None:
    """Resolve user-supplied transition aliases and validate against supported transitions."""
    if name is None:
        return None
    key = name.strip().lower()
    if key in TRANSITION_ALIASES:
        return TRANSITION_ALIASES[key]
    if key in TRANSITIONS:
        return key
    raise ValueError(f"unsupported transition {name!r}; expected one of: {', '.join(TRANSITIONS)}")


def resolve_beat_transition(
    card: dict,
    prev_card: dict | None,
    index: int,
    *,
    default_enabled: bool = True,
) -> str:
    """Pick the inter-beat ffmpeg xfade transition entering `card` at `index`.

    Explicit `card["transition"]` wins, followed by legacy `enter: wipe` / `enter: cut`.
    When omitted, a smart editorial default gives every deck fluid directional choreography.
    """
    if index == 0 or prev_card is None:
        return "cut"
    explicit = card.get("transition")
    if explicit:
        return normalize_transition(explicit) or "cut"
    enter = card.get("enter")
    if enter == "wipe":
        return "wipeleft"
    if enter == "cut":
        return "cut"
    if not default_enabled:
        return "cut"
    kind = card.get("type", "")
    prev_kind = prev_card.get("type", "")
    if prev_kind == "hook":
        return "smoothleft"
    if kind in ("delta", "callout"):
        return "slideup"
    if kind in ("bar_compare", "waterfall_delta", "matrix_heatmap"):
        return "wipeleft"
    if kind in ("spark_trend", "pareto_scatter"):
        return "smoothleft"
    if card.get("plate") or kind == "proof":
        return "circleopen" if card.get("loupe") else "wipeleft"
    if kind == "stamp":
        return "slideup"
    if kind == "flag":
        return "slideup"
    return "smoothleft" if index % 2 == 1 else "wipeleft"


def transition_duration_frames(
    seg_a_frames: int,
    seg_b_frames: int,
    fps: int = 60,
    seconds: float = DEFAULT_TRANSITION_S,
) -> int:
    """Clamp transition duration so it stays crisp (140-200ms) and <= 25% of either beat."""
    target = max(1, round(seconds * fps))
    cap = max(1, min(seg_a_frames, seg_b_frames) // 4)
    return min(target, cap)


def build_xfade_filter(
    timeline: list[dict],
    fps: int = 60,
    *,
    transition_s: float = DEFAULT_TRANSITION_S,
    default_enabled: bool = True,
) -> tuple[str | None, list[dict]]:
    """Build an ffmpeg xfade filter_complex that preserves EXACT total duration & beat starts.

    Each segment i before a non-cut transition is tail-padded by T_i frames so that the
    transition sweeps across [start_{i+1}, start_{i+1} + T_i] without shortening total length
    or shifting any audio beat onset. `default_enabled=False` cuts wherever a card names no transition.
    """
    if len(timeline) < 2:
        return None, [{"transition": "cut", "pad_tail_frames": 0, "dur_frames": 0} for _ in timeline]

    plan: list[dict] = []
    for idx, entry in enumerate(timeline):
        plan.append({"transition": "cut", "pad_tail_frames": 0, "dur_frames": 0})
        if idx == 0:
            continue
        prev_card = timeline[idx - 1]["card"]
        tname = resolve_beat_transition(entry["card"], prev_card, idx, default_enabled=default_enabled)
        if tname == "cut":
            continue
        dur_f = transition_duration_frames(timeline[idx - 1]["frames"], entry["frames"], fps=fps, seconds=transition_s)
        plan[idx]["transition"] = tname
        plan[idx]["dur_frames"] = dur_f
        plan[idx - 1]["pad_tail_frames"] = dur_f

    has_xfade = any(p["transition"] != "cut" and p["dur_frames"] > 0 for p in plan)
    if not has_xfade:
        return None, plan

    # Every stream starts at 0 with exact duration = frames + pad_tail_frames.
    parts: list[str] = []
    for idx in range(len(timeline)):
        parts.append(f"[{idx}:v]settb=1/{fps},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{idx}]")

    cur = "[v0]"
    for idx in range(1, len(timeline)):
        tname = plan[idx]["transition"]
        dur_f = plan[idx]["dur_frames"]
        offset_s = timeline[idx]["start"] / fps
        out = f"[vx{idx}]" if idx < len(timeline) - 1 else "[vout]"
        if tname != "cut" and dur_f > 0:
            dur_s = dur_f / fps
            parts.append(f"{cur}[v{idx}]xfade=transition={tname}:duration={dur_s:.6f}:offset={offset_s:.6f}{out}")
        else:
            prev_trim = f"[vt{idx}]"
            parts.append(f"{cur}trim=end_frame={timeline[idx]['start']},setpts=PTS-STARTPTS{prev_trim}")
            parts.append(f"{prev_trim}[v{idx}]concat=n=2:v=1:a=0,settb=1/{fps},setpts=PTS-STARTPTS{out}")
        cur = out

    return ";".join(parts), plan


# Shared JS injected into headless Chromium pages for deterministic 60fps seeking.
MOTION_SEEK_JS = COVER_JS + "".join(Path(__file__).with_name(name).read_text() for name in ("kinetic.js", "demo.js")) + """
window.ready = 0;
let updateWelch;
let updateKinetic = () => {};
let updateDemo = () => [];
function _clamp01(p) { return p <= 0 ? 0 : p >= 1 ? 1 : p; }
function _easeOutCubic(p) { const q = 1 - _clamp01(p); return 1 - q * q * q; }
function _easeOutExpo(p) { const u = _clamp01(p); return u >= 1 ? 1 : 1 - Math.pow(2, -10 * u); }
function _fmtNum(val, dec, prefix, suffix, forcePlus) {
  const sign = (forcePlus && val > 0) ? '+' : '';
  const body = dec <= 0 ? String(Math.round(val)) : val.toFixed(dec);
  return prefix + sign + body + suffix;
}
function fitCopy() {
  for (const title of document.querySelectorAll('.stage.has-plate .topband h1')) {
    const band = title.closest('.topband');
    if (getComputedStyle(band).display !== 'flex') continue;
    for (let size = parseFloat(getComputedStyle(title).fontSize);
         size > 20 && (title.offsetHeight > band.clientHeight || title.scrollWidth > band.clientWidth);) {
      title.style.setProperty('font-size', (size -= 2) + 'px', 'important');
    }
  }
  for (const copy of document.querySelectorAll('.scene .copy')) {
    const body = copy.firstElementChild;
    const type = [...body.querySelectorAll('.hero,.bigstat,h1')];
    const room = copy.clientHeight - parseFloat(getComputedStyle(copy).paddingTop) - parseFloat(getComputedStyle(copy).paddingBottom);
    const over = () => body.offsetHeight > room || type.some(el => el.scrollWidth > el.clientWidth + 1);
    const sizes = type.map(el => parseFloat(getComputedStyle(el).fontSize));
    const resize = scale => type.forEach((el, i) => { el.style.fontSize = (sizes[i] * scale).toFixed(1) + 'px'; });
    let scale = 1;
    while (scale > .4 && over()) resize(scale -= .02);
    saveLine(type);
  }
}
function updateTracers(sec) {
  for (const group of document.querySelectorAll('[data-tracer]')) {
    const spec = group.tracer ||= JSON.parse(group.dataset.tracer);
    const last = spec.points.length - 1;
    const at = _easeOutCubic((sec - spec.delay) / spec.dur) * last;
    const i = Math.min(last - 1, Math.floor(at)), part = at - i;
    const [a, b] = [spec.points[i], spec.points[i + 1]];
    const x = a[0] + (b[0] - a[0]) * part, y = a[1] + (b[1] - a[1]) * part;
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const u = (b[0] - a[0]) / length * spec.slope, v = (b[1] - a[1]) / length * spec.slope;
    const ends = {drop: [x, y, x, spec.floor], reach: [x, y, spec.wall, y], tangent: [x - u, y - v, x + u, y + v]};
    for (const el of group.children) {
      const values = el.dataset.part === 'dot' ? {cx: x, cy: y}
        : Object.fromEntries(['x1', 'y1', 'x2', 'y2'].map((key, n) => [key, ends[el.dataset.part][n]]));
      for (const [key, value] of Object.entries(values)) el.setAttribute(key, value.toFixed(2));
    }
  }
}
// Turn a solid around its upright axis. motifs/solid.py draws the same projection at rest.
function updateOrbits(sec) {
  for (const group of document.querySelectorAll('[data-orbit]')) {
    const spec = group.orbit ||= JSON.parse(group.dataset.orbit);
    const part = _clamp01(sec / spec.seconds) - .5;
    const yaw = (spec.yaw + spec.sweep * part) * Math.PI / 180, pitch = spec.pitch * Math.PI / 180;
    const [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)];
    let at = 0;
    spec.n.forEach((count, face) => {
      const points = [];
      for (let i = 0; i < count; i++, at += 3) {
        const [x, y, z] = [spec.v[at], spec.v[at + 1], spec.v[at + 2]];
        const side = x * cy - z * sy, back = x * sy + z * cy;
        const rise = y * cp + back * sp, deep = back * cp - y * sp;
        const size = spec.scale * spec.distance / (spec.distance + deep);
        points.push((spec.at[0] + side * size).toFixed(1) + ' ' + (spec.at[1] - rise * size).toFixed(1));
      }
      const path = group.children[face];
      path.setAttribute('d', 'M' + points.join('L') + (path.getAttribute('fill') === 'none' ? '' : 'Z'));
    });
  }
}
function pauseAll() {
  for (const a of document.getAnimations({subtree: true})) { a.pause(); }
}
function updateMotionNodes(sec) {
  for (const el of document.querySelectorAll('[data-anim-num="1"]')) {
    const from = parseFloat(el.dataset.from || '0');
    const to = parseFloat(el.dataset.to || '0');
    const dur = parseFloat(el.dataset.dur || '0.48');
    const delay = parseFloat(el.dataset.delay || '0');
    const dec = parseInt(el.dataset.dec || '0', 10);
    const prefix = el.dataset.prefix || '';
    const suffix = el.dataset.suffix || '';
    const finalText = el.dataset.final || '';
    const easing = el.dataset.ease || 'cubic';
    if (dur <= 0 || sec >= delay + dur) {
      el.textContent = finalText;
      continue;
    }
    const rawP = _clamp01((sec - delay) / dur);
    const e = easing === 'expo' ? _easeOutExpo(rawP) : _easeOutCubic(rawP);
    const val = from + (to - from) * e;
    const forcePlus = prefix === '' && finalText.startsWith('+');
    el.textContent = _fmtNum(val, dec, prefix, suffix, forcePlus);
  }
  for (const bar of document.querySelectorAll('[data-prog-dur]')) {
    const pFrom = parseFloat(bar.dataset.progFrom || '0');
    const pTo = parseFloat(bar.dataset.progTo || '100');
    const pDur = Math.max(0.05, parseFloat(bar.dataset.progDur || '2'));
    const p = _clamp01(sec / pDur);
    bar.style.width = (pFrom + (pTo - pFrom) * p).toFixed(3) + '%';
  }
  for (const dot of document.querySelectorAll('[data-pulse-ring="1"]')) {
    const freq = parseFloat(dot.dataset.pulseHz || '1.15');
    const phase = (Math.sin(sec * Math.PI * 2 * freq) + 1) * 0.5;
    const baseR = parseFloat(dot.dataset.baseR || '12');
    const scale = 1 + phase * 0.42;
    dot.setAttribute('r', (baseR * scale).toFixed(2));
    dot.setAttribute('opacity', (0.38 - phase * 0.24).toFixed(3));
  }
  for (const orb of document.querySelectorAll('[data-ambient="1"]')) {
    const ampX = parseFloat(orb.dataset.ampX || '8');
    const ampY = parseFloat(orb.dataset.ampY || '6');
    const speed = parseFloat(orb.dataset.speed || '0.55');
    const phaseOff = parseFloat(orb.dataset.phase || '0');
    const dx = Math.sin(sec * Math.PI * 2 * speed + phaseOff) * ampX;
    const dy = Math.cos(sec * Math.PI * 2 * speed * 0.78 + phaseOff) * ampY;
    orb.setAttribute('transform', 'translate(' + dx.toFixed(2) + ' ' + dy.toFixed(2) + ')');
  }
}
// Chrome keeps a scaled layer's old raster between seeks, so edge pixels depend on the frame before.
// Rebuilding an illustrated scene's layers makes each frame depend only on its time.
function freshLayers() {
  const scene = document.querySelector('.stage.illustrated, .stage.geography');
  if (!scene) return;
  scene.style.display = 'none';
  scene.offsetHeight;
  scene.style.display = '';
}
window.seek = function(sec) {
  if (updateWelch) { updateWelch(sec); return 1; }
  freshLayers();
  for (const a of document.getAnimations({subtree: true})) {
    a.pause();
    a.currentTime = sec * 1000;
  }
  seekCover(sec);
  updateMotionNodes(sec);
  updateTracers(sec);
  updateOrbits(sec);
  const plate = document.querySelector('.plate img[data-frames]');
  updateKinetic(sec);
  const decoding = updateDemo(sec);
  if (decoding.length) return Promise.all(decoding).then(() => 1);
  if (plate) {
    const frame = Math.max(0, Math.min(plate.dataset.frames - 1, Math.floor(sec * plate.dataset.fps + 1e-8)));
    plate.src = plate.dataset.folder + '/' + String(frame).padStart(4, '0') + '.png';
    return plate.decode().then(() => 1);
  }
  return 1;
};
Promise.all([...document.fonts].map(face => face.load())).then(() => document.fonts.ready).then(async () => {
  if (window.setupWelch) {
    try { updateWelch = await window.setupWelch(); }
    catch (error) {
      window.studioError = String(error);
      const status = document.createElement("p");
      status.textContent = "WebGPU required";
      status.style.cssText = "color:#F4EFE6;background:#0B0E14;padding:2em;font:32px system-ui";
      document.querySelector("[data-welch]").replaceWith(status);
      return;
    }
  }
  pauseAll();
  fitCopy();
  prepareCover();
  updateKinetic = setupKinetic();
  updateDemo = setupDemo();
  await window.seek(0);
  window.ready = 1;
});
"""
