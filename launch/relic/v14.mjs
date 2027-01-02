// Builds .scratch/relic/v14/project.json — the 68s Bloodsynth Dune Chant Launch Trailer (v14) for Relic.
// 100% Bloodshot Metal + VideoToolbox, zero FFmpeg, locked frame-for-frame to launch/relic/bloodsynth_dune/.
// Centerpiece hero run (14.6-23.5s, f876..f1410): continuous F/A-18E Super Hornet canopy-blow + rocket-seat ejection
// -> SF-hills wingsuit dive -> live skyscraper collapse + Mode 2 dust surge -> fixed-knee web swing (vengeance >= 292014c).
import {mkdirSync, writeFileSync} from 'node:fs'
import {dirname, relative, resolve} from 'node:path'

const out = '.scratch/relic/v14/project.json'
const local = p => relative(dirname(resolve(out)), resolve(p))
const cin = name => local(`../vengeance/.scratch/cinema/v12/${name}.mp4`)
const cin14 = name => local(`../vengeance/.scratch/cinema/v14/${name}.mp4`)
const web = name => local(`.scratch/v12-web-captures/${name}.mp4`)

const BAND = 900
const SETTLE = {ease: 'bezier', bezier: [0.16, 1, 0.3, 1]}
const key = (at, value, extra = {}) => ({at, value, ...extra})
const keys = (a, b, v0, v1, ease = {ease: 'linear'}) => [key(a, v0, ease), key(b, v1)]
const even = n => 2 * Math.round(n / 2)
const drift = (dur, by, h = 1080, base = 1) => ({
  anchor_x: 960,
  anchor_y: h / 2,
  scale_x: keys(0, dur - 1, base, base + by),
  scale_y: keys(0, dur - 1, base, base + by),
})

const media = {
  score: local('out/relic/Relic-Trailer-score-bloodsynth.wav'),
  asphalt: cin('asphalt'),
  prism: cin('spectral-glass'),
  tide: cin('tide'),
  arrow: web('arrow-sand-water'),
  rover: cin('the-relay'),
  origami: cin('origami'),
  wingsuit_collapse: cin14('wingsuit-collapse'),
  maverick: cin('maverick'),
  trail: cin('forest-trail'),
  silk: cin('velvet-silk'),
  cascade: cin('cascade'),
  pool: cin('pool'),
  cstack_ref: web('cstack-reference'),
  cstack_best: web('cstack-relic-best'),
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

function wipePair(name, at, duration, {beforeSrc, afterSrc, start, speed = '1', before, after, result, credit, headline = ''}) {
  const shot = {in: start, speed, fit: 'cover', audio: false}
  const edge = [0.92 * 1920, 0.22 * 1920]
  const t1 = Math.round(duration * 0.22)
  const t2 = Math.round(duration * 0.68)
  const tf = drift(duration, 0.03, BAND)
  put(name + '.orig', beforeSrc, 1, at, duration, {...shot, rect: [0, 0, 1920, BAND], transform: tf})
  put(name + '.relic', afterSrc, 2, at, duration, {
    ...shot,
    rect: [0, 0, 1920, BAND],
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
// Audio track: 68.000 s Bloodsynth Dune Chant (4,080 frames @ 60 fps)
// =============================================================================
put('score', 'score', 30, 0, 4080, {video: false})

// =============================================================================
// ACT I (0.0 - 14.0 s, f0 - f840): Rain drops -> Sardaukar throat-singing thesis
// =============================================================================
// 0.0-3.0s: Tight Wet Asphalt rain reflection opening (<= 3.0s)
put('rain_open', 'asphalt', 1, 0, 180, {in: 80, audio: false, fit: 'cover', transform: drift(180, 0.06)})
// 3.0-6.0s: First throat-chant enters on Spectral Glass prism refraction
put('prism_open', 'prism', 1, 180, 180, {in: 20, audio: false, fit: 'cover', transform: drift(180, 0.07)})
// 6.0-9.0s: Tide water-only bioluminescence glowing across dark dusk shore
put('tide_open', 'tide', 1, 360, 180, {in: 80, audio: false, fit: 'cover', transform: drift(180, 0.06)})
// 9.0-11.5s: Arrow carving black volcanic sand (HUD-free full-bleed WebGPU capture)
put('arrow_sand', 'arrow', 1, 540, 150, {in: 10, audio: false, fit: 'cover', transform: drift(150, 0.05)})
// 11.5-14.0s: The Relay full-bleed Mars rover wheel rolling across red dust (1.24x crops thin cinema matte)
put('rover_wheel', 'rover', 1, 690, 150, {in: 10, audio: false, fit: 'cover', transform: drift(150, 0.06, 1080, 1.24)})

// Soft dark horizontal scrim behind white opening thesis copy (f180..f840)
put('open_scrim', 'black', 6, 180, 660, {rect: [0, 410, 1920, 260], transform: {opacity: 0.48}})
words('thesis1', 'Real-time shaders and simulation are expensive.', 62, [960, 540, 'center'], 7, 180, 330, {color: '#FFFFFF', arrive: true})
words('thesis2', 'Relic compresses them into neural weights.', 64, [960, 540, 'center'], 7, 510, 330, {color: '#FFFFFF', arrive: true})

// =============================================================================
// SILENCE (14.0 - 14.6 s) + CONTINUOUS HERO RUN (14.6 - 23.5 s, f876 - f1410)
// =============================================================================
// 14.0-14.6s: True digital silence — dark atmospheric Origami PBR+POM fold suspended in stillness
put('silence_hold', 'origami', 1, 840, 36, {in: 80, speed: '1/2', audio: false, fit: 'cover', effects: [{type: 'grade', stops: -1.2}], transform: drift(36, 0.03)})

// 14.6-15.0s (f876..f900): Dark reverse-inhale pickup — F/A-18E Super Hornet canopy-blow + rocket-seat ejection (source F114..F138)
put('inhale_jump', 'wingsuit_collapse', 1, 876, 24, {
  in: 114, audio: false, fit: 'cover',
  transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 23, 1.0, 1.12), scale_y: keys(0, 23, 1.0, 1.12)},
})

// 15.0-21.0s (f900..f1260): Seamless continuous SF-hills wingsuit dive -> live skyscraper collapse + Mode 2 dust surge!
// Source F138..F858 at 2x: seat separation -> wingsuit deploy past Hornet -> SF cloud dive -> live tower collapse -> dust surge.
put('wingsuit_collapse_dive', 'wingsuit_collapse', 1, 900, 360, {
  in: 138, speed: '2', audio: false, fit: 'cover',
  transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 359, 1.06, 1.02), scale_y: keys(0, 359, 1.06, 1.02)},
})

