// Generates the 3 multi-track Bloodsynth score JSONs for the 68.000 s Relic Dune Chant score.
// Bloodsynth's offline score engine caps (tracks + 4) * output_frames <= 32,000,000 stereo frames,
// so at 68.000 s (3,264,000 frames @ 48 kHz) each bounce carries 5 instruments (15 instruments total).
// Run via ./render.sh to bounce all 3 stems natively with `bloodsynth score bounce` and master in Blood.
import {mkdirSync, writeFileSync} from 'node:fs'
import {dirname, resolve} from 'node:path'

const SR = 48000
const TOTAL_S = 68.0
const TOTAL_FRAMES = Math.round(TOTAL_S * SR) // 3,264,000 stereo frames

// 16 exact accelerating cue timestamps (seconds) across 26.0..54.0 s
const CUES = [
  26.0, 29.0, 32.0, 35.0, 38.0,
  40.0, 42.0, 44.0,
  45.5, 47.0, 48.5, 50.0,
  51.0, 52.0, 53.0, 53.5,
]

// D Phrygian harmonic bass roots per cue (D1=26, Eb1=27, F1=29, G1=31, A1=33, Bb1=34)
const CUE_ROOT_LO = [
  26, 26, 27, 26, 29,
  26, 27, 31,
  26, 27, 29, 31,
  33, 34, 33, 34,
]

const f = s => Math.max(0, Math.min(TOTAL_FRAMES - 65, Math.round(s * SR)))
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x))

function note(atS, durS, midi, velocity, extra = {}) {
  const at = f(atS)
  const maxFrames = TOTAL_FRAMES - at
  const frames = Math.max(64, Math.min(maxFrames, Math.round(durS * SR)))
  if (frames < 64) return null
  return {
    at,
    frames,
    midi: clamp(midi, 16, 114),
    velocity: clamp(Number(velocity.toFixed(3)), 0.02, 1.0),
    ...extra,
  }
}

function pushNote(arr, atS, durS, midi, velocity, extra = {}) {
  const n = note(atS, durS, midi, velocity, extra)
  if (n) arr.push(n)
}

function autoPts(pts) {
  // Ensure strictly increasing frame positions within [0, TOTAL_FRAMES - 1]
  const out = []
  let last = -1
  for (const p of pts) {
    const at = Math.max(last + 1, Math.min(TOTAL_FRAMES - 1, Math.round(p.s * SR)))
    if (at <= last || at >= TOTAL_FRAMES) continue
    last = at
    const entry = {at}
    if (p.gain !== undefined) entry.gain = clamp(Number(p.gain.toFixed(4)), 0.0, 4.0)
    if (p.pan !== undefined) entry.pan = clamp(Number(p.pan.toFixed(4)), -1.0, 1.0)
    if (p.send !== undefined) entry.send = clamp(Number(p.send.toFixed(4)), 0.0, 1.0)
    out.push(entry)
  }
  return out
}

function track(name, instrument, opts = {}) {
  return {
    name,
    instrument,
    level_db: opts.level_db ?? -6.0,
    pan: opts.pan ?? 0.0,
    send: opts.send ?? 0.35,
    mute: false,
    solo: false,
    tight: opts.tight ?? 0.5,
    bright: opts.bright ?? 0.55,
    warm: opts.warm ?? 0.65,
    grit: opts.grit ?? 0.35,
    punch: opts.punch ?? 0.6,
    articulation: opts.articulation ?? 'natural',
    round_robin: opts.round_robin ?? true,
    dynamics: opts.dynamics ?? 0.65,
    vowel: opts.vowel ?? 'O',
    to: opts.to ?? 'A',
    part: opts.part ?? 'auto',
    notes: opts.notes ?? [],
    automation: opts.automation ?? [],
  }
}

function scoreDoc(tracks, opts = {}) {
  return {
    schema: 1,
    frames: TOTAL_FRAMES,
    tail: 0,
    bpm: 120.0,
    swing: 50.0,
    humanize_ms: 0.0,
    seed: opts.seed ?? 1337,
    gain_db: opts.gain_db ?? -6.0,
    hall_s: opts.hall_s ?? 3.6,
    hall_db: opts.hall_db ?? -11.0,
    tracks,
  }
}

