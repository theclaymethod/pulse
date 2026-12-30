import { chromium } from 'playwright-core';
import { execFileSync, spawn, execFile } from 'node:child_process';
import { once } from 'node:events';
import { writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

process.chdir(path.dirname(fileURLToPath(import.meta.url)));
const FPS = 30;
const lines = [
  'Our video renderer drew a black dot at the center of contoured shapes. Apple Metal returns NaN for atan 2 of zero, zero.',
  'Higher export quality and more detail did not help. A one line guard did.',
  'On line 68, skip atan 2 at the exact center. That fixed every video.',
  'The center pixel went from 16, with 88 around it, to 76, with 89 around.',
  'Next, we check for NaN pixels on every change.',
];

let peakTreeKb = 0;
const sample = () => execFile('ps', ['-axo', 'pid=,ppid=,rss='], (err, out) => {
  if (err) return;
  const rows = out.trim().split('\n').map(l => l.trim().split(/\s+/).map(Number));
  const tree = new Set([process.pid]);
  for (let grew = true; grew;) {
    grew = false;
    for (const [pid, ppid] of rows) if (tree.has(ppid) && !tree.has(pid)) { tree.add(pid); grew = true; }
  }
  peakTreeKb = Math.max(peakTreeKb, rows.reduce((s, [pid, , rss]) => s + (tree.has(pid) ? rss : 0), 0));
});
const sampler = setInterval(sample, 250);

const scenes = lines.map((text, i) => {
  for (let attempt = 1; ; attempt++) {
    try { execFileSync('uvx', ['edge-tts', '--voice', 'en-US-AndrewMultilingualNeural', '--rate=+65%', '--text', text, '--write-media', `vo${i}.mp3`], { stdio: 'pipe' }); break; }
    catch (err) {
      if (attempt === 3) throw err;
      console.error(`edge-tts retry for scene ${i}`);
    }
  }
  const trim = 'silenceremove=start_periods=1:start_threshold=-45dB,areverse';
  execFileSync('ffmpeg', ['-y', '-v', 'error', '-i', `vo${i}.mp3`, '-af', `${trim},${trim}`, '-ar', '48000', '-ac', '1', `vo${i}.wav`]);
  const audio = Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', `vo${i}.wav`]));
  const frames = Math.ceil((audio + 0.3) * FPS);
  execFileSync('ffmpeg', ['-y', '-v', 'error', '-i', `vo${i}.wav`, '-af', 'apad', '-t', String(frames / FPS), `pad${i}.wav`]);
  return { audio, frames };
});
writeFileSync('audio.txt', scenes.map((_, i) => `file 'pad${i}.wav'`).join('\n'));

const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1080, height: 1440 } });
await page.goto(pathToFileURL(path.resolve('template.html')).href);
const enc = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
  '-f', 'concat', '-i', 'audio.txt', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
  '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', 'out.mp4'], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = once(enc, 'close');

for (const [i, { frames }] of scenes.entries()) {
  for (let f = 0; f < frames; f++) {
    await page.evaluate(([i, t, d]) => window.seek(i, t, d), [i, f / FPS, frames / FPS]);
    if (!enc.stdin.write(await page.screenshot({ type: 'jpeg', quality: 95 }))) await once(enc.stdin, 'drain');
  }
}
enc.stdin.end();
const [code] = await done;
await browser.close();
clearInterval(sampler);
if (code !== 0) throw new Error(`ffmpeg exited ${code}`);
const total = scenes.reduce((s, x) => s + x.frames, 0);
console.log(JSON.stringify({ frames: total, seconds: total / FPS, sceneFrames: scenes.map(s => s.frames), peakTreeRssMB: Math.round(peakTreeKb / 1024) }));