// 21.0-23.5s (f1260..f1410): Seamless continuation from F858..F1008 at 1x — fixed-knee web swing
// bursting out of the Mode 2 dust surge past collapsing debris down the SF neon avenue.
put('wingsuit_collapse_swing', 'wingsuit_collapse', 1, 1260, 150, {
  in: 858, speed: '1', audio: false, fit: 'cover',
  effects: [{type: 'blur', radius: 0.8}, {type: 'grade', stops: -0.15}],
  transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 149, 1.02, 1.0), scale_y: keys(0, 149, 1.02, 1.0)},
})

// 23.5-26.0s (f1410..f1560): Sub whoosh into percussion — Maverick Alpine Viper canyon run
put('maverick_canyon', 'maverick', 1, 1410, 150, {in: 130, speed: '1/2', audio: false, fit: 'cover', effects: [{type: 'blur', radius: 1.1}, {type: 'grade', stops: -0.15}], transform: {anchor_x: 960, anchor_y: 540, scale_x: keys(0, 149, 1.08, 1.0), scale_y: keys(0, 149, 1.08, 1.0)}})

// =============================================================================
// ACT III & IV (26.0 - 54.0 s, f1560 - f3240): 16 Exact Accelerating Ritual Cues
// CUES: 26, 29, 32, 35, 38, 40, 42, 44, 45.5, 47, 48.5, 50, 51, 52, 53, 53.5 s
// =============================================================================

// Cue 0 (26.0-29.0s, f1560..1740): 3-Panel Shader Compression Triptych
put('tri0', 'prism', 1, 1560, 180, {in: 110, audio: false, fit: 'cover', rect: [0, 0, 636, BAND]})
put('tri1', 'trail', 2, 1560, 180, {in: 20, audio: false, fit: 'cover', rect: [642, 0, 636, BAND]})
put('tri2', 'silk', 3, 1560, 180, {in: 30, audio: false, fit: 'cover', rect: [1284, 0, 636, BAND]})
put('tri_scrim', 'shade', 11, 1560, 180, {rect: [0, 0, 1920, 240]})
words('tri_head', 'Train a neural network on the expensive shader.', 56, [960, 82, 'center'], 12, 1560, 180)
band('tri', 1560, 180, 'Refraction   ·   Surface relief   ·   Cloth shading', 'Neural shader compression · Drop-in WebGPU runtime')

// Cue 1 (29.0-32.0s, f1740..1920): CStack Black Hole Wipe — C-Stack Reference -> Relic Best (3.5× faster)
wipePair('cstack', 1740, 180, {
  beforeSrc: 'cstack_ref', afterSrc: 'cstack_best', start: 40, speed: '1',
  before: ['C-Stack Reference', '1.0×'], after: ['Relic Best', '3.5× faster'],
  result: '3.5× faster', credit: 'C-Stack Singularity · WebGPU',
  headline: 'Replace the expensive pass — keep the scene.',
})

// Cue 2 (32.0-35.0s, f1920..2100): Maverick Alpine Viper Cloud Hunt & Volumetric Smoke
put('mav_alpine', 'maverick', 1, 1920, 180, {in: 295, speed: '1/3', audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'blur', radius: 1.6}, {type: 'grade', stops: -0.55}], transform: drift(180, 0.06, BAND)})
band('mav', 1920, 180, 'Alpine Viper · Cloud Hunt & volumetric smoke', 'Maverick · 60 FPS WebGPU')

