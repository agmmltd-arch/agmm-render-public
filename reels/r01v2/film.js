// R01 v2 film page: await window.film.frame(t) draws the whole 1080x1920 frame for any t (MOTION-SPEC.md).
// Deterministic: no Date.now, no timers, no CSS transitions; the same t always gives the same frame. Footage frames are
// JPEG stills (footage/<clip>/0001.jpg ...) chosen from t, and frame() waits for the image to decode before returning.
import { SCENES, SCENE_CSS, prog, spring, eout, eio, expo, clamp } from './cards.js';
import { createAlfredGL, makePose } from './alfred.js';

const qs = new URLSearchParams(location.search);
const SS = Number(qs.get('ss') || 1.75);
const FPS = 30;

// Alfred's place per layout (MOTION-SPEC 5): canvas box in frame px and the camera zoom
const LAYOUT = {
  home: { cx: 540, cy: 1605, w: 960, h: 960, zoom: 0.84, ss: SS, ty: 0 },
  close: { cx: 540, cy: 640, w: 960, h: 960, zoom: 0.95, ss: SS, ty: 0 },
  closeup: { cx: 540, cy: 1130, w: 1080, h: 1920, zoom: 0.70, ss: 1, ty: 0.02 },
};
const TAU = Math.PI * 2;
const lerp = (a, b, k) => a + (b - a) * k;

