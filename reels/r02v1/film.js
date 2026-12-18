// R01 v2 film page: await window.film.frame(t) draws the whole 1080x1920 frame for any t (MOTION-SPEC.md).
// Deterministic: no Date.now, no timers, no CSS transitions; the same t always gives the same frame. Footage frames are
// JPEG stills (footage/<clip>/0001.jpg ...) chosen from t, and frame() waits for the image to decode before returning.
import { SCENES, SCENE_CSS, prog, spring, eout, eio, expo, clamp } from './cards.js';
import { createAlfredGL, makePose } from './alfred.js';

const qs = new URLSearchParams(location.search);
const SS = Number(qs.get('ss') || 1.75);
const FPS = 30;

// v3: ONE full-frame Alfred canvas (1080x1920 at SS). Each layout is a virtual 960 px box centred at (cx, cy) with camera zoom z;
// moves interpolate the eye point and z continuously (no canvas swaps). Eye sits EYE*z px above cy, crest CREST*z, plate PLATE*z below.
const EYE = 125, CREST = 423, PLATE = 196;
const LAYOUT = {
  home: { cx: 540, cy: 1370, z: 0.72 },      // crest ~1065 (under the caption band), plate ~1511 (above the IG bottom 20 percent)
  closeup: { cx: 540, cy: 1275, z: 1.0 },    // v4: the "but" push is moderate (1.39x home), never a full-frame fill
  gold: { cx: 540, cy: 1380, z: 0.80 },      // v4: the catch beat stays in the cream world, a 1.11x lean at home
  close: { cx: 540, cy: 660, z: 0.88 },      // the close: base ~965, slab and field below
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
      <div class="bubble">${tl.bubble.text}</div><div id="titles"><div class="title" id="tA"></div><div class="title" id="tB"></div></div><canvas id="alf"></canvas><div id="topw"><div class="bigline"></div></div></div>
    <div id="over"><div class="caption"></div></div><div id="grain"></div>
    <svg id="svgf"><filter id="mbx" x="-20%" y="-5%" width="140%" height="110%"><feGaussianBlur id="mbxg" stdDeviation="0 0"/></filter>
      <filter id="mby" x="-5%" y="-60%" width="110%" height="220%"><feGaussianBlur id="mbyg" stdDeviation="0 0"/></filter>
      <filter id="mba" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur id="mbag" stdDeviation="0 0"/></filter></svg>`;
  const world = document.getElementById('world'), grid = document.getElementById('grid'), dark = document.getElementById('dark');
  const glow = document.getElementById('glow'), scenesEl = document.getElementById('scenes'), bubble = frame.querySelector('.bubble');
  const big = frame.querySelector('.bigline'), cap = frame.querySelector('.caption'), grainEl = document.getElementById('grain');
  const mbx = document.getElementById('mbxg'), mby = document.getElementById('mbyg'), mba = document.getElementById('mbag');
  const tA = document.getElementById('tA'), tB = document.getElementById('tB');
  const canvas = document.getElementById('alf');
  const alf = createAlfredGL(canvas);
  const pose = makePose(tl.alfred.cues, tl.total, tl.structural || []);
  canvas.width = Math.round(1080 * SS); canvas.height = Math.round(1920 * SS);
  canvas.style.left = '0px'; canvas.style.top = '0px'; canvas.style.width = '1080px'; canvas.style.height = '1920px';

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
    const titleAnim = false;
    el.innerHTML = (s.card ? SCENES[s.card].html(s.variant, s) : '');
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
    const nA4 = tl.shots[tl.shots.findIndex((z) => z.id === 'A4') + 1];
    env(A4.count0, A4.count1 + 0.05, A4.count1 + 0.5, nA4.t0 + 0.1, 0.085, 470, 640);
    if (A6 && A6.push != null) env(A6.push - 0.1, A6.push + 0.45, A6.t3 + 0.4, tl.shots.find((z) => z.id === 'A7').t0 + 0.15, 0.065, 380, 680);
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
  const S = tl.shots, SH = Object.fromEntries(S.map((s) => [s.id, s]));
  const F = 1 / FPS, N = tl.frames;
  const sstep = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };

  // ---- footage crop per clip (v3 #6): crop for the action, in source px of the 1440x960 stills; fi = clip frame index
  const CROP = {
    // R02 (source px of the 1440x960 stills; the clips are the sources scaled to 1440 wide, padded below)
    st_hook: (fi) => { const w = 1283 - 60 * sstep(fi / 110); return { x: 708 - w / 2, y: 0, w }; },
    st_browse: (fi) => { const w = 670 - 40 * sstep(fi / 120); return { x: 1038 - w / 2, y: 133, w }; },
    st_type: (fi) => ({ x: 169, y: 225, w: 900 }),
    st_agent: (fi) => { const w = 1271 - 50 * sstep(fi / 120); return { x: 742 - w / 2, y: 62, w }; },
    dd_traffic: (fi) => ({ x: 735, y: 248, w: 615 }),
    st_code: (fi) => ({ x: 79, y: 34, w: 1316 }),
    sky_type: (fi) => ({ x: 140 + 540 * sstep(fi / 48), y: 253, w: 760 }),                        // follows the typed line
    sky_listen: (fi) => { const w = 580 - 50 * sstep(fi / 56); return { x: 712 - w / 2, y: 400 - (w * 480 / 980) / 2, w }; },  // pill + notch, slow push
    ff_found: () => ({ x: 330, y: 10, w: 1110 }),                                                   // search field, the found row
    ff_drive: (fi) => ({ x: 330, y: 430 * (1 - sstep((fi - 30) / 30)), w: 1110 }),                 // voice pill, then up to the search field
  };
  async function footage(sc, t) {
    if (!sc.img) return;
    const cl = sc.shot.clips.find((c) => t >= c.t0 && t < c.t1) || sc.shot.clips[0];
    const n = man[cl.clip];
    const fi = clamp(Math.floor((t - cl.t0) * cl.rate * FPS + 1e-6), 0, n - 1);
    const c = (CROP[cl.clip] || (() => ({ x: 0, y: 0, w: 1440 })))(fi), k = 980 / c.w;
    const im = sc.img.style;
    im.width = `${1440 * k}px`; im.height = `${960 * k}px`; im.left = `${-c.x * k}px`; im.top = `${-c.y * k}px`;
    im.transformOrigin = `${c.x * k + 490}px ${c.y * k + 240}px`;
    const src = `footage/${cl.clip}/${String(fi + 1).padStart(4, '0')}.jpg`;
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

  // ---- Alfred's framing as one continuous function of t (v3 #2, #3, #4)
  const T8b = SH.A8b ? SH.A8b.t0 : 1e9, T8c = SH.A8c ? SH.A8c.t0 : 1e9, T9 = SH.A9.t0, T9b = SH.A9b.t0, T12 = SH.A12.t0;
  const G1 = T9b - 5 * F, R1 = T12 - 6 * F, RV0 = T9b - 4 * F;
  const eyeOf = (L) => L.cy - EYE * L.z;
  const mixL = (a, b, k) => { const z = lerp(a.z, b.z, k), ey = lerp(eyeOf(a), eyeOf(b), k); return { cx: 540, z, cy: ey + EYE * z }; };
  const loopU = (t) => { const f = Math.round(t * FPS); return f >= N - 14 ? (f - (N - 15)) / 14 : 0; };
  function alfLayout(t) {
    let L = { ...LAYOUT.home }, travel = false, sq = 1;
    const a1 = T8b - 2 * F;
    if (t >= a1 && t < T8c) { const u = clamp((t - a1) / (7 * F), 0, 1); L = mixL(LAYOUT.home, LAYOUT.closeup, 1 - Math.pow(1 - u, 4)); }
    else if (t >= T8c && t < T9) { const u = clamp((t - T8c) / (6 * F), 0, 1); L = mixL(LAYOUT.closeup, LAYOUT.home, eio(u)); }
    else if (t >= T9 && t < G1) { const u = clamp((t - T9) / (5 * F), 0, 1); const z = LAYOUT.gold.z * (1 + 0.04 * (1 - eout(u))); L = { cx: 540, z, cy: eyeOf(LAYOUT.gold) + EYE * z }; }
    else if (t >= G1 && t < R1) { const u = clamp((t - G1) / (10 * F), 0, 1); L = mixL(LAYOUT.gold, LAYOUT.home, eio(u)); }
    else if (t >= R1) {
      const u = clamp((t - R1) / (16 * F), 0, 1), d = 2 / 16;
      if (u < d) { const a = sstep(u / d); L.cy += 8 * a; sq = 1 - 0.04 * a; }
      else { const k = eio((u - d) / (1 - d)); L = mixL(LAYOUT.home, LAYOUT.close, k); L.cy += 8 * (1 - k); travel = u < 1; sq = 1 - 0.04 * Math.max(0, 1 - (u - d) / 0.1); }
      const lu = loopU(t);
      if (lu > 0) {                                     // the loop: a short lift, then a freefall drop home, at rest on the last frame
        const d2 = 2 / 14;
        if (lu < d2) { L = { ...LAYOUT.close }; L.cy -= 12 * sstep(lu / d2); }
        else { const k = eio((lu - d2) / (1 - d2)); L = mixL(LAYOUT.close, LAYOUT.home, k); L.cy -= 12 * (1 - k); travel = lu < 1; }
        sq = 1;
      }
    }
    return { ...L, travel, sq };
  }

  // ---- persistent section titles (v3 #10/#11): only animate when the text changes
  const dispT = (s) => (s && s.layout === 'home' && s.title ? s.title : null);
  const setWords = (el, txt) => { if (el.dataset.txt !== (txt || '')) { el.innerHTML = txt ? txt.split(' ').map((w) => `<span>${w}</span>`).join(' ') : ''; el.dataset.txt = txt || ''; } };
  function titles(t, hide) {
    let i = 0;
    for (let k = 0; k < S.length; k++) if (t >= enterTime(S[k])) i = k;
    const s = S[i], prev = S[i - 1], E = enterTime(s);
    let lastHome = null;
    for (let k = i - 1; k >= 0; k--) if (S[k].layout !== 'closeup') { lastHome = dispT(S[k]); break; }
    const cur = dispT(s), pv = prev ? dispT(prev) : null;
    const W = (el) => [...el.children];
    tA.style.visibility = tB.style.visibility = hide ? 'hidden' : '';
    const still = (el, o) => W(el).forEach((w) => { w.style.opacity = o; w.style.transform = 'none'; });
    if (s.layout === 'closeup') {                       // close-up: the title steps aside
      setWords(tB, null); setWords(tA, null); return;
    }
    if (cur && prev && prev.layout === 'closeup' && lastHome === cur) {      // back from a close-up: same title, no retype
      setWords(tB, cur); still(tB, clamp((t - E - 0.13) / 0.15, 0, 1)); setWords(tA, null); return;
    }
    if (cur === pv || (prev && prev.layout === 'closeup' && !cur)) { setWords(tB, cur); still(tB, 1); setWords(tA, null); return; }
    setWords(tA, prev && prev.layout === 'closeup' ? null : pv);
    W(tA).forEach((w) => { const u = clamp((t - E) / 0.2, 0, 1); w.style.opacity = 1 - u; w.style.transform = `translateY(${-20 * eout(u)}px)`; });
    setWords(tB, cur);
    W(tB).forEach((w, k) => { const u = (t - E - (prev && prev.layout === 'closeup' ? 0.4 : 0.17) - k * 0.06) / 0.45; w.style.opacity = clamp(u * 3, 0, 1); w.style.transform = `translateY(${(1 - spring(u)) * 34}px)`; });
  }

  // caption hide windows (Alfred moves and close-ups, v3 #5/#12)
  const HIDE = [[T8b - 2 * F, T8c + 6 * F], [T9, T9b + 5 * F], [R1, R1 + 16 * F]];

  const show = new Set();
  let lastCap = -1, lastCapClass = '';

  async function frameAt(t) {
    t = Math.max(0, Math.min(tl.total - 1e-6, t));
    const lu = loopU(t);
    const st = state(t);
    const vis = [st.a, st.b].filter(Boolean);
    if (lu > 0 && !vis.includes(SH.A1)) vis.push(SH.A1);
    const outCard = !st.b && st.a.id === 'A8b' && t < T8b + 5 * F;     // A8's card keeps flying out for 5 frames after the cut
    if (outCard) vis.push(SH.A8);
    for (const id of [...show]) if (!vis.some((s) => s.id === id)) { sceneOf[id].el.style.display = 'none'; show.delete(id); }
    for (const s of vis) {
      const sc = sceneOf[s.id];
      const tt = lu > 0 && s.id === 'A1' ? 0 : t;          // the loop lands on A1's frame-0 state
      if (!show.has(s.id)) { sc.el.style.display = 'block'; show.add(s.id); }
      sc.el.style.transform = ''; sc.el.style.filter = ''; sc.el.style.opacity = ''; sc.el.style.clipPath = ''; sc.el.style.zIndex = ''; sc.el.style.webkitMaskImage = '';
      const te = s.tin === 'morph' ? enterTime(s) - 5 : enterTime(s);     // morph: the incoming card is already settled
      if (s.card) SCENES[s.card].update(sc.el, tt, s.ev, s.variant, te, s);
      rest(sc, tt);
    }
    await Promise.all(vis.map((s) => footage(sceneOf[s.id], lu > 0 && s.id === 'A1' ? 0 : t)));

    // ---- transition styling (MOTION-SPEC 2, v3 fixes)
    mbx.setAttribute('stdDeviation', '0 0'); mby.setAttribute('stdDeviation', '0 0');
    let alfKick = { dx: 0, dy: 0, rot: 0 };
    const ring = document.getElementById('iris-ring');
    if (ring) ring.style.display = 'none';
    if (st.b) {
      const A = sceneOf[st.a.id].el, B = sceneOf[st.b.id].el, p = clamp(st.p, 0, 1);
      B.style.zIndex = 2; A.style.zIndex = 1;
      const bell = Math.sin(Math.PI * p);
      if (st.type === 'iris') {
        // v3 #8: a lens, not a glitch: centred on the lock glyph, eased so the hole reads for 6+ frames; A only outside the hole
        const IX = 160, IY = 815, e = eio(p), R = 1400 * e;
        B.style.clipPath = `circle(${R}px at ${IX}px ${IY}px)`;
        A.style.webkitMaskImage = `radial-gradient(circle at ${IX}px ${IY}px, transparent ${R}px, #000 ${R + 1}px)`;
        const hd = A.querySelector('.headline'); if (hd) hd.style.opacity = String(1 - clamp(p / 0.3, 0, 1));
        const lk = A.querySelector('.lk');
        if (lk) { lk.style.transform = `scale(${1 + 3 * eio(p)})`; lk.style.opacity = 1 - clamp((p - 0.2) / 0.4, 0, 1); lk.style.filter = `blur(${10 * eio(p)}px)`; }
        let rg = document.getElementById('iris-ring');
        if (!rg) { rg = document.createElement('div'); rg.id = 'iris-ring'; rg.style.cssText = `position:absolute;left:${IX}px;top:${IY}px;width:0;height:0;z-index:3`; rg.innerHTML = '<div style="position:absolute;border-radius:50%;border:8px solid #01b0cf;box-shadow:0 0 30px rgba(1,176,207,0.8), inset 0 0 60px rgba(1,176,207,0.75)"></div>'; scenesEl.appendChild(rg); }
        rg.style.display = 'block';
        const d = rg.firstChild, r2 = Math.max(R, 10);
        d.style.left = d.style.top = `${-r2}px`; d.style.width = d.style.height = `${2 * r2}px`;
        d.style.borderWidth = `${8 - 6 * e}px`; d.style.opacity = String(Math.max(0, 1 - p / 0.42));
        d.style.background = p < 0.18 ? 'radial-gradient(closest-side, rgba(1,176,207,0.55), rgba(1,176,207,0.15))' : 'none';
        alfKick = { dx: 0, dy: -14 * bell, rot: 0 };
      } else if (st.type === 'whip') {
        // v3 #9: bigger filter region (no hard edge), 30 px peak held about 2 frames, layers darken a touch so cards keep an edge
        const vert = st.b.id === 'A6', e = expo(p), D = vert ? 1920 : 1080;
        const blur = 30 * Math.pow(bell, 3);
        (vert ? mby : mbx).setAttribute('stdDeviation', vert ? `0 ${blur}` : `${blur} 0`);
        const f = `url(#${vert ? 'mby' : 'mbx'}) brightness(${1 - 0.08 * bell})`;
        A.style.filter = f; B.style.filter = f;
        A.style.transform = vert ? `translateY(${-D * e}px)` : `translateX(${-D * e}px)`;
        B.style.transform = vert ? `translateY(${D * (1 - e)}px)` : `translateX(${D * (1 - e)}px)`;
        alfKick = vert ? { dx: 0, dy: 22 * bell, rot: 0 } : { dx: -34 * bell, dy: 0, rot: -2.5 * bell };
      } else if (st.type === 'zoom') {
        const ea = eio(clamp(p / 0.75, 0, 1)), eb = eout(clamp((p - 0.15) / 0.85, 0, 1));
        const b0 = st.b.id === 'A9b' ? 0.9 : 0.72;
        A.style.transform = `scale(${1 + 0.75 * ea})`; A.style.opacity = String(1 - ea); A.style.filter = `blur(${14 * ea}px)`;
        B.style.transform = `scale(${b0 + (1 - b0) * eb})`; B.style.opacity = String(clamp(eb * 1.6, 0, 1)); B.style.filter = `blur(${10 * (1 - eb)}px)`;
        alfKick = st.b.id === 'A9b' ? alfKick : { dx: 0, dy: 16 * bell, rot: 0 };
      } else if (st.type === 'flip') {
        // v3 #15: a depth push replaces the card turn (no edge-on empty frames)
        const ua = clamp(p / 0.6, 0, 1), ub = clamp((p - 0.3) / 0.7, 0, 1), ea = eio(ua), eb = eout(ub);
        A.style.transform = `scale(${1 - 0.1 * ea})`; A.style.filter = `blur(${8 * ea}px)`; A.style.opacity = String(1 - ea);
        B.style.transform = `scale(${1.08 - 0.08 * eb})`; B.style.filter = `blur(${8 * (1 - eb)}px)`; B.style.opacity = String(clamp(ub / 0.5, 0, 1));
        alfKick = { dx: 0, dy: 6 * bell, rot: 0 };
      } else if (st.type === 'morph') {
        // v3 #7: B is already composed underneath; A dissolves on top, so only what differs changes (no blank-and-rebuild)
        const e = eio(p);
        A.style.zIndex = 2; B.style.zIndex = 1;
        A.style.opacity = String(1 - e);
        const ai = sceneOf[st.a.id].inner; if (ai) ai.style.boxShadow = 'none';
        if (st.a.id === 'A3b') {   // v4: the MIT badge clears before the counter rolls (f266-267 ghost)
          const bg = A.querySelector('.rp-big'), cp = A.querySelector('.rp-copy');
          if (bg) bg.style.opacity = String(1 - clamp(p / 0.2, 0, 1));
          if (cp) cp.style.opacity = String(1 - clamp(p / 0.2, 0, 1));
        }
      } else if (st.type === 'recede') {
        const ea = eio(clamp(p / 0.8, 0, 1)), eb = eout(clamp((p - 0.25) / 0.75, 0, 1));
        A.style.transform = `translateY(${-160 * ea}px) scale(${1 - 0.42 * ea})`; A.style.opacity = String(1 - ea); A.style.filter = `blur(${8 * ea}px)`;
        B.style.opacity = String(eb);
      }
    }
    if (!(st.b && st.type === 'morph' && st.a.id === 'A3b') && sceneOf.A3b) { const r = sceneOf.A3b.el || null; const q = r ? r : null; if (q) { const bg = q.querySelector('.rp-big'), cp = q.querySelector('.rp-copy'); if (bg) bg.style.opacity = ''; if (cp) cp.style.opacity = ''; } }
    for (const s of vis) { if (!(st.b && st.type === 'morph' && s.id === st.a.id)) { const ii = sceneOf[s.id].inner; if (ii) ii.style.boxShadow = ''; } }
    const cur = st.b && st.p >= 0.5 ? st.b : st.a;
    // back from the "but" close-up: the price card comes up from depth while Alfred pulls out (v3 Z2)
    if (!st.b && cur.id === 'A8c') {
      const u = (t - cur.t0) / (6 * F);
      if (u < 1) { const e = eio(u), el = sceneOf.A8c.el; el.style.transform = `scale(${0.96 + 0.04 * e})`; el.style.filter = `blur(${6 * (1 - e)}px)`; el.style.opacity = String(clamp(u * 2.5, 0, 1)); }
    }
    if (outCard) {
      const u = (t - T8b) / (5 * F), e = eout(u), el = sceneOf.A8.el;
      el.style.opacity = String(1 - e); el.style.transform = `scale(${1 + 0.14 * e})`; el.style.filter = `blur(${8 * e}px)`; el.style.zIndex = 1;
    }
    // the loop: the close lets go and A1's frame-0 state comes back (v3 #3)
    if (lu > 0) {
      const a1 = sceneOf.A1.el, cl = sceneOf.A12.el, k = eio((lu - 0.45) / 0.55);
      a1.style.opacity = String(k); a1.style.transform = `scale(${1.04 - 0.04 * k})`; a1.style.zIndex = 3;
      cl.style.opacity = String(1 - eio((lu - 0.3) / 0.4));
    }

    // ---- the gold beat: dark ground from the A9 cut; out through a circular light reveal from the card (v3 #3)
    let dk = 0;
    dark.style.webkitMaskImage = '';
    // v4: no blackout. A warm gold light blooms on the cut and eases away through the zoom into the catch card
    if (t >= T9 && t < G1) dk = eout(clamp((t - T9) / (6 * F), 0, 1));
    else if (t >= G1 && t < G1 + 10 * F) dk = 1 - eio((t - G1) / (10 * F));
    dark.style.opacity = dk;

    // ---- close-up big line (it flies past camera with the scene when the zoom leaves the close-up)
    const lay = cur.layout;
    const exitCU = st.b && st.a.layout === 'closeup' && st.b.layout !== 'closeup';
    const ea0 = exitCU ? eio(clamp(st.p / 0.75, 0, 1)) : 0;
    const outA8 = !st.b && cur.id === 'A8c' && t < cur.t0 + 4 * F;
    const bs = exitCU ? st.a : (lay === 'closeup' ? cur : (outA8 ? SH.A8b : null));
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
      big.style.transformOrigin = '540px 380px';
      const uo = outA8 ? (t - cur.t0) / (4 * F) : 0;
      big.style.transform = exitCU ? `scale(${1 + 0.9 * ea0})` : (outA8 ? `translateY(${-24 * uo}px)` : '');
      big.style.opacity = exitCU ? String(1 - ea0) : (outA8 ? String(1 - uo) : '');
      big.style.filter = exitCU ? `blur(${12 * ea0}px)` : '';
    }

    // ---- the viewer's question bubble
    const bv = t >= tl.bubble.t0 && t < tl.bubble.t1;
    bubble.style.display = bv ? 'block' : 'none';
    if (bv) { const u = (t - tl.bubble.t0) / 0.45; bubble.style.transform = `scale(${0.6 + 0.4 * spring(u)}) rotate(${(1 - spring(u)) * -4}deg)`; bubble.style.opacity = clamp(u * 4, 0, 1); }
    titles(t, bv);

    // ---- camera and parallax
    const cam = camera(t);
    world.style.transformOrigin = `${cam.ox}px ${cam.oy}px`;
    world.style.transform = `translate(${cam.x}px, ${cam.y}px) rotate(${cam.rot}deg) scale(${cam.s})`;
    grid.style.transform = `translate(${-cam.x * 0.55}px, ${-cam.y * 0.55}px) scale(${1 / (1 + (cam.s - 1) * 0.6)})`;
    dark.style.transform = grid.style.transform;

    // ---- Alfred: one canvas, continuous framing, motion blur from his own speed
    const L = alfLayout(t), L0 = alfLayout(t - F);
    const p = pose(t);
    const par = 0.18;
    const eye = eyeOf(L), vel = Math.max(Math.abs(eye - eyeOf(L0)), Math.abs(L.z - L0.z) * 480);
    const mb = Math.min(12, vel * 0.08);
    mba.setAttribute('stdDeviation', `0 ${mb.toFixed(2)}`);
    canvas.style.filter = mb > 0.4 ? 'url(#mba)' : 'none';
    const sy = L.sq * (L.travel ? 1 + Math.min(0.04, vel / 2500) : 1);
    canvas.style.transformOrigin = `${L.cx}px ${eye}px`;
    canvas.style.transform = `translate(${cam.x * par + alfKick.dx}px, ${cam.y * par + alfKick.dy}px) rotate(${alfKick.rot}deg) scale(${2 - sy}, ${sy})`;
    let gl = 0;
    for (const h of hits) { const x = t - h; if (x >= 0 && x < 0.9) gl = Math.max(gl, Math.exp(-4 * x)); }
    gl *= 1 - lu;
    const cuK = clamp((L.z - 0.95) / 0.2, 0, 1), gz = L.z / 0.84;
    glow.style.opacity = String((0.32 + 0.5 * gl) * (1 - cuK) * (1 - dk));
    glow.style.width = `${800 * gz}px`; glow.style.height = `${760 * gz}px`;
    glow.style.left = `${L.cx - 400 * gz}px`; glow.style.top = `${L.cy - 420 * gz}px`;
    glow.style.transform = `translate(${cam.x * par}px, ${cam.y * par}px) scale(${1 + 0.12 * gl})`;
    const H = 960 * SS;
    alf.render(p, { zoom: L.z * (p.scale || 1), tx: 0, ty: 0, glow: 1 + 0.6 * gl, box: { w: H, h: H, ox: L.cx * SS - H / 2, oy: (1920 - L.cy) * SS - H / 2 } });

    // ---- captions: a chunk springs in whole and stays until the next; none after the keyword lands
    let ci = -1;
    for (let i = 0; i < tl.captions.length; i++) if (t >= tl.captions[i].t0 && t < tl.captions[i].t1) ci = i;
    const fNow = Math.round(t * FPS), loopCap = fNow >= N - 8;
    if (loopCap) ci = 0;
    if (ci !== lastCap) {
      cap.innerHTML = ci < 0 ? '' : tl.captions[ci].words.map((w) => `<span class="${w.hl ? 'hl' : ''}">${w.w}</span>`).join('');
      lastCap = ci;
    }
    const cc = loopCap ? '' : (lay === 'close' ? 'cl' : '');
    if (cc !== lastCapClass) { cap.className = 'caption ' + cc; lastCapClass = cc; }
    // hidden while Alfred moves through the band or fills the frame; back in over 4 frames
    let capK = 1;
    if (lay === 'closeup') capK = 0;
    for (const [h0, h1] of HIDE) { if (t >= h0 && t < h1) capK = 0; else if (t >= h1 && t < h1 + 4 * F) capK = Math.min(capK, (t - h1) / (4 * F)); }
    if (ci >= 0) {
      const u = loopCap || tl.captions[ci].t0 < 0.01 ? 1 : (t - tl.captions[ci].t0) / 0.3;   // the first chunk is already up on frame 0
      cap.style.transform = `scale(${0.9 + 0.1 * spring(u)})`;
      cap.style.opacity = loopCap ? clamp((fNow - (N - 9)) / 8, 0, 1) : clamp(u * 5, 0, 1) * capK;
      const hl = cap.querySelector('.hl');
      if (hl) hl.style.clipPath = `inset(0 ${(1 - expo(clamp(u * 3, 0, 1))) * 100}% 0 0 round 10px)`;
    }

    // ---- grain
    const f = Math.round(t * FPS);
    grainEl.style.backgroundImage = `url(${tiles[f % 4]})`;
    grainEl.style.backgroundPosition = `${(f * 73) % 256}px ${(f * 151) % 256}px`;
    return { shot: cur.id, caption: ci, transition: st.type, p: Math.round(st.p * 100) / 100, alf: { cy: Math.round(L.cy), z: +L.z.toFixed(3), mb: +mb.toFixed(1) } };
  }

  window.film = { ready: Promise.resolve(true), frame: frameAt, total: tl.total, fps: tl.fps, frames: tl.frames, renderer: alf.renderer, timeline: tl };
  window.__filmReady = true;
  return true;
}

window.filmReady = boot().catch((e) => { window.__filmError = String(e && e.stack || e); console.error(e); throw e; });
