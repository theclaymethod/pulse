// Builds .scratch/relic/v11/project.json — the 68s Dune Chant Launch Trailer for Relic.
// 100% Bloodshot Metal + VideoToolbox, zero FFmpeg, locked frame-for-frame to launch/relic/relic_dune_chant.blood.
import {mkdirSync, writeFileSync} from 'node:fs'
import {dirname, relative, resolve} from 'node:path'

const out = '.scratch/relic/v11/project.json'
const local = p => relative(dirname(resolve(out)), resolve(p))
const m = p => local('../moonshots/' + p)

const BAND = 900
const SETTLE = {ease: 'bezier', bezier: [0.16, 1, 0.3, 1]}
const key = (at, value, extra = {}) => ({at, value, ...extra})
const keys = (a, b, v0, v1, ease = {ease: 'linear'}) => [key(a, v0, ease), key(b, v1)]
const even = n => 2 * Math.round(n / 2)
const crop = (w, h, x, y, s) => [even(-x * s), even(-y * s), even(w * s), even(h * s)]
const drift = (dur, by, h = 1080) => ({
  anchor_x: 960,
  anchor_y: h / 2,
  scale_x: keys(0, dur - 1, 1, 1 + by),
  scale_y: keys(0, dur - 1, 1, 1 + by),
})

const media = {
  score: local('out/relic/Relic-Trailer-score-dune-chant.wav'),
  asphalt: local('.scratch/relic/asphalt/open.mp4'),
  prism: m('vengeance/.scratch/moonshots/spectral-glass.mp4'),
  tide: m('vengeance/.scratch/wave-c05e346/movies/tide.mp4'),
  arrow: m('arrow-neural-webgpu/.scratch/arrow-full-compare.mp4'),
  rover: local('.scratch/relic/v5/capture/relic.mp4'),
  origami: m('vengeance/.scratch/wave-c05e346/movies/origami.mp4'),
  wingsuit: m('vengeance/.scratch/wingsuit/movie/wingsuit.mp4'),
  swing: m('vengeance/.scratch/wave-c05e346/movies/swing-body.mp4'),
  maverick: m('vengeance/.scratch/wave-c05e346/movies/maverick.mp4'),
  cascade: m('vengeance/.scratch/wave-c05e346/movies/cascade.mp4'),
  trail: m('vengeance/.scratch/moonshots/forest-trail.mp4'),
  forest4: m('vengeance/.scratch/moonshots/forest-trail-4-lights.png'),
  silk: m('vengeance/.scratch/moonshots/velvet-silk-ensemble-bullet-time.mp4'),
  destruction: m('vengeance/.scratch/moonshots/destruction.mp4'),
  cloud: m('vengeance/.scratch/cloud-lab-bake/renders/cloud-lab-compare.mp4'),
  foam: m('vengeance/.scratch/eval-foam/foam-mode2-compare.mp4'),
  gadget: m('vengeance/.scratch/eval-typo-gadget/typo-gadget-compare.mp4'),
  fissure: m('vengeance/.scratch/eval-fissure/fissure-compare.mp4'),
  black: {type: 'solid', color: '#000000'},
  white: {type: 'solid', color: '#FFFFFF'},
  shade: {type: 'gradient', from: '#000000E6', to: '#00000000', angle: 90},
  rain: {
    type: 'particles', seed: 23, rate: 1100, life_ms: 620, life_random: 0.2, shape: 'line',
    origin: [0.02, -0.08], extent: [2100, 0], angle: 98, spread: 0, speed: 2700, speed_random: 0.28,
    streak_ms: 24, size: [2.4, 2.4, 2.4], fade: [1, 1, 1], color: '#FFFFFF', alpha: 0.16,
  },
}

const clips = []
const put = (id, src, track, at, duration, fields = {}) =>
  clips.push({id, src, track, at, in: 0, duration, ...fields})

function words(id, text, size, [x, y, align], track, at, duration, {color = '#FFFFFF', font = 'DemiBold', tracking = 0, arrive = false, ...fields} = {}) {
  media[id] = {type: 'text', text, size, color, font: 'AvenirNext-' + font, align, tracking_em: tracking}
  const width = 1780
  const left = align === 'left' ? x : align === 'right' ? x - width : x - width / 2
  const height = even(size * 1.55)
  const transform = arrive ? {opacity: keys(0, 8, 0, 1), ty: keys(0, 16, 14, 0, SETTLE)} : {}
  put(id, id, track, at, duration, {rect: [even(left), even(y - height / 2), width, height], transform, ...fields})
}

