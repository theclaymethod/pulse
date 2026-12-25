// M3: x-space style Bun/JS DSP + Schroeder room reverb (48kHz stereo, zero samples).
// Usage: bun m3_xspace.mjs <out_wav> <duration_seconds> [bpm]
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

const outPath = process.argv[2];
const durArg = Number(process.argv[3] ?? "5.5");
const bpmArg = Number(process.argv[4] ?? "124");

if (!outPath || !Number.isFinite(durArg) || durArg <= 0) {
  console.error("usage: bun m3_xspace.mjs <out_wav> <duration_seconds> [bpm]");
  process.exit(1);
}

const SR = 48000;
const DUR = Math.max(0.25, durArg);
const TOTAL = Math.round(DUR * SR);
const BPM = Number.isFinite(bpmArg) && bpmArg > 0 ? bpmArg : 124;
const BEAT = 60 / BPM;
const BAR = 4 * BEAT;
const TAU = 2 * Math.PI;
const at = s => Math.round(s * SR);
const midi = n => 440 * 2 ** ((n - 69) / 12);

function random(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), state | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const mono = (seconds, sample) => Float32Array.from({ length: Math.max(0, at(seconds)) }, (_, i) => sample(i / SR, i));
const noise = (seconds, seed) => {
  const next = random(seed);
  return mono(seconds, () => next() * 2 - 1);
};
function osc(seconds, hz, amp, shape = p => Math.sin(TAU * p)) {
  let phase = 0;
  return mono(seconds, t => {
    phase = (phase + hz(t) / SR) % 1;
    return shape(phase) * amp(t);
  });
}
const saw = p => 2 * p - 1;
const decay = s => t => Math.exp(-6.9 * t / s);
const edges = (t, len, a = 0.001, r = 0.006) => Math.max(0, Math.min(1, t / a, (len - t) / r));
const sum = (...parts) =>
  Float32Array.from({ length: Math.max(0, ...parts.map(p => p.length)) }, (_, i) =>
    parts.reduce((acc, p) => acc + (p[i] ?? 0), 0),
  );

function biquad(input, type, freqOrFn, q = 0.707) {
  const out = new Float32Array(input.length);
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < input.length; i++) {
    const fc = Math.max(20, Math.min(SR * 0.45, typeof freqOrFn === "function" ? freqOrFn(i) : freqOrFn));
    const w0 = TAU * fc / SR;
    const cosw = Math.cos(w0);
    const alpha = Math.sin(w0) / (2 * q);
    let b0, b1, b2, a0, a1, a2;
    if (type === "lowpass") {
      b0 = (1 - cosw) / 2; b1 = 1 - cosw; b2 = b0; a0 = 1 + alpha; a1 = -2 * cosw; a2 = 1 - alpha;
    } else if (type === "highpass") {
      b0 = (1 + cosw) / 2; b1 = -(1 + cosw); b2 = b0; a0 = 1 + alpha; a1 = -2 * cosw; a2 = 1 - alpha;
    } else {
      b0 = alpha; b1 = 0; b2 = -alpha; a0 = 1 + alpha; a1 = -2 * cosw; a2 = 1 - alpha;
    }
    const x = input[i];
    const y = (b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0;
    out[i] = y;
    x2 = x1; x1 = x; y2 = y1; y1 = y;
  }
  return out;
}

function place(target, sig, start, gain = 1, pan = 0) {
  const [L, R] = Array.isArray(sig) ? sig : [sig, sig];
  const off = at(start);
  const angle = (pan + 1) * Math.PI / 4;
  const gl = gain * Math.cos(angle) * Math.SQRT2;
  const gr = gain * Math.sin(angle) * Math.SQRT2;
  for (let i = Math.max(0, -off); i < L.length && off + i < TOTAL; i++) {
    target[0][off + i] += L[i] * gl;
    target[1][off + i] += R[i] * gr;
  }
}

function schroederRoom(channels, rt60 = 2.2) {
  return channels.map((input, side) => {
    const out = new Float32Array(TOTAL);
    for (const seconds of [0.0297, 0.0371, 0.0411, 0.0437]) {
      const line = new Float32Array(at(seconds + side * 0.0013));
      const feedback = 10 ** (-3 * line.length / SR / rt60);
      let low = 0;
      for (let i = 0, p = 0; i < TOTAL; i++, p = (p + 1) % line.length) {
        const delayed = line[p];
        low += 0.38 * (delayed - low);
        line[p] = input[i] + low * feedback;
        out[i] += delayed * 0.25;
      }
    }
    return biquad(out, "highpass", 220, 0.707);
  });
}

const tonal = [new Float32Array(TOTAL), new Float32Array(TOTAL)];
const drums = [new Float32Array(TOTAL), new Float32Array(TOTAL)];
const send = [new Float32Array(TOTAL), new Float32Array(TOTAL)];

const kick = sum(
  osc(0.26, t => 45 + 105 * Math.exp(-t / 0.026), t => decay(0.24)(t) * edges(t, 0.26, 0.0008, 0.02)),
  biquad(noise(0.004, 23), "highpass", 2000, 0.707).map(v => v * 0.35),
);
const hat = biquad(noise(0.04, 37), "highpass", 7500, 0.8).map(
  (v, i) => v * decay(0.032)(i / SR) * edges(i / SR, 0.04, 0.0004),
);
const snap = biquad(noise(0.14, 71), "bandpass", 1750, 0.9).map(
  (v, i) => v * decay(0.12)(i / SR) * edges(i / SR, 0.14, 0.0006),
);
const sonar = hz =>
  mono(1.1, t =>
    (
      Math.sin(TAU * hz * t + 0.35 * Math.exp(-t / 0.08) * Math.sin(TAU * hz * 1.5 * t)) * 0.72
      + Math.sin(TAU * hz * 2.0 * t) * 0.22 * Math.exp(-t / 0.25)
    )
    * decay(0.85)(t)
    * edges(t, 1.1, 0.006, 0.08),
  );