// =============================================================================
// STEM 1: 01_atmosphere_choir.json
// Night Rain + Sardaukar Throat Singer + Vocal Tract Priest + Bass Choir + Cathedral Choir
// =============================================================================
function buildAtmosphereChoir() {
  // 1. Night Rain & Puddle Drops (0.0-13.95s, 56.0-67.7s)
  const rainNotes = []
  pushNote(rainNotes, 0.02, 13.90, 60, 0.78)
  pushNote(rainNotes, 56.0, 11.65, 60, 0.70)
  const rainAuto = autoPts([
    {s: 0.0, gain: 0.05},
    {s: 0.35, gain: 1.05},
    {s: 3.0, gain: 0.92},
    {s: 13.4, gain: 0.70},
    {s: 13.96, gain: 0.0},
    {s: 55.8, gain: 0.0},
    {s: 57.5, gain: 0.28},
    {s: 61.0, gain: 0.28},
    {s: 66.2, gain: 0.18},
    {s: 67.6, gain: 0.01},
  ])

  // 2. Sardaukar Overtone Throat Singer (Left)
  const throatNotes = []
  // Act I: lone throat singer awakening (2.2-13.85s)
  pushNote(throatNotes, 2.2, 6.6, 38, 0.72, {crest: 0.45})
  pushNote(throatNotes, 9.0, 1.55, 39, 0.78, {crest: 0.40})
  pushNote(throatNotes, 10.65, 3.15, 38, 0.86, {crest: 0.55})
  // Act II: Metropolis Plane Drop -> Wingsuit Dive -> City Collapse drone
  pushNote(throatNotes, 15.1, 5.2, 38, 0.82, {crest: 0.38})
  pushNote(throatNotes, 20.4, 5.4, 39, 0.88, {crest: 0.62})
  // Act III: 16 accelerating ritual cues
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const span = nextT - t
    const key = CUE_ROOT_LO[i] + 12
    const vel = clamp(0.80 + 0.013 * i, 0.80, 0.99)
    if (span >= 2.5) {
      pushNote(throatNotes, t, 0.92, key, vel)
      pushNote(throatNotes, t + 1.0, 0.84, key, vel * 0.84)
      pushNote(throatNotes, t + 2.0, 0.84, key % 12 === 2 ? key + 1 : key, vel * 0.88)
    } else if (span >= 1.4) {
      pushNote(throatNotes, t, span * 0.50, key, vel)
      pushNote(throatNotes, t + span * 0.54, span * 0.40, key, vel * 0.88)
    } else {
      pushNote(throatNotes, t, Math.max(0.32, span - 0.05), key, vel)
    }
  }
  // Act IV: Monumental RELIC title throat drone
  pushNote(throatNotes, 55.5, 8.6, 38, 0.96, {crest: 0.14})

  // 3. Kelly-Lochbaum Vocal Tract — Sardaukar Kargyraa Fry Priest (Right)
  const priestNotes = []
  const introT = [3.2, 6.4, 9.4, 11.9]
  const introK = [38, 38, 39, 38]
  for (let i = 0; i < 4; i++) {
    pushNote(priestNotes, introT[i], i === 3 ? 1.85 : 2.15, introK[i], 0.78 + 0.05 * i, {crest: 0.35})
  }
  const act2T = [16.2, 18.8, 21.4, 23.0, 24.4, 25.25]
  const act2K = [38, 39, 38, 45, 46, 45]
  for (let i = 0; i < act2T.length; i++) {
    const dur = i < 2 ? 1.85 : i < 4 ? 1.10 : 0.58
    pushNote(priestNotes, act2T[i], dur, act2K[i], 0.80 + 0.03 * i)
  }
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const span = nextT - t
    const k = CUE_ROOT_LO[i] + 12 + (i >= 6 ? 7 : 0)
    const vel = clamp(0.84 + 0.01 * i, 0.84, 0.99)
    pushNote(priestNotes, t, Math.min(0.42, span * 0.46), k, vel)
    let off = 0.5
    let sub = 1
    while (off + 0.22 < span) {
      const sk = sub % 3 === 2 ? k + 1 : k
      pushNote(priestNotes, t + off, Math.min(0.32, span - off - 0.06), sk, vel * (sub % 2 === 0 ? 0.85 : 0.72))
      off += 0.5
      sub += 1
    }
  }
  pushNote(priestNotes, 55.5, 6.4, 45, 0.96, {crest: 0.16})

  // 4. Monastic Bass Choir (`bs_choir_bass`)
  const bassChoirNotes = []
  pushNote(bassChoirNotes, 6.0, 7.85, 26, 0.74, {crest: 0.55})
  pushNote(bassChoirNotes, 6.8, 7.05, 33, 0.62, {crest: 0.55})
  pushNote(bassChoirNotes, 9.4, 4.45, 38, 0.70, {crest: 0.50})
  // Act II
  pushNote(bassChoirNotes, 15.1, 5.3, 26, 0.78, {crest: 0.40})
  pushNote(bassChoirNotes, 15.2, 5.2, 33, 0.68, {crest: 0.40})
  pushNote(bassChoirNotes, 15.3, 5.1, 38, 0.74, {crest: 0.40})
  pushNote(bassChoirNotes, 20.6, 5.2, 27, 0.82, {crest: 0.48})
  pushNote(bassChoirNotes, 20.65, 5.15, 34, 0.70, {crest: 0.48})
  pushNote(bassChoirNotes, 20.7, 5.1, 39, 0.76, {crest: 0.48})
  // Act III
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const span = nextT - t
    const lo = CUE_ROOT_LO[i]
    const vel = clamp(0.78 + 0.013 * i, 0.78, 0.99)
    if (span >= 2.5) {
      pushNote(bassChoirNotes, t, 1.42, lo, vel)
      pushNote(bassChoirNotes, t, 1.42, lo + 12, vel * 0.90)
      pushNote(bassChoirNotes, t + 1.5, 1.38, lo, vel * 0.86)
      pushNote(bassChoirNotes, t + 1.5, 1.38, lo + 7, vel * 0.76)
    } else {
      const dur = Math.max(0.32, span - 0.06)
      pushNote(bassChoirNotes, t, dur, lo, vel)
      pushNote(bassChoirNotes, t, dur, lo + 7, vel * 0.80)
      pushNote(bassChoirNotes, t, dur, lo + 12, vel * 0.92)
    }
  }
  // Act IV: Colossal RELIC bass foundation
  pushNote(bassChoirNotes, 55.5, 6.8, 26, 0.99, {crest: 0.12})
  pushNote(bassChoirNotes, 55.5, 6.6, 33, 0.88, {crest: 0.12})
  pushNote(bassChoirNotes, 55.5, 6.8, 38, 0.95, {crest: 0.12})

  // 5. Cathedral Choir (`bs_choir_cathedral`)
  const cathNotes = []
  // Act II: Vast Phrygian skyline clusters
  pushNote(cathNotes, 15.3, 4.8, 50, 0.68, {crest: 0.45})
  pushNote(cathNotes, 15.4, 4.7, 57, 0.64, {crest: 0.45})
  pushNote(cathNotes, 15.6, 4.5, 62, 0.58, {crest: 0.45})
  pushNote(cathNotes, 20.6, 4.9, 51, 0.74, {crest: 0.52})
  pushNote(cathNotes, 20.7, 4.8, 58, 0.70, {crest: 0.52})
  pushNote(cathNotes, 20.8, 4.7, 62, 0.68, {crest: 0.52})
  // Act III: Building war-chant shouts
  pushNote(cathNotes, 29.0, 2.4, 50, 0.66, {crest: 0.40})
  pushNote(cathNotes, 29.0, 2.4, 57, 0.62, {crest: 0.40})
  pushNote(cathNotes, 32.0, 2.4, 51, 0.72, {crest: 0.40})
  pushNote(cathNotes, 32.0, 2.4, 58, 0.68, {crest: 0.40})
  pushNote(cathNotes, 35.0, 2.4, 50, 0.78, {crest: 0.35})
  pushNote(cathNotes, 35.0, 2.4, 57, 0.74, {crest: 0.35})
  pushNote(cathNotes, 38.0, 1.7, 53, 0.84, {crest: 0.30})
  pushNote(cathNotes, 38.0, 1.7, 60, 0.80, {crest: 0.30})
  for (let i = 5; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const dur = Math.max(0.32, nextT - t - 0.05)
    const r = CUE_ROOT_LO[i] + 24
    const vel = clamp(0.80 + 0.018 * (i - 5), 0.80, 0.99)
    pushNote(cathNotes, t, dur, r, vel)
    pushNote(cathNotes, t, dur, r + 7, vel * 0.92)
    if (i >= 10) {
      pushNote(cathNotes, t, dur, r + 12, vel * 0.86)
    }
  }
  // Act IV: Monumental RELIC Title Choir
  pushNote(cathNotes, 55.5, 6.8, 50, 0.98, {crest: 0.14})
  pushNote(cathNotes, 55.5, 6.6, 57, 0.95, {crest: 0.14})
  pushNote(cathNotes, 55.5, 6.4, 62, 0.94, {crest: 0.14})
  pushNote(cathNotes, 55.5, 2.0, 63, 0.68, {crest: 0.10})

  return scoreDoc([
    track('rain_puddle', 'bs_studio_puddle_rain', {level_db: -4.0, pan: 0.0, send: 0.18, notes: rainNotes, automation: rainAuto}),
    track('throat_singer', 'bs_throat_singer', {level_db: -4.5, pan: -0.32, send: 0.45, bright: 0.68, grit: 0.55, notes: throatNotes}),
    track('vocal_tract', 'bs_vocal_tract', {level_db: -5.0, pan: 0.32, send: 0.42, bright: 0.72, grit: 0.65, notes: priestNotes}),
    track('choir_bass', 'bs_choir_bass', {level_db: -4.0, pan: 0.0, send: 0.52, warm: 0.78, vowel: 'O', to: 'A', part: 'bass', notes: bassChoirNotes}),
    track('choir_cathedral', 'bs_choir_cathedral', {level_db: -5.5, pan: 0.0, send: 0.66, bright: 0.64, vowel: 'A', to: 'O', notes: cathNotes}),
  ], {seed: 101, gain_db: -5.0, hall_s: 4.0, hall_db: -10.5})
}