// Cue 3 (35.0-38.0s, f2100..2280): Arrow Open Water & Surf Spray (HUD-free full-bleed)
put('arrow_water', 'arrow', 1, 2100, 180, {in: 300, speed: '1/2', audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'blur', radius: 1.4}, {type: 'grade', stops: -0.25}], transform: drift(180, 0.05, BAND)})
band('arrow', 2100, 180, 'Sand & water simulation on neural wind and light fields', 'Arrow over Black Sand · WebGPU')

// Cue 4 (38.0-40.0s, f2280..2400): Base Primitives & Ecosystem Callout — Blender, WebGL & WebGPU
put('eco_bg', 'pool', 1, 2280, 120, {in: 40, audio: false, fit: 'cover', effects: [{type: 'grade', stops: -0.45}], transform: drift(120, 0.06)})
put('eco_scrim', 'black', 6, 2280, 120, {rect: [0, 380, 1920, 320], transform: {opacity: 0.50}})
words('eco_top', 'Base primitives & neural shaders for', 56, [960, 488, 'center'], 7, 2280, 120, {color: '#E2E2E2', font: 'Medium'})
words('eco_bot', 'Blender, WebGL & WebGPU.', 82, [960, 588, 'center'], 8, 2280, 120, {color: '#FFFFFF'})

// Cue 5 (40.0-42.0s, f2400..2520): The Relay Full-Bleed Mars Rover Valley Port
put('relay_wide', 'rover', 1, 2400, 120, {in: 185, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(120, 0.05, BAND, 1.24)})
band('relay', 2400, 120, 'Blender to WebGPU · Full-bleed live scene port', 'The Relay by Derek Nee · MIT / CC BY 4.0')

// Cue 6 (42.0-44.0s, f2520..2640): Velvet & Silk Microfiber Sheen
put('silk_hero', 'silk', 1, 2520, 120, {in: 180, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'blur', radius: 0.8}], transform: drift(120, 0.07, BAND)})
band('silk', 2520, 120, 'Microfiber sheen compressed into kilobytes', 'Velvet & Silk · Real-time WebGPU')

// Cue 7 (44.0-45.5s, f2640..2730, 1.5s): Cascade Unified Bronze Palette
put('cascade_cut', 'cascade', 1, 2640, 90, {in: 190, speed: '1/2', audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], effects: [{type: 'blur', radius: 0.8}, {type: 'grade', stops: -0.1}], transform: drift(90, 0.05, BAND)})
band('cascade', 2640, 90, 'Unified bronze palette · Neural field lighting', 'Cascade · 60 FPS WebGPU')

// Cue 8 (45.5-47.0s, f2730..2820, 1.5s): Tide Water-Only Bioluminescence
put('tide_cut', 'tide', 1, 2730, 90, {in: 175, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(90, 0.05, BAND)})
band('tide', 2730, 90, 'Water-only bioluminescence · Zero pre-baking', 'Tide · 60 FPS WebGPU')

// Cue 9 (47.0-48.5s, f2820..2910, 1.5s): Origami PBR + POM
put('origami_cut', 'origami', 1, 2820, 90, {in: 105, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(90, 0.08, BAND)})
band('origami', 2820, 90, 'PBR + parallax occlusion in real time', 'Origami · 60 FPS WebGPU')

// Cue 10 (48.5-50.0s, f2910..3000, 1.5s): Forest Trail Terrain Deformation & Mud Wake
put('trail_cut', 'trail', 1, 2910, 90, {in: 180, audio: false, fit: 'cover', rect: [0, 0, 1920, BAND], transform: drift(90, 0.06, BAND)})
band('trail', 2910, 90, 'Real-time terrain deformation & neural lighting', 'Forest Trail · 60 FPS WebGPU')

// Cues 11-14 (50.0-53.5s, f3000..3210): Rapid Pareto Compression Ladder on exact 1s -> 0.5s drum hits!
put('ladder_bg', 'pool', 1, 3000, 210, {
  in: 160, speed: '1/2', fit: 'cover', audio: false,
  effects: [{type: 'blur', radius: 14}, {type: 'grade', stops: -3.2, saturation: 0.45}],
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

// Cue 15 (53.5-54.0s, f3210..3240): Final snare crack — CStack Black Hole Relic Best close-in punch!
put('snare_flash', 'cstack_best', 1, 3210, 30, {in: 250, fit: 'cover', audio: false, transform: drift(30, 0.10, 1080)})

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

mkdirSync('.scratch/relic/v14', {recursive: true})
writeFileSync(out, JSON.stringify({
  version: 1,
  size: [1920, 1080],
  rate: '60',
  media,
  markers: {
    open: 0, chant: 180, silence1: 840, inhale: 876, braam: 900,
    maverick_run: 1410, triptych: 1560, cstack: 1740, maverick: 1920, arrow: 2100,
    ecosystem: 2280, relay: 2400, silk: 2520, cascade: 2640,
    tide: 2730, origami: 2820, trail: 2910,
    ladder: 3000, silence2: 3240, title: 3330,
  },
  clips,
}, null, 2) + '\n')
console.log('Wrote ' + out + ' (' + clips.length + ' clips, 4080 frames @ 60fps = 68.0s)')
