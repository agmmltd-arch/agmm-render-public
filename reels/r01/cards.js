// R01 cards (STYLE-GUIDE v2 section 5). Each card: html(variant) and update(root, t, ev, variant). Every visible state is a
// pure function of t. Facts only from FACT-SHEET.md (rows noted per card). On-screen text: British English, no em-dashes.

const lock = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><rect x="4.5" y="10.5" width="15" height="10.5" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/></svg>`;
const star = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" d="M12 2.6l2.85 6.07 6.65.78-4.92 4.54 1.3 6.57L12 17.3l-5.88 3.26 1.3-6.57L2.5 9.45l6.65-.78z"/></svg>`;
const tickSvg = (c, s, w = 3.2) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
const mic = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/></svg>`;
const screen = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12.5" rx="2"/><path d="M8.5 20.5h7M12 16.5v4"/></svg>`;
const cursor = (c, s) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" stroke="#fbfaf6" stroke-width="1.2" stroke-linejoin="round" d="M5 2.8l13.6 9.1-6.1 1.2 3.4 6.6-2.7 1.4-3.4-6.6-4.6 4.2z"/></svg>`;

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
export const prog = (t, at, dur = 0.12) => (at == null ? 1 : clamp((t - at) / dur, 0, 1));
const eout = (x) => 1 - Math.pow(1 - x, 3);
const back = (x) => { const c = 1.7; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
const $ = (root, s) => root.querySelector(s);
function pop(el, t, at, { dur = 0.12, rise = 14, scale = 0, from = 0 } = {}) {   // hard-ish entrance: fade, small rise or scale
  if (!el) return;
  const p = prog(t, at, dur);
  el.style.opacity = t < at ? from : (from + (1 - from) * Math.min(1, p * 1.6));
  const k = eout(p);
  el.style.transform = `translateY(${(1 - k) * rise}px)` + (scale ? ` scale(${1 + scale * (1 - back(p))})` : '');
}
const SRC_GH = 'github.com/walidboulanouar/freefall';

// ---------------------------------------------------------------- 4 LockedAccess (rows 16; OpenAI page section 6)
const locked = {
  css: `
.locked .la-name { margin-top: 26px; display: flex; align-items: center; gap: 22px; font-weight: 800; font-size: 112px; letter-spacing: -0.04em; line-height: 0.95; }
.locked .la-sub { margin-top: 14px; font-weight: 500; font-size: 32px; color: var(--ink-2); white-space: nowrap; }
.locked .la-sub b { font-weight: 600; color: var(--ink-2); background: linear-gradient(var(--cyan), var(--cyan)) no-repeat 0 100% / 0% 5px; padding-bottom: 3px; }
.locked .la-pro { position: absolute; right: 46px; top: 32px; }
.locked .la-quote { position: absolute; left: 46px; top: 452px; font-weight: 500; font-size: 28px; line-height: 1.4; color: var(--ink-2); white-space: nowrap; }
.locked .la-quote i { font-style: normal; font-weight: 700; color: var(--ink); margin-left: 6px; }
.locked .la-stampw { position: absolute; left: 40px; top: 296px; transform-origin: 0 50%; }
.locked .la-stamp { transform: rotate(-3deg); transform-origin: 0 50%;
  display: flex; align-items: center; gap: 18px; padding: 16px 30px 18px 24px;
  border: 7px solid var(--rust); border-radius: 14px; color: var(--rust); background: var(--rust-tint);
  font-weight: 900; font-size: 64px; letter-spacing: -0.015em; text-transform: uppercase; line-height: 1; white-space: nowrap; }`,
  html: () => `
  <div class="card locked">
    <div class="kicker"><span class="dot rust"></span>OpenAI</div>
    <span class="tag ink la-pro">Pro plan</span>
    <div class="la-name">Skydive${lock('#a8442a', 70)}</div>
    <div class="la-sub">In the <b>ChatGPT</b> desktop app for Mac</div>
    <div class="la-stampw"><div class="la-stamp">${lock('#a8442a', 64)}<span>Pro: UK not yet</span></div></div>
    <div class="la-quote">“We’re working to bring it to Pro users in these areas.” <i>OpenAI</i></div>
    <div class="source">openai.com/index/meet-skydive · page dated 14 Dec</div>
  </div>`,
  update(r, t, ev) {
    pop($(r, '.la-sub'), t, ev.sub);
    $(r, '.la-sub b').style.backgroundSize = `${eout(prog(t, ev.chat, 0.25)) * 100}% 5px`;
    pop($(r, '.la-pro'), t, ev.pro, { rise: 0, scale: 0.35 });
    const s = $(r, '.la-stampw'), p = prog(t, ev.stamp, 0.1);
    s.style.opacity = t < ev.stamp ? 0 : 1;
    s.style.transform = `scale(${1 + 0.55 * (1 - back(p))})`;
    pop($(r, '.la-quote'), t, ev.quote);
  },
};

// ---------------------------------------------------------------- 3 RivalVersus (rows 16, 2, 3)
const versus = {
  css: `
.versus .vs-row { position: absolute; left: 46px; right: 46px; height: 170px; border-radius: 10px; display: flex; align-items: center; padding: 0 34px; gap: 26px; }
.versus .vs-a { top: 100px; background: var(--rust-tint); border: 2px solid #e6c3b5; }
.versus .vs-b { top: 300px; background: #e9f7fa; border: 2px solid #9edbe7; }
.versus .vs-name { font-weight: 800; font-size: 64px; letter-spacing: -0.035em; }
.versus .vs-val { margin-left: auto; text-align: right; font-weight: 700; font-size: 36px; line-height: 1.15; }
.versus .vs-a .vs-val { color: var(--rust); }
.versus .vs-b .vs-val { color: var(--ink); }
.versus .vs-tick { width: 64px; height: 64px; border-radius: 50%; background: var(--cyan); display: flex; align-items: center; justify-content: center; }`,
  html: () => `
  <div class="card versus">
    <div class="kicker"><span class="dot"></span>Side by side</div>
    <div class="vs-row vs-a">${lock('#a8442a', 62)}<span class="vs-name">Skydive</span><span class="vs-val">UK Pro users:<br>not yet</span></div>
    <div class="vs-row vs-b"><span class="vs-tick">${tickSvg('#13252e', 44)}</span><span class="vs-name">Freefall</span><span class="vs-val">Open source,<br>MIT licence</span></div>
    <div class="source">openai.com · ${SRC_GH}</div>
  </div>`,
  update(r, t, ev) {
    const b = $(r, '.vs-b'), p = prog(t, ev.right, 0.14);
    b.style.opacity = t < ev.right ? 0 : 1;
    b.style.transform = `translateX(${(1 - eout(p)) * 70}px)`;
    const k = $(r, '.vs-tick'), q = prog(t, ev.tick, 0.12);
    k.style.transform = `scale(${t < ev.tick ? 0 : back(q)})`;
  },
};

// ---------------------------------------------------------------- 1 RepoCard: head, licence, count (rows 2, 3, 4, 19; created date)
const repo = {
  css: `
.repo .rp-slug { margin-top: 30px; font-family: "JetBrains Mono", monospace; font-size: 50px; letter-spacing: -0.03em; white-space: nowrap; }
.repo .rp-slug .own { color: var(--ink-2); }
.repo .rp-slug .nm { font-weight: 700; color: var(--ink); background: linear-gradient(var(--cyan-soft), var(--cyan-soft)) no-repeat 0 100% / 0% 16px; }
.repo .rp-desc { margin-top: 16px; font-weight: 500; font-size: 34px; color: var(--ink-2); white-space: nowrap; }
.repo .rp-tags { margin-top: 46px; display: flex; gap: 16px; }
.repo .rp-tags .tag { font-size: 28px; padding: 10px 18px; }
.repo .lic { margin-left: auto; }
.repo .rp-big { position: absolute; left: 46px; top: 236px; display: flex; align-items: center; gap: 26px; }
.repo .rp-badge { display: inline-flex; align-items: center; gap: 18px; padding: 18px 34px 22px; border: 6px solid var(--ink); border-radius: 14px; font-weight: 900; font-size: 104px; letter-spacing: -0.04em; line-height: 1; transform-origin: 0 50%; }
.repo .rp-copy { position: absolute; left: 46px; top: 420px; font-family: "JetBrains Mono", monospace; font-size: 26px; color: var(--ink-2); white-space: nowrap; }
.repo .rp-count { position: absolute; left: 46px; top: 246px; }
.repo .rp-num { font-feature-settings: "tnum" 1; display: flex; align-items: center; gap: 22px; font-weight: 900; font-size: 150px; letter-spacing: -0.05em; line-height: 1; white-space: nowrap; }
.repo .rp-num .ico { margin-top: 6px; }
.repo .rp-mark { margin: 14px 0 0 114px; width: 566px; height: 10px; background: var(--cyan); border-radius: 2px; transform-origin: 0 50%; }
.repo .rp-lbl { margin: 16px 0 0 114px; font-weight: 600; font-size: 34px; color: var(--ink-2); white-space: nowrap; }
.repo .source.hot { color: var(--ink); }`,
  html: (v) => {
    const head = `<div class="kicker"><span class="dot"></span>GitHub repository${v === 'licence' ? '' : '<span class="tag ink lic">MIT licence</span>'}</div>`;
    if (v === 'head') return `
  <div class="card repo">${head}
    <div class="rp-slug"><span class="own">walidboulanouar /</span> <span class="nm">freefall</span></div>
    <div class="rp-desc">Open-source voice and screen agent for Mac</div>
    <div class="rp-tags"><span class="tag t1">Open source</span><span class="tag t2">Created 15 Dec 2026</span></div>
    <div class="source">${SRC_GH}</div>
  </div>`;
    if (v === 'licence') return `
  <div class="card repo">${head}
    <div class="rp-slug" style="font-size:40px"><span class="own">walidboulanouar /</span> <span class="nm" style="background-size:100% 12px">freefall</span></div>
    <div class="rp-big"><div class="rp-badge">MIT licence</div></div>
    <div class="rp-copy">Copyright (c) 2026 Freefall contributors</div>
    <div class="source">${SRC_GH} · LICENSE</div>
  </div>`;
    return `
  <div class="card repo">${head}
    <div class="rp-slug" style="font-size:40px;margin-top:24px"><span class="own">walidboulanouar /</span> <span class="nm" style="background-size:100% 12px">freefall</span></div>
    <div class="rp-desc" style="font-size:33px;margin-top:14px">Open-source voice and screen agent for Mac</div>
    <div class="rp-count">
      <div class="rp-num">${star('#01b0cf', 92)}<span class="n">0</span></div>
      <div class="rp-mark"></div>
      <div class="rp-lbl">stars in its first 3½ days</div>
    </div>
    <div class="source">${SRC_GH} · checked 18 Dec</div>
  </div>`;
  },
  update(r, t, ev, v) {
    const card = $(r, '.card');
    if (v === 'head') {
      const p = prog(t, ev.in, 0.2);
      card.style.transform = `scale(${0.94 + 0.06 * eout(p)})`;
      $(r, '.nm').style.backgroundSize = `${eout(prog(t, ev.sweep, 0.25)) * 100}% 16px`;
      pop($(r, '.t1'), t, ev.in + 0.3, { rise: 0, scale: 0.3 });
      pop($(r, '.t2'), t, ev.in + 0.75, { rise: 0, scale: 0.3 });
    } else if (v === 'licence') {
      const b = $(r, '.rp-badge'), p = prog(t, ev.badge, 0.1);
      b.style.transform = `scale(${1 + 0.4 * (1 - back(p))})`;
      pop($(r, '.rp-copy'), t, ev.badge + 0.35);
      $(r, '.source').classList.toggle('hot', t >= ev.src);
    } else {
      const p = clamp((t - ev.count0) / Math.max(0.1, ev.count1 - ev.count0), 0, 1);
      const n = t >= ev.count1 ? 28000 : Math.floor(28000 * eout(p) / 10) * 10;
      $(r, '.n').textContent = n.toLocaleString('en-GB') + (t >= ev.count1 ? '+' : '');
      const m = $(r, '.rp-mark'), q = prog(t, ev.count1, 0.25);
      m.style.transform = `scaleX(${t < ev.count1 ? 0 : eout(q)})`;
      pop($(r, '.rp-lbl'), t, ev.label);
    }
  },
};

// ---------------------------------------------------------------- reframe of the RepoCard: the 3½ days (rows 4, 19; created 15 Dec 00:03 UTC)
const days = {
  css: `
.days .dy-stars { margin-top: 30px; display: flex; align-items: center; gap: 16px; font-weight: 900; font-size: 64px; letter-spacing: -0.04em; font-feature-settings: "tnum" 1; }
.days .dy-stars small { font-size: 40px; font-weight: 700; color: var(--ink-2); letter-spacing: -0.02em; }
.days .dy-big { margin-top: 10px; font-weight: 900; font-size: 150px; letter-spacing: -0.05em; line-height: 1; white-space: nowrap; }
.days .dy-strip { position: absolute; left: 46px; right: 46px; top: 352px; display: flex; gap: 14px; }
.days .dy-day { flex: 1; height: 92px; border: 2px solid #cfc9bc; border-radius: 8px; position: relative; overflow: hidden; background: #f3f0e8; }
.days .dy-fill { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: var(--cyan); }
.days .dy-lbl { position: absolute; left: 14px; bottom: 10px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 24px; color: var(--ink); }`,
  html: () => `
  <div class="card days">
    <div class="kicker"><span class="dot"></span>GitHub repository</div>
    <div class="dy-stars">${star('#01b0cf', 58)}<span>28,000+</span><small>stars</small></div>
    <div class="dy-big">in 3½ days</div>
    <div class="dy-strip">${['15 Dec', '16 Dec', '17 Dec', '18 Dec'].map((d) => `<div class="dy-day"><div class="dy-fill"></div><div class="dy-lbl">${d}</div></div>`).join('')}</div>
    <div class="source">created 15 Dec 00:03 UTC · checked 18 Dec 12:30 UTC</div>
  </div>`,
  update(r, t, ev) {
    const f = [...r.querySelectorAll('.dy-fill')];
    const p = clamp((t - ev.fill0) / Math.max(0.1, ev.fill1 - ev.fill0), 0, 1) * 3.5;
    f.forEach((el, i) => { el.style.width = `${clamp(p - i, 0, 1) * 100}%`; });
  },
};

// ---------------------------------------------------------------- 11 HowItWorks (rows 14, 15)
const how = {
  css: `
.how .hw-node { position: absolute; left: 46px; right: 46px; height: 118px; display: flex; align-items: center; gap: 28px; padding: 0 30px; border: 2px solid var(--hair); border-radius: 12px; background: #ffffff; }
.how .hw-node .ic { width: 78px; height: 78px; border-radius: 50%; background: var(--cyan-soft); display: flex; align-items: center; justify-content: center; }
.how .hw-node span { font-weight: 800; font-size: 54px; letter-spacing: -0.03em; white-space: nowrap; }
.how .n1 { top: 104px; } .how .n2 { top: 300px; }
.how .hw-con { position: absolute; left: 114px; top: 224px; width: 6px; height: 74px; background: var(--cyan); transform-origin: 50% 0; }`,
  html: () => `
  <div class="card how">
    <div class="kicker"><span class="dot"></span>README · how it works</div>
    <div class="hw-node n1"><div class="ic">${mic('#13252e', 46)}</div><span>You talk</span></div>
    <div class="hw-con"></div>
    <div class="hw-node n2"><div class="ic">${screen('#13252e', 46)}</div><span>It reads your screen</span></div>
    <div class="source">${SRC_GH} · README</div>
  </div>`,
  update(r, t, ev) {
    pop($(r, '.n1'), t, ev.n1, { rise: 0, scale: 0.12 });
    const c = $(r, '.hw-con'); c.style.transform = `scaleY(${t < ev.c1 ? 0 : eout(prog(t, ev.c1, 0.2))})`;
    pop($(r, '.n2'), t, ev.n2, { rise: 0, scale: 0.12 });
  },
};

// ---------------------------------------------------------------- 7 ReadmeQuote "Talk, it clicks." (row 15; Drive mode quote)
const drive = {
  css: `
.drive .dv-q { margin-top: 36px; font-weight: 900; font-size: 112px; letter-spacing: -0.045em; line-height: 1; white-space: nowrap; }
.drive .dv-q i { font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; color: var(--ink-2); }
.drive .dv-cur { position: absolute; left: 740px; top: 176px; width: 120px; height: 120px; }
.drive .dv-cur .ico { position: absolute; left: 40px; top: 40px; }
.drive .dv-ring { position: absolute; left: 26px; top: 26px; width: 40px; height: 40px; border-radius: 50%; border: 5px solid var(--cyan); }
.drive .dv-line { position: absolute; left: 46px; top: 300px; right: 46px; font-weight: 600; font-size: 40px; color: var(--ink); line-height: 1.25; }
.drive .dv-line .caret { display: inline-block; width: 4px; height: 44px; background: var(--cyan); vertical-align: -8px; margin-left: 3px; }
.drive .dv-mac { position: absolute; left: 46px; top: 432px; font-size: 28px; padding: 9px 18px; }`,
  html: () => `
  <div class="card drive">
    <div class="kicker"><span class="dot"></span>README</div>
    <div class="dv-q"><i>“</i>Talk, it clicks.<i>”</i></div>
    <div class="dv-cur"><div class="dv-ring"></div>${cursor('#13252e', 58)}</div>
    <div class="dv-line"><span class="txt"></span><span class="caret"></span></div>
    <span class="tag ink dv-mac">macOS</span>
    <div class="source">${SRC_GH} · README, Drive mode</div>
  </div>`,
  update(r, t, ev) {
    const ring = $(r, '.dv-ring'), p = prog(t, ev.click, 0.35);
    ring.style.opacity = t < ev.click ? 0 : (1 - p);
    ring.style.transform = `scale(${0.4 + 2.4 * eout(p)})`;
    const ic = $(r, '.dv-cur .ico'); ic.style.transform = `scale(${t >= ev.click && t < ev.click + 0.1 ? 0.86 : 1})`;
    const full = 'Drive mode uses your real mouse and keyboard';
    const n = t < ev.type ? 0 : Math.min(full.length, Math.floor((t - ev.type) * 38));
    $(r, '.txt').textContent = full.slice(0, n);
    $(r, '.caret').style.opacity = (t >= ev.type && (n < full.length || Math.floor(t * 2.5) % 2 === 0)) ? 1 : 0;
    pop($(r, '.dv-mac'), t, ev.mac, { rise: 0, scale: 0.3 });
  },
};

// ---------------------------------------------------------------- 6 FeatureTicks "It asks first" (row 15; README safety claims)
const ticks = {
  css: `
.ticks .tk-in { position: absolute; left: 0; top: 0; width: 930px; height: 600px; transform-origin: 46px 300px; }
.ticks .tk-head { position: absolute; left: 46px; top: 100px; font-weight: 700; font-size: 40px; color: var(--ink-2); white-space: nowrap; }
.ticks .tk-row { position: absolute; left: 46px; display: flex; align-items: center; gap: 28px; font-weight: 800; font-size: 76px; letter-spacing: -0.035em; color: #b9c2c5; white-space: nowrap; }
.ticks .tk-row.on { color: var(--ink); }
.ticks .tk-box { width: 76px; height: 76px; border: 4px solid #cfc9bc; border-radius: 12px; display: flex; align-items: center; justify-content: center; background: #ffffff; }
.ticks .tk-row.on .tk-box { border-color: var(--cyan); background: var(--cyan); }
.ticks .r1 { top: 170px; } .ticks .r2 { top: 278px; } .ticks .r3 { top: 386px; }`,
  html: () => `
  <div class="card ticks"><div class="kicker"><span class="dot"></span>README · safety</div><div class="tk-in">
    <div class="tk-head">It asks before it</div>
    ${['sends', 'deletes', 'pays'].map((w, i) => `<div class="tk-row r${i + 1}"><span class="tk-box">${tickSvg('#13252e', 56, 3.6)}</span><span>${w}</span></div>`).join('')}
  </div><div class="source">${SRC_GH} · README</div></div>`,
  update(r, t, ev, v) {
    pop($(r, '.tk-head'), t, ev.head);
    [1, 2, 3].forEach((i) => {
      const row = $(r, '.r' + i), at = ev['t' + i];
      row.classList.toggle('on', t >= at);
      const svg = row.querySelector('svg'); svg.style.opacity = t >= at ? 1 : 0;
      const b = row.querySelector('.tk-box'); b.style.transform = `scale(${t >= at ? back(prog(t, at, 0.12)) : 1})`;
    });
    $(r, '.tk-in').style.transform = v === 'zoom' ? 'translate(6px, 4px) scale(1.12)' : 'none';
  },
};

// ---------------------------------------------------------------- 9 WorksWith "The maker says" (row 8, CREDIT)
const works = {
  css: `
.works .wk-lbl { position: absolute; left: 46px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 26px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--ink-2); }
.works .wk-chips { position: absolute; left: 46px; right: 46px; display: flex; flex-wrap: wrap; gap: 18px; }
.works .chip { display: inline-flex; align-items: center; padding: 16px 28px 18px; border: 2.5px solid var(--ink); border-radius: 999px; font-weight: 800; font-size: 50px; letter-spacing: -0.03em; line-height: 1; background: #ffffff; white-space: nowrap; }
.works .chip.loc { border-color: var(--cyan); background: var(--cyan-soft); }
.works.v-local .hosted .chip { font-size: 34px; padding: 10px 20px 12px; border-color: #b9c2c5; color: var(--ink-2); }
.works.v-local .chip.loc { font-size: 76px; padding: 22px 40px 26px; }`,
  html: (v) => `
  <div class="card works ${v === 'local' ? 'v-local' : ''}">
    <div class="kicker"><span class="dot"></span>README · models</div>
    <div class="wk-lbl" style="top:${v === 'local' ? 100 : 110}px">Hosted</div>
    <div class="wk-chips hosted" style="top:${v === 'local' ? 146 : 160}px">${['OpenAI', 'Anthropic', 'Gemini', 'OpenRouter'].map((n, i) => `<span class="chip c${i + 1}">${n}</span>`).join('')}</div>
    <div class="wk-lbl" style="top:${v === 'local' ? 250 : 384}px">Local</div>
    <div class="wk-chips" style="top:${v === 'local' ? 296 : 430}px">${['Ollama', 'LM Studio'].map((n, i) => `<span class="chip loc l${i + 1}">${n}</span>`).join('')}</div>
    <div class="source">${SRC_GH} · README, the maker's list</div>
  </div>`,
  update(r, t, ev, v) {
    if (v === 'local') {
      pop($(r, '.l1'), t, ev.l1, { rise: 0, scale: 0.25 }); pop($(r, '.l2'), t, ev.l2, { rise: 0, scale: 0.25 });
    } else {
      [1, 2, 3, 4].forEach((i) => pop($(r, '.c' + i), t, ev['c' + i], { rise: 0, scale: 0.25 }));
      r.querySelectorAll('.loc').forEach((el) => { el.style.opacity = 0; });
      r.querySelectorAll('.wk-lbl')[1].style.opacity = 0;
    }
  },
};

// ---------------------------------------------------------------- 7 ReadmeQuote: price (row 1, with its rider)
const quote = {
  css: `
.quote .qt-row { position: absolute; left: 46px; right: 46px; top: 110px; display: flex; gap: 34px; }
.quote .qt-k { padding-top: 22px; font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 30px; color: var(--ink-2); text-transform: uppercase; letter-spacing: 0.06em; }
.quote .qt-v { font-weight: 900; font-size: 92px; letter-spacing: -0.045em; line-height: 1.08; }
.quote .qt-v i { font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; color: var(--ink-2); }
.quote .qt-v .hlw { background: linear-gradient(var(--cyan-soft), var(--cyan-soft)) no-repeat 0 82% / 0% 34%; }`,
  html: () => `
  <div class="card quote">
    <div class="kicker"><span class="dot"></span>README · Freefall compared</div>
    <div class="qt-row"><div class="qt-k">Price</div><div class="qt-v"><i>“</i><span class="hlw h1">Free</span>, <span class="hlw h2">you pay your model usage</span><i>”</i></div></div>
    <div class="source">${SRC_GH} · README</div>
  </div>`,
  update(r, t, ev, v) {
    $(r, '.h1').style.backgroundSize = `${v === 'pay' ? 100 : eout(prog(t, ev.free, 0.22)) * 100}% 34%`;
    $(r, '.h2').style.backgroundSize = `${v === 'pay' ? eout(prog(t, ev.pay, 0.4)) * 100 : 0}% 34%`;
  },
};

// ---------------------------------------------------------------- 10 CatchCard (rows 13, 22, 21; catches S9.3, S9.2, S9.4)
const CATCH = ['Apple silicon Mac, macOS 14 or later', 'It streams your screen to the model you pick', 'Unsigned, so macOS blocks the first open'];
const catchCard = {
  css: `
.catch { border-color: #e2d3ae; }
.catch .ct-row { position: absolute; left: 46px; right: 46px; display: flex; gap: 22px; align-items: flex-start; }
.catch .ct-n { flex: none; width: 54px; height: 54px; border-radius: 50%; background: var(--gold-tint); color: var(--gold); display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 30px; margin-top: 2px; }
.catch .ct-t { font-weight: 800; font-size: 34px; line-height: 1.15; color: var(--ink-4); letter-spacing: -0.02em; }
.catch .ct-row.cur .ct-t { font-size: 54px; color: var(--ink); letter-spacing: -0.03em; }
.catch .ct-row.cur .ct-n { width: 64px; height: 64px; font-size: 34px; background: var(--gold); color: #fbfaf6; }
.catch .ct-ul { height: 7px; background: var(--gold); margin-top: 10px; transform-origin: 0 50%; border-radius: 2px; }`,
  html: (v) => {
    const k = Number(v);
    let y = 104;
    const rows = CATCH.slice(0, k).map((txt, i) => {
      const cur = i === k - 1;
      const h = cur ? (txt.length > 26 ? 138 : 74) : (txt.length > 40 ? 88 : 48);
      const row = `<div class="ct-row ${cur ? 'cur' : ''} r${i + 1}" style="top:${y}px"><span class="ct-n">${i + 1}</span><div><div class="ct-t">${txt}</div>${cur ? '<div class="ct-ul"></div>' : ''}</div></div>`;
      y += h + (cur ? 40 : 26);
      return row;
    }).join('');
    return `
  <div class="card catch">
    <div class="kicker" style="color:var(--gold)"><span class="dot gold"></span>The catch</div>
    ${rows}
    <div class="source">${SRC_GH} · README</div>
  </div>`;
  },
  update(r, t, ev, v) {
    const k = Number(v);
    pop($(r, '.r' + k), t, ev['r' + k], { rise: 18 });
    const ul = $(r, '.ct-ul');
    if (ul) ul.style.transform = `scaleX(${t < ev['u' + k] ? 0 : eout(prog(t, ev['u' + k], 0.3))})`;
  },
};

// ---------------------------------------------------------------- 13 KeywordClose (style guide section 7)
const close = {
  css: `
.kc-comment { position: absolute; left: 0; right: 0; top: 1010px; text-align: center; font-family: "Zodiak", Georgia, serif; font-style: italic; font-size: 72px; line-height: 1; }
.kc-word { position: absolute; left: 0; right: 0; top: 1124px; display: flex; justify-content: center; }
.kc-word i { font-family: "Zodiak", Georgia, serif; font-style: italic; font-weight: 400; font-size: 110px; color: var(--ink); margin: 0 10px 0 2px; position: relative; top: 6px; }
.kc-word span { background: var(--cyan); color: var(--ink); font-weight: 900; font-size: 104px; letter-spacing: -0.02em; line-height: 1; padding: 22px 34px 24px; border-radius: 8px; white-space: nowrap; }
.kc-field { position: absolute; left: 150px; right: 150px; top: 1330px; height: 112px; display: flex; align-items: center; padding: 0 34px;
  background: var(--card); border: 2px solid #cfc9bc; border-radius: 56px; font-weight: 600; font-size: 44px; letter-spacing: 0.02em; white-space: nowrap; }
.kc-field .ph { color: var(--ink-4); font-weight: 500; letter-spacing: 0; }
.kc-field .caret { width: 4px; height: 52px; background: var(--cyan); margin-left: 6px; }
.kc-field .send { margin-left: auto; width: 64px; height: 64px; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
.kc-field .send.on { background: var(--cyan); }`,
  html: () => `
  <div class="kc-comment">Comment</div>
  <div class="kc-word"><span><i>“</i>FREEFALL<i>”</i></span></div>
  <div class="kc-field"><span class="ph">Add a comment…</span><span class="typed"></span><span class="caret"></span>
    <span class="send"><svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#13252e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg></span></div>`,
  update(r, t, ev) {
    const on = t >= ev.kw;
    $(r, '.kc-comment').style.opacity = on ? 1 : 0;
    $(r, '.kc-word').style.opacity = on ? 1 : 0;
    const word = 'FREEFALL';
    const n = on ? Math.min(word.length, Math.floor((t - ev.kw) * 12) + 1) : 0;
    $(r, '.typed').textContent = word.slice(0, n);
    $(r, '.ph').style.display = n ? 'none' : '';
    $(r, '.caret').style.opacity = !on ? (Math.floor(t * 2.5) % 2 ? 0 : 1) : 1;
    $(r, '.send').classList.toggle('on', t >= ev.type1);
  },
};

export const CARDS = { locked, versus, repo, days, how, drive, ticks, works, quote, catch: catchCard, close };
export const CARD_CSS = Object.values(CARDS).map((c) => c.css).join('\n');