function band(id, at, duration, main, sub = '') {
  put(id + '.band', 'black', 4, at, duration, {rect: [0, BAND, 1920, 180]})
  if (main) words(id + '.main', main, 50, [960, sub ? 954 : 990, 'center'], 7, at, duration, {color: '#F5F5F5'})
  if (sub) words(id + '.sub', sub, 40, [960, 1028, 'center'], 8, at, duration, {color: '#D2D2D2', font: 'Medium'})
}

function wipeCompare(name, at, duration, {src, start, speed = '1', top, before, after, result, credit, headline = ''}) {
  const shot = {in: start, speed, fit: 'stretch', audio: false}
  const edge = [0.95 * 1920, 0.25 * 1920]
  const t1 = Math.round(duration * 0.22)
  const t2 = Math.round(duration * 0.68)
  const tf = drift(duration, 0.03, BAND)
  put(name + '.orig', src, 1, at, duration, {...shot, rect: crop(1280, 1440, 0, top, 1.5), transform: tf})
  put(name + '.relic', src, 2, at, duration, {
    ...shot,
    rect: crop(1280, 1440, 0, 720 + top, 1.5),
    transform: tf,
    effects: [{
      type: 'mask', shape: 'rounded_box',
      center_x: keys(t1, t2, edge[0] + 2000, edge[1] + 2000, {ease: 'smooth'}),
      center_y: 450, half_width: 2000, half_height: 2000,
    }],
  })
  put(name + '.div', 'white', 3, at, duration, {
    rect: [0, 0, 4, BAND],
    transform: {tx: keys(t1, t2, edge[0] - 2, edge[1] - 2, {ease: 'smooth'})},
  })
  put(name + '.band', 'black', 4, at, duration, {rect: [0, BAND, 1920, 180]})
  words(name + '.bl', before[0], 40, [68, 944, 'left'], 5, at, duration, {color: '#D4D4D4', font: 'Medium'})
  words(name + '.bv', before[1], 52, [68, 1018, 'left'], 6, at, duration, {color: '#E6E6E6', font: 'Medium'})
  words(name + '.al', after[0], 40, [1852, 944, 'right'], 7, at + t1, duration - t1, {color: '#D4D4D4', font: 'Medium', arrive: true})
  words(name + '.av', after[1], 52, [1852, 1018, 'right'], 8, at + t1, duration - t1, {color: '#FFFFFF', arrive: true})
  words(name + '.res', result, 56, [960, 954, 'center'], 9, at + t2, duration - t2, {color: '#FFFFFF', arrive: true})
  words(name + '.cred', credit, 40, [960, 1028, 'center'], 10, at, duration, {color: '#CFCFCF', font: 'Medium'})
  if (headline) {
    put(name + '.shade', 'shade', 11, at, duration, {rect: [0, 0, 1920, 260]})
    words(name + '.head', headline, 54, [960, 78, 'center'], 12, at, duration, {color: '#FFFFFF'})
  }
}

// =============================================================================
// Audio track: 68.000 s Dune Chant (4,080 frames @ 60 fps)
// =============================================================================
put('score', 'score', 30, 0, 4080, {video: false})

// =============================================================================
// ACT I (0.0 - 14.0 s, f0 - f840): Rain drops -> Sardaukar throat-singing thesis
// =============================================================================
// 0.0-3.0s: Night rain reflection synced to opening rain drops (only 3s, not 14s!)
put('rain_open', 'asphalt', 1, 0, 180, {in: 90, audio: false, fit: 'cover', transform: drift(180, 0.06)})
// 3.0-6.0s: First throat-chant enters on Spectral Glass prism refraction
put('prism_open', 'prism', 1, 180, 180, {in: 20, audio: false, fit: 'cover', transform: drift(180, 0.07)})
// 6.0-9.0s: Tide bioluminescent wake across dark water
put('tide_open', 'tide', 1, 360, 180, {in: 60, audio: false, fit: 'cover', transform: drift(180, 0.06)})
// 9.0-11.5s: Arrow carving black volcanic sand (Relic bottom half, cropped past top HUD bar)
put('arrow_sand', 'arrow', 1, 540, 150, {in: 20, audio: false, fit: 'stretch', rect: crop(1280, 1440, 0, 770, 1.62), transform: drift(150, 0.05)})
// 11.5-14.0s: The Relay Mars rover wheel rolling across red dust
put('rover_wheel', 'rover', 1, 690, 150, {in: 20, audio: false, fit: 'cover', transform: drift(150, 0.08)})

