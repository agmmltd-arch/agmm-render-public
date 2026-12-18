// Alfred for R01: the real WebGL2 character (alfred-shader.js, AGMM wordmark chest plate) driven by a cue list.
// pose(t) is a pure function of t and the cues: idle (breathe, sway, blinks, eye darts) plus additive acts, each with
// anticipation, a key pose on its trigger frame and follow-through on the crest. No clocks, no physics state.
import { FRAG } from './alfred-shader.js';

const VERT = `#version 300 es
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.0-1.0,0.0,1.0);}`;

function rotXYZ(yaw, pitch, roll) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch), cr = Math.cos(roll), sr = Math.sin(roll);
  const r00 = cy * cr + sy * sp * sr, r01 = -cy * sr + sy * sp * cr, r02 = sy * cp;
  const r10 = cp * sr, r11 = cp * cr, r12 = -sp;
  const r20 = -sy * cr + cy * sp * sr, r21 = sy * sr + cy * sp * cr, r22 = cy * cp;
  return new Float32Array([r00, r01, r02, r10, r11, r12, r20, r21, r22]);
}

export function createAlfredGL(canvas) {
  const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false,
    powerPreference: 'high-performance', preserveDrawingBuffer: true });
  if (!gl) throw new Error('alfred: no WebGL2');
  const prog = gl.createProgram();
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(prog, s); return s; };
  sh(gl.VERTEX_SHADER, VERT);
  const fs = sh(gl.FRAGMENT_SHADER, FRAG);
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error('alfred shader: ' + (gl.getShaderInfoLog(fs) || gl.getProgramInfoLog(prog)));
  gl.useProgram(prog);
  const U = {};
  for (const n of ['uRes', 'uRot', 'uHead', 'uPose', 'uEye', 'uMood', 'uCrest', 'uSpk', 'uSpk4', 'uArms', 'uGlow', 'uShift', 'uMac', 'uRip', 'uMask', 'uSun', 'uKeyC', 'uFillC', 'uRoom', 'uOff']) U[n] = gl.getUniformLocation(prog, n);
  gl.bindVertexArray(gl.createVertexArray());
  gl.disable(gl.BLEND);
  const px = new Uint8Array(4);
  let renderer = '';
  try { const d = gl.getExtension('WEBGL_debug_renderer_info'); renderer = String(gl.getParameter(d ? d.UNMASKED_RENDERER_WEBGL : gl.RENDERER)); } catch (e) { /* unknown */ }
  function render(p, v) {
    // v3: v.box = { w, h, ox, oy } virtual box in canvas px (origin bottom-left); defaults to the whole canvas
    const w = canvas.width, h = canvas.height, B = v.box || { w, h, ox: 0, oy: 0 };
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(U.uRes, B.w, B.h);
    gl.uniform2f(U.uOff, B.ox, B.oy);
    gl.uniformMatrix3fv(U.uRot, false, rotXYZ(p.yaw, p.pitch, p.roll));
    gl.uniformMatrix3fv(U.uHead, false, rotXYZ(p.hYaw, p.hPitch, p.hRoll));
    gl.uniform4f(U.uPose, p.squash, 0, p.bob, v.zoom);
    gl.uniform4f(U.uEye, p.gazeX, p.gazeY, p.blink, p.dilate);
    gl.uniform4f(U.uMood, p.happy, p.lid, 0, p.belly);
    gl.uniform4f(U.uCrest, p.crest, p.fan, 1, 0);           // z = 1: the fixed five-spike crest (no spikes popping on head turns)
    gl.uniform4f(U.uSpk, p.sp[0], p.sp[1], p.sp[2], p.sp[3]);
    gl.uniform1f(U.uSpk4, p.sp[4]);
    gl.uniform4f(U.uArms, p.armL, p.armR, p.armLf, p.armRf);
    gl.uniform3f(U.uGlow, v.glow ?? 1, 0, 0);
    gl.uniform2f(U.uShift, v.tx || 0, v.ty || 0);
    gl.uniform4f(U.uMac, 0, 0, 0, 0);                        // chest plate lit, no macro
    gl.uniform4f(U.uRip, -1, -1, 0, 0);
    gl.uniform4f(U.uMask, 99, 100, -99, -98);
    gl.uniform4f(U.uSun, 0, 1, 0, 0); gl.uniform3f(U.uKeyC, 1, 1, 1); gl.uniform3f(U.uFillC, 1, 1, 1);
    gl.uniform2f(U.uRoom, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);  // the draw is finished before the page is captured
  }
  return { render, renderer, lost: () => gl.isContextLost() };
}