// =============================================================================
// STEM 2: 02_brass_strings.json
// Braam + Dune Bass Sub + Tuba + French Horn + Bowed Cello
// =============================================================================
function buildBrassStrings() {
  // 1. Monumental Braam (`bs_braam`)
  const braamNotes = []
  pushNote(braamNotes, 15.0, 4.6, 26, 0.92)
  pushNote(braamNotes, 20.5, 4.4, 27, 0.94)
  for (const [t, k, v] of [
    [26.0, 26, 0.84], [32.0, 27, 0.88], [38.0, 29, 0.90],
    [44.0, 31, 0.92], [48.5, 29, 0.94], [51.0, 33, 0.96], [53.0, 33, 0.98],
  ]) {
    pushNote(braamNotes, t, 1.8, k, v)
  }
  pushNote(braamNotes, 55.5, 6.2, 26, 1.0)

  // 2. Dune Bass Sub Foundation (`dune_bass`)
  const duneNotes = []
  pushNote(duneNotes, 6.5, 7.35, 26, 0.62)
  pushNote(duneNotes, 15.0, 5.4, 26, 0.82)
  pushNote(duneNotes, 20.5, 5.35, 27, 0.86)
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const dur = Math.max(0.32, nextT - t - 0.06)
    pushNote(duneNotes, t, dur, CUE_ROOT_LO[i], clamp(0.82 + 0.011 * i, 0.82, 0.98))
  }
  pushNote(duneNotes, 55.5, 7.8, 26, 0.98)

  // 3. Low Brass Tuba (`bs_tuba`)
  const tubaNotes = []
  pushNote(tubaNotes, 15.0, 5.3, 26, 0.80, {crest: 0.35})
  pushNote(tubaNotes, 15.0, 5.3, 38, 0.74, {crest: 0.35})
  pushNote(tubaNotes, 20.5, 5.3, 27, 0.82, {crest: 0.42})
  pushNote(tubaNotes, 20.5, 5.3, 39, 0.76, {crest: 0.42})
  for (let i = 4; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const dur = Math.min(1.35, nextT - t - 0.05)
    pushNote(tubaNotes, t, dur, CUE_ROOT_LO[i], clamp(0.80 + 0.016 * (i - 4), 0.80, 0.99))
  }
  pushNote(tubaNotes, 55.5, 6.8, 26, 0.99, {crest: 0.14})
  pushNote(tubaNotes, 55.5, 6.6, 38, 0.92, {crest: 0.14})

  // 4. French Horn (`bs_french_horn`)
  const hornNotes = []
  pushNote(hornNotes, 15.1, 5.1, 50, 0.78, {crest: 0.42})
  pushNote(hornNotes, 16.6, 3.6, 57, 0.70, {crest: 0.45})
  pushNote(hornNotes, 20.5, 5.2, 51, 0.82, {crest: 0.55})
  pushNote(hornNotes, 22.0, 3.7, 58, 0.76, {crest: 0.55})
  for (let i = 4; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const dur = Math.min(1.05, nextT - t - 0.05)
    pushNote(hornNotes, t, dur, CUE_ROOT_LO[i] + 24, clamp(0.80 + 0.016 * (i - 4), 0.80, 0.99))
  }
  // Monumental RELIC Title Horn unison + fifth + octave
  pushNote(hornNotes, 55.5, 6.9, 50, 0.98, {crest: 0.12})
  pushNote(hornNotes, 55.5, 6.7, 57, 0.92, {crest: 0.12})
  pushNote(hornNotes, 55.5, 6.4, 62, 0.86, {crest: 0.12})

  // 5. Bowed Cello (`bs_bowed_cello`)
  const celloNotes = []
  pushNote(celloNotes, 15.0, 5.3, 38, 0.76, {crest: 0.40})
  pushNote(celloNotes, 15.2, 5.1, 45, 0.64, {crest: 0.40})
  pushNote(celloNotes, 20.5, 5.3, 39, 0.80, {crest: 0.50})
  pushNote(celloNotes, 20.6, 5.2, 46, 0.68, {crest: 0.50})
  // Driving dark 8th-note ostinato across 26.0..53.75 s
  let idx = 0
  for (let t = 26.0; t < 53.70; t += 0.25) {
    let ci = 0
    for (let c = 0; c < CUES.length; c++) {
      if (t >= CUES[c] - 0.001) ci = c
    }
    const base = CUE_ROOT_LO[ci] + 12
    const accent = idx % 4 === 0 || idx % 4 === 3
    const k = idx % 8 === 6 ? base + 1 : base
    const prog = (t - 26.0) / 28.0
    const vel = clamp((accent ? 0.80 : 0.58) + 0.18 * prog, 0.55, 0.98)
    pushNote(celloNotes, t, 0.20, k, vel)
    idx += 1
  }
  pushNote(celloNotes, 55.5, 7.2, 38, 0.88, {crest: 0.14})

  return scoreDoc([
    track('braam', 'bs_braam', {level_db: -4.5, pan: 0.0, send: 0.52, grit: 0.62, warm: 0.72, notes: braamNotes}),
    track('dune_bass', 'dune_bass', {level_db: -5.5, pan: 0.0, send: 0.22, warm: 0.82, grit: 0.45, notes: duneNotes}),
    track('tuba', 'bs_tuba', {level_db: -5.5, pan: -0.18, send: 0.44, warm: 0.76, notes: tubaNotes}),
    track('french_horn', 'bs_french_horn', {level_db: -4.5, pan: 0.18, send: 0.58, bright: 0.68, notes: hornNotes}),
    track('bowed_cello', 'bs_bowed_cello', {level_db: -5.5, pan: -0.24, send: 0.38, articulation: 'accent', notes: celloNotes}),
  ], {seed: 202, gain_db: -5.5, hall_s: 3.8, hall_db: -11.0})
}

