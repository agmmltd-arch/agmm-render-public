// R01 v2 scenes (STYLE-GUIDE v2 section 5, MOTION-SPEC.md). Each scene: html(variant, shot) and update(root, t, ev, variant, te)
// where te is the time the scene starts entering (its transition start). Every visible state is a pure function of t.
// Facts only from FACT-SHEET.md. On-screen text: British English, no em-dashes. Cards arrive composed: every element is
// in place within 0.4 s of the entrance (staggered), and the spoken events only light, tick or grow what is already there.

const lock = (c, s, w = 2.4) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><rect x="4.5" y="10.5" width="15" height="10.5" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/></svg>`;
const star = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" d="M12 2.6l2.85 6.07 6.65.78-4.92 4.54 1.3 6.57L12 17.3l-5.88 3.26 1.3-6.57L2.5 9.45l6.65-.78z"/></svg>`;
const tickSvg = (c, s, w = 3.2) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
const mic = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/></svg>`;
const cursor = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" stroke="#ffffff" stroke-width="1.2" stroke-linejoin="round" d="M5 2.8l13.6 9.1-6.1 1.2 3.4 6.6-2.7 1.4-3.4-6.6-4.6 4.2z"/></svg>`;
const keys = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/></svg>`;
const apple = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12.5" rx="2"/><path d="M8.5 20.5h7M12 16.5v4"/></svg>`;

export const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
export const prog = (t, at, dur = 0.12) => (at == null ? 1 : clamp((t - at) / dur, 0, 1));
export const eout = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
export const eio = (x) => { x = clamp(x, 0, 1); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
export const expo = (x) => { x = clamp(x, 0, 1); return x === 0 ? 0 : x === 1 ? 1 : x < 0.5 ? Math.pow(2, 20 * x - 10) / 2 : (2 - Math.pow(2, -20 * x + 10)) / 2; };
// damped spring 0 -> 1 over u in [0, 1], about 8 percent overshoot near u = 0.35, settled by u = 1
export const spring = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : 1 - Math.exp(-7 * u) * Math.cos(9 * u));
const $ = (root, s) => root.querySelector(s);
const $$ = (root, s) => [...root.querySelectorAll(s)];

// staggered arrival of every .st element: rise 26 px, spring, 0.045 s apart, from the scene's entrance (te)
function arrive(root, t, te, { gap = 0.045, dur = 0.5, rise = 26, delay = 0.05 } = {}) {
  $$(root, '.st').forEach((el, i) => {
    const u = (t - te - delay - i * gap) / dur;
    const k = spring(u);
    el.style.opacity = clamp(u * 3, 0, 1);
    el.style.transform = `translate3d(0, ${(1 - k) * rise}px, 0)`;
  });
}
// a pop on an event: scale from (1 + amt) with a spring, opacity from `from`
function pop(el, t, at, { dur = 0.42, amt = 0.35, from = 0 } = {}) {
  if (!el) return;
  const u = (t - at) / dur;
  el.style.opacity = t < at ? from : 1;
  el.style.transform = `scale(${t < at ? 1 : 1 + amt * (1 - spring(u))})`;
}
// light sweep across a card: s in [0, 1] runs the band from left to right
export function sheen(root, t, ats, dur = 0.6) {
  const sh = $(root, '.sheen');
  if (!sh) return;
  let x = -1;
  for (const a of ats) if (a != null && t >= a && t < a + dur) x = eout((t - a) / dur);
  sh.style.opacity = x < 0 ? 0 : 1;
  sh.style.backgroundPosition = `${-60 + x * 220}% 0`;
}
const SRC_GH = 'github.com/walidboulanouar/freefall';
const SHEEN = '<div class="sheen"></div>';