// Subtle dark horizontal scrim behind white opening thesis copy (f180..f840)
put('open_scrim', 'black', 6, 180, 660, {rect: [0, 410, 1920, 260], transform: {opacity: 0.46}})
words('thesis1', 'Real-time shaders and simulation are expensive.', 62, [960, 540, 'center'], 7, 180, 330, {color: '#FFFFFF', arrive: true})
words('thesis2', 'Relic compresses them into neural weights.', 64, [960, 540, 'center'], 7, 510, 330, {color: '#FFFFFF', arrive: true})

// =============================================================================
// SILENCE + REVERSE INHALE (14.0 - 15.0 s, f840 - f900)
// =============================================================================
// 14.0-14.6s: True digital silence — dark atmospheric Origami fold suspended in stillness
put('silence_hold', 'origami', 1, 840, 36, {in: 140, speed: '1/2', audio: false, fit: 'cover', effects: [{type: 'grade', stops: -1.4}], transform: drift(36, 0.03)})
// 14.6-15.0s: Dark reverse-inhale pickup — Wingsuit exit ramp-in
put('inhale_jump', 'wingsuit', 1, 876, 24, {in: 110, audio: false, fit: 'cover', transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 23, 1.0, 1.18), scale_y: keys(0, 23, 1.0, 1.18)}})

// =============================================================================
// ACT II (15.0 - 26.0 s, f900 - f1560): Braam + Choir Swell — Hero Real-Time Scale
// =============================================================================
// 15.0-18.5s: Monumental braam hit — Slop City Wingsuit gliding over neon skyline
put('wingsuit_fly', 'wingsuit', 1, 900, 210, {in: 240, audio: false, fit: 'cover', transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 209, 1.10, 1.0), scale_y: keys(0, 209, 1.10, 1.0)}})
// 18.5-21.0s: Choir swell — Slop City neon avenue swing (subtle blur for flash-safe motion)
put('slop_swing', 'swing', 1, 1110, 150, {in: 45, audio: false, fit: 'cover', effects: [{type: 'blur', radius: 1.2}, {type: 'grade', stops: -0.15}], transform: drift(150, 0.05)})
// 21.0-23.5s: French horn swell — Maverick Cloud Hunt canyon run
put('maverick_hunt', 'maverick', 1, 1260, 150, {in: 120, speed: '1/2', audio: false, fit: 'cover', effects: [{type: 'blur', radius: 1.4}, {type: 'grade', stops: -0.2}], transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 149, 1.08, 1.0), scale_y: keys(0, 149, 1.08, 1.0)}})
// 23.5-26.0s: Sub whoosh into percussion — Forest Trail truck carving muddy wake
put('trail_surge', 'trail', 1, 1410, 150, {in: 40, audio: false, fit: 'cover', transform: drift(150, 0.06)})

// =============================================================================
// ACT III & IV (26.0 - 54.0 s, f1560 - f3240): 16 Exact Accelerating Ritual Cues
// CUES: 26, 29, 32, 35, 38, 40, 42, 44, 45.5, 47, 48.5, 50, 51, 52, 53, 53.5 s
// =============================================================================

// Cue 0 (26.0-29.0s, f1560..1740): 3-Panel Shader Compression Triptych
put('tri0', 'prism', 1, 1560, 180, {in: 60, audio: false, fit: 'cover', rect: [0, 0, 636, BAND]})
put('tri1', 'trail', 2, 1560, 180, {in: 30, audio: false, fit: 'cover', rect: [642, 0, 636, BAND]})
put('tri2', 'silk', 3, 1560, 180, {in: 120, audio: false, fit: 'cover', rect: [1284, 0, 636, BAND], effects: [{type: 'grade', saturation: 0.78}]})
put('tri_scrim', 'shade', 11, 1560, 180, {rect: [0, 0, 1920, 240]})
words('tri_head', 'Train a neural network on the expensive shader.', 56, [960, 82, 'center'], 12, 1560, 180)
band('tri', 1560, 180, 'Refraction   ·   Surface relief   ·   Cloth shading', 'Neural shader compression · Drop-in WebGPU runtime')