// =============================================================================
// STEM 3: 03_percussion_fx.json
// Cinema Boom + Taiko War Drums + Orchestral Anvil + Rope Snare + Reverse Inhale / Whooshes
// =============================================================================
function buildPercussionFx() {
  // 1. Cinema Boom (`bs_cinema_boom`)
  const boomNotes = []
  pushNote(boomNotes, 15.0, 2.2, 36, 0.96) // Plane Drop impact
  pushNote(boomNotes, 18.5, 1.8, 36, 0.84) // Wingsuit Dive into city
  pushNote(boomNotes, 21.0, 1.8, 37, 0.88) // Skyscrapers collapsing live
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const vel = clamp(0.84 + 0.01 * i, 0.84, 0.99)
    pushNote(boomNotes, t, 1.2, 36, vel)
  }
  pushNote(boomNotes, 55.5, 3.2, 36, 1.0) // Monumental RELIC title boom

  // 2. Ritual Taiko War Drums (`taiko`)
  const taikoNotes = []
  for (let i = 0; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const span = nextT - t
    const vel = clamp(0.82 + 0.011 * i, 0.82, 0.99)
    pushNote(taikoNotes, t, 0.45, 57, vel)
    // Sub-beat ritual pattern accelerating with cue density
    const step = span >= 2.5 ? 0.5 : span >= 1.4 ? 0.375 : 0.25
    let off = step
    let sidx = 1
    while (off + 0.12 < span) {
      const sv = vel * (sidx % 2 === 0 ? 0.82 : 0.62)
      pushNote(taikoNotes, t + off, 0.28, sidx % 3 === 0 ? 55 : 57, sv)
      off += step
      sidx += 1
    }
  }
  pushNote(taikoNotes, 55.5, 0.85, 55, 0.98)

  // 3. Orchestral Anvil (`bs_orchestral_anvil`)
  const anvilNotes = []
  for (const t of [29.0, 35.0, 38.0, 42.0, 44.0, 47.0, 50.0, 51.0, 52.0, 53.0, 53.5]) {
    pushNote(anvilNotes, t, 0.65, 62, t >= 50.0 ? 0.95 : 0.80)
  }
  pushNote(anvilNotes, 55.5, 1.2, 62, 0.96)

  // 4. Orchestral Rope Snare (`bs_orchestral_rope_snare`)
  const snareNotes = []
  for (let i = 3; i < CUES.length; i++) {
    const t = CUES[i]
    const nextT = i + 1 < CUES.length ? CUES[i + 1] : 53.92
    const span = nextT - t
    const vel = clamp(0.74 + 0.02 * (i - 3), 0.74, 0.99)
    pushNote(snareNotes, t, 0.28, 57, vel)
    if (span >= 1.4) {
      pushNote(snareNotes, t + span * 0.5, 0.24, 57, vel * 0.78)
      pushNote(snareNotes, t + span - 0.125, 0.14, 57, vel * 0.68)
    } else if (i < CUES.length - 1) {
      pushNote(snareNotes, t + span * 0.5, 0.18, 57, vel * 0.82)
    }
  }
  // Sharp final snare crack right at 53.5s before 54.0s hard silence
  pushNote(snareNotes, 53.5, 0.36, 57, 1.0)

  // 5. Reverse Inhale & Doppler Whooshes (`bs_air_reverse_whoosh`)
  const fxNotes = []
  // 14.6-15.0s: Dark reverse-inhale pickup into Plane Drop!
  pushNote(fxNotes, 14.60, 0.40, 48, 0.96)
  // Act II Doppler sub-pass whooshes (Wingsuit Dive -> Collapse -> Maverick -> Act III)
  pushNote(fxNotes, 17.80, 0.70, 45, 0.78)
  pushNote(fxNotes, 20.20, 0.80, 43, 0.84)
  pushNote(fxNotes, 22.90, 0.60, 46, 0.86)
  pushNote(fxNotes, 25.35, 0.65, 48, 0.90)
  // Final tension inhale into 53.5s snare crack
  pushNote(fxNotes, 53.05, 0.45, 50, 0.88)

  return scoreDoc([
    track('cinema_boom', 'bs_cinema_boom', {level_db: -3.5, pan: 0.0, send: 0.42, punch: 0.88, notes: boomNotes}),
    track('taiko', 'taiko', {level_db: -4.5, pan: -0.20, send: 0.36, punch: 0.82, articulation: 'accent', notes: taikoNotes}),
    track('anvil', 'bs_orchestral_anvil', {level_db: -7.5, pan: 0.28, send: 0.48, bright: 0.76, notes: anvilNotes}),
    track('rope_snare', 'bs_orchestral_rope_snare', {level_db: -5.5, pan: 0.16, send: 0.34, tight: 0.72, punch: 0.85, notes: snareNotes}),
    track('reverse_whoosh', 'bs_air_reverse_whoosh', {level_db: -4.0, pan: 0.0, send: 0.36, notes: fxNotes}),
  ], {seed: 303, gain_db: -5.0, hall_s: 3.2, hall_db: -11.5})
}

const outDir = resolve(process.argv[2] || '.scratch/relic/v13/bloodsynth_stems')
mkdirSync(outDir, {recursive: true})

const scores = [
  ['01_atmosphere_choir.json', buildAtmosphereChoir()],
  ['02_brass_strings.json', buildBrassStrings()],
  ['03_percussion_fx.json', buildPercussionFx()],
]

for (const [name, doc] of scores) {
  const path = resolve(outDir, name)
  writeFileSync(path, JSON.stringify(doc, null, 2) + '\n')
  const cues = doc.tracks.reduce((a, t) => a + t.notes.length, 0)
  console.log(`Wrote ${path} (${doc.tracks.length} tracks, ${cues} cues, ${TOTAL_FRAMES} frames @ ${SR} Hz)`)
}