// ================================================================= footage scenes (A1 Skydive, A2 / A5 Freefall)
const foot = {
  css: `
.fwin { position: absolute; left: 40px; top: 380px; width: 1000px; height: 500px; padding: 10px; border-radius: 36px;
  background: linear-gradient(165deg, rgba(255,255,255,0.96) 0%, rgba(236,233,225,0.92) 55%, rgba(250,249,245,0.96) 100%);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,0.95), inset 0 -1px 0 rgba(19,37,46,0.06), 0 1px 2px rgba(19,37,46,0.10),
    0 18px 36px -12px rgba(19,37,46,0.28), 0 60px 110px -30px rgba(19,37,46,0.38); transform-origin: 50% 50%; }
.fwin .fv { position: relative; width: 980px; height: 480px; border-radius: 27px; overflow: hidden; background: #0e1a20; }
.fwin .fimg { position: absolute; left: 0; top: 0; width: 1440px; height: 960px; display: block; }
.fwin .fdim { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 50%, rgba(19,37,46,0.25), rgba(19,37,46,0.62)); opacity: 0; }
.fwin .fv::after { content: ""; position: absolute; inset: 0; border-radius: 27px; box-shadow: inset 0 0 0 1px rgba(19,37,46,0.10), inset 0 30px 60px -40px rgba(255,255,255,0.35); pointer-events: none; }
.credit { position: absolute; left: 16px; bottom: -46px; padding: 6px 16px 7px; border-radius: 999px; background: rgba(19,37,46,0.80);
  font-family: "JetBrains Mono", monospace; font-size: 26px; letter-spacing: 0.01em; color: rgba(255,255,255,0.95); white-space: nowrap; }
.gchip { position: absolute; display: inline-flex; align-items: center; gap: 12px; padding: 12px 22px 13px 16px; border-radius: 999px;
  background: linear-gradient(180deg, rgba(255,255,255,0.97), rgba(246,244,238,0.95)); color: var(--ink); white-space: nowrap;
  box-shadow: inset 0 0 0 1px rgba(255,255,255,1), 0 0 0 1px rgba(19,37,46,0.08), 0 10px 26px -8px rgba(19,37,46,0.35);
  font-weight: 800; font-size: 34px; letter-spacing: -0.02em; transform-origin: 30% 50%; }
.gchip .cdot { width: 44px; height: 44px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: var(--cyan-soft); }
.gchip.on .cdot { background: var(--cyan); }
.gchip.rust .cdot { background: var(--rust-tint); }
.chiprow { position: absolute; left: 72px; top: 352px; z-index: 2; display: flex; gap: 14px; }
.chiprow .gchip { position: relative; }
.lockb { position: absolute; left: 50%; top: 50%; width: 0; height: 0; }
.lockb .lk { position: absolute; left: -330px; top: -72px; width: 660px; height: 144px; display: flex; align-items: center; justify-content: center; gap: 22px;
  border-radius: 999px; background: linear-gradient(180deg, rgba(25,36,42,0.94), rgba(14,22,27,0.94)); color: #fbfaf6;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.22), inset 0 0 0 1.5px rgba(168,68,42,0.9), 0 30px 70px -10px rgba(0,0,0,0.55);
  font-weight: 900; font-size: 60px; letter-spacing: -0.02em; white-space: nowrap; }
.lockb .lk .lc { width: 86px; height: 86px; border-radius: 50%; background: var(--rust); display: flex; align-items: center; justify-content: center; }
.lockb .ring { position: absolute; left: -100px; top: -100px; width: 200px; height: 200px; border-radius: 50%; border: 5px solid rgba(214,110,80,0.95); opacity: 0; }
.fquote { position: absolute; left: 34px; right: 34px; bottom: 34px; text-align: center; font-weight: 600; font-size: 30px; line-height: 1.3; color: rgba(255,255,255,0.94); }
.fquote i { font-style: normal; font-weight: 800; color: #fff; }
.headline { position: absolute; left: 75px; top: 276px; width: 930px; }
.headline .l1 { font-weight: 800; font-size: 70px; line-height: 1.04; letter-spacing: -0.03em; white-space: nowrap; }
.headline .l1 span { display: inline-block; }
.headline .l2 { display: inline-block; margin-top: 10px; padding: 0 24px 6px 20px; background: var(--cyan); color: var(--ink); white-space: nowrap; border-radius: 6px;
  font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; font-size: 60px; line-height: 1.14; letter-spacing: -0.01em; }`,
  html(v, shot) {
    if (shot.card === 'skydive') return `
  <div class="headline"><div class="l1">${'UK Pro: no Skydive yet'.split(' ').map((w) => `<span>${w}</span>`).join(' ')}</div></div>
  <div class="fwin"><div class="fv"><img class="fimg" alt=""><div class="fdim"></div>
    <div class="gchip c1" style="left:22px;top:22px"><span class="cdot">${apple('#13252e', 26)}</span>Skydive in ChatGPT for Mac</div>
    <div class="gchip c2 rust" style="right:22px;top:22px;padding-left:22px">Pro plan</div>
    <div class="fquote">“We’re working to bring it to Pro users in these areas.” <i>OpenAI</i></div>
    <div class="lockb"><div class="ring"></div><div class="lk"><span class="lc">${lock('#fbfaf6', 52, 2.6)}</span>Pro: UK not yet</div></div>
  </div><div class="credit">${shot.credit}</div></div>`;
    const chips = v === 'found'
      ? `<div class="gchip st k1"><span class="cdot">${tickSvg('#13252e', 28, 3.4)}</span>Open source</div><div class="gchip st k2"><span class="cdot">${tickSvg('#13252e', 28, 3.4)}</span>MIT licence</div>`
      : `<div class="gchip k1"><span class="cdot">${mic('#13252e', 28)}</span>You talk</div><div class="gchip k2"><span class="cdot">${cursor('#13252e', 26)}</span>It clicks</div><div class="gchip k3"><span class="cdot">${keys('#13252e', 28)}</span>It types</div>`;
    return `
  <div class="fwin"><div class="fv"><img class="fimg" alt="">
    ${v === 'drive' ? '<div class="gchip k4" style="left:22px;bottom:18px;font-size:28px;padding:8px 18px 9px 12px"><span class="cdot" style="width:36px;height:36px">' + apple('#13252e', 22) + '</span>macOS</div>' : ''}
  </div><div class="credit">${shot.credit}</div></div>
  <div class="chiprow">${chips}</div>`;
  },
  update(r, t, ev, v, te, shot) {
    const win = $(r, '.fwin');
    if (shot.card === 'skydive') {
      // v3: the headline is fully composed on frame 0 (the scroll-stopper); a cyan underline sweeps under "Skydive"
      const H = $(r, '.headline'), W = $$(H, '.l1 span');
      W.forEach((el) => { el.style.opacity = 1; el.style.transform = 'none'; el.style.filter = 'none'; });
      W[3].style.backgroundImage = 'linear-gradient(var(--cyan), var(--cyan))'; W[3].style.backgroundRepeat = 'no-repeat';
      W[3].style.backgroundPosition = '0 92%'; W[3].style.backgroundSize = `${expo(prog(t, 0.15, 0.5)) * 100}% 10px`;
      // window settles from a tilt while the footage already plays
      const s = eout(prog(t, 0, 1.1));
      win.dataset.tilt = String(5.5 - 4 * s); win.dataset.sc = String(0.965 + 0.035 * s);
      // the in-window cut (typing -> listening) punches in
      const img = $(r, '.fimg'), pu = (t - ev.sw) / 0.3;
      img.style.transform = `scale(${t >= ev.sw ? 1 + 0.07 * (1 - eout(pu)) : 1})`;
      pop($(r, '.c1'), t, 0.12, { amt: 0.25 });
      pop($(r, '.c2'), t, ev.pro, { amt: 0.45 });
      // the UK lock: footage drains, badge slams in with a shock ring, OpenAI's own line under it
      const d = eout(prog(t, ev.stamp - 0.02, 0.3));
      img.style.filter = `grayscale(${d}) brightness(${1 - 0.28 * d}) contrast(${1 - 0.1 * d})`;
      $(r, '.fdim').style.opacity = d;
      const lk = $(r, '.lk'), u = (t - ev.stamp) / 0.42;
      lk.style.opacity = t < ev.stamp ? 0 : 1;
      lk.style.transform = `scale(${t < ev.stamp ? 1 : 1 + 0.9 * (1 - spring(u))}) rotate(${t < ev.stamp ? 0 : -2.5 * (1 - spring(u))}deg)`;
      const ring = $(r, '.ring'), ru = prog(t, ev.stamp, 0.55);
      ring.style.opacity = t < ev.stamp ? 0 : (1 - ru) * 0.9;
      ring.style.transform = `scale(${0.6 + 5.4 * eout(ru)})`;
      ring.style.borderWidth = `${5 * (1 - ru) + 1}px`;
      const q = $(r, '.fquote'), qu = (t - ev.quote) / 0.4;
      q.style.opacity = clamp(qu * 2.5, 0, 1); q.style.transform = `translateY(${(1 - spring(qu)) * 18}px)`;
      return;
    }
    arrive(r, t, te + 0.05);
    const s = eout(prog(t, te, 0.7));
    win.dataset.tilt = String(4 - 2.5 * s); win.dataset.sc = '1';
    if (v === 'found') {
      $(r, '.k1').classList.toggle('on', t >= ev.chip); $(r, '.k2').classList.toggle('on', t >= ev.tick);
      const k2 = $(r, '.k2 .cdot'); k2.style.transform = `scale(${t < ev.tick ? 1 : 1 + 0.5 * (1 - spring((t - ev.tick) / 0.4))})`;
    } else {
      [['k1', ev.talk], ['k2', ev.click], ['k3', ev.type]].forEach(([c, at]) => { pop($(r, '.' + c), t, at, { amt: 0.4 }); $(r, '.' + c).classList.toggle('on', t >= at); });
      pop($(r, '.k4'), t, ev.mac, { amt: 0.4 });
    }
  },
};

