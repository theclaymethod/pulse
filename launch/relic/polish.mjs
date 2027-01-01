// Writes the v6 Bloodshot project: v5 underneath, the proof passage and close reset on top.
// usage: node launch/relic/polish.mjs OUT.json [MOONSHOTS]
import {writeFileSync} from 'node:fs'
import {dirname, relative, resolve} from 'node:path'

const [out, moonshots = '../moonshots'] = process.argv.slice(2)
if (!out) throw Error('usage: node launch/relic/polish.mjs OUT.json [MOONSHOTS]')
const local = path => relative(dirname(resolve(out)), resolve(path))
const scratch = path => local(moonshots + '/vengeance/.scratch/' + path)

const DRUM = 45
const BAND = 900
const SETTLE = {ease: 'bezier', bezier: [0.16, 1, 0.3, 1]}
const media = {
  v5: local('out/relic/v5/launch.mp4'),
  score: local('.scratch/relic/preroll/score-74.wav'),
  cloud: scratch('cloud-lab-bake/renders/cloud-lab-compare.mp4'),
  foam: scratch('eval-foam/foam-mode2-compare.mp4'),
  gadget: scratch('eval-typo-gadget/typo-gadget-compare.mp4'),
  fissure: scratch('eval-fissure/fissure-compare.mp4'),
  forest: scratch('moonshots/forest-trail-4-lights.png'),
  black: {type: 'solid', color: '#000000'},
  white: {type: 'solid', color: '#FFFFFF'},
  shade: {type: 'gradient', from: '#000000E6', to: '#00000000', angle: 90},
  rain: {type: 'particles', seed: 23, rate: 620, life_ms: 620, life_random: 0.2, shape: 'line', origin: [0.02, -0.08],
    extent: [2100, 0], angle: 98, spread: 0, speed: 2700, speed_random: 0.28, streak_ms: 24, size: [1.3, 1.3, 1.3],
    fade: [1, 1, 1], color: '#FFFFFF', alpha: 0.018},
}
const clips = []
const put = (id, src, track, at, duration, fields = {}) => clips.push({id, src, track, at, in: 0, duration, ...fields})
const keys = (from, to, a, b, ease = {ease: 'linear'}) => [{at: from, value: a, ...ease}, {at: to, value: b}]
const even = n => 2 * Math.round(n / 2)
const grey = level => '#' + Math.round(level * 255).toString(16).padStart(2, '0').repeat(3)

function words(id, text, size, [x, y, align], track, at, duration, {level = 1, font = 'DemiBold', tracking = 0, arrive = false, ...fields} = {}) {
  media[id] = {type: 'text', text, size, color: grey(level), font: 'AvenirNext-' + font, align, tracking_em: tracking}
  const width = 1780
  const left = align === 'left' ? x : align === 'right' ? x - width : x - width / 2
  const height = even(size * 1.5)
  const transform = arrive ? {opacity: keys(0, 8, 0, 1), ty: keys(0, 18, 14, 0, SETTLE)} : {}
  put(id, id, track, at, duration, {rect: [even(left), even(y - height / 2), width, height], transform, ...fields})
}

// A source region scaled to fill the picture from its top left corner.
const crop = (width, height, x, y, scale) => [even(-x * scale), even(-y * scale), even(width * scale), even(height * scale)]
const drift = (duration, by, height) => ({anchor_x: 960, anchor_y: height / 2, scale_x: keys(0, duration, 1, 1 + by), scale_y: keys(0, duration, 1, 1 + by)})
const band = (id, at, duration) => put(id + '.band', 'black', 4, at, duration, {rect: [0, BAND, 1920, 180]})