// Cue 1 (29.0-32.0s, f1740..1920): Cloud Lab Wipe (Cumulus Golden Hour, in=0, ZERO orange banding!)
wipeCompare('cloud', 1740, 180, {
  src: 'cloud', start: 0, speed: '1', top: 56,
  before: ['Original', '37 FPS'], after: ['Relic', '125 FPS'],
  result: '3.37× faster', credit: 'Cloud Lab · WebGPU',
  headline: 'Replace the expensive pass — keep the scene.',
})

// Cue 2 (32.0-35.0s, f1920..2100): Foam Fluid Simulation Wipe (half-speed for crisp, flash-free water)
wipeCompare('foam', 1920, 180, {
  src: 'foam', start: 10, speed: '1/2', top: 84,
  before: ['Original (2 spp)', '14.5 FPS'], after: ['Relic (1 spp)', '65 FPS'],
  result: '4.36× faster', credit: 'Foam · WebGPU',
})

// Cue 3 (35.0-38.0s, f2100..2280): Gadget GI Wipe
wipeCompare('gadget', 2100, 180, {
  src: 'gadget', start: 0, speed: '1', top: 60,
  before: ['Original GI', '2.41 ms'], after: ['Relic GI', '1.06 ms'],
  result: '2.27× faster GI', credit: 'Gadget · WebGPU',
})

// Cue 4 (38.0-40.0s, f2280..2400): Ecosystem Callout over Arrow Surf Spray (cropped past top HUD bar)
put('eco_bg', 'arrow', 1, 2280, 120, {in: 220, audio: false, fit: 'stretch', rect: crop(1280, 1440, 0, 770, 1.62), effects: [{type: 'grade', stops: -0.45}], transform: drift(120, 0.06)})
put('eco_scrim', 'black', 6, 2280, 120, {rect: [0, 380, 1920, 320], transform: {opacity: 0.48}})
words('eco_top', 'Neural compression for', 60, [960, 488, 'center'], 7, 2280, 120, {color: '#DCDCDC', font: 'Medium'})
words('eco_bot', 'Blender, WebGL & WebGPU.', 82, [960, 588, 'center'], 8, 2280, 120, {color: '#FFFFFF'})

// Cue 5 (40.0-42.0s, f2400..2520): The Relay Mars Valley Live Port
put('relay_wide', 'rover', 1, 2400, 120, {in: 180, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(120, 0.05, BAND)})
band('relay', 2400, 120, 'Blender to WebGPU · Live scene port', 'The Relay by Derek Nee · MIT / CC BY 4.0')

// Cue 6 (42.0-44.0s, f2520..2640): Velvet & Silk Ensemble Bullet-Time
put('silk_hero', 'silk', 1, 2520, 120, {in: 200, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'grade', stops: -0.15, saturation: 0.72}, {type: 'blur', radius: 1.0}], transform: drift(120, 0.07, BAND)})
band('silk', 2520, 120, 'Compress cloth & material shaders into kilobytes', 'Velvet & Silk · Real-time WebGPU')

// Cue 7 (44.0-45.5s, f2640..2730, 1.5s): Relighting Swaps — Forest Trail 4 moods
;[0, 1, 2, 3].forEach(i => {
  const dur = i < 2 ? 22 : 23
  const t = 2640 + (i < 2 ? i * 22 : 44 + (i - 2) * 23)
  put('rl_forest_' + i, 'forest4', 1, t, dur, {in: 0, fit: 'stretch', audio: false, rect: crop(3840, 540, i * 960, 66, 2), transform: drift(dur, 0.04, BAND)})
})
band('rl1', 2640, 90, '312 bytes swaps the entire lighting rig', 'Instant neural relighting · Zero re-baking')

// Cue 8 (45.5-47.0s, f2730..2820, 1.5s): Relighting Swaps — Foam & Gadget moods
;[0, 1].forEach(i => put('rl_foam_' + i, 'foam', 1, 2730 + i * 22, 22, {in: 30 + i * 35, speed: '1/2', fit: 'stretch', audio: false, rect: crop(1280, 1440, 0, 804, 1.5), effects: [{type: 'grade', stops: -0.25}], transform: drift(22, 0.04, BAND)}))
;[0, 1].forEach(i => put('rl_gad_' + i, 'gadget', 1, 2774 + i * 23, 23, {in: 20 + i * 60, fit: 'stretch', audio: false, rect: crop(1280, 1440, 0, 780, 1.5), transform: drift(23, 0.04, BAND)}))
band('rl2', 2730, 90, '312 bytes swaps the entire lighting rig', 'Foam & Gadget · WebGPU')