// ================================================================= repo card: head, licence, count (rows 2, 3, 4, 19)
const DIG = 'h:0123456789';
function odometer(n) { // n digits with one comma after the second
  const col = (k) => `<span class="od-c" data-k="${k}"><span class="od-s">${[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0].map((d) => `<i>${d}</i>`).join('')}</span></span>`;
  return `${col(4)}${col(3)}<span class="od-comma">,</span>${col(2)}${col(1)}${col(0)}<span class="od-plus">+</span>`;
}
const repo = {
  css: `
.card { position: absolute; left: 75px; top: 365px; width: 930px; height: 540px; color: var(--ink); padding: 42px 48px 0 48px; border-radius: 30px;
  background: linear-gradient(180deg, #fefdfb 0%, #f9f7f2 100%);
  box-shadow: inset 0 1px 0 rgba(255,255,255,1), inset 0 0 0 1px rgba(19,37,46,0.07), 0 1px 2px rgba(19,37,46,0.07),
    0 12px 28px -8px rgba(19,37,46,0.14), 0 50px 100px -30px rgba(19,37,46,0.26); transform-origin: 50% 50%; }
.card .clip { position: absolute; inset: 0; border-radius: 30px; overflow: hidden; pointer-events: none; }
.sheen { position: absolute; inset: 0; border-radius: 30px; opacity: 0; pointer-events: none; mix-blend-mode: soft-light;
  background: linear-gradient(105deg, rgba(255,255,255,0) 38%, rgba(255,255,255,0.95) 50%, rgba(255,255,255,0) 62%) no-repeat; background-size: 60% 100%; }
.kicker { font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 27px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-2); display: flex; align-items: center; gap: 14px; white-space: nowrap; }
.kicker .dot { width: 12px; height: 12px; border-radius: 50%; background: var(--cyan); box-shadow: 0 0 0 5px rgba(1,176,207,0.16); }
.kicker .dot.gold { background: var(--gold); box-shadow: 0 0 0 5px rgba(128,100,46,0.16); }
.source { position: absolute; left: 48px; right: 70px; bottom: 30px; padding-top: 18px; border-top: 1.5px solid var(--hair);
  font-family: "JetBrains Mono", monospace; font-size: 26px; color: var(--ink-2); letter-spacing: -0.01em; white-space: nowrap; }
.tag { font-family: "JetBrains Mono", monospace; font-size: 26px; padding: 8px 15px; border: 1.5px solid #cfc9bc; border-radius: 8px; color: var(--ink-2); letter-spacing: 0.02em; text-transform: none; background: rgba(255,255,255,0.6); }
.tag.ink { border-color: var(--ink); color: var(--ink); font-weight: 700; }
.ico { display: inline-block; vertical-align: middle; flex: none; }
.repo .rp-slug { margin-top: 30px; font-family: "JetBrains Mono", monospace; font-size: 50px; letter-spacing: -0.03em; white-space: nowrap; }
.repo .rp-slug .own { color: var(--ink-2); }
.repo .rp-slug .nm { font-weight: 700; color: var(--ink); background: linear-gradient(var(--cyan-soft), var(--cyan-soft)) no-repeat 0 100% / 0% 16px; }
.repo .rp-desc { margin-top: 16px; font-weight: 500; font-size: 34px; color: var(--ink-2); white-space: nowrap; }
.repo .rp-tags { margin-top: 46px; display: flex; gap: 16px; }
.repo .rp-tags .tag { font-size: 28px; padding: 10px 18px; }
.repo .lic { margin-left: auto; }
.repo .rp-big { position: absolute; left: 48px; top: 205px; }
.repo .rp-badge { display: inline-flex; align-items: center; gap: 22px; padding: 22px 40px 26px 30px; border-radius: 22px; background: var(--ink); color: #fbfaf6;
  font-weight: 900; font-size: 104px; letter-spacing: -0.04em; line-height: 1; transform-origin: 20% 50%; box-shadow: 0 20px 40px -14px rgba(19,37,46,0.5); }
.repo .rp-badge .bt { width: 86px; height: 86px; border-radius: 50%; background: var(--cyan); display: flex; align-items: center; justify-content: center; }
.repo .rp-copy { position: absolute; left: 48px; top: 392px; font-family: "JetBrains Mono", monospace; font-size: 26px; color: var(--ink-2); white-space: nowrap; }
.repo .rp-count { position: absolute; left: 48px; top: 196px; }
.repo .rp-num { display: flex; align-items: center; gap: 18px; font-weight: 900; font-size: 160px; letter-spacing: -0.05em; line-height: 1; white-space: nowrap; }
.repo .rp-num .ico { margin-top: 6px; }
.repo .od { display: inline-flex; align-items: flex-start; height: 160px; overflow: hidden; font-feature-settings: "tnum" 1; padding-right: 4px; }
.repo .od-c { display: inline-block; width: 0.6em; height: 160px; overflow: hidden; position: relative; }
.repo .od-s { position: absolute; left: 0; top: 0; display: flex; flex-direction: column; }
.repo .od-s i { font-style: normal; height: 160px; line-height: 160px; display: block; text-align: center; width: 0.6em; }
.repo .od-comma { display: inline-block; height: 160px; line-height: 160px; margin: 0 -0.02em; }
.repo .od-plus { display: inline-block; height: 160px; line-height: 160px; color: var(--cyan); margin-left: 0.02em; transform-origin: 30% 60%; }
.repo .rp-mark { margin: 10px 0 0 116px; width: 600px; height: 10px; background: var(--cyan); border-radius: 5px; transform-origin: 0 50%; }
.repo .rp-lbl { margin: 16px 0 0 116px; font-weight: 600; font-size: 34px; color: var(--ink-2); white-space: nowrap; }
.burst { position: absolute; left: 0; top: 0; width: 0; height: 0; }
.burst b { position: absolute; left: -14px; top: -14px; width: 28px; height: 28px; opacity: 0; }
.burst b svg { width: 28px; height: 28px; display: block; }`,
  html: (v) => {
    const head = `<div class="kicker st"><span class="dot"></span>GitHub repository${v === 'licence' ? '' : '<span class="tag ink lic">MIT licence</span>'}</div>`;
    if (v === 'head') return `
  <div class="card repo"><div class="clip">${SHEEN}</div>${head}
    <div class="rp-slug st"><span class="own">walidboulanouar /</span> <span class="nm">freefall</span></div>
    <div class="rp-desc st">Open-source voice and screen agent for Mac</div>
    <div class="rp-tags st"><span class="tag t1">Open source</span><span class="tag t2">Created 15 Dec 2026</span></div>
    <div class="source st">${SRC_GH}</div>
  </div>`;
    if (v === 'licence') return `
  <div class="card repo"><div class="clip">${SHEEN}</div>${head}
    <div class="rp-slug st" style="font-size:40px"><span class="own">walidboulanouar /</span> <span class="nm" style="background-size:100% 12px">freefall</span></div>
    <div class="rp-big"><div class="rp-badge"><span class="bt">${tickSvg('#13252e', 56, 3.4)}</span>MIT licence</div></div>
    <div class="rp-copy st">Copyright (c) 2026 Freefall contributors</div>
    <div class="source st">${SRC_GH} · LICENSE</div>
  </div>`;
    return `
  <div class="card repo"><div class="clip">${SHEEN}</div>${head}
    <div class="rp-slug st" style="font-size:40px;margin-top:24px"><span class="own">walidboulanouar /</span> <span class="nm" style="background-size:100% 12px">freefall</span></div>
    <div class="rp-count">
      <div class="rp-num st">${star('#01b0cf', 96)}<span class="od">${odometer()}</span></div>
      <div class="rp-mark"></div>
      <div class="rp-lbl st">stars in its first 3½ days</div>
    </div>
    <div class="burst" style="left:150px;top:274px">${Array.from({ length: 9 }, () => `<b>${star('#01b0cf', 28)}</b>`).join('')}</div>
    <div class="source st">${SRC_GH} · checked 18 Dec</div>
  </div>`;
  },
  update(r, t, ev, v, te) {
    arrive(r, t, te);
    if (v === 'head') {
      $(r, '.nm').style.backgroundSize = `${expo(prog(t, ev.sweep, 0.4)) * 100}% 16px`;
      sheen(r, t, [te + 0.25, ev.sweep]);
    } else if (v === 'licence') {
      const b = $(r, '.rp-badge'), u = (t - Math.max(ev.badge, te + 0.06)) / 0.5;
      b.style.opacity = clamp(u * 4, 0, 1);
      b.style.transform = `scale(${1 + 0.45 * (1 - spring(u))})`;
      $(r, '.source').style.color = t >= ev.src ? 'var(--ink)' : '';
      sheen(r, t, [ev.badge + 0.15]);
    } else {
      // odometer: every column rolls to its digit of 28000, the ones fastest; lands on count1
      // v3: a mechanical odometer on a monotonic count. val rises 0 -> 28,000 (expo-out, exactly 28,000 at count1); the ones
      // column follows val, and each higher column only turns while the column below carries from 9 to 0, so every frame
      // reads as a valid count at or under 28,000 (v2 let the ten-thousands column drift to "3"). Blur follows column speed.
      const c0 = ev.count0, c1 = Math.max(ev.count0 + 0.2, ev.count1);
      const valAt = (tt) => { const u = clamp((tt - c0) / (c1 - c0), 0, 1); return u >= 1 ? 28000 : 28000 * (1 - Math.pow(2, -10 * u)) / (1 - Math.pow(2, -10)); };
      const colAt = (k, v) => {
        if (k === 0) return v;
        // a real odometer: a higher column turns only during the last unit (x...9 -> x+1...0), together with the ones
        const P = Math.pow(10, k), c = clamp(v - (Math.floor(v / P) * P + P - 1), 0, 1);
        return Math.floor(v / P) + c;
      };
      const v1 = valAt(t), v0 = valAt(t - 1 / 30);
      $$(r, '.od-c').forEach((c) => {
        const k = Number(c.dataset.k);
        const x = colAt(k, v1), sp = Math.min(10, Math.abs(x - colAt(k, v0))) * 160;   // px per frame (capped at one turn)
        const xm = ((x % 10) + 10) % 10;
        c.firstChild.style.transform = `translateY(${-xm * 160}px)`;
        const bl = Math.min(10, 0.9 * sp / 16);
        c.firstChild.style.filter = bl > 0.4 ? `blur(${bl.toFixed(2)}px)` : 'none';
      });
      const plus = $(r, '.od-plus'), pu = (t - ev.count1) / 0.45;
      plus.style.opacity = t < ev.count1 ? 0 : 1;
      plus.style.transform = `scale(${t < ev.count1 ? 0.3 : 1 + 0.6 * (1 - spring(pu))})`;
      const m = $(r, '.rp-mark');
      m.style.transform = `scaleX(${t < ev.count1 ? 0 : expo(prog(t, ev.count1, 0.45))})`;
      // star burst on the landing
      $$(r, '.burst b').forEach((b, i) => {
        const a = (i / 9) * Math.PI * 2 + 0.3, u2 = prog(t, ev.count1, 0.8), d = 60 + 230 * eout(u2) * (0.75 + 0.25 * ((i * 7) % 3));
        b.style.opacity = t < ev.count1 ? 0 : (1 - u2) * (u2 < 0.08 ? u2 / 0.08 : 1);
        b.style.transform = `translate(${Math.cos(a) * d}px, ${Math.sin(a) * d * 0.7}px) scale(${1 - 0.5 * u2}) rotate(${u2 * 90}deg)`;
      });
      sheen(r, t, [ev.count1 + 0.05]);
    }
  },
};

