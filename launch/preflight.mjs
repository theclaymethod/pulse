#!/usr/bin/env node
import {createHash} from 'node:crypto'
import {createReadStream, lstatSync, readFileSync, statSync} from 'node:fs'
import {fileURLToPath} from 'node:url'

process.chdir(fileURLToPath(new URL('..', import.meta.url)))
const versionName = /^v[1-9]\d*$/

async function verify(project, version) {
  if (!/^[a-z][a-z0-9-]*$/.test(project ?? '') || !versionName.test(version ?? '')) {
    throw Error('usage: node launch/preflight.mjs PROJECT vN')
  }
  const file = 'launch/' + project + '/MANIFEST.yaml'
  const {project: id, latest, versions, heroes, rigs, score} = JSON.parse(readFileSync(file, 'utf8'))
  if (id !== project || !Object.hasOwn(versions, latest) || !Array.isArray(heroes) || !heroes.length ||
      heroes.some(shot => typeof shot !== 'string' || !shot.trim())) {
    throw Error('Missing project, reference or hero shots in ' + file)
  }
  const dest = 'out/' + project + '/' + version
  for (const old of Object.keys(versions)) {
    if (!versionName.test(old)) throw Error('Invalid saved version ' + old)
    if (BigInt(version.slice(1)) <= BigInt(old.slice(1))) throw Error('Choose a fresh version above ' + old)
  }
  if (lstatSync(dest, {throwIfNoEntry: false})) throw Error('Already exists: ' + dest)
  for (const group of [rigs, score, versions]) {
    if (!group || !Object.keys(group).length) throw Error('Empty manifest section in ' + file)
    for (const {path, sha256} of Object.values(group)) {
      if (!statSync(path).isFile()) throw Error('Expected a file at ' + path)
      const hash = createHash('sha256')
      for await (const chunk of createReadStream(path)) hash.update(chunk)
      if (hash.digest('hex') !== sha256) throw Error('Pin mismatch: ' + path)
    }
  }
  console.log('Reference: ' + versions[latest].path + '\nKeep: ' + heroes.join(', ') + '\nNew destination: ' + dest)
}

try {
  await verify(...process.argv.slice(2))
} catch (error) {
  console.error('Preflight failed: ' + error.message)
  process.exitCode = 1
}