const ping = sonar(midi(62));

const prog = [
  { root: 38, chord: [50, 57, 62, 65] },
  { root: 34, chord: [50, 53, 58, 65] },
  { root: 41, chord: [53, 57, 60, 64] },
  { root: 40, chord: [52, 55, 59, 64] },
];

const numBars = Math.max(1, Math.ceil(DUR / BAR));
for (let bar = 0; bar < numBars; bar++) {
  const start = bar * BAR;
  const len = Math.min(BAR, DUR - start);
  if (len <= 0) break;
  const { root, chord } = prog[bar % prog.length];
  const ch = [0, 1].map(side =>
    biquad(
      sum(
        ...chord.flatMap(n =>
          [side ? -7 : -4, side ? 5 : 8].map(c =>
            osc(len + 0.1, () => midi(n) * 2 ** (c / 1200), t => 0.11 * edges(t, len + 0.1, 0.05, 0.1), saw),
          ),
        ),
      ),
      "lowpass",
      i => 320 + 520 * Math.min(1, (start + i / SR) / 1.5),
      0.8,
    ),
  );
  place(tonal, ch, start, 0.48);
  place(tonal, osc(len, () => midi(root - 12), t => edges(t, len, 0.08, 0.06)), start, 0.14);
  if (bar % 2 === 0) {
    place(tonal, ping, start + 0.12, 0.26, bar % 4 === 0 ? -0.2 : 0.2);
    place(send, ping, start + 0.12, 0.26, bar % 4 === 0 ? 0.2 : -0.2);
  }
  for (let step = 0; step < 16; step++) {
    const t = start + step * BEAT / 4;
    if (t >= DUR - 0.04) break;
    if (step % 4 === 0) place(drums, kick, t, 0.72);
    if (step % 2 === 1) place(drums, hat, t, 0.34, step % 4 === 1 ? -0.2 : 0.2);
    if (step === 4 || step === 12) place(drums, snap, t, 0.30, 0.05);
    if ([2, 3, 6, 10, 11, 14, 15].includes(step)) {
      const note = root + (step === 15 || step === 11 ? 12 : 0);
      const hold = BEAT / 4 * (step % 4 === 2 ? 1.1 : 0.8);
      const wave = osc(
        hold,
        () => midi(note),
        s => (0.4 + 0.6 * Math.exp(-s / 0.07)) * edges(s, hold, 0.003, 0.02),
        saw,
      );
      const sub = osc(hold, () => midi(note > 45 ? note - 12 : note), s => edges(s, hold, 0.004, 0.025));
      const voiced = biquad(wave, "lowpass", i => 220 + 380 * Math.exp(-i / SR / 0.045), 1.2);
      place(tonal, sum(voiced.map(v => v * 0.6), sub.map(v => v * 0.55)).map(v => Math.tanh(1.05 * v)), t, 0.36);
    }
  }
}

// Subtle closing chime near the end so trailing silence stays crisp
if (DUR > 0.3) {
  place(tonal, sonar(midi(74)), Math.max(0, DUR - 0.24), 0.22, 0);
}

const wet = schroederRoom(send, 2.2);
const outL = new Float32Array(TOTAL);
const outR = new Float32Array(TOTAL);
const fadeSamples = Math.min(at(0.08), TOTAL);
let peak = 1e-6;
for (let i = 0; i < TOTAL; i++) {
  const fade = i > TOTAL - fadeSamples ? (TOTAL - i) / Math.max(1, fadeSamples) : 1;
  outL[i] = Math.tanh((tonal[0][i] + drums[0][i] + wet[0][i] * 0.85) * 0.9) * fade;
  outR[i] = Math.tanh((tonal[1][i] + drums[1][i] + wet[1][i] * 0.85) * 0.9) * fade;
  peak = Math.max(peak, Math.abs(outL[i]), Math.abs(outR[i]));
}
const scale = Math.min(1, 0.92 / peak);

const pcm = Buffer.alloc(TOTAL * 4);
for (let i = 0; i < TOTAL; i++) {
  pcm.writeInt16LE(Math.round(Math.max(-1, Math.min(1, outL[i] * scale)) * 32767), i * 4);
  pcm.writeInt16LE(Math.round(Math.max(-1, Math.min(1, outR[i] * scale)) * 32767), i * 4 + 2);
}
const hdr = Buffer.alloc(44);
hdr.write("RIFF", 0); hdr.writeUInt32LE(36 + pcm.length, 4); hdr.write("WAVE", 8);
hdr.write("fmt ", 12); hdr.writeUInt32LE(16, 16); hdr.writeUInt16LE(1, 20); hdr.writeUInt16LE(2, 22);
hdr.writeUInt32LE(SR, 24); hdr.writeUInt32LE(SR * 4, 28); hdr.writeUInt16LE(4, 32); hdr.writeUInt16LE(16, 34);
hdr.write("data", 36); hdr.writeUInt32LE(pcm.length, 40);

mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, Buffer.concat([hdr, pcm]));