// ================================================================= the 3½ days (rows 4, 19)
const days = {
  css: `
.days .dy-stars { margin-top: 20px; display: flex; align-items: center; gap: 16px; font-weight: 900; font-size: 64px; letter-spacing: -0.04em; font-feature-settings: "tnum" 1; }
.days .dy-stars small { font-size: 40px; font-weight: 700; color: var(--ink-2); letter-spacing: -0.02em; }
.days .dy-big { margin-top: 10px; font-weight: 900; font-size: 150px; letter-spacing: -0.05em; line-height: 1; white-space: nowrap; }
.days .dy-strip { position: absolute; left: 48px; right: 48px; top: 328px; display: flex; gap: 14px; }
.days .dy-day { flex: 1; height: 96px; border-radius: 14px; position: relative; overflow: hidden; background: #f1eee6; box-shadow: inset 0 0 0 1.5px #ddd7ca; }
.days .dy-fill { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: linear-gradient(180deg, #19c1de, #01a6c3); }
.days .dy-lbl { position: absolute; left: 16px; bottom: 12px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 24px; color: var(--ink); }`,
  html: () => `
  <div class="card days"><div class="clip">${SHEEN}</div>
    <div class="kicker st"><span class="dot"></span>GitHub repository</div>
    <div class="dy-stars st">${star('#01b0cf', 58)}<span>28,000+</span><small>stars</small></div>
    <div class="dy-big st">in 3½ days</div>
    <div class="dy-strip st">${['15 Dec', '16 Dec', '17 Dec', '18 Dec'].map((d) => `<div class="dy-day"><div class="dy-fill"></div><div class="dy-lbl">${d}</div></div>`).join('')}</div>
    <div class="source st">created 15 Dec 00:03 UTC · checked 18 Dec 12:30 UTC</div>
  </div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, te);
    const p = eio(clamp((t - ev.fill0) / Math.max(0.1, ev.fill1 - ev.fill0), 0, 1)) * 3.5;
    $$(r, '.dy-fill').forEach((el, i) => { el.style.width = `${clamp(p - i, 0, 1) * 100}%`; });
    sheen(r, t, [ev.fill1]);
  },
};

// ================================================================= It asks first (row 15; README safety claims)
const ticks = {
  css: `
.ticks .tk-head { position: absolute; left: 48px; top: 90px; font-weight: 700; font-size: 40px; color: var(--ink-2); white-space: nowrap; }
.ticks .tk-row { position: absolute; left: 48px; display: flex; align-items: center; gap: 30px; font-weight: 800; font-size: 80px; letter-spacing: -0.035em; color: #8d9a9f; white-space: nowrap; }
.ticks .tk-row.on { color: var(--ink); }
.ticks .tk-box { width: 80px; height: 80px; border-radius: 20px; display: flex; align-items: center; justify-content: center; background: #ffffff; box-shadow: inset 0 0 0 3px #d6d0c4, 0 2px 4px rgba(19,37,46,0.06); }
.ticks .tk-row.on .tk-box { background: var(--cyan); box-shadow: 0 10px 22px -8px rgba(1,176,207,0.7); }
.ticks .r1 { top: 156px; } .ticks .r2 { top: 258px; } .ticks .r3 { top: 360px; }`,
  html: () => `
  <div class="card ticks"><div class="clip">${SHEEN}</div><div class="kicker st"><span class="dot"></span>README · safety</div>
    <div class="tk-head st">It asks before it</div>
    ${['sends', 'deletes', 'pays'].map((w, i) => `<div class="tk-row st r${i + 1}"><span class="tk-box">${tickSvg('#13252e', 58, 3.6)}</span><span>${w}</span></div>`).join('')}
    <div class="source st">${SRC_GH} · README</div></div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, te);
    [1, 2, 3].forEach((i) => {
      const row = $(r, '.r' + i), at = ev['t' + i];
      row.classList.toggle('on', t >= at);
      const svg = row.querySelector('svg'); svg.style.opacity = t >= at ? 1 : 0;
      svg.style.strokeDasharray = '24'; svg.style.strokeDashoffset = String(24 * (1 - eout(prog(t, at, 0.18))));
      const b = row.querySelector('.tk-box'); b.style.transform = `scale(${t >= at ? 1 + 0.35 * (1 - spring((t - at) / 0.4)) : 1})`;
    });
    sheen(r, t, [te + 0.3, ev.t3 + 0.05]);
  },
};