function comparison(name, at, {start, speed, top, before, after, result, size, credit}) {
  const shot = {in: start, speed, fit: 'stretch', audio: false}
  const sweep = {ease: 'smooth'}
  const edge = [0.985 * 1920, 0.265 * 1920]
  put(name + '.original', name, 1, at, 180, {...shot, rect: crop(1280, 1440, 0, top, 1.5)})
  put(name + '.relic', name, 2, at, 180, {...shot, rect: crop(1280, 1440, 0, 720 + top, 1.5), effects: [
    {type: 'mask', shape: 'rounded_box', center_x: keys(DRUM, 2 * DRUM, edge[0] + 2000, edge[1] + 2000, sweep), center_y: 450, half_width: 2000, half_height: 2000}]})
  put(name + '.divider', 'white', 3, at, 180, {rect: [0, 0, 4, BAND], transform: {tx: keys(DRUM, 2 * DRUM, edge[0] - 2, edge[1] - 2, sweep)}})
  band(name, at, 180)
  const second = {arrive: true}
  words(name + '.before.label', before[0], 30, [70, 956, 'left'], 5, at, 180, {level: 0.72, font: 'Medium'})
  words(name + '.before', before[1], 54, [70, 1014, 'left'], 6, at, 180, {level: 0.86, font: 'Medium'})
  words(name + '.after.label', after[0], 30, [1850, 956, 'right'], 7, at + DRUM, 180 - DRUM, {level: 0.72, font: 'Medium', ...second})
  words(name + '.after', after[1], 54, [1850, 1014, 'right'], 8, at + DRUM, 180 - DRUM, second)
  words(name + '.result', result, size, [960, 962, 'center'], 9, at + 2 * DRUM, 180 - 2 * DRUM, second)
  words(name + '.credit', credit, 28, [960, 1026, 'center'], 10, at, 180, {level: 0.68, font: 'Medium'})
}

put('film', 'v5', 0, 0, 4440, {audio: false})
put('score', 'score', 30, 0, 4440, {video: false})

comparison('cloud', 1920, {start: 378, speed: '1', top: 56, before: ['Original', '37 FPS'], after: ['Relic', '125 FPS'],
  result: '3.37× faster', size: 62, credit: 'Cloud Lab, WebGPU  ·  lovisdotio/cloud-lab'})
for (const [i, height] of [[0, 300], [1, 380]]) put('headline.shade' + i, 'shade', 11 + i, 1920, 180, {rect: [0, 0, 1920, height]})
words('headline', 'Replace the expensive part of a WebGPU scene.', 56, [960, 84, 'center'], 13, 1920, 180)
comparison('foam', 2100, {start: 0, speed: '13/15', top: 84, before: ['Original, 2 samples', '14.5 FPS'], after: ['Relic, 1 sample', '65 FPS'],
  result: 'At 2 samples, Relic ran at 36.8 FPS', size: 46, credit: 'Foam, WebGPU  ·  jeantimex/foam'})
comparison('gadget', 2280, {start: 0, speed: '1', top: 60, before: ['Original', 'GI 2.41 ms'], after: ['Relic', 'GI 1.06 ms'],
  result: '2.27× faster GI', size: 62, credit: 'Gadget, WebGPU  ·  typo.toys/gadget'})

band('relay', 2460, 180)
words('relay', 'Blender to WebGPU  ·  Live scene port', 54, [960, 962, 'center'], 5, 2460, 180)
words('relay.credit', 'The Relay by Derek Nee  ·  MIT code, CC BY 4.0 art  ·  No SpaceX affiliation', 30, [960, 1026, 'center'], 6, 2460, 180, {level: 0.78, font: 'Medium'})

