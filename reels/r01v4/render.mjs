// Capture R01 frames [f0, f1) from film.html with headless Chromium (SwiftShader WebGL2) and encode them as one segment.
// node render.mjs <url> <f0> <f1> <out.mp4>    (env SS = Alfred supersampling, FRAMES = optional comma list instead of a range)
import { chromium } from 'playwright-core';
import { spawn } from 'node:child_process';

const [url, f0s, f1s, out] = process.argv.slice(2);
const list = process.env.FRAMES ? process.env.FRAMES.split(',').map(Number) : null;
const browser = await chromium.launch({
  headless: true,
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog',
    '--enable-webgl', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--font-render-hinting=none'],
});
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
const logs = [];
page.on('console', (m) => logs.push(m.type() + ': ' + m.text()));
page.on('pageerror', (e) => logs.push('pageerror: ' + e.message));
await page.goto(url, { waitUntil: 'load', timeout: 120000 });
await page.waitForFunction(() => window.__filmReady || window.__filmError, null, { timeout: 180000 });
const info = await page.evaluate(() => ({ err: window.__filmError || null, renderer: window.film && window.film.renderer, frames: window.film && window.film.frames, fps: window.film && window.film.fps }));
console.log('PAGE', JSON.stringify(info));
if (info.err) { console.log(logs.join('\n')); throw new Error(info.err); }

const frames = list || Array.from({ length: Number(f1s) - Number(f0s) }, (_, i) => Number(f0s) + i);
const ff = spawn('ffmpeg', ['-nostdin', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(info.fps), '-c:v', 'png', '-i', '-',
  '-c:v', 'libx264', '-preset', 'medium', '-crf', '8', '-pix_fmt', 'yuv444p', '-r', String(info.fps), out], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = new Promise((res, rej) => ff.on('close', (c) => (c === 0 ? res() : rej(new Error('ffmpeg ' + c)))));
const t0 = Date.now();
let k = 0;
for (const f of frames) {
  const r = await page.evaluate((t) => { const x = window.film.frame(t); return x; }, f / info.fps);
  const png = await page.screenshot({ type: 'png', clip: { x: 0, y: 0, width: 1080, height: 1920 } });
  if (!ff.stdin.write(png)) await new Promise((res) => ff.stdin.once('drain', res));
  k++;
  if (k % 30 === 0) console.log(`frame ${f} (${k}/${frames.length}) shot ${r.shot} ${((Date.now() - t0) / k / 1000).toFixed(3)} s/frame`);
}
ff.stdin.end();
await done;
const lost = await page.evaluate(() => { const c = document.getElementById('alf'); const g = c.getContext('webgl2'); return g ? g.isContextLost() : true; });
const bad = logs.filter((l) => /error|lost|shader/i.test(l));
console.log(`TIMING frames=${k} wall_s=${((Date.now() - t0) / 1000).toFixed(1)} per_frame_s=${((Date.now() - t0) / 1000 / Math.max(1, k)).toFixed(3)} context_lost=${lost}`);
if (bad.length) console.log('PAGE LOG\n' + bad.slice(0, 20).join('\n'));
await browser.close();
if (lost || bad.some((l) => /lost|shader/i.test(l))) process.exit(3);