// ================================================================= models (row 8, the maker's list)
const works = {
  css: `
.works .wk-lbl { position: absolute; left: 48px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 26px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--ink-2); }
.works .wk-chips { position: absolute; left: 48px; right: 40px; display: flex; flex-wrap: wrap; gap: 16px; }
.works .chip { display: inline-flex; align-items: center; padding: 15px 28px 17px; border-radius: 999px; font-weight: 800; font-size: 48px; letter-spacing: -0.03em; line-height: 1;
  background: #ffffff; white-space: nowrap; color: #84939a; box-shadow: inset 0 0 0 2.5px #d2cbbd; }
.works .chip.on { color: var(--ink); box-shadow: inset 0 0 0 2.5px var(--ink), 0 10px 20px -10px rgba(19,37,46,0.4); }
.works .chip.loc.on { background: var(--cyan-soft); box-shadow: inset 0 0 0 2.5px var(--cyan), 0 12px 24px -10px rgba(1,176,207,0.6); }
.works.v-local .hosted .chip { font-size: 34px; padding: 10px 20px 12px; }
.works.v-local .chip.loc { font-size: 76px; padding: 22px 40px 26px; }`,
  html: (v) => `
  <div class="card works ${v === 'local' ? 'v-local' : ''}"><div class="clip">${SHEEN}</div>
    <div class="kicker st"><span class="dot"></span>README · models</div>
    <div class="wk-lbl st" style="top:${v === 'local' ? 96 : 96}px">Hosted</div>
    <div class="wk-chips hosted st" style="top:${v === 'local' ? 140 : 138}px">${['OpenAI', 'Anthropic', 'Gemini', 'OpenRouter'].map((n, i) => `<span class="chip c${i + 1}">${n}</span>`).join('')}</div>
    <div class="wk-lbl st" style="top:${v === 'local' ? 236 : 326}px">Local</div>
    <div class="wk-chips st" style="top:${v === 'local' ? 280 : 366}px">${['Ollama', 'LM Studio'].map((n, i) => `<span class="chip loc l${i + 1}">${n}</span>`).join('')}</div>
    <div class="source st">${SRC_GH} · README</div>
  </div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, te);
    if (v === 'local') {
      [1, 2, 3, 4].forEach((i) => $(r, '.c' + i).classList.add('on'));
      [1, 2].forEach((i) => { const el = $(r, '.l' + i), at = ev['l' + i]; el.classList.toggle('on', t >= at); el.style.transform = `scale(${t >= at ? 1 + 0.18 * (1 - spring((t - at) / 0.45)) : 0.96})`; });
      sheen(r, t, [ev.l2 + 0.1]);
    } else {
      [1, 2, 3, 4].forEach((i) => { const el = $(r, '.c' + i), at = ev['c' + i]; el.classList.toggle('on', t >= at); el.style.transform = `scale(${t >= at ? 1 + 0.2 * (1 - spring((t - at) / 0.4)) : 1})`; });
      sheen(r, t, [te + 0.3]);
    }
  },
};

// ================================================================= price (row 1, with its rider)
const quote = {
  css: `
.quote .qt-row { position: absolute; left: 48px; right: 48px; top: 110px; display: flex; gap: 34px; }
.quote .qt-k { padding-top: 22px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 30px; color: var(--ink-2); text-transform: uppercase; letter-spacing: 0.06em; }
.quote .qt-v { font-weight: 900; font-size: 92px; letter-spacing: -0.045em; line-height: 1.08; }
.quote .qt-v i { font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; color: var(--ink-2); }
.quote .qt-v .hlw { background: linear-gradient(var(--cyan-soft), var(--cyan-soft)) no-repeat 0 82% / 0% 34%; }`,
  html: () => `
  <div class="card quote"><div class="clip">${SHEEN}</div>
    <div class="kicker st"><span class="dot"></span>README · Freefall compared</div>
    <div class="qt-row st"><div class="qt-k">Price</div><div class="qt-v"><i>“</i><span class="hlw h1">Free</span>, <span class="hlw h2">you pay your model usage</span><i>”</i></div></div>
    <div class="source st">${SRC_GH} · README</div>
  </div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, v === 'pay' ? te - 2 : te);  // the punch back in lands on a composed card
    $(r, '.h1').style.backgroundSize = `${v === 'pay' ? 100 : expo(prog(t, ev.free, 0.35)) * 100}% 34%`;
    $(r, '.h2').style.backgroundSize = `${v === 'pay' ? expo(prog(t, ev.pay, 0.6)) * 100 : 0}% 34%`;
    sheen(r, t, [ev.free, ev.pay]);
  },
};

