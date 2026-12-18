"""alfred_voice.py: Alfred's voice and body sounds, synthesised (H02 v2, 26 Oct 2026).

Alfred never says words (the bubble does that). He talks like Wall-E / BB-8: little pitched chirps, coos and trills,
rounded with a couple of soft harmonics, a touch of vibrato and a small room. His body sounds like Luxo Jr: a soft
servo whirr when he turns, a spring squeak when he crouches or lands. One synth, so it is one consistent character.

Runs on the Actions runner inside build_film.py (pure Python, no numpy): writes assets/sfx/alf_*.wav (48 kHz mono
16-bit, onset at 0). python3 alfred_voice.py <out_dir>
"""
import math, os, random, struct, sys, wave

SR = 48000


def env(n, a=0.008, r=0.04):
    na, nr = max(1, int(a * SR)), max(1, int(r * SR))
    return [min(1.0, i / na) * min(1.0, (n - i) / nr) for i in range(n)]


def chirp(f0, f1, dur, vib=0.0, vib_hz=7.0, curve=1.0, bright=0.28, a=0.008, r=0.045, amp=1.0):
    """a rounded, voice-like pitched glide: fundamental + soft 2nd/3rd harmonic + a detuned twin (chorus)"""
    n = int(dur * SR); e = env(n, a, r); out = []; ph = ph2 = 0.0
    for i in range(n):
        k = (i / max(1, n - 1)) ** curve
        f = f0 * (f1 / f0) ** k
        f *= 1 + vib * math.sin(2 * math.pi * vib_hz * i / SR) * min(1.0, i / (0.06 * SR))
        ph += 2 * math.pi * f / SR; ph2 += 2 * math.pi * f * 1.004 / SR
        s = math.sin(ph) + bright * math.sin(2 * ph) + 0.09 * math.sin(3 * ph) + 0.35 * math.sin(ph2)
        out.append(amp * e[i] * s / 1.7)
    return out


def gap(dur):
    return [0.0] * int(dur * SR)


def cat(*parts):
    o = []
    for p in parts:
        o += p
    return o


def mix(*layers):
    n = max(len(x) for x in layers); o = [0.0] * n
    for x in layers:
        for i, v in enumerate(x):
            o[i] += v
    return o


def squeak(dur=0.09, f=2400, amp=0.5):
    """spring squeak: a high, fast-wobbling glide (Luxo's lamp spring)"""
    return chirp(f, f * 1.25, dur, vib=0.06, vib_hz=38, bright=0.1, a=0.004, r=0.03, amp=amp)


def servo(dur=0.22, f0=180, f1=260, amp=0.35, seed=1):
    """a tiny motor whirr: buzzy saw-ish tone gliding up, with a breath of noise"""
    rnd = random.Random(seed); n = int(dur * SR); e = env(n, 0.02, 0.06); out = []; ph = 0.0; lp = 0.0
    for i in range(n):
        f = f0 + (f1 - f0) * math.sin(math.pi * 0.5 * i / n)
        ph += 2 * math.pi * f / SR
        saw = sum(math.sin(h * ph) / h for h in range(1, 7))
        lp += 0.08 * (rnd.uniform(-1, 1) - lp)
        out.append(amp * e[i] * (0.55 * saw + 0.5 * lp))
    return out


def tick(f=2600, dur=0.012, amp=0.5):
    return chirp(f, f * 0.8, dur, bright=0.0, a=0.001, r=0.008, amp=amp)


def room(x, wet=0.16):
    """a small soft room: a handful of decaying early reflections and a short tail"""
    taps = [(0.019, 0.5), (0.031, 0.38), (0.047, 0.28), (0.071, 0.2), (0.097, 0.13), (0.13, 0.08)]
    n = len(x) + int(0.16 * SR); o = x + [0.0] * (n - len(x))
    for d, g in taps:
        k = int(d * SR)
        for i, v in enumerate(x):
            o[i + k] += wet * g * v
    return o


def norm(x, peak_db=-3.0):
    m = max(1e-9, max(abs(v) for v in x)); g = 10 ** (peak_db / 20) / m
    return [v * g for v in x]


def write(path, x):
    x = norm(room(x))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32767)) for v in x))



def drone(dur=6.0, seed=7):
    """a low, uneasy drone for the hook: two detuned low sines a fifth apart, a slow beating, filtered noise breathing in"""
    rnd = random.Random(seed); n = int(dur * SR); out = []; lp = 0.0; ph = [0.0, 0.0, 0.0]
    for i in range(n):
        tt = i / SR
        f = (55.0, 82.6, 110.7)
        for j in range(3):
            ph[j] += 2 * math.pi * f[j] * (1 + 0.003 * math.sin(2 * math.pi * 0.13 * tt + j)) / SR
        lp += 0.004 * (rnd.uniform(-1, 1) - lp)
        swell = 0.6 + 0.4 * math.sin(2 * math.pi * 0.21 * tt - 1.2)
        e = min(1.0, tt / 0.8) * min(1.0, (dur - tt) / 1.0)
        out.append(e * (0.55 * math.sin(ph[0]) + 0.3 * math.sin(ph[1]) + 0.12 * math.sin(ph[2]) + 2.2 * lp * swell))
    return out


