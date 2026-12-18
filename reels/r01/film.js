// R01 v1 film page: window.film.frame(t) draws the whole 1080x1920 frame for any t (cards, captions, headline, Alfred).
// Deterministic: no Date.now, no timers, no CSS transitions; the same t always gives the same frame.
import { CARDS, CARD_CSS, prog } from './cards.js';
import { createAlfredGL, makePose } from './alfred.js';

const qs = new URLSearchParams(location.search);
const SS = Number(qs.get('ss') || 2);          // Alfred supersampling on the home and close layouts

// Alfred's place per layout: canvas box in frame px and the camera zoom (style frames F1/F2 and F3; close-up per guide 6)
const LAYOUT = {
  home: { cx: 540, cy: 1520, w: 760, h: 760, zoom: 0.76, ss: SS, ty: 0 },
  close: { cx: 540, cy: 690, w: 760, h: 760, zoom: 0.8, ss: SS, ty: 0 },
  closeup: { cx: 540, cy: 1130, w: 1080, h: 1920, zoom: 0.70, ss: 1, ty: 0.02 },   // v1 render: crest ran under the big line; 0.70 and 170 px lower clears it
};

const eout = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);

async function boot() {
  const tl = window.TIMELINE || await (await fetch(qs.get('tl') || 'timeline.json', { cache: 'no-store' })).json();
  document.getElementById('card-css').textContent = CARD_CSS;
  const frame = document.getElementById('frame');
  const under = document.getElementById('under'), over = document.getElementById('over');
  under.innerHTML = `<div class="headline"><div class="l1">${tl.headline.l1.split(' ').map((w) => `<span>${w}</span>`).join(' ')}</div><div class="l2"><span>${tl.headline.l2}</span></div></div>
    <div class="section-title"></div><div id="panel"></div><div class="bubble">${tl.bubble.text}</div>`;
  over.innerHTML = `<div class="bigline"></div><div class="caption"></div>`;
  const H = under.querySelector('.headline'), H1 = [...H.querySelectorAll('.l1 span')], H2 = H.querySelector('.l2'), H2t = H2.querySelector('span');
  const title = under.querySelector('.section-title'), panel = document.getElementById('panel'), bubble = under.querySelector('.bubble');
  const big = over.querySelector('.bigline'), cap = over.querySelector('.caption');
  const canvas = document.getElementById('alf');
  const alf = createAlfredGL(canvas);
  const pose = makePose(tl.alfred.cues, tl.total);
  await document.fonts.ready;
  await Promise.all(['800 72px Inter', 'italic 62px Zodiak', '700 24px "JetBrains Mono"', '400 24px "JetBrains Mono"', '900 100px Inter', '500 30px Inter', '600 30px Inter'].map((f) => document.fonts.load(f)));

  let curShot = null, curLay = null, curCap = -1;

  function frameAt(t) {
    t = Math.max(0, Math.min(tl.total - 1e-6, t));
    const si = tl.shots.findIndex((s) => t >= s.t0 && t < s.t1);
    const shot = tl.shots[si < 0 ? tl.shots.length - 1 : si];
    // ---- layout and panel
    if (shot !== curShot) {
      frame.className = 'lay-' + shot.layout;
      panel.innerHTML = shot.card ? CARDS[shot.card].html(shot.variant) : '';
      title.textContent = shot.title || '';
      curShot = shot;
    }
    if (shot.card) CARDS[shot.card].update(panel, t, shot.ev, shot.variant);
    // ---- headline: words rise in from frame 1, the cyan box grows from a thin bar 0.30 to 0.45 s; hard cut at the first cut
    const hv = t < tl.headline.t_out;
    H.style.display = hv ? '' : 'none';
    if (hv) {
      H1.forEach((el, i) => { const p = prog(t, tl.headline.t_in + i * 0.08, 0.1); el.style.opacity = p; el.style.transform = `translateY(${(1 - eout(p)) * 12}px)`; });
      const g = prog(t, 0.3, 0.15);
      H2.style.opacity = t < 0.26 ? 0 : 1;
      H2.style.clipPath = `inset(${(1 - eout(Math.min(1, (t - 0.26) / 0.06))) * 45}% ${(1 - eout(g)) * 100}% ${(1 - eout(Math.min(1, (t - 0.26) / 0.06))) * 45}% 0)`;
      H2t.style.opacity = prog(t, 0.36, 0.1);
    }
    title.style.display = (!hv && shot.title && !(t >= tl.bubble.t0 && t < tl.bubble.t1)) ? '' : 'none';
    // ---- the viewer's question (silent), pops in 3 frames, leaves on the cut
    const bv = t >= tl.bubble.t0 && t < tl.bubble.t1;
    bubble.style.display = bv ? '' : 'none';
    if (bv) { const p = prog(t, tl.bubble.t0, 0.1); bubble.style.transform = `scale(${0.82 + 0.18 * eout(p)})`; bubble.style.opacity = Math.min(1, p * 2); }
    // ---- close-up line
    const line = tl.lines[shot.id];
    big.style.display = shot.layout === 'closeup' && line ? '' : 'none';
    if (line) { big.className = 'bigline' + (shot.variant === 'catch' ? ' gold' : ''); big.innerHTML = `<span>${line}</span>`; }
    // ---- captions: a chunk pops whole on one frame and stays until the next; none after the keyword lands
    let ci = -1;
    for (let i = 0; i < tl.captions.length; i++) if (t >= tl.captions[i].t0 && t < tl.captions[i].t1) ci = i;
    if (ci !== curCap) {
      cap.innerHTML = ci < 0 ? '' : tl.captions[ci].words.map((w) => `<span class="${w.hl ? 'hl' : ''}">${w.w}</span>`).join('');
      curCap = ci;
    }
    // ---- Alfred
    const L = LAYOUT[shot.layout];
    if (shot.layout !== curLay) {
      canvas.width = Math.round(L.w * L.ss); canvas.height = Math.round(L.h * L.ss);
      canvas.style.width = L.w + 'px'; canvas.style.height = L.h + 'px';
      curLay = shot.layout;
    }
    const p = pose(t);
    const sc = p.scale || 1;
    canvas.style.left = (L.cx - L.w / 2) + 'px'; canvas.style.top = (L.cy - L.h / 2) + 'px';
    alf.render(p, { zoom: L.zoom * sc, tx: 0, ty: L.ty, glow: 1 });
    return { shot: shot.id, caption: ci };
  }

  window.film = { ready: Promise.resolve(true), frame: frameAt, total: tl.total, fps: tl.fps, frames: tl.frames, renderer: alf.renderer, timeline: tl };
  window.__filmReady = true;
  return true;
}

window.filmReady = boot().catch((e) => { window.__filmError = String(e && e.stack || e); console.error(e); throw e; });