async function boot() {
  const tl = window.TIMELINE || await (await fetch(qs.get('tl') || 'timeline.json', { cache: 'no-store' })).json();
  const man = await (await fetch('footage/manifest.json', { cache: 'no-store' })).json();
  document.getElementById('card-css').textContent = SCENE_CSS;
  if (qs.get('view')) { document.body.classList.add('view'); document.body.style.transform = `scale(${Number(qs.get('view'))}) translate(${-Number(qs.get('ox') || 0)}px, ${-Number(qs.get('oy') || 0)}px)`; }
  const frame = document.getElementById('frame');
  frame.innerHTML = `
    <div id="world"><div id="grid"></div><div id="dark"></div><div id="glow"></div><div id="scenes"></div>
      <div class="bubble">${tl.bubble.text}</div><canvas id="alf"></canvas><div id="topw"><div class="bigline"></div></div></div>
    <div id="over"><div class="caption"></div></div><div id="grain"></div>
    <svg id="svgf"><filter id="mbx" x="-20%" y="-5%" width="140%" height="110%"><feGaussianBlur id="mbxg" stdDeviation="0 0"/></filter>
      <filter id="mby" x="-5%" y="-20%" width="110%" height="140%"><feGaussianBlur id="mbyg" stdDeviation="0 0"/></filter></svg>`;
  const world = document.getElementById('world'), grid = document.getElementById('grid'), dark = document.getElementById('dark');
  const glow = document.getElementById('glow'), scenesEl = document.getElementById('scenes'), bubble = frame.querySelector('.bubble');
  const big = frame.querySelector('.bigline'), cap = frame.querySelector('.caption'), grainEl = document.getElementById('grain');
  const mbx = document.getElementById('mbxg'), mby = document.getElementById('mbyg');
  const canvas = document.getElementById('alf');
  const alf = createAlfredGL(canvas);
  const pose = makePose(tl.alfred.cues, tl.total);

  // ---- grain: four seeded 256 px noise tiles, one per frame
  const tiles = [];
  for (let k = 0; k < 4; k++) {
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d'), im = g.createImageData(256, 256);
    let s = 1234567 + k * 7919;
    for (let i = 0; i < im.data.length; i += 4) { s = (s * 1103515245 + 12345) >>> 0; const v = 128 + (((s >>> 16) & 255) - 128) * 0.9; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = 255; }
    g.putImageData(im, 0, 0); tiles.push(c.toDataURL('image/png'));
  }

  // ---- one scene element per shot, built once
  const sceneOf = {};
  tl.shots.forEach((s, i) => {
    const el = document.createElement('div');
    el.className = 'scene'; el.id = 'sc-' + s.id;
    const prev = tl.shots[i - 1];
    const titleAnim = !prev || prev.title !== s.title || prev.layout !== 'home';
    el.innerHTML = (s.title ? `<div class="title">${s.title.split(' ').map((w) => `<span>${w}</span>`).join(' ')}</div>` : '') +
      (s.card ? SCENES[s.card].html(s.variant, s) : '');
    scenesEl.appendChild(el);
    sceneOf[s.id] = { el, shot: s, i, titleAnim, img: el.querySelector('.fimg'), inner: el.querySelector('.card, .fwin'), src: '' };
  });

  await document.fonts.ready;
  await Promise.all(['800 72px Inter', 'italic 62px Zodiak', '700 24px "JetBrains Mono"', '400 24px "JetBrains Mono"', '900 100px Inter', '500 30px Inter', '600 30px Inter'].map((f) => document.fonts.load(f)));

  // hits that light Alfred's glow pool
  const hits = (tl.sfx || []).filter((x) => x.kind === 'hit').map((x) => x.t);
  const ev = Object.fromEntries(tl.shots.map((s) => [s.id, s.ev]));

  // ---- camera: drift + slow breathing push + hero envelopes (continuous everywhere, so no jumps on morphs)
  function camera(t) {
    let x = 7 * Math.sin(TAU * 0.19 * t + 0.6), y = 6 * Math.sin(TAU * 0.15 * t + 1.9), rot = 0.22 * Math.sin(TAU * 0.11 * t + 0.3);
    let s = 1 + 0.011 * (1 - Math.cos(TAU * t / 7.3));
    let ox = 540, oy = 760, w = 0;
    const env = (a, b, c, d, amt, px, py) => {          // rise a->b, hold, fall c->d
      const k = t < a || t > d ? 0 : t < b ? eio((t - a) / (b - a)) : t < c ? 1 : 1 - eio((t - c) / (d - c));
      if (k > 0) { s += amt * k; ox = lerp(ox, px, Math.min(1, k * 1.5)); oy = lerp(oy, py, Math.min(1, k * 1.5)); w = Math.max(w, k); }
    };
    const A4 = ev.A4, A6 = ev.A6, A12 = ev.A12;
    env(A4.count0, A4.count1 + 0.05, A4.count1 + 0.5, tl.shots.find((z) => z.id === 'A4b').t0 + 0.1, 0.085, 470, 640);
    env(A6.push - 0.1, A6.push + 0.45, A6.t3 + 0.4, tl.shots.find((z) => z.id === 'A7').t0 + 0.15, 0.065, 380, 680);
    env(A12.kw - 0.05, A12.kw + 0.5, tl.total - 0.9, tl.total - 0.3, 0.05, 540, 1180);
    // loop: the last 0.45 s settle into the frame-0 camera
    const k = eio((t - (tl.total - 0.45)) / 0.4);
    if (k > 0) {
      const c0 = { x: 7 * Math.sin(0.6), y: 6 * Math.sin(1.9), rot: 0.22 * Math.sin(0.3), s: 1 };
      x = lerp(x, c0.x, k); y = lerp(y, c0.y, k); rot = lerp(rot, c0.rot, k); s = lerp(s, c0.s, k);
    }
    return { x, y, rot, s, ox, oy };
  }

  // ---- which scenes are on screen, and the transition between them
  function state(t) {
    const S = tl.shots;
    let i = S.findIndex((s) => t >= s.t0 && t < s.t1);
    if (i < 0) i = S.length - 1;
    const n = S[i + 1];
    if (n && n.tdur > 0 && t >= n.t0 - n.tdur / 2 / FPS) return { a: S[i], b: n, type: n.tin, p: (t - (n.t0 - n.tdur / 2 / FPS)) / (n.tdur / FPS) };
    const c = S[i];
    if (c.tdur > 0 && i > 0 && t < c.t0 + c.tdur / 2 / FPS) return { a: S[i - 1], b: c, type: c.tin, p: (t - (c.t0 - c.tdur / 2 / FPS)) / (c.tdur / FPS) };
    return { a: c, b: null, type: null, p: 0 };
  }
  const enterTime = (s) => s.t0 - (s.tdur ? s.tdur / 2 / FPS : 0);

  function setTitle(sc, t) {
    const T = sc.el.querySelector('.title');
    if (!T) return;
    [...T.children].forEach((w, i) => {
      if (!sc.titleAnim) { w.style.opacity = 1; w.style.transform = 'none'; return; }
      const u = (t - enterTime(sc.shot) - 0.04 - i * 0.06) / 0.45;
      w.style.opacity = clamp(u * 3, 0, 1); w.style.transform = `translateY(${(1 - spring(u)) * 34}px)`;
    });
  }

  async function footage(sc, t) {
    if (!sc.img) return;
    const cl = sc.shot.clips.find((c) => t >= c.t0 && t < c.t1) || sc.shot.clips[0];
    const n = man[cl.clip];
    const idx = clamp(Math.floor((t - cl.t0) * cl.rate * FPS + 1e-6), 0, n - 1);
    const src = `footage/${cl.clip}/${String(idx + 1).padStart(4, '0')}.jpg`;
    if (src !== sc.src) {
      sc.img.src = src; sc.src = src;
      // the runner waits for the decode; a hidden local preview tab may never settle it, so give up after 4 s there
      await Promise.race([sc.img.decode().catch(() => {}), new Promise((r) => setTimeout(r, qs.get('view') ? 400 : 4000))]);
    }
  }

  function rest(sc, t) {             // the card's resting 3D pose: tilt + drift-following yaw
    if (!sc.inner) return;
    const tilt = sc.inner.dataset.tilt != null ? Number(sc.inner.dataset.tilt) : 1.6;
    const sc0 = sc.inner.dataset.sc != null ? Number(sc.inner.dataset.sc) : 1;
    const yaw = 1.2 * Math.sin(TAU * 0.13 * t + 1.1);
    sc.inner.style.transform = `rotateX(${tilt}deg) rotateY(${yaw}deg) scale(${sc0})`;
  }

  const show = new Set();
  let lastCap = -1, lastCapClass = '';

  async function frameAt(t) {
    t = Math.max(0, Math.min(tl.total - 1e-6, t));
    const st = state(t);
    const vis = [st.a, st.b].filter(Boolean);
    for (const id of [...show]) if (!vis.some((s) => s.id === id)) { sceneOf[id].el.style.display = 'none'; show.delete(id); }
    for (const s of vis) {
      const sc = sceneOf[s.id];
      if (!show.has(s.id)) { sc.el.style.display = 'block'; show.add(s.id); }
      sc.el.style.transform = ''; sc.el.style.filter = ''; sc.el.style.opacity = ''; sc.el.style.clipPath = ''; sc.el.style.zIndex = '';
      if (s.card) SCENES[s.card].update(sc.el, t, s.ev, s.variant, enterTime(s), s);
      setTitle(sc, t);
      rest(sc, t);
    }
    await Promise.all(vis.map((s) => footage(sceneOf[s.id], t)));

    // ---- transition styling (MOTION-SPEC 2)
    mbx.setAttribute('stdDeviation', '0 0'); mby.setAttribute('stdDeviation', '0 0');
    let alfKick = { dx: 0, dy: 0, rot: 0 };
    const ring = document.getElementById('iris-ring');
    if (ring) ring.style.display = 'none';
    if (st.b) {
      const A = sceneOf[st.a.id].el, B = sceneOf[st.b.id].el, p = clamp(st.p, 0, 1);
      B.style.zIndex = 2; A.style.zIndex = 1;
      const bell = Math.sin(Math.PI * p);
      if (st.type === 'iris') {
        const e = expo(p), R = 1500 * e;
        B.style.clipPath = `circle(${R}px at 540px 649px)`;
        const lk = A.querySelector('.lk');
        if (lk) { lk.style.transform = `scale(${1 + 6 * eio(p)})`; lk.style.opacity = 1 - clamp((p - 0.35) / 0.4, 0, 1); lk.style.filter = `blur(${14 * eio(p)}px)`; }
        A.style.transform = `scale(${1 + 0.08 * eio(p)})`; A.style.opacity = String(1 - clamp(e * 1.5, 0, 1));  // scenes are transparent: A must not show through B
        let rg = document.getElementById('iris-ring');
        if (!rg) { rg = document.createElement('div'); rg.id = 'iris-ring'; rg.style.cssText = 'position:absolute;left:540px;top:649px;width:0;height:0;z-index:3'; rg.innerHTML = '<div style="position:absolute;border-radius:50%;border:8px solid #01b0cf;box-shadow:0 0 30px rgba(1,176,207,0.8), inset 0 0 30px rgba(1,176,207,0.6)"></div>'; scenesEl.appendChild(rg); }
        rg.style.display = 'block';
        const d = rg.firstChild; d.style.left = d.style.top = `${-R}px`; d.style.width = d.style.height = `${2 * R}px`; d.style.opacity = String(1 - e * 0.85);
        alfKick = { dx: 0, dy: -14 * bell, rot: 0 };
      } else if (st.type === 'whip') {
        const vert = st.b.id === 'A6', e = expo(p), D = vert ? 1920 : 1080;
        const blur = 38 * Math.pow(bell, 1.5);
        (vert ? mby : mbx).setAttribute('stdDeviation', vert ? `0 ${blur * 1.4}` : `${blur} 0`);
        const f = `url(#${vert ? 'mby' : 'mbx'})`;
        A.style.filter = f; B.style.filter = f;
        A.style.transform = vert ? `translateY(${-D * e}px)` : `translateX(${-D * e}px)`;
        B.style.transform = vert ? `translateY(${D * (1 - e)}px)` : `translateX(${D * (1 - e)}px)`;
        alfKick = vert ? { dx: 0, dy: 22 * bell, rot: 0 } : { dx: -34 * bell, dy: 0, rot: -2.5 * bell };
      } else if (st.type === 'zoom') {
        const ea = eio(clamp(p / 0.75, 0, 1)), eb = eout(clamp((p - 0.15) / 0.85, 0, 1));
        A.style.transform = `scale(${1 + 0.75 * ea})`; A.style.opacity = String(1 - ea); A.style.filter = `blur(${14 * ea}px)`;
        B.style.transform = `scale(${0.72 + 0.28 * eb})`; B.style.opacity = String(clamp(eb * 1.6, 0, 1)); B.style.filter = `blur(${10 * (1 - eb)}px)`;
        alfKick = { dx: 0, dy: 16 * bell, rot: 0 };
      } else if (st.type === 'flip') {
        // overlapping halves so no frame is empty: out turns 0 to -80 deg over p 0..0.55, in turns 80 to 0 deg over p 0.45..1
        const ua = clamp(p / 0.55, 0, 1), ub = clamp((p - 0.45) / 0.55, 0, 1), ea = eio(ua), eb = eout(ub);
        A.style.transform = `rotateY(${-80 * ea}deg) scale(${1 - 0.08 * ea})`; A.style.opacity = String(1 - clamp((ua - 0.7) / 0.3, 0, 1)); A.style.filter = `brightness(${1 - 0.18 * ea})`;
        B.style.transform = `rotateY(${80 * (1 - eb)}deg) scale(${0.92 + 0.08 * eb})`; B.style.opacity = String(clamp(ub / 0.3, 0, 1)); B.style.filter = `brightness(${0.82 + 0.18 * eb})`;
        alfKick = { dx: 0, dy: 0, rot: 2 * bell };
      } else if (st.type === 'morph') {
        const e = eio(p);
        B.style.opacity = String(e); B.style.filter = `blur(${6 * (1 - e)}px)`; B.style.transform = `scale(${1.015 - 0.015 * e})`;
        A.style.filter = `blur(${6 * e}px)`; A.style.transform = `scale(${1 - 0.012 * e})`;
      } else if (st.type === 'recede') {
        const ea = eio(clamp(p / 0.8, 0, 1)), eb = eout(clamp((p - 0.25) / 0.75, 0, 1));
        A.style.transform = `translateY(${-160 * ea}px) scale(${1 - 0.42 * ea})`; A.style.opacity = String(1 - ea); A.style.filter = `blur(${8 * ea}px)`;
        B.style.opacity = String(eb);
      }
    }
    // punch-in on hard cuts
    const cur = st.b && st.p >= 0.5 ? st.b : st.a;
    if (!st.b && (cur.tin === 'punch' || cur.tin === 'dark')) {
      const u = (t - cur.t0) / (5 / FPS);
      if (u < 1) sceneOf[cur.id].el.style.transform = `scale(${1 + 0.06 * (1 - eout(u))})`;
    }

    // ---- the gold beat: dark ground from the A9 cut, out through the zoom into A9b
    const A9 = tl.shots.find((z) => z.id === 'A9'), A9b = tl.shots.find((z) => z.id === 'A9b');
    let dk = 0;
    if (t >= A9.t0 && t < A9b.t0 - A9b.tdur / 2 / FPS) dk = 1;
    else if (st.b && st.b.id === 'A9b') dk = 1 - eio(st.p);
    dark.style.opacity = dk;

    // ---- close-up big line (it flies past camera with the scene when the zoom leaves the close-up)
    const lay = cur.layout;
    const exitCU = st.b && st.a.layout === 'closeup' && st.b.layout !== 'closeup';
    const ea0 = exitCU ? eio(clamp(st.p / 0.75, 0, 1)) : 0;
    const bs = exitCU ? st.a : (lay === 'closeup' ? cur : null);
    const line = bs && tl.lines[bs.id];
    big.style.display = line ? 'block' : 'none';
    if (line) {
      const gold = bs.variant === 'catch';
      big.className = 'bigline' + (gold ? ' gold' : '');
      if (big.dataset.id !== bs.id) { big.innerHTML = gold ? line.split('').map((c) => `<span>${c === ' ' ? '&nbsp;' : c}</span>`).join('') : line.split(' ').map((w) => `<span>${w}</span>`).join('&nbsp;'); big.dataset.id = bs.id; }
      [...big.children].forEach((sp, i) => {
        const u = (t - bs.t0 - i * (gold ? 0.035 : 0.06)) / 0.45;
        sp.style.opacity = clamp(u * 3, 0, 1);
        sp.style.transform = gold ? `translateY(${(1 - spring(u)) * 60}px) scale(${1 + 0.4 * (1 - spring(u))})` : `translateY(${(1 - spring(u)) * 40}px)`;
      });
      big.style.transformOrigin = '540px 240px';
      big.style.transform = exitCU ? `scale(${1 + 0.9 * ea0})` : '';
      big.style.opacity = exitCU ? String(1 - ea0) : '';
      big.style.filter = exitCU ? `blur(${12 * ea0}px)` : '';
    }

    // ---- the viewer's question bubble
    const bv = t >= tl.bubble.t0 && t < tl.bubble.t1;
    bubble.style.display = bv ? 'block' : 'none';
    if (bv) { const u = (t - tl.bubble.t0) / 0.45; bubble.style.transform = `scale(${0.6 + 0.4 * spring(u)}) rotate(${(1 - spring(u)) * -4}deg)`; bubble.style.opacity = clamp(u * 4, 0, 1); }
    if (bv) { const T = sceneOf[cur.id].el.querySelector('.title'); if (T) T.style.visibility = 'hidden'; }
    else for (const s of vis) { const T = sceneOf[s.id].el.querySelector('.title'); if (T) T.style.visibility = ''; }

    // ---- camera and parallax
    const cam = camera(t);
    world.style.transformOrigin = `${cam.ox}px ${cam.oy}px`;
    world.style.transform = `translate(${cam.x}px, ${cam.y}px) rotate(${cam.rot}deg) scale(${cam.s})`;
    grid.style.transform = `translate(${-cam.x * 0.55}px, ${-cam.y * 0.55}px) scale(${1 / (1 + (cam.s - 1) * 0.6)})`;
    dark.style.transform = grid.style.transform;

    // ---- Alfred: layout (blended through the recede), pose, parallax and secondary motion
    let L = LAYOUT[lay];
    if (st.b && st.type === 'recede') {
      const k = eio(clamp((st.p - 0.1) / 0.9, 0, 1)), a = LAYOUT[st.a.layout], b = LAYOUT[st.b.layout];
      L = { ...a, cy: lerp(a.cy, b.cy, k), zoom: lerp(a.zoom, b.zoom, k) };
    }
    if (canvas.dataset.lay !== (L === LAYOUT.closeup ? 'closeup' : 'std')) {
      canvas.width = Math.round(L.w * L.ss); canvas.height = Math.round(L.h * L.ss);
      canvas.style.width = L.w + 'px'; canvas.style.height = L.h + 'px';
      canvas.dataset.lay = L === LAYOUT.closeup ? 'closeup' : 'std';
    }
    const p = pose(t);
    const par = 0.18;
    canvas.style.left = (L.cx - L.w / 2) + 'px'; canvas.style.top = (L.cy - L.h / 2) + 'px';
    canvas.style.transformOrigin = L === LAYOUT.closeup ? '50% 47%' : '50% 85%';
    let aS = 1, aO = 1;
    if (exitCU) {                    // the close-up Alfred flies past camera, the home Alfred rises back into place
      if (st.p < 0.5) { aS = 1 + 0.6 * ea0; aO = 1 - ea0; } else { const u = eout((st.p - 0.5) / 0.5); aS = 0.9 + 0.1 * u; aO = u; }
    }
    canvas.style.opacity = String(aO);
    canvas.style.transform = `translate(${cam.x * par + alfKick.dx}px, ${cam.y * par + alfKick.dy}px) rotate(${alfKick.rot}deg) scale(${aS})`;
    let gl = 0;
    for (const h of hits) { const x = t - h; if (x >= 0 && x < 0.9) gl = Math.max(gl, Math.exp(-4 * x)); }
    glow.style.opacity = String(lay === 'closeup' ? 0 : 0.32 + 0.5 * gl);
    glow.style.top = (L.cy - 420) + 'px';
    glow.style.transform = `translate(${cam.x * par}px, ${cam.y * par}px) scale(${1 + 0.12 * gl})`;
    alf.render(p, { zoom: L.zoom * (p.scale || 1), tx: 0, ty: L.ty, glow: 1 + 0.6 * gl });

    // ---- captions: a chunk springs in whole and stays until the next; none after the keyword lands
    let ci = -1;
    for (let i = 0; i < tl.captions.length; i++) if (t >= tl.captions[i].t0 && t < tl.captions[i].t1) ci = i;
    if (ci !== lastCap) {
      cap.innerHTML = ci < 0 ? '' : tl.captions[ci].words.map((w) => `<span class="${w.hl ? 'hl' : ''}">${w.w}</span>`).join('');
      lastCap = ci;
    }
    const cc = (lay === 'closeup' ? 'cu' : '') + (dk > 0.5 ? ' inv' : '');
    if (cc !== lastCapClass) { cap.className = 'caption ' + cc; lastCapClass = cc; }
    if (ci >= 0) {
      const u = tl.captions[ci].t0 < 0.01 ? 1 : (t - tl.captions[ci].t0) / 0.3;   // the first chunk is already up on frame 0
      cap.style.transform = `scale(${0.9 + 0.1 * spring(u)})`;
      cap.style.opacity = clamp(u * 5, 0, 1);
      const hl = cap.querySelector('.hl');
      if (hl) hl.style.clipPath = `inset(0 ${(1 - expo(clamp(u * 3, 0, 1))) * 100}% 0 0 round 10px)`;
    }

    // ---- grain
    const f = Math.round(t * FPS);
    grainEl.style.backgroundImage = `url(${tiles[f % 4]})`;
    grainEl.style.backgroundPosition = `${(f * 73) % 256}px ${(f * 151) % 256}px`;
    return { shot: cur.id, caption: ci, transition: st.type, p: Math.round(st.p * 100) / 100 };
  }

  window.film = { ready: Promise.resolve(true), frame: frameAt, total: tl.total, fps: tl.fps, frames: tl.frames, renderer: alf.renderer, timeline: tl };
  window.__filmReady = true;
  return true;
}

window.filmReady = boot().catch((e) => { window.__filmError = String(e && e.stack || e); console.error(e); throw e; });
