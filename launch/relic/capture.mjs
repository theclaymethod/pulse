#!/usr/bin/env node
// The caller serves one immutable winner snapshot until the capture exits.
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'
import {createHash} from 'node:crypto'
import {createReadStream} from 'node:fs'
import {link, mkdtemp, readFile, readdir, rm, writeFile} from 'node:fs/promises'
import {join, resolve} from 'node:path'
import {fileURLToPath} from 'node:url'

const run = promisify(execFile)
async function capture(name, address, destination) {
  const manifest = JSON.parse(await readFile(new URL('MANIFEST.yaml', import.meta.url)))
  if (!destination || !Object.hasOwn(manifest.capture, name))
    throw Error('usage: node launch/relic/capture.mjs winner|relay|asphalt LOOPBACK_URL EMPTY_DIRECTORY')
  const preset = manifest.capture[name]
  const {scene, target, width, height, fps, frames} = preset
  const url = new URL(address)
  if (url.protocol !== 'http:' || !['127.0.0.1','localhost'].includes(url.hostname) ||
      !url.port || url.username || url.password) throw Error('Expected a local HTTP scene with a port')
  if (scene !== 'relic' || target !== 'landscape' || width !== 1920 || height !== 1080 ||
      fps !== 60 || !Number.isSafeInteger(frames) || frames < 1) throw Error('Invalid Relic capture preset')
  const dir = resolve(destination)
  if ((await readdir(dir)).length) throw Error('Choose an empty capture directory')
  const work = await mkdtemp(join(dir, '.pulse-'))
  try {
    const temp = join(work,'relic.mp4')
    const out = join(dir,'relic.mp4')
    const pulse = process.env.PULSE_BIN || fileURLToPath(new URL('../../bin/pulse',import.meta.url))
    const {stdout} = await run(pulse, ['capture',scene,url.href,String(frames),'--target',target,'-o',temp],
      {env:{...process.env,PULSE_EVAL_LOG:'off'},timeout:480000})
    const details = 'scene='+scene+' video='+width+'x'+height+'@'+fps+' frames='+frames+' webgl_contexts=0'
    if (!stdout.split('\n').includes('ok=1 mp4='+temp+' '+details)) throw Error('Missing Pulse receipt for '+details)
    const probe = await run('ffprobe',['-v','error','-select_streams','v:0','-show_entries',
      'stream=width,height,avg_frame_rate,nb_frames','-of','json',temp])
    const [v] = JSON.parse(probe.stdout).streams
    if (v?.width !== width || v.height !== height || v.avg_frame_rate !== fps+'/1' || Number(v.nb_frames) !== frames)
      throw Error('Encoded movie does not match the preset')
    const hash = createHash('sha256')
    for await (const chunk of createReadStream(temp)) hash.update(chunk)
    const receipt = {preset:name,...preset,movie:'relic.mp4',sha256:hash.digest('hex'),webgl_contexts:0}
    await writeFile(join(work,'capture.json'),JSON.stringify(receipt,null,2)+'\n')
    // Exclusive publication. Consumers use capture.json as the completion marker.
    await link(temp,out)
    try { await link(join(work,'capture.json'),join(dir,'capture.json')) }
    catch (error) { await rm(out); throw error }
    console.log('ok=1 mp4='+out+' '+details)
  } finally { await rm(work,{recursive:true,force:true}) }
}
capture(...process.argv.slice(2)).catch(error=>{console.error(error.message);process.exitCode=1})
