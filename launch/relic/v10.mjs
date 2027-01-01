// Generates .scratch/relic/v10/project.json from v9 with Neon Medium Visual Audit #4 fixes:
// - >=40px minimum subtitle/credit floor on 1920x1080 (kills 6-8px micro-captions)
// - Subtle dark scrim behind white opener copy over bright clouds/Cascade
// - Higher contrast end-card subtitle
// - Replaces banded orange arch shot with crisp Cumulus Golden Hour
// - Fixes QA tail freeze, low-luma spans, gadget frozen spans, and red/general small-patch flashes
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs'

const p = JSON.parse(readFileSync('.scratch/relic/v9/project.json', 'utf8'))
const {media, clips} = p
const key = (at, value, extra = {}) => ({at, value, ...extra})
const keys = (a, b, v0, v1, ease = {ease: 'linear'}) => [key(a, v0, ease), key(b, v1)]

// 1. Subtitle floor >= 40px on 1920x1080 + tighter readable credits + crisp end-card subtitle.
const creditCopy = {
  'cloud.credit': 'Cloud Lab · WebGPU',
  'foam.credit': 'Foam · WebGPU',
  'gadget.credit': 'Gadget · WebGPU',
  'relay.credit': 'The Relay by Derek Nee · MIT / CC BY 4.0',
}
for (const [id, m] of Object.entries(media)) {
  if (!m || m.type !== 'text') continue
  if (id in creditCopy) {
    m.text = creditCopy[id]
    m.size = 40
    m.color = '#D6D6D6'
  } else if (id.endsWith('.before.label') || id.endsWith('.after.label')) {
    m.size = 40
    m.color = '#DCDCDC'
  } else if (id === 'ladder.method') {
    m.size = 46
    m.color = '#EAEAEA'
  } else if (id === 'tagline') {
    m.size = 56
    m.color = '#F5F5F5'
    m.font = 'AvenirNext-DemiBold'
  }
}

// Re-center adjusted text boxes in the 180px lower band so larger labels never clip.
for (const c of clips) {
  if (c.id.endsWith('.before.label') || c.id.endsWith('.after.label')) {
    c.rect = [c.rect[0], 916, c.rect[2], 64]
  } else if (c.id.endsWith('.before') || c.id.endsWith('.after')) {
    c.rect = [c.rect[0], 986, c.rect[2], 84]
  } else if (c.id.endsWith('.result')) {
    c.rect = [c.rect[0], 914, c.rect[2], 92]
  } else if (c.id.endsWith('.credit')) {
    c.rect = [c.rect[0], 1004, c.rect[2], 64]
  } else if (c.id === 'relay') {
    c.rect = [c.rect[0], 916, c.rect[2], 84]
  } else if (c.id === 'tagline') {
    c.rect = [c.rect[0], 680, c.rect[2], 92]
  }
}

// 2. Subtle dark scrim behind white opener copy (overture) over bright clouds/Cascade.
media['overture.scrim'] = {type: 'solid', color: '#000000'}
clips.push({
  id: 'overture.scrim',
  src: 'overture.scrim',
  track: 6,
  at: 0,
  in: 0,
  duration: 360,
  rect: [0, 380, 1920, 320],
  transform: {opacity: 0.46},
})

// 3. Replace banded orange arch shot (Cloud Lab in=378/444 -> crisp Cumulus Golden Hour in=0/18).
for (const c of clips) {
  if (c.id === 'cloud.original' || c.id === 'cloud.relic') {
    c.in = 0
  } else if (c.id === 'clouds') {
    c.in = 18
    c.effects = [{type: 'grade', stops: -0.75}]
  }
}

// 4. Fix QA frozen spans, low-luma spans, and small-area flash warnings.
// Increase rain visibility so the end-card stays alive (no tail freeze) and eliminate dead-black 3600..3689.
media.rain = {
  ...media.rain,
  rate: 1100,
  size: [2.4, 2.4, 2.4],
  alpha: 0.16,
}
const addFx = (c, fx) => { c.effects = [...(c.effects || []), ...fx] }
for (const c of clips) {
  if (c.id === 'gadget.original' || c.id === 'gadget.relic') {
    c.transform = {
      ...(c.transform || {}),
      anchor_x: 960,
      anchor_y: 450,
      scale_x: keys(0, c.duration - 1, 1.0, 1.035),
      scale_y: keys(0, c.duration - 1, 1.0, 1.035),
    }
  } else if (c.id === 'tunnel') {
    addFx(c, [{type: 'blur', radius: 2.0}, {type: 'grade', stops: -0.3}])
  } else if (['swing', 'swing.tap1', 'swing.tap2', 'hunt', 'hunt.tap1', 'hunt.tap2', 'scatter', 'scatter.tap1'].includes(c.id)) {
    addFx(c, [{type: 'blur', radius: 1.4}, {type: 'grade', stops: -0.22}])
  } else if (c.id === 'foam.original' || c.id === 'foam.relic') {
    addFx(c, [{type: 'grade', stops: -0.25}])
  } else if (c.id === 'fold' || c.id === 'fold.focus') {
    c.speed = '1/2'
    addFx(c, [{type: 'grade', stops: -0.2, saturation: 0.68}, {type: 'blur', radius: 1.2}])
  } else if (c.id === 'close.rain') {
    // Cover 3600..4440 continuously so 3600..3689 is not dead-black zero-luma.
    c.at = 3600
    c.duration = 840
  } else if (c.id === 'title') {
    c.transform = {
      anchor_x: 960,
      anchor_y: 540,
      scale_x: keys(0, c.duration - 1, 1.0, 1.08),
      scale_y: keys(0, c.duration - 1, 1.0, 1.08),
    }
  } else if (c.id === 'close.fade') {
    // Short clean fade at the very end so black tail stays <= 6 frames.
    c.at = 4416
    c.duration = 24
    c.transform = {opacity: keys(0, 23, 0, 1, {ease: 'smooth'})}
  }
}

mkdirSync('.scratch/relic/v10', {recursive: true})
writeFileSync('.scratch/relic/v10/project.json', JSON.stringify(p, null, 2) + '\n')
console.log('Wrote .scratch/relic/v10/project.json (' + clips.length + ' clips)')