// ----------------------------------------------------------------------------------------------------------- the pose
const REST = { yaw: 0, pitch: 0, roll: 0, hYaw: 0, hPitch: 0, hRoll: 0, squash: 1, bob: 0, gazeX: 0, gazeY: 0, blink: 0,
  dilate: 0.45, happy: 0, lid: 0, belly: 0.28, crest: 0.55, fan: 0.15, armL: 0.42, armR: 0.42, armLf: 0.15, armRf: 0.15, scale: 1, dx: 0 };
const CH = Object.keys(REST);

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const sstep = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const back = (x) => { x = clamp(x, 0, 1); const c = 1.9; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
const eout = (x) => { x = clamp(x, 0, 1); return 1 - Math.pow(1 - x, 3); };
const ein = (x) => { x = clamp(x, 0, 1); return x * x * x; };
const EASE = { s: sstep, o: back, e: eout, i: ein, l: (x) => clamp(x, 0, 1) };

// keys: [[u, value, ease], ...], u in seconds from the act's start; the value before the first key is the first value
function track(keys, u) {
  if (u <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [u1, v1, e] = keys[i];
    if (u <= u1) {
      const [u0, v0] = keys[i - 1];
      return v0 + (v1 - v0) * EASE[e || 's']((u - u0) / Math.max(1e-6, u1 - u0));
    }
  }
  return keys[keys.length - 1][1];
}

// Each act: given the cue, returns { start, end, keys: {channel: keys}, flicks: [[u, amp]], gaze: {keys for gx, gy, w} }.
// Key poses land at u = A (the anticipation length) so the cue's key time is the trigger word's first frame.
const ACTS = {
  doubletake(c) {          // glance up at the panel, back to camera, snap: squash, small pupil, crest up, arms out
    const G = c.glance || 0.6, A = G;
    return { A, end: A + 0.55, keys: {
      squash: [[0, 0], [A - 0.1, -0.06], [A, 0.13, 'o'], [A + 0.25, 0.02], [A + 0.55, 0]],
      dilate: [[0, 0], [A - 0.05, 0.05], [A, -0.33, 'o'], [A + 0.4, -0.15], [A + 0.55, 0]],
      crest: [[0, 0], [A, 0.45, 'o'], [A + 0.55, 0]],
      fan: [[0, 0], [A, 0.45, 'o'], [A + 0.55, 0]],
      armL: [[0, 0], [A, 0.62, 'o'], [A + 0.55, 0.05]], armR: [[0, 0], [A, 0.55, 'o'], [A + 0.55, 0.05]],
      lid: [[0, 0], [A, -0.12], [A + 0.55, 0]],
      hPitch: [[0, 0], [Math.min(0.22, G * 0.3), -0.2], [A - 0.12, -0.2], [A, 0.05, 'o'], [A + 0.4, 0]],
      hYaw: [[0, 0], [Math.min(0.22, G * 0.3), -0.1], [A - 0.12, -0.1], [A, 0.02], [A + 0.4, 0]],
    }, gaze: { gx: [[0, 0], [Math.min(0.2, G * 0.3), -0.3], [A - 0.12, -0.3], [A, 0, 'o']], gy: [[0, 0], [Math.min(0.2, G * 0.3), 0.8], [A - 0.12, 0.8], [A, 0, 'o']],
      w: [[0, 0], [0.08, 1], [A + 0.05, 1], [A + 0.1, 0]] }, flicks: [[A, 0.35]] };
  },
  cheer(c) {               // arms up, happy eye, lit belly, a hop; lands on c.sfx (default 0.45 after the key)
    const A = 0.14, L = Math.max(0.4, c.sfx > 0.25 ? c.sfx : 0.45);
    return { A, end: A + L + 0.35, keys: {
      squash: [[0, 0], [A - 0.04, -0.08], [A, 0.08, 'o'], [A + L - 0.05, 0.02], [A + L, -0.07], [A + L + 0.15, 0.02], [A + L + 0.35, 0]],
      bob: [[0, 0], [A - 0.04, -0.01], [A + 0.12, 0.12, 'e'], [A + L - 0.12, 0.09], [A + L, 0, 'i'], [A + L + 0.35, 0]],
      armL: [[0, 0], [A, 1.68, 'o'], [A + L, 1.5], [A + L + 0.35, 0]], armR: [[0, 0], [A, 1.68, 'o'], [A + L, 1.5], [A + L + 0.35, 0]],
      armLf: [[0, 0], [A, -0.1], [A + L + 0.35, 0]], armRf: [[0, 0], [A, -0.1], [A + L + 0.35, 0]],
      happy: [[0, 0], [A, 0.85, 'e'], [A + L + 0.1, 0.8], [A + L + 0.35, 0]],
      belly: [[0, 0], [A, 0.8, 'e'], [A + L + 0.35, 0]],
      crest: [[0, 0], [A, 0.45, 'o'], [A + L + 0.35, 0]], fan: [[0, 0], [A, 0.75, 'o'], [A + L + 0.35, 0]],
    }, flicks: [[A, 0.3], [A + L, 0.35]] };
  },
  point(c) {               // arm angled up at the element, gaze locked on it; release (crest flick) at c.sfx (default 0.75)
    const A = 0.16, R = c.sfx || 0.75;
    const tx = c.tx ?? 0.25, ty = c.ty ?? 0.9;
    return { A, end: A + R + 0.35, keys: {
      armR: [[0, 0], [A - 0.06, -0.08], [A, 1.33, 'o'], [A + R, 1.25], [A + R + 0.3, 0]],
      armRf: [[0, 0], [A, 0.32], [A + R + 0.3, 0]],
      armL: [[0, 0], [A, 0.12], [A + R + 0.3, 0]],
      hPitch: [[0, 0], [A, -0.2], [A + R, -0.18], [A + R + 0.3, 0]], hYaw: [[0, 0], [A, tx * 0.35], [A + R + 0.3, 0]],
      roll: [[0, 0], [A, -0.06], [A + R + 0.3, 0]], dilate: [[0, 0], [A, 0.2], [A + R + 0.3, 0]],
      belly: [[0, 0], [A, 0.35], [A + R + 0.3, 0]],
    }, gaze: { gx: [[0, tx]], gy: [[0, ty]], w: [[0, 0], [A - 0.06, 1], [A + R, 1], [A + R + 0.25, 0]] }, flicks: [[A, 0.2], [A + R, 0.4]] };
  },
  emphasis(c) {            // small bob, crest flick, eye dilates; flick at c.sfx (default 0.2)
    const A = 0.08, F = c.sfx || 0.2;
    return { A, end: A + 0.5, keys: {
      bob: [[0, 0], [A, 0.045, 'o'], [A + 0.35, 0]], squash: [[0, 0], [A, 0.05, 'o'], [A + 0.35, 0]],
      dilate: [[0, 0], [A, 0.22], [A + 0.5, 0]], crest: [[0, 0], [A, 0.3, 'o'], [A + 0.5, 0]],
    }, flicks: [[A + F, 0.4]] };
  },
  countoff(c) {            // a nod and a crest flick
    const A = 0.07;
    return { A, end: A + 0.3, keys: { hPitch: [[0, 0], [A, 0.16, 'e'], [A + 0.28, 0]], squash: [[0, 0], [A, -0.03], [A + 0.28, 0]] }, flicks: [[A, 0.25]] };
  },
  look(c) {                // head and eye up to the panel event
    const A = 0.22, H = c.hold || 1.0;
    return { A, end: A + H + 0.3, keys: { hPitch: [[0, 0], [A, -0.14], [A + H, -0.12], [A + H + 0.3, 0]], hYaw: [[0, 0], [A, (c.tx || 0) * 0.3], [A + H + 0.3, 0]] },
      gaze: { gx: [[0, c.tx || 0]], gy: [[0, c.ty ?? 0.8]], w: [[0, 0], [A, 1], [A + H, 1], [A + H + 0.25, 0]] } };
  },
  leanin(c) {              // body tilts to camera, eye grows
    const A = 0.3, H = c.hold || 1.0;
    return { A, end: A + H + 0.35, keys: { pitch: [[0, 0], [A, 0.13, 'e'], [A + H, 0.11], [A + H + 0.35, 0]], scale: [[0, 0], [A, 0.05, 'e'], [A + H + 0.35, 0]],
      dilate: [[0, 0], [A, 0.28], [A + H + 0.35, 0]], squash: [[0, 0], [A - 0.1, -0.03], [A, 0.02], [A + H + 0.35, 0]] }, flicks: [[A, 0.15]] };
  },
  shrug(c) {               // arms out, head tilt, lids half down, then a gentle sway; settle at c.sfx (default 0.3)
    const A = 0.18, S = c.sfx || 0.3;
    return { A, end: A + 2.0, keys: {
      armL: [[0, 0], [A - 0.06, -0.05], [A, 0.88, 'o'], [A + S, 0.8], [A + 1.05, 0.75], [A + 1.5, 0]],
      armR: [[0, 0], [A - 0.06, -0.05], [A, 0.88, 'o'], [A + S, 0.8], [A + 1.05, 0.75], [A + 1.5, 0]],
      armLf: [[0, 0], [A, 0.35], [A + 1.5, 0]], armRf: [[0, 0], [A, 0.35], [A + 1.5, 0]],
      hRoll: [[0, 0], [A, 0.2, 'o'], [A + 1.1, 0.16], [A + 1.6, 0]], lid: [[0, 0], [A, 0.32], [A + 1.1, 0.3], [A + 1.6, 0]],
      squash: [[0, 0], [A - 0.06, 0.03], [A, -0.05, 'o'], [A + S, -0.02], [A + 1.2, 0]], dilate: [[0, 0], [A, -0.08], [A + 1.6, 0]],
      roll: [[0, 0], [A + 1.0, 0], [A + 1.35, 0.045], [A + 1.7, -0.03], [A + 2.0, 0]],
    }, gaze: { gx: [[0, 0.15]], gy: [[0, -0.15]], w: [[0, 0], [A, 0.8], [A + 1.1, 0.8], [A + 1.5, 0]] }, flicks: [[S + A, 0.3]] };
  },
  ask(c, cues) {           // head tilt, arms open, gaze up at the bubble; holds until c.until
    const A = 0.15, H = Math.max(0.8, (c.until || c.key + 1.5) - c.key);
    return { A, end: A + H + 0.35, keys: {
      hRoll: [[0, 0], [A, -0.14, 'o'], [A + H, -0.13], [A + H + 0.35, 0]], hPitch: [[0, 0], [A, -0.16], [A + H, -0.15], [A + H + 0.35, 0]],
      armL: [[0, 0], [A, 0.42, 'o'], [A + H, 0.38], [A + H + 0.35, 0]], armR: [[0, 0], [A, 0.42, 'o'], [A + H, 0.38], [A + H + 0.35, 0]],
      armLf: [[0, 0], [A, 0.25], [A + H + 0.35, 0]], armRf: [[0, 0], [A, 0.25], [A + H + 0.35, 0]], dilate: [[0, 0], [A, 0.15], [A + H + 0.35, 0]],
    }, gaze: { gx: [[0, -0.25]], gy: [[0, 0.95]], w: [[0, 0], [A, 1], [A + H, 1], [A + H + 0.3, 0]] }, flicks: [[A, 0.2]] };
  },
  lookdown(c) {            // gaze and arm down at the comment field, held to the end
    const A = 0.18;
    return { A, end: 1e9, keys: {
      hPitch: [[0, 0], [A, 0.3, 'e']], armR: [[0, 0], [A, 0.3, 'o']], armRf: [[0, 0], [A, 0.35]], dilate: [[0, 0], [A, 0.12]], crest: [[0, 0], [A, 0.05]],
    }, gaze: { gx: [[0, 0.05]], gy: [[0, -0.9]], w: [[0, 0], [A, 1]] } };
  },
  nod(c) {
    const A = 0.12;
    return { A, end: A + 0.5, keys: { hPitch: [[0, 0], [A, 0.22, 'e'], [A + 0.2, -0.06], [A + 0.45, 0]], squash: [[0, 0], [A, -0.04], [A + 0.3, 0]],
      happy: [[0, 0], [A, 0.5], [A + 0.45, 0]] }, flicks: [[A, 0.35]] };
  },
};

export function makePose(cues, total, cuts = []) {
  const acts = cues.map((c) => {
    const a = ACTS[c.act](c, cues);
    return { ...a, t0: c.key - a.A, t1: c.key - a.A + a.end, c };
  });
  // blinks every 2.3 to 3.7 s (fixed sequence), not while the eye is happy
  const blinks = [];
  { let t = 1.6, k = 0; while (t < total + 2) { let b = t; for (let n = 0; n < 3; n++) if (cuts.some((c) => Math.abs(c - b) < 0.2)) b += 0.3; blinks.push(b); k++; t += 2.3 + 1.4 * ((k * 0.6180339) % 1); } }
  // eye darts: a new small offset every ~0.7 s, eased
  const dart = (t) => {
    const p = 0.73, i = Math.floor(t / p), f = sstep((t - i * p) / 0.12);
    const h = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x) - 0.5; };
    return [h(i) * (1 - f) * 0.12 + h(i + 1) * f * 0.12, h(i + 99) * (1 - f) * 0.08 + h(i + 100) * f * 0.08];
  };

  function raw(t) {
    const p = { ...REST };
    // idle: breathe, hover, sway, crest wiggle
    const w = 2 * Math.PI;
    p.squash += 0.014 * Math.sin(w * 0.42 * t);
    p.bob += 0.018 * Math.sin(w * 0.42 * t + 1.1);
    p.roll += 0.022 * Math.sin(w * 0.21 * t + 0.4);
    p.hYaw += 0.04 * Math.sin(w * 0.16 * t + 2.0);
    p.hRoll += 0.025 * Math.sin(w * 0.19 * t + 0.7);
    p.armL += 0.05 * Math.sin(w * 0.42 * t + 1.6); p.armR += 0.05 * Math.sin(w * 0.42 * t + 1.9);
    p.sp = [0, 1, 2, 3, 4].map((i) => 0.05 * Math.sin(w * (0.55 + 0.11 * i) * t + i * 1.3));
    const d = dart(t);
    let gx = d[0], gy = d[1] + 0.05, gw = 0;
    let gxA = 0, gyA = 0;
    for (const a of acts) {
      if (t < a.t0 - 0.001 || t > a.t1 + 1.5) continue;
      const u = t - a.t0;
      for (const ch in a.keys) p[ch] += track(a.keys[ch], u);
      if (a.flicks) for (const [fu, amp] of a.flicks) {
        const x = u - fu;
        if (x > 0 && x < 1.2) for (let i = 0; i < 5; i++) p.sp[i] += amp * Math.exp(-5.5 * x) * Math.sin(17 * x + i * 0.9) * (i % 2 ? -1 : 1);
      }
      if (a.gaze) {
        const wv = track(a.gaze.w, u);
        if (wv > gw) { gw = wv; gxA = track(a.gaze.gx, u); gyA = track(a.gaze.gy, u); }
      }
    }
    p.gazeX = gx * (1 - gw) + gxA * gw; p.gazeY = gy * (1 - gw) + gyA * gw;
    // blink unless the eye is happy (closed smile) or wide in a snap
    let b = 0;
    for (const bt of blinks) { const x = t - bt; if (x > -0.07 && x < 0.12) b = Math.max(b, x < 0 ? 1 + x / 0.07 : 1 - x / 0.12); }
    p.blink = p.happy > 0.3 ? 0 : clamp(b, 0, 1);
    p.happy = clamp(p.happy, 0, 1); p.belly = clamp(p.belly, 0, 1.2); p.crest = clamp(p.crest, 0, 1.1); p.fan = clamp(p.fan, 0, 1);
    p.dilate = clamp(p.dilate, 0.05, 1); p.lid = clamp(p.lid, -0.2, 0.6);
    return p;
  }
  const P0 = raw(0);
  return function pose(t) {
    const p = raw(t);
    // loop: the last 0.4 s settle into the frame-0 pose, so the last frame matches the first
    const k = sstep((t - (total - 0.45)) / 0.4);
    if (k > 0) {
      for (const ch of CH) p[ch] = p[ch] * (1 - k) + P0[ch] * k;
      p.sp = p.sp.map((v, i) => v * (1 - k) + P0.sp[i] * k);
    }
    return p;
  };
}