// ================================================================= the catch (rows 13, 22, 21): all three on arrival, the current one grows
const CATCH = ['Apple silicon Mac, macOS 14 or later', 'It streams your screen to the model you pick', 'Unsigned, so macOS blocks the first open'];
const catchCard = {
  css: `
.catch { box-shadow: inset 0 1px 0 rgba(255,255,255,1), inset 0 0 0 1.5px #e6d7b2, 0 1px 2px rgba(19,37,46,0.07), 0 12px 28px -8px rgba(128,100,46,0.18), 0 50px 100px -30px rgba(19,37,46,0.26); }
.catch .ct-row { position: absolute; left: 48px; right: 44px; display: flex; gap: 22px; align-items: flex-start; transform-origin: 0 50%; }
.catch .ct-n { flex: none; width: 56px; height: 56px; border-radius: 50%; background: var(--gold-tint); color: var(--gold); display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 30px; margin-top: 0; }
.catch .ct-t { font-weight: 800; font-size: 38px; line-height: 1.14; color: #8a979b; letter-spacing: -0.025em; }
.catch .ct-row.cur .ct-t { color: var(--ink); }
.catch .ct-row.cur .ct-n { background: var(--gold); color: #fbfaf6; box-shadow: 0 8px 18px -6px rgba(128,100,46,0.7); }
.catch .ct-row.done .ct-t { color: var(--ink-2); }
.catch .ct-ul { height: 7px; background: linear-gradient(90deg, #a07c34, #c9a24e); margin-top: 10px; transform-origin: 0 50%; border-radius: 4px; transform: scaleX(0); }
.catch .r1 { top: 96px; } .catch .r2 { top: 212px; } .catch .r3 { top: 328px; }`,
  html: (v) => `
  <div class="card catch"><div class="clip">${SHEEN}</div>
    <div class="kicker st" style="color:var(--gold)"><span class="dot gold"></span>The catch</div>
    ${CATCH.map((txt, i) => `<div class="ct-row st r${i + 1}"><span class="ct-n">${i + 1}</span><div><div class="ct-t">${txt}</div><div class="ct-ul"></div></div></div>`).join('')}
    <div class="source st">${SRC_GH} · README</div>
  </div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, te, { gap: 0.06 });
    const k = Number(v);
    [1, 2, 3].forEach((i) => {
      const row = $(r, '.r' + i);
      row.classList.toggle('cur', i === k); row.classList.toggle('done', i < k);
      const at = ev['r' + k];
      let s = 1;
      if (i === k) s = 1.035 + 0.05 * (1 - spring((t - Math.max(at ?? te, te)) / 0.5));
      const base = row.style.transform || '';
      row.style.transform = base.replace(/ ?scale\([^)]*\)/g, '') + ` scale(${s})`;
      const ul = row.querySelector('.ct-ul');
      if (i < k) ul.style.transform = 'scaleX(1)';
      else if (i === k) ul.style.transform = `scaleX(${t < ev['u' + k] ? 0 : expo(prog(t, ev['u' + k], 0.5))})`;
      else ul.style.transform = 'scaleX(0)';
      ul.style.opacity = i < k ? 0.35 : 1;
    });
    sheen(r, t, [te + 0.25, ev['u' + k]]);
  },
};

// ================================================================= KeywordClose (style guide section 7): composer in shot from the start
const close = {
  css: `
.kc-comment { position: absolute; left: 0; right: 0; top: 996px; text-align: center; font-family: "Zodiak", Georgia, serif; font-style: italic; font-size: 76px; line-height: 1; color: var(--ink); }
.kc-word { position: absolute; left: 0; right: 0; top: 1124px; display: flex; justify-content: center; }
.kc-slab { position: relative; display: flex; align-items: center; padding: 22px 40px 26px; border-radius: 18px; background: linear-gradient(180deg, #1bc3e0, #01aecd);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.45), 0 24px 50px -16px rgba(1,150,178,0.75); transform-origin: 50% 50%; overflow: hidden; }
.kc-slab .sheen { border-radius: 18px; mix-blend-mode: normal; background: linear-gradient(105deg, rgba(255,255,255,0) 38%, rgba(255,255,255,0.55) 50%, rgba(255,255,255,0) 62%) no-repeat; background-size: 60% 100%; }
.kc-slab i { font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; font-size: 112px; color: var(--ink); line-height: 1; position: relative; top: 8px; }
.kc-slab b { display: inline-block; font-weight: 900; font-size: 110px; letter-spacing: -0.02em; line-height: 1; color: var(--ink); }
.kc-field { position: absolute; left: 140px; right: 140px; top: 1318px; height: 116px; display: flex; align-items: center; padding: 0 16px 0 38px;
  background: linear-gradient(180deg, #ffffff, #f8f6f1); border-radius: 58px; font-weight: 700; font-size: 44px; letter-spacing: 0.02em; white-space: nowrap;
  box-shadow: inset 0 0 0 1.5px #d8d2c5, 0 14px 30px -12px rgba(19,37,46,0.25); }
.kc-field.hot { box-shadow: inset 0 0 0 3px var(--cyan), 0 18px 40px -12px rgba(1,176,207,0.55); }
.kc-field .ph { color: var(--ink-4); font-weight: 500; letter-spacing: 0; }
.kc-field .caret { width: 4px; height: 54px; background: var(--cyan); margin-left: 6px; border-radius: 2px; }
.kc-field .send { margin-left: auto; width: 84px; height: 84px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: #ece8df; position: relative; }
.kc-field .send.on { background: var(--cyan); }
.kc-field .send .sr { position: absolute; inset: 0; border-radius: 50%; border: 4px solid var(--cyan); opacity: 0; }
.kc-spark { position: absolute; left: 540px; top: 1202px; width: 0; height: 0; }
.kc-spark b { position: absolute; left: -15px; top: -15px; width: 30px; height: 30px; opacity: 0; }
.kc-spark b svg { width: 30px; height: 30px; display: block; }`,
  html: () => `
  <div class="kc-comment">Comment</div>
  <div class="kc-word"><div class="kc-slab">${SHEEN}<i>“</i>${'FREEFALL'.split('').map((c) => `<b>${c}</b>`).join('')}<i>”</i></div></div>
  <div class="kc-spark">${Array.from({ length: 10 }, (_, i) => `<b>${star(i % 3 ? '#01b0cf' : '#c9a24e', 30)}</b>`).join('')}</div>
  <div class="kc-field st"><span class="ph">Add a comment…</span><span class="typed"></span><span class="caret"></span>
    <span class="send"><span class="sr"></span><svg width="46" height="46" viewBox="0 0 24 24" fill="none" stroke="#13252e" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg></span></div>`,
  update(r, t, ev, v, te) {
    arrive(r, t, te + 0.1, { rise: 40 });
    const on = t >= ev.kw;
    const cm = $(r, '.kc-comment'), cu = (t - ev.kw) / 0.45;
    cm.style.opacity = on ? clamp(cu * 3, 0, 1) : 0; cm.style.transform = `translateY(${(1 - spring(cu)) * 30}px)`;
    // v3: the slab is in shot from the recede (ghost letters), then each letter lands on the word, with a punch on kw
    const slab = $(r, '.kc-slab'), s0 = te + 0.45, su = (t - s0) / 0.5, ku = (t - ev.kw) / 0.4;
    slab.style.opacity = clamp(su * 3, 0, 1);
    slab.style.transform = `scale(${(0.7 + 0.3 * spring(su)) * (on ? 1 + 0.08 * (1 - spring(ku)) : 1)})`;
    $$(r, '.kc-slab b').forEach((b, i) => {
      const u = (t - ev.kw - 0.05 - i * 0.035) / 0.42;
      b.style.opacity = t < ev.kw ? 0.18 : 0.18 + 0.82 * clamp(u * 4, 0, 1);
      b.style.transform = t < ev.kw ? 'none' : `translateY(${(1 - spring(u)) * -70}px) rotate(${(1 - spring(u)) * (i % 2 ? 8 : -8)}deg)`;
    });
    $$(r, '.kc-slab i').forEach((q) => { q.style.opacity = t < ev.kw ? 0.18 : 0.18 + 0.82 * clamp((t - ev.kw - 0.25) / 0.15, 0, 1); });
    sheen(slab, t, [ev.kw + 0.4, ev.type1 + 0.3], 0.7);
    $$(r, '.kc-spark b').forEach((b, i) => {
      const a = (i / 10) * Math.PI * 2 + 0.2, u2 = prog(t, ev.kw + 0.12, 0.9), d = 120 + 300 * eout(u2) * (0.7 + 0.3 * ((i * 5) % 3) / 2);
      b.style.opacity = t < ev.kw + 0.12 ? 0 : (1 - u2);
      b.style.transform = `translate(${Math.cos(a) * d * 1.3}px, ${Math.sin(a) * d * 0.55}px) scale(${1.2 - 0.7 * u2}) rotate(${u2 * 120}deg)`;
    });
    const word = 'FREEFALL';
    const n = on ? Math.min(word.length, Math.floor((t - ev.kw) * 12) + 1) : 0;
    $(r, '.typed').textContent = word.slice(0, n);
    $(r, '.ph').style.display = n ? 'none' : '';
    $(r, '.caret').style.opacity = n ? 1 : (Math.floor(t * 2.4) % 2 ? 0.15 : 1);
    $(r, '.kc-field').classList.toggle('hot', on);
    const send = $(r, '.send'), sOn = t >= ev.type1;
    send.classList.toggle('on', sOn);
    send.style.transform = `scale(${sOn ? 1 + 0.3 * (1 - spring((t - ev.type1) / 0.45)) : 1})`;
    const sr = $(r, '.sr'), ru = prog(t, ev.type1, 0.6);
    sr.style.opacity = sOn ? 1 - ru : 0; sr.style.transform = `scale(${1 + 1.2 * eout(ru)})`;
  },
};

export const SCENES = { skydive: foot, freefall: foot, repo, days, ticks, works, quote, catch: catchCard, close };
export const SCENE_CSS = [foot, repo, days, ticks, works, quote, catchCard, close].map((c) => c.css).join('\n');