let at = 3000
const mood = (src, start, duration, rect, by) => {
  put('mood' + at, src, 1, at, duration, {in: start, fit: 'stretch', audio: false, rect, transform: drift(duration, by, BAND)})
  at += duration
}
const odd = i => 22 + i % 2
;[60, 153, 216, 300].forEach((start, i) => mood('fissure', start, odd(i), crop(1920, 1080, 335, 546, 1.7), 0.04))
;[0, 1, 2, 3].forEach(i => mood('forest', 0, odd(i), crop(3840, 540, i * 960, 66, 2), 0.05))
;[165, 189, 210].forEach(start => mood('foam', start, 30, crop(1280, 1440, 0, 804, 1.5), 0.04))
;[36, 138, 216, 300].forEach((start, i) => mood('gadget', start, odd(i), crop(1280, 1440, 0, 780, 1.5), 0.04))
band('fissure', 3000, 90)
words('fissure.before.label', 'Original', 30, [70, 956, 'left'], 5, 3000, 90, {level: 0.72, font: 'Medium'})
words('fissure.before', '4.07 ms', 54, [70, 1014, 'left'], 6, 3000, 90, {level: 0.86, font: 'Medium'})
words('fissure.after.label', 'Relic', 30, [1850, 956, 'right'], 7, 3000, 90, {level: 0.72, font: 'Medium'})
words('fissure.after', '5.61 ms', 54, [1850, 1014, 'right'], 8, 3000, 90)
words('fissure.result', 'Fissure took longer to relight.', 54, [960, 990, 'center'], 9, 3000, 90)
band('relight', 3090, 270)
words('relight', '312 bytes swaps the light', 62, [960, 990, 'center'], 9, 3090, 270)

put('ladder', 'foam', 1, 3360, 210, {in: 30, speed: '1/2', fit: 'stretch', audio: false, rect: crop(1280, 1440, 107, 804, 1.8),
  effects: [{type: 'blur', radius: 14}, {type: 'grade', stops: -4, saturation: 0.5}], transform: drift(210, 0.08, 1080)})
const unit = 1400
;[['4,920 B', '1.02 ms compute   26.90 dB'], ['2,088 B', '0.37 ms compute   26.91 dB'], ['840 B', '0.20 ms compute   26.92 dB'], ['+312 B', 'per new lighting mood']]
  .forEach(([size, detail], i) => {
    const duration = i < 3 ? 60 : 30
    words('rung' + i, size, 260, [unit, 500, 'right'], 5, 3360 + 60 * i, duration, {tracking: -0.02})
    words('rung' + i + '.detail', detail, 54, [unit, 690, 'right'], 6, 3360 + 60 * i, duration, {level: 0.94, font: 'Medium'})
  })
words('ladder.method', 'Autoresearch and hill-climbing down the Pareto ladder', 40, [unit, 920, 'right'], 7, 3360, 210, {level: 0.84, font: 'Medium'})
put('flash', 'fissure', 1, 3570, 30, {in: 318, fit: 'stretch', audio: false, rect: crop(1920, 1080, 440, 546, 2.04), transform: drift(30, 0.06, 1080)})

const CLOSE = 3690
const BELL = 3870
put('close.black', 'black', 1, CLOSE, 750)
put('close.rain', 'rain', 2, CLOSE, 750, {in: 60})
words('title', 'RELIC', 220, [960, 530, 'center'], 5, CLOSE, 750, {level: 0.94, font: 'Medium', tracking: 0.33, transform: drift(750, 0.045, 1080)})
words('tagline', 'A neural engine for real-time graphics', 46, [960, 716, 'center'], 6, BELL, 570, {level: 0.8, font: 'Medium',
  transform: {...drift(750, 0.045, 1080), scale_x: keys(CLOSE - BELL, 570, 1, 1.045), scale_y: keys(CLOSE - BELL, 570, 1, 1.045), opacity: keys(0, 45, 0, 1, {ease: 'smooth'})}})
put('close.fade', 'black', 29, CLOSE + 660, 90, {transform: {opacity: keys(0, 84, 0, 1, {ease: 'smooth'})}})

writeFileSync(out, JSON.stringify({version: 1, size: [1920, 1080], rate: '60', media, markers: {relay: 2460, fissure: 3000, title: CLOSE, bell: BELL}, clips}, null, 2) + '\n')