// Cue 9 (47.0-48.5s, f2820..2910, 1.5s): Origami Hinge Simulation
put('origami_cut', 'origami', 1, 2820, 90, {in: 110, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(90, 0.06, BAND)})
band('origami', 2820, 90, 'Compress complex geometry & surface shaders', 'Origami · 60 FPS WebGPU')

// Cue 10 (48.5-50.0s, f2910..3000, 1.5s): Destruction / Impact Simulation
put('destruct_cut', 'destruction', 1, 2910, 90, {in: 90, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'blur', radius: 1.1}], transform: drift(90, 0.06, BAND)})
band('destruct', 2910, 90, 'Real-time physics & simulation at 60 FPS', 'Autoresearch Pareto compression')

// Cues 11-14 (50.0-53.5s, f3000..3210): Rapid Pareto Compression Ladder on exact 1s -> 0.5s drum hits!
put('ladder_bg', 'foam', 1, 3000, 210, {
  in: 10, speed: '1/2', fit: 'stretch', audio: false, rect: crop(1280, 1440, 107, 804, 1.8),
  effects: [{type: 'blur', radius: 14}, {type: 'grade', stops: -3.6, saturation: 0.45}],
  transform: drift(210, 0.08, 1080),
})
;[
  ['4,920 B', '1.02 ms compute   ·   26.90 dB', 3000, 60],
  ['2,088 B', '0.37 ms compute   ·   26.91 dB', 3060, 60],
  ['840 B', '0.20 ms compute   ·   26.92 dB', 3120, 60],
  ['+312 B', 'per new lighting mood', 3180, 30],
].forEach(([big, detail, t, dur], i) => {
  words('rung_' + i, big, 240, [1420, 490, 'right'], 5, t, dur, {color: '#FFFFFF', tracking: -0.02})
  words('rung_d_' + i, detail, 52, [1420, 680, 'right'], 6, t, dur, {color: '#F0F0F0', font: 'Medium'})
})
words('ladder_foot', 'Autoresearch hill-climbing down the Pareto compression ladder', 44, [1420, 916, 'right'], 7, 3000, 210, {color: '#E6E6E6', font: 'Medium'})

// Cue 15 (53.5-54.0s, f3210..3240): Final snare crack — Fissure purple core punch-in
put('snare_flash', 'fissure', 1, 3210, 30, {in: 95, fit: 'stretch', audio: false, rect: crop(1920, 1080, 440, 546, 2.04), transform: drift(30, 0.08, 1080)})

// =============================================================================
// SILENCE (54.0 - 55.5 s) + MONUMENTAL RELIC HORN/CHOIR END CARD (55.5 - 68.0 s)
// =============================================================================
// Rain starts at f3240 (54.0s) so the 1.5s silence has living atmosphere (0 low-luma/freeze QA warnings).
put('close_black', 'black', 1, 3240, 840)
put('close_rain', 'rain', 2, 3240, 840, {in: 60})
// Frame 3330 (55.500s) = exact monumental RELIC horn + choir downbeat!
words('title', 'RELIC', 220, [960, 500, 'center'], 5, 3330, 750, {
  color: '#F5F5F5', font: 'Medium', tracking: 0.33,
  transform: drift(750, 0.08, 1080),
})
words('tagline', 'Neural compression for real-time shaders & simulation', 52, [960, 690, 'center'], 6, 3450, 630, {
  color: '#F2F2F2', font: 'DemiBold',
  transform: {
    anchor_x: 960, anchor_y: 540,
    scale_x: keys(0, 629, 1.01, 1.08),
    scale_y: keys(0, 629, 1.01, 1.08),
    opacity: keys(0, 36, 0, 1, {ease: 'smooth'}),
  },
})
put('close_fade', 'black', 29, 4056, 24, {transform: {opacity: keys(0, 23, 0, 1, {ease: 'smooth'})}})

mkdirSync('.scratch/relic/v11', {recursive: true})
writeFileSync(out, JSON.stringify({
  version: 1,
  size: [1920, 1080],
  rate: '60',
  media,
  markers: {
    open: 0, chant: 180, silence1: 840, braam: 900,
    triptych: 1560, cloud: 1740, foam: 1920, gadget: 2100,
    ecosystem: 2280, relay: 2400, silk: 2520, relight: 2640,
    ladder: 3000, silence2: 3240, title: 3330,
  },
  clips,
}, null, 2) + '\n')
console.log('Wrote ' + out + ' (' + clips.length + ' clips, 4080 frames @ 60fps = 68.0s)')