def swell(dur=1.2, seed=9):
    """a rising air swell that ends abruptly (reverse-cymbal feel), for the pause before a reveal"""
    rnd = random.Random(seed); n = int(dur * SR); out = []; lp = 0.0; hp = 0.0; prev = 0.0
    for i in range(n):
        k = i / n
        x = rnd.uniform(-1, 1)
        a = 0.02 + 0.5 * k * k                      # the filter opens as it rises
        lp += a * (x - lp)
        hp = 0.97 * (hp + lp - prev); prev = lp
        out.append((k ** 2.2) * hp * (1 if i < n - int(0.004 * SR) else 0))
    return out

BANK = {
    # voice
    "alf_wake": cat(chirp(420, 520, 0.1, vib=0.01), gap(0.03), chirp(500, 760, 0.18, vib=0.02, curve=1.6)),              # "mm-hm?" coming to
    "alf_hmm": cat(chirp(560, 520, 0.11), gap(0.04), chirp(600, 980, 0.24, vib=0.025, curve=1.8)),                     # curious "hm?"
    "alf_ooh": chirp(520, 860, 0.34, vib=0.03, vib_hz=6, curve=0.7),                                                   # "ooh?" looking up
    "alf_whoa": cat(chirp(650, 1650, 0.09, curve=0.6), chirp(1650, 1150, 0.16, vib=0.02)),                              # double take "whoa!"
    "alf_hup": chirp(430, 760, 0.075, a=0.004),                                                                         # effort on take-off
    "alf_whee": chirp(900, 1550, 0.36, vib=0.035, vib_hz=8, curve=0.8),                                                # in the air
    "alf_oof": chirp(620, 360, 0.1, bright=0.4),                                                                        # landing
    "alf_hi": cat(chirp(880, 900, 0.09), gap(0.025), chirp(1050, 1250, 0.2, vib=0.03, curve=1.5)),                      # "hi-i!"
    "alf_giggle": cat(*[cat(chirp(f, f * 1.08, 0.045, vib=0.0, a=0.003, r=0.02), gap(0.028)) for f in (920, 1010, 1120, 1250, 1400)]),
    "alf_yip": chirp(1000, 1320, 0.065, a=0.003),                                                                       # catch
    "alf_hupa": cat(chirp(700, 920, 0.06), gap(0.02), chirp(1150, 820, 0.09)),                                          # toss
    "alf_wheee": chirp(800, 1700, 0.62, vib=0.05, vib_hz=9, curve=0.5),                                                 # spin
    "alf_tada": cat(chirp(784, 800, 0.1), gap(0.02), chirp(1047, 1080, 0.24, vib=0.03)),                                # done
    "alf_eep": chirp(1500, 1850, 0.07, a=0.002),                                                                        # startled by the thud
    "alf_boop": cat(chirp(1250, 1250, 0.04, a=0.002, r=0.015), gap(0.02), chirp(640, 560, 0.08)),                       # poke
    "alf_there": cat(chirp(900, 1300, 0.09), chirp(1300, 1100, 0.14, vib=0.02)),                                        # pointing
    "alf_bye": cat(chirp(1047, 790, 0.13, vib=0.02), gap(0.05), chirp(1047, 790, 0.18, vib=0.025)),                     # "bye-bye"
    "alf_dance": cat(*[cat(chirp(f, f, 0.07, a=0.003, r=0.03), gap(0.09)) for f in (784, 988, 1175, 988, 1319)]),       # little tune
    # body (Luxo)
    "mystery_drone": drone(),
    "hook_swell": swell(),
    "alf_blink": tick(2800, 0.01, 0.6),
    "alf_squeak": squeak(),
    "alf_squeak_hi": squeak(0.07, 3000, 0.45),
    "alf_servo": servo(),
    "alf_servo_long": servo(0.42, 160, 300, seed=2),
    "alf_step": mix(chirp(240, 120, 0.06, bright=0.0, a=0.002, r=0.05, amp=0.9), tick(1800, 0.008, 0.25)),            # soft rubber foot
}

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/sfx"
    os.makedirs(out, exist_ok=True)
    for name, x in BANK.items():
        write(os.path.join(out, name + ".wav"), x)
    print("alfred voice:", len(BANK), "sounds ->", out)
