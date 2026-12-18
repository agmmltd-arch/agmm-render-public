# R01 v2 motion spec (18 Dec 2026)

Keeps: script A, voice read A, Alfred's design and AGMM belly, paper ground, Inter / Zodiak italic / JetBrains Mono, cyan, gold, rust.
Changes: the opening (real footage), every transition, depth and light, kinetic type, card build, Alfred's size, the close.

## 1. Camera and depth (always on, nothing is ever static)
- One camera on `#world` (ground, scenes, Alfred). Captions and grain sit above it and never move with it.
- Drift: x 7 px sin(0.19 Hz), y 6 px sin(0.15 Hz), roll 0.22 deg sin(0.11 Hz). Per-shot slow push 1.000 to 1.022, ease-in-out over the shot.
- Hero pushes: 28,000 counter 1.00 to 1.09 (count start to landing, spring settle to 1.06); ticks push 1.07 on "deletes"; FREEFALL 1.00 to 1.05.
- Parallax: dot grid moves at 0.45 of the camera translation, cards at 1.0, Alfred at 1.18 (he is nearest).
- Cards: 3D perspective 1800 px, rest tilt rotateX 1.6 deg, rotateY follows the drift (plus/minus 1.2 deg). Shadow stack (contact, 24 px soft, 80 px ambient), top inner highlight, 28 px radius.
- Light: specular sheen sweeps across a card 0.12 s after it lands and again on each hero hit (0.55 s, ease-out).
- Grain: 4 pre-made 256 px noise tiles, one per frame (seeded), 3.5 percent soft-light, kills banding on the gradients.

## 2. Transition family ("glass and depth": everything moves through Z)
All centred on the cut frame; the incoming scene is live (footage plays) through it. Easing: expo in-out for position, spring (stiffness 170, damping 18, about 6 percent overshoot) for arrivals.
| Type | Frames | What happens | Used into |
|---|---|---|---|
| iris | 12 | the UK lock badge flies at camera (scale 1 to 7, blur 0 to 14 px) while a circular mask opens from its centre with a cyan rim, revealing the next shot already moving | A2 |
| whip | 8 | both scenes pan 1080 px with a directional (x only) blur peaking at 38 px on the middle frames, incoming settles with spring | A3, A6 (vertical), A8 |
| zoom | 9 to 10 | outgoing flies past camera (scale 1 to 1.7, blur, fade); incoming rises from depth (scale 0.72 to 1, blur 10 to 0) | A4b, A9b |
| flip | 10 | card turns about Y with depth (0 to -90 deg out, 90 to 0 deg in), shadow stretches, sheen on the turn | A5, A7 |
| morph | 6 | same card frame, contents cross-dissolve with 6 px blur and 2 percent scale: reads as one card updating | A3b, A4, A7b, A10, A11 |
| punch | 0 | hard cut on the word, scale 1.06 to 1 over 5 frames (hits harder than a move) | A8b, A8c |
| dark | 0 | hard cut into the gold beat: ground drops to warm black, gold spotlight, "The catch" in per-letter springs | A9 |
| recede | 12 | the catch card falls back into depth while Alfred rises to the close position in one move | A12 |

## 3. Shot list (12 beats)
| Beat | Shot(s) | Picture | In |
|---|---|---|---|
| 1 Skydive locked (0 to 3.9) | A1 | Skydive working in a glass window from frame 0 (email reply typing itself, then the "Listening" pill), headline already landing; on "UK" the footage drains to grey and a glass lock badge "Pro: UK not yet" slams in with a shock ring | open |
| 2 Alternative (3.9 to 5.4) | A2 | Freefall working (README demo: types "Jev", finds one result), chips "Open source", "MIT licence" spring in | iris |
| 3 It's Freefall, MIT (5.4 to 8.9) | A3, A3b | repo card, composed on arrival; MIT badge | whip, morph |
| 4 28,000 in 3.5 days (8.9 to 12.7) | A4, A4b | odometer counter hero with camera push and star burst; day strip | morph, zoom |
| 5 Talk, click, type (12.7 to 16.1) | A5 | Freefall demo in the window; chips "You talk", "It clicks", "It types", "macOS" land on the words | flip |
| 6 It asks first (16.1 to 19.7) | A6 | all three rows on arrival, ticks land on the words, camera push on "deletes" | whip |
| 7 Models (19.7 to 23.7) | A7, A7b | hosted and local rows on arrival, chips light on the words; local grows | flip, morph |
| 8 Free, but (23.7 to 27.1) | A8, A8b, A8c | price quote; question bubble; Alfred close-up on "but"; back to the quote | whip, punch, punch |
| 9 The catch (27.1 to 28.3) | A9 | gold dramatic beat on dark | dark |
| 10 to 11 Catches (28.3 to 37.0) | A9b, A10, A11 | all three catches on arrival, the current one grows and is underlined in gold | zoom, morph, morph |
| 12 Close (37.0 to end) | A12 | comment composer in shot from 37.0 (no bare stretch); FREEFALL lands letter by letter on a cyan slab with push and sheen, typed into the field, send lights; loop: Alfred and camera settle to their frame-0 state | recede |

## 4. Footage slots (credit pill on every footage frame)
- A1: Skydive 84.20 to 86.30 s (crop 1200x800 at 40,150: email reply typing itself), then 4.85 to 6.65 s (crop 1620x1080 at 120,0: "Listening" pill). Credit "Footage: OpenAI". Screen shots only, no faces, no logo, no audio.
- A2: Freefall README demo 3.55 to 5.05 s; A5: 0.40 to 3.55 s (window crop 560x373 at 20,157, interpolated 15 to 30 fps). Credit "Footage: Freefall README". It is a motion-graphic demo, so nothing calls it a screen recording.
- Window: 960 x 640 video, 30 px radius, 10 px frosted glass bezel with specular rim, contact plus ambient shadow, rest tilt rotateX 4 deg easing to 1.5 deg.

## 5. Alfred
- Home: canvas 960 px, zoom 0.86, centre y 1545: about 650 px tall (v1 about 480), eye near y 1415, crest tip near y 1205.
- Close: same canvas, centre y 640, zoom 0.95; he travels up from home during the recede transition.
- Close-up: unchanged framing from v1 (eye large, captions on his chin), lit by a gold rim spot in A9.
- Reactions: secondary motion on every transition (lags the camera by 3 frames, leans 2.5 deg into whips, dips on zooms); a cyan glow pool behind him pulses on each hit.

## 6. Sound hooks
`timeline.json` key `sfx` lists every transition and hit with frame and sound; `noises` keeps Alfred's 9 squeak cue points (not mixed in v2: the SAMAI pack is pending).
