// Alfred's fragment shader for the R01 reel. Source: agmm-video-render adam/h40b-voice hailmary/H40B/film-voice/alfred.html
// (the film port of the site's alfred.frag with the AGMM wordmark chest plate), copied unchanged except that the H03 coin slot
// block is removed. Do not edit the character here: change it at the source.
export const FRAG = `#version 300 es
precision highp float;
out vec4 o;
uniform vec2 uRes;
uniform mat3 uRot;
uniform mat3 uHead;
uniform vec4 uPose;   // squash, flat, bob, scale
uniform vec4 uEye;    // gazeX, gazeY, blink, dilate
uniform vec4 uMood;   // happy, lid (shy droop), blush, belly glow
uniform vec4 uCrest;  // raise, fan, -, -
uniform vec4 uSpk;    // per-spike wiggle 0..3 (spike 5 reuses 0, mirrored)
uniform float uSpk4;
uniform vec4 uArms;   // left raise, right raise, left fwd, right fwd
uniform vec3 uGlow;   // intensity, grain seed (film t), room integration (14 Dec: 1 on FLOOR's office plate: lamp fill, cool window rim, exposure, grain)
uniform vec2 uShift;  // robot offset in frame (local units)
uniform vec2 uOff;    // v3: virtual box origin in canvas px (one full-frame canvas, Alfred placed by uOff + zoom)
uniform vec4 uMac;    // belly macro: x tablet unlit (1) .. lit (0), y slit glow, z bevel flash, w macro weight (fog + halo, 1 at the cut)
uniform vec4 uRip;    // x ripple front round the bevel (0..1, <0 off), y surface ripple radius, z ripple strength, w coin cap height (0 = no coin)
uniform vec4 uMask;   // belly macro mist: top edge lo/hi and bottom edge lo/hi, in robot-space height (anchored to the body, so it lifts as the camera pulls out)
uniform vec4 uSlotG;  // slot opening half width, half height, bevel width, coin radius (robot units, from the page's own pixel targets)
uniform vec4 uSun;    // ending v3: xyz = the plate's key (the low sun) in robot space, w = how much of the plate's light he takes (0 in the macro, 1 on the desk)
uniform vec3 uKeyC;   // the plate's key colour (plate.json key_rgb)
uniform vec3 uFillC;  // the plate's fill colour (plate.json fill_rgb)
uniform vec2 uRoom;   // 14 Dec, FLOOR's office: x = his height off the carpet (0 standing .. 1 a body height up), y = the monitor / projection glow (0..1)

// the coin slot sits on the belly, centred on the midline above the tablet (robot space)
const vec2 SLOTC = vec2(0.0, -0.215);
float gPix = 0.001;
float gNV = 1.0;     // how squarely the hit surface faces the camera (for the macro's soft lower rim)
float gY = -0.3;     // robot-space height of the hit point (for the mist)   // robot units per canvas pixel at the hit point, set in main

const vec3 HEADC = vec3(0.0, 0.30, 0.0);
const float HEADR = 0.70;
const vec3 NECK = vec3(0.0, -0.12, 0.0);
const vec3 EYED = vec3(0.0, 0.0995, 0.995);
const float BASEY = -0.98;
const float ARML = 0.44;   // the site's arm is 0.3; longer here so reaches and pointing read at video size

float smin(float a, float b, float k){ float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float sdEll(vec3 p, vec3 r){ float k0 = length(p / r); float k1 = length(p / (r * r)); return k0 * (k0 - 1.0) / k1; }
float sdCap(vec3 p, vec3 a, vec3 b, float r){ vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0); return length(pa - ba * h) - r; }
float sdRCone(vec3 p, vec3 a, vec3 b, float r1, float r2){
  vec3 ba = b - a; float l2 = dot(ba, ba); float rr = r1 - r2; float a2 = l2 - rr * rr; float il2 = 1.0 / l2;
  vec3 pa = p - a; float y = dot(pa, ba); float z = y - l2; vec3 xv = pa * l2 - ba * y; float x2 = dot(xv, xv);
  float y2 = y * y * l2; float z2 = z * z * l2; float k = sign(rr) * rr * rr * x2;
  if (sign(z) * a2 * z2 > k) return sqrt(x2 + z2) * il2 - r2;
  if (sign(y) * a2 * y2 < k) return sqrt(x2 + y2) * il2 - r1;
  return (sqrt(x2 * a2 * il2) + y * rr) * il2 - r1;
}

float spk(int i){ return i == 0 ? uSpk.x : i == 1 ? uSpk.y : i == 2 ? uSpk.z : i == 3 ? uSpk.w : uSpk4; }

// head-space point
vec3 headP(vec3 p){ return uHead * (p - NECK) + NECK; }

// materials: 1 body, 2 crest, 3 lens, 4 bezel
vec2 map(vec3 p){
  // squash and stretch about the base, volume kept roughly constant
  float s = uPose.x;
  p.y = (p.y - BASEY) / s + BASEY;
  p.xz *= sqrt(s);
  float zs = mix(1.0, 0.22, uPose.y);
  p.z /= zs;
  vec3 h = headP(p);
  float dHead = length(h - HEADC) - HEADR;
  float dBody = sdEll(p - vec3(0.0, -0.4, 0.0), vec3(0.6, 0.44, 0.56));
  float dTip = length(p - vec3(0.0, -0.76, 0.0)) - 0.2;
  float d = smin(dHead, dBody, 0.42);
  d = smin(d, dTip, 0.4);
  // arms
  float aL = uArms.x, aR = uArms.y;
  vec3 shL = vec3(-0.5, -0.3, 0.04), shR = vec3(0.5, -0.3, 0.04);
  vec3 dl = normalize(vec3(-sin(aL), -cos(aL), uArms.z));
  vec3 dr = normalize(vec3(sin(aR), -cos(aR), uArms.w));
  float dA = min(sdRCone(p, shL, shL + dl * ARML, 0.1, 0.125), sdRCone(p, shR, shR + dr * ARML, 0.1, 0.125));
  d = smin(d, dA, 0.08);
  float m = 1.0;
  // lens dome and bezel
  vec3 lc = HEADC + EYED * 0.37;
  float dLens = length(h - lc) - 0.43;
  vec3 q = h - (HEADC + EYED * 0.594);
  // eye frame: z along EYED
  vec3 qe = vec3(q.x, q.y * 0.995 - q.z * 0.0995, q.y * 0.0995 + q.z * 0.995);
  vec2 tq = vec2(length(qe.xy) - 0.372, qe.z);
  float dBez = length(tq) - 0.046;
  if (dLens < d) { d = dLens; m = 3.0; }
  if (dBez < d) { d = dBez; m = 4.0; }
  // crest: a tall spike at the crown, then three mirrored pairs running back
  // over the head. From the front they read as a fan of hair, from behind as
  // spiky back hair. The mirror (abs x) makes six spikes cost three.
  float raise = uCrest.x, fan = uCrest.y;
  float ph0 = mix(-0.2 + 1.2, -0.04, raise) + uSpk.x;
  vec3 b0 = HEADC + vec3(0.0, cos(-0.2), -sin(-0.2)) * 0.6;
  float dC = sdRCone(h, b0, b0 + vec3(0.0, cos(ph0), -sin(ph0)) * (0.48 * mix(0.75, 1.1, raise)), 0.115, 0.036);
  vec3 hm = vec3(abs(h.x), h.yz);
  for (int i = 1; i < 4; i++) {
    float fi = float(i);
    // H40B desk (uCrest.z = 1): a FIXED visible count. The rear pair sat on the head outline and came and went with every head turn
    // (3-5 spikes); here it is dropped, and the middle pair stands a little forward and longer so it always clears the outline: 5 spikes
    bool dk = uCrest.z > 0.5;
    if (dk && i == 3) break;
    float th = -0.08 + fi * 0.4;
    vec3 dir = normalize(vec3(0.16 + 0.07 * fi, cos(th), -sin(th)));
    vec3 b = HEADC + dir * 0.6;
    float w = spk(i) * (h.x < 0.0 ? -1.0 : 1.0);
    float ph = mix(th + 1.15, 0.12 + 0.3 * fi, raise) + w + ((dk && i == 2) ? -0.6 : 0.0);
    float splay = mix(0.2, 0.42 + 0.1 * fi, raise) + fan * 0.32;
    vec3 sd = normalize(vec3(sin(splay), cos(ph) * cos(splay), -sin(ph) * cos(splay)));
    float L = (0.43 - 0.04 * fi) * mix(0.8, 1.1, raise) * ((dk && i == 2) ? 1.4 : 1.0);
    dC = min(dC, sdRCone(hm, b, b + sd * L, 0.105 - fi * 0.008, 0.034));
  }
  float dd = smin(d, dC, 0.07);
  if (dC < d + 0.01) m = 2.0;
  d = dd;
  return vec2(d * min(zs, 1.0) * min(s, 1.0 / s) * 0.95, m);
}

vec3 calcN(vec3 p){
  const vec2 k = vec2(1.0, -1.0); float e = 0.0015;
  return normalize(k.xyy * map(p + k.xyy * e).x + k.yyx * map(p + k.yyx * e).x + k.yxy * map(p + k.yxy * e).x + k.xxx * map(p + k.xxx * e).x);
}

vec3 env(vec3 r){
  vec3 floorC = vec3(0.56, 0.58, 0.58);
  vec3 horiz = vec3(0.93, 0.92, 0.89);
  vec3 c = mix(floorC, horiz, smoothstep(-0.45, 0.05, r.y));
  c = mix(c, vec3(1.0), smoothstep(0.15, 0.85, r.y) * 0.75);
  vec2 sb = vec2(r.x + 0.42, r.y - 0.55);
  c += 0.9 * smoothstep(0.34, 0.16, max(abs(sb.x) * 0.75, abs(sb.y) * 1.5));
  vec2 sb2 = vec2(r.x - 0.75, r.y - 0.1);
  c += 0.35 * smoothstep(0.3, 0.1, max(abs(sb2.x) * 1.4, abs(sb2.y) * 0.8));
  c += vec3(0.0, 0.62, 0.78) * 0.32 * smoothstep(0.6, 0.95, dot(r, normalize(vec3(0.75, 0.05, -0.65))));
  if (uSun.w > 0.001) {     // H19B: what the pearl reflects in the office (owner: "bright like he is, not brown"): a pale desk below, a
    // near-white room at the horizon, a cool ceiling above, the lamp. Neutral on purpose: the dusk windows are behind camera for him
    vec3 sky = mix(vec3(0.95, 0.93, 0.90), vec3(0.86, 0.90, 0.97), smoothstep(0.05, 0.85, r.y));
    vec3 pc = mix(vec3(0.66, 0.64, 0.61), sky, smoothstep(-0.28, 0.06, r.y));
    pc += uKeyC * 1.1 * pow(max(dot(r, uSun.xyz), 0.0), 18.0);
    c = mix(c, pc, uSun.w);
  }
  return c;
}

float ao(vec3 p, vec3 n){
  float occ = 0.0, sca = 1.0;
  for (int i = 1; i <= 3; i++) { float h = 0.05 * float(i); occ += (h - map(p + n * h).x) * sca; sca *= 0.6; }
  return clamp(1.0 - 2.4 * occ, 0.0, 1.0);
}

float sqr(float x){ return x * x; }
float sdSeg2(vec2 p, vec2 a, vec2 b){ vec2 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0); return length(pa - ba * h); }
// The AGMM wordmark on the chest plate: distance to the letter strokes, in plate space (robot units, x right, y up, origin at the plate
// centre). Four letters, cap height 0.19, x from -0.2855 to 0.2855. The same geometry is drawn by room.html (SLOT_FS, projected to its
// macro pixels) and by the SVG fallback below: change all three together.
float agmmSD(vec2 p){
  const float H = 0.095;
  // A
  float d = min(sdSeg2(p, vec2(-0.2855, -H), vec2(-0.2355, H)), sdSeg2(p, vec2(-0.2355, H), vec2(-0.1855, -H)));
  d = min(d, sdSeg2(p, vec2(-0.265, -0.031), vec2(-0.206, -0.031)));
  // G: a left stem, a top arc that stops short on the right, a full bottom arc, a short right stem and the bar
  const float GX = -0.0885, GR = 0.05, GY = 0.045;
  d = min(d, sdSeg2(p, vec2(GX - GR, -GY), vec2(GX - GR, GY)));
  vec2 qt = p - vec2(GX, GY);
  d = min(d, (qt.y >= 0.0 && qt.y >= qt.x * 0.5774) ? abs(length(qt) - GR) : length(qt - GR * vec2(0.866, 0.5)));
  vec2 qb = p - vec2(GX, -GY);
  d = min(d, qb.y <= 0.0 ? abs(length(qb) - GR) : min(length(qb - vec2(-GR, 0.0)), length(qb - vec2(GR, 0.0))));
  d = min(d, sdSeg2(p, vec2(GX + GR, -GY), vec2(GX + GR, -0.002)));
  d = min(d, sdSeg2(p, vec2(GX + GR, -0.002), vec2(GX + 0.006, -0.002)));
  // M, M
  d = min(d, min(min(sdSeg2(p, vec2(0.0085, -H), vec2(0.0085, H)), sdSeg2(p, vec2(0.0085, H), vec2(0.066, -0.025))), min(sdSeg2(p, vec2(0.066, -0.025), vec2(0.1235, H)), sdSeg2(p, vec2(0.1235, H), vec2(0.1235, -H)))));
  d = min(d, min(min(sdSeg2(p, vec2(0.1705, -H), vec2(0.1705, H)), sdSeg2(p, vec2(0.1705, H), vec2(0.228, -0.025))), min(sdSeg2(p, vec2(0.228, -0.025), vec2(0.2855, H)), sdSeg2(p, vec2(0.2855, H), vec2(0.2855, -H)))));
  return d;
}

vec3 shade(vec3 p, vec3 n, vec3 rd, float m){
  float s = uPose.x;
  // the material lookups happen in undeformed space
  vec3 pu = p; pu.y = (pu.y - BASEY) / s + BASEY; pu.xz *= sqrt(s); pu.z /= mix(1.0, 0.22, uPose.y);
  vec3 h = headP(pu);
  vec3 v = -rd;
  float ndv = clamp(dot(n, v), 0.0, 1.0);
  gY = pu.y; gNV = ndv;
  vec3 L = normalize(mix(vec3(-0.55, 0.8, 0.62), uSun.xyz, uSun.w));
  float dif = clamp(dot(n, L), 0.0, 1.0);
  float hemi = 0.5 + 0.5 * n.y;
  vec3 amb = mix(mix(vec3(0.74, 0.72, 0.68), vec3(0.97, 0.98, 0.99), hemi), mix(vec3(0.84, 0.84, 0.83), uFillC * 1.12, hemi), uSun.w);   // H19B: neutral bounce off a pale desk
  vec3 R = reflect(rd, n);
  float fres = pow(1.0 - ndv, 4.0);
  float occ = ao(p, n);
  vec3 col;
  float flatK = uPose.y;
  vec3 base;
  if (m < 1.5) {
    // pearl metal, cool against the warm paper page
    base = mix(vec3(0.90, 0.93, 0.94), vec3(0.97, 0.975, 0.97), smoothstep(-0.6, 0.6, n.y));
    vec3 pearl = mix(vec3(1.0, 0.985, 0.965), vec3(0.93, 0.975, 1.0), 0.5 + 0.5 * sin(ndv * 5.0 + n.x * 2.0));
    vec3 refl = env(R) * pearl;
    vec3 T = normalize(cross(n, vec3(0.0, 1.0, 0.0)) + 1e-4);
    vec3 H = normalize(L + v);
    float th = dot(H, T), bh = dot(H, cross(n, T)), nh = max(dot(H, n), 1e-3);
    float aniso = exp(-((th * th) / 0.012 + (bh * bh) / 0.18) / (nh * nh)) * 0.55;
    float wmK = uMac.w;
    float difM = clamp(dot(n, normalize(vec3(-0.25, 0.55, 0.85))), 0.0, 1.0);
    col = base * (amb * (mix(0.62, 0.95, wmK) + 0.2 * uSun.w) + mix(vec3(1.0), mix(vec3(1.2), uKeyC * 1.3, 0.2), uSun.w) * mix(dif, difM, wmK) * mix(0.42, 0.3, wmK) * (1.0 + 0.5 * uSun.w)) * mix(0.62, 1.0, occ);
    col = mix(col, refl, (0.34 + 0.5 * fres) * (1.0 - 0.8 * wmK));   // matte in the macro: the belly must not mirror the floor
    col += aniso * vec3(1.0, 0.99, 0.97) * occ;
    // the eyelid crease and the shy droop are drawn on the lens, but the
    // belly panel is drawn here: a glowing rounded chest plate (0.68 x 0.36 robot units) with the AGMM wordmark
    vec2 bp = vec2(pu.x, pu.y + 0.47);
    if (pu.z > 0.2) {
      vec2 bq = abs(bp) - vec2(0.27, 0.11);
      float bd = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0) - 0.07;
      float glow = clamp(uMood.w, 0.0, 1.4);
      float dimT = uMac.x;
      float aaT = mix(0.006, max(gPix * 1.6, 0.0012), uMac.w);   // crisp edges in the macro, the original softness once he is small
      vec3 panel = mix(vec3(0.05, 0.16, 0.2), vec3(0.04, 0.3, 0.37), glow);
      panel += vec3(0.0, 0.45, 0.55) * 0.35 * mix(1.0 - smoothstep(-0.16, 0.0, bd), 1.0 - smoothstep(0.3, 1.1, length(bp / vec2(0.37, 0.2))), uMac.w) * (0.4 + glow) * (1.0 - dimT);
      panel = mix(panel, vec3(0.17, 0.21, 0.25) * (0.9 + 0.1 * smoothstep(-0.12, 0.12, bp.y)), dimT);   // unlit: blue-grey glass
      float md = agmmSD(bp);
      float hwM = max(gPix * 1.4, 0.0012);                         // the letters stay crisp at every size (the plate edge keeps its softness)
      float mk = (1.0 - smoothstep(0.013 - hwM, 0.013 + hwM, md)) * (1.0 - 0.62 * dimT);
      float mh = exp(-md * md * 2600.0) * (0.25 + 0.75 * glow) * (1.0 - dimT);
      vec3 markC = mix(mix(vec3(0.2, 0.78, 0.9), vec3(0.75, 0.98, 1.0), glow), vec3(0.36, 0.46, 0.52), dimT);
      panel = mix(panel, markC, mk) + vec3(0.0, 0.7, 0.85) * mh * 0.5;
      panel += env(R) * (0.1 + 0.6 * fres) * vec3(0.85, 0.95, 1.0);
      // lit in the macro: the cyan spills onto the pearl round the tablet
      col += vec3(0.0, 0.5, 0.62) * exp(-max(bd, 0.0) / 0.07) * glow * 0.3 * (1.0 - dimT) * uMac.w;
      float inP = 1.0 - smoothstep(-aaT, aaT, bd);
      float rim = (1.0 - smoothstep(0.0, mix(0.022, 0.006, uMac.w), abs(bd + mix(0.004, 0.0015, uMac.w))));
      col = mix(col, panel, inP);
      col = mix(col, vec3(0.97, 0.98, 0.98), rim * 0.5);
    }
    // (R01: the H03 coin slot is left out: Alfred's chest plate carries only the AGMM wordmark)
    // blush
    vec2 bl = vec2(abs(h.x) - 0.42, h.y - 0.08);
    if (h.z > 0.2) col = mix(col, vec3(0.98, 0.70, 0.66), uMood.z * 0.55 * (1.0 - smoothstep(0.0, 0.13, length(bl))));
  } else if (m < 2.5) {
    base = vec3(0.0, 0.69, 0.81);
    vec3 deep = vec3(0.02, 0.45, 0.56);
    col = mix(deep, base, dif * 0.7 + 0.3 * hemi) * mix(0.7, 1.0, occ);
    col += env(R) * (0.12 + 0.45 * fres) * vec3(0.8, 0.95, 1.0);
    float sp = pow(max(dot(R, L), 0.0), 24.0);
    col += sp * 0.45;
  } else if (m < 3.5) {
    // the lens: deep glass, cyan iris that tracks, lids, glints
    vec3 q = h - (HEADC + EYED * 0.594);
    vec2 uv = vec2(q.x, q.y * 0.995 - q.z * 0.0995) / 0.372;
    vec2 g = vec2(uEye.x, uEye.y) * 0.27;
    vec2 iu = uv - g;
    float r = length(iu);
    float irisR = 0.58, pupR = mix(0.22, 0.36, uEye.w);
    vec3 glass = vec3(0.035, 0.085, 0.105);
    float ang = atan(iu.y, iu.x);
    vec3 iris = mix(vec3(0.0, 0.78, 0.9), vec3(0.02, 0.42, 0.55), smoothstep(pupR, irisR, r));
    iris *= 0.85 + 0.15 * sin(ang * 22.0) * smoothstep(pupR, irisR * 0.9, r);
    col = mix(glass, iris, 1.0 - smoothstep(irisR - 0.03, irisR + 0.02, r));
    col = mix(col, vec3(0.012, 0.03, 0.04), 1.0 - smoothstep(pupR - 0.03, pupR + 0.01, r));
    col += env(R) * (0.08 + 0.75 * fres) * vec3(0.85, 0.95, 1.0);
    // catchlights: a soft window and a crisp dot
    vec2 c1 = uv - vec2(-0.32, 0.36) - g * 0.15;
    col += vec3(1.0) * (1.0 - smoothstep(0.1, 0.16, length(c1 * vec2(1.0, 1.25)))) * 0.95;
    col += vec3(1.0) * (1.0 - smoothstep(0.035, 0.06, length(uv - vec2(0.24, -0.3) - g * 0.15))) * 0.8;
    // lids: satin metal closing over the lens (blink, shy droop) with a seam
    float hap = smoothstep(0.25, 0.55, uMood.x);
    float blink = max(uEye.z, hap);
    float top = mix(1.12, 0.02, blink) - uMood.y * 0.55;
    float edgeT = top - 0.16 * (1.0 - uv.x * uv.x);
    float bot = mix(-1.12, -0.02, blink) + uMood.y * 0.1;
    float edgeB = bot + 0.1 * (1.0 - uv.x * uv.x);
    float lidT = smoothstep(edgeT - 0.025, edgeT + 0.025, uv.y);
    float lidB = 1.0 - smoothstep(edgeB - 0.025, edgeB + 0.025, uv.y);
    float lid = max(lidT, lidB);
    vec3 lidC = vec3(0.86, 0.89, 0.9) * (amb * 0.62 + dif * 0.4) + env(R) * (0.14 + 0.3 * fres);
    lidC *= 0.92 + 0.08 * smoothstep(-1.0, 1.0, uv.y);
    col = mix(col, lidC, lid);
    float lineT = 1.0 - smoothstep(0.012, 0.045, abs(uv.y - edgeT));
    float lineB = 1.0 - smoothstep(0.012, 0.04, abs(uv.y - edgeB));
    // closed: one soft seam, a downward curve; open: the top lid's crease and a faint lower one
    float shut = smoothstep(0.8, 0.98, blink);
    float seam = 1.0 - smoothstep(0.015, 0.05, abs(uv.y - (0.02 - 0.2 * (1.0 - uv.x * uv.x))));
    float lines = max(lineT * step(-0.98, edgeT), lineB * 0.6 * step(edgeB, 0.98));
    col = mix(col, vec3(0.16, 0.24, 0.27), mix(lines, seam * step(abs(uv.x), 0.92), shut) * 0.85 * (1.0 - hap));
    // happy: a closed smiling eye, a bright cyan arch on the lid
    float arc = abs(uv.y - (0.26 - 1.0 * uv.x * uv.x));
    float arcM = (1.0 - smoothstep(0.075, 0.115, arc)) * (1.0 - smoothstep(0.55, 0.66, abs(uv.x))) * smoothstep(0.35, 0.6, uMood.x);
    col = mix(col, vec3(0.0, 0.6, 0.74), arcM);
    col += vec3(0.0, 0.5, 0.62) * exp(-arc * arc * 60.0) * 0.25 * smoothstep(0.35, 0.6, uMood.x) * (1.0 - smoothstep(0.5, 0.8, abs(uv.x)));
  } else {
    // bezel: bright chrome
    col = env(R) * mix(vec3(0.82, 0.86, 0.88), vec3(1.0), fres) * mix(0.75, 1.0, occ);
    col += pow(max(dot(R, L), 0.0), 40.0) * 0.6;
  }
  // silhouette definition against a pale page, and a cool cyan rim from behind
  col *= mix(mix(0.8, 1.0, smoothstep(0.0, 0.42, ndv)), 1.0, 0.85 * uMac.w);
  // the rim: the site's cool cyan rim on the paper page; on the desk a golden rim from the low sun on the key side
  float rimSide = mix(1.0, clamp(dot(normalize(n.xy + 1e-4), normalize(uSun.xy + 1e-4)) * 0.75 + 0.3, 0.0, 1.0), uSun.w);
  col += mix(vec3(0.0, 0.55, 0.7), uKeyC * vec3(1.0, 0.95, 0.86) * 1.25, uSun.w) * pow(1.0 - ndv, 3.0) * mix(0.28, 0.62, uSun.w) * rimSide * step(m, 2.5) * (1.0 - uMac.w) * (1.0 - 0.8 * uGlow.z);
  // the shade side takes the plate's cool fill, the lit side its warm key (the lens and the lit chest plate keep their own light)
  if (m < 2.5) col *= mix(vec3(1.0), mix(uFillC * 1.05, uKeyC * 1.08, smoothstep(-0.25, 0.55, dot(n, L))), 0.09 * uSun.w);
  // 14 Dec, FLOOR's office: the room's own sources on him. The 2700 K desk lamp off the page's right edge (a warm fill on his right
  // flank), the monitor behind him to the right (a faint cool glow), and the dusk windows behind (a cool rim instead of the gold one);
  // the shade side and the underside fall off toward the carpet's grey so he sits in the room's contrast
  if (uGlow.z > 0.001 && m < 2.5) {
    float wl = clamp(dot(n, normalize(vec3(0.88, 0.12, 0.46))), 0.0, 1.0);
    float wm = clamp(dot(n, normalize(vec3(0.55, 0.35, -0.75))), 0.0, 1.0);
    vec3 room = vec3(1.0, 0.70, 0.42) * 0.30 * wl * wl + mix(vec3(0.72, 0.86, 1.0) * 0.06, vec3(0.45, 0.85, 1.0) * 0.30, uRoom.y) * wm;
    float rimW = pow(1.0 - ndv, 3.0) * smoothstep(-0.3, 0.6, n.y + 0.25);
    room += uFillC * 0.42 * rimW;
    float under = smoothstep(0.1, -0.75, n.y);
    // 16 Dec: a little of the carpet's light bounces back up onto his underside (warm grey, strongest just above the carpet), and the
    // cool ceiling panels lift his crown, so he takes the room's light from below and above as well as from the side
    room += vec3(0.62, 0.56, 0.50) * 0.07 * under * (1.0 - clamp(uRoom.x, 0.0, 1.0)) + vec3(0.80, 0.88, 1.0) * 0.05 * smoothstep(0.55, 0.95, n.y);
    // the carpet's occlusion on his lower body: strongest at the base, gone once he is a body height up
    float baseAO = smoothstep(-0.45, -0.98, pu.y) * (1.0 - clamp(uRoom.x, 0.0, 1.0));
    col = col * mix(1.0, 0.72, under * uGlow.z) * (1.0 - 0.42 * baseAO * uGlow.z) + room * uGlow.z * (m < 1.5 ? 1.0 : 0.5);
  }
  // paper-cut: flat fills with one shadow tone, as if cut from card
  if (flatK > 0.001) {
    vec3 fc = m < 1.5 ? vec3(0.975, 0.972, 0.96) : m < 2.5 ? vec3(0.0, 0.69, 0.81) : m < 3.5 ? floor(col * 3.0 + 0.5) / 3.0 : vec3(0.85, 0.89, 0.9);
    if (m < 1.5 && pu.z > 0.2 && abs(pu.x) < 0.35 && abs(pu.y + 0.47) < 0.19) fc = mix(fc, floor(col * 3.0 + 0.5) / 3.0, 0.9);
    float tone = smoothstep(-0.25, 0.15, dot(n, normalize(vec3(-0.4, 0.9, 0.3))));
    fc *= mix(0.88, 1.0, tone);
    fc *= mix(0.55, 1.0, smoothstep(0.04, 0.22, ndv));
    col = mix(col, fc, flatK);
  }
  return col;
}

void main(){
  vec2 fc = gl_FragCoord.xy - uOff;
  // Alfred's logo occlusion uses the live vector glyph outside the shader.
  float tanH = 0.235 / uPose.w;
  vec2 uv = (fc - 0.5 * uRes) / uRes.y * 2.0 * tanH;
  vec3 ro = vec3(0.0, 0.05, 6.0);
  vec3 rd = normalize(vec3(uv, -1.0));
  vec3 T = vec3(uShift.x, uShift.y + uPose.z, 0.0);
  vec3 rol = uRot * (ro - T);
  vec3 rdl = uRot * rd;
  vec4 outc = vec4(0.0);
  // hover glow under the robot, in screen space
  vec3 gw = vec3(0.0, BASEY - 0.12 - uPose.z * 0.0, 0.0) + vec3(uShift, 0.0);
  float gy = (gw.y - ro.y) / (ro.z) / (2.0 * tanH) * uRes.y + 0.5 * uRes.y;
  float gx = (gw.x) / ro.z / (2.0 * tanH) * uRes.y + 0.5 * uRes.x;
  vec2 gd = (fc - vec2(gx, gy)) / uRes.y;
  float lift = clamp(uPose.z * 3.0, -0.6, 1.0);
  float ge = length(gd * vec2(1.0, 4.2)) / (0.16 * (1.0 + 0.25 * lift));
  float gA = uGlow.x * exp(-ge * ge * 2.2) * (0.55 - 0.2 * lift);
  outc = vec4(vec3(0.0, 0.69, 0.81) * gA, gA);
  // bounding sphere
  vec3 bc = vec3(0.0, 0.12, 0.0);
  vec3 oc = rol - bc;
  float b = dot(oc, rdl);
  float c = dot(oc, oc) - 1.62 * 1.62;
  float disc = b * b - c;
  if (disc > 0.0) {
    float sq = sqrt(disc);
    float t = max(-b - sq, 0.0), tEnd = -b + sq;
    float pix = 2.0 * tanH / uRes.y;
    float dmin = 1e5, tmin = t;
    bool hit = false;
    vec2 res;
    for (int i = 0; i < 72; i++) {
      res = map(rol + rdl * t);
      float d = res.x;
      float rel = d / (pix * t);
      if (rel < dmin) { dmin = rel; tmin = t; }
      if (d < 0.0012 * t) { hit = true; break; }
      t += d;
      if (t > tEnd) break;
    }
    float a = 0.0;
    float th;
    if (hit) { a = 1.0; th = t; }
    else if (dmin < 1.2) { a = 1.0 - smoothstep(0.0, 1.0, dmin); th = tmin; }
    if (a > 0.0) {
      vec3 p = rol + rdl * th;
      gPix = pix * th;
      vec2 mm = map(p);
      vec3 n = calcN(p);
      vec3 col = shade(p, n, rdl, mm.y);
      if (uGlow.z > 0.001) {
        // the plate's exposure and black level (a 540p Cycles frame: whites near 0.9, no pure black) and its grain
        // measured on FLOOR's plate (f1 sheets, 14 Dec): its brightest lit white (the mug by the lamp) reads p99 187, max 198 of 255;
        // he read p99 252, max 255. A soft shoulder puts his white at ~0.64 (163) and caps it near 0.81 (207)
        col = mix(col, 0.03 + 0.78 * (vec3(1.0) - exp(-1.6 * max(col, vec3(0.0)))), uGlow.z);
        vec2 gq = floor(fc / max(1.0, uRes.y / 480.0));
        float gn = fract(sin(dot(gq + fract(uGlow.y * 7.13) * 91.7, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
        col += gn * 0.006 * uGlow.z;                 // the plate is a denoised Cycles frame: its grain is ~0.3 of 255 (std)
      }
      outc = vec4(col * a, a) + outc * (1.0 - a);
    }
  }
  // belly macro mist: the head above and the foot below dissolve into the clean space (anchored to the body, so it lifts as the camera pulls out)
  outc *= (1.0 - smoothstep(uMask.x, uMask.y, gY)) * smoothstep(uMask.z, uMask.w, gY);
  // in the macro the belly's lower rim reaches the frame edges: let it melt into the mist instead of showing as two diagonal corners
  outc *= mix(1.0, smoothstep(0.08, 0.62, gNV), uMac.w * (1.0 - smoothstep(-0.62, -0.5, gY)));
  o = outc;
}`;
