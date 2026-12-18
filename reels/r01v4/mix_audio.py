"""mix_audio.py (runner, v2): the voice plus the transition and hit sounds from the timeline's "sfx" cue sheet, then -14 LUFS.

    python3 mix_audio.py timeline.json voice.wav sfx_dir out_dir

Only the voiceover speaks. Alfred's own noises are NOT mixed in v2 (Sam's SAMAI pack is not on this Mac yet); the
timeline keeps their 9 cue points under "noises" so the pack drops in later. The sfx are CC0 / MIT files (sfx/SOURCES.md),
fetched from the private asset branch. Each sound's loudest 20 ms is landed on its cue ("t", the cut frame or the hit), and
it is set UNDER[snd] dB under the read's average speech level, so it sits under the voice. Identical sounds closer than
0.12 s are played once. Writes mix.wav (48 kHz stereo, -14 LUFS integrated, true peak <= -1 dBTP) and audio_report.json.
"""
import json, os, subprocess, sys, wave
import numpy as np

SR = 48000
UNDER = {"deep_whoosh": 13, "little_whoosh": 14, "air_whoosh": 14, "toss_swish": 15, "card_tick": 17, "lock_hit": 12,
         "point_ding": 16, "bubble_pop": 15, "sparkle": 17, "shimmer": 15}
tl = json.load(open(sys.argv[1])); voice_path = sys.argv[2]; sfx_dir = sys.argv[3]; out = sys.argv[4]
os.makedirs(out, exist_ok=True)


def read_mono(path):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def db(x):
    return 20 * np.log10(max(1e-9, x))


def env_peak(x, win=int(0.02 * SR)):
    if len(x) <= win:
        return 0, float(np.sqrt(np.mean(x ** 2)))
    c = np.convolve(x ** 2, np.ones(win) / win, mode="valid")
    i = int(np.argmax(c))
    return i + win // 2, float(np.sqrt(c[i]))


voice = read_mono(voice_path)
N = int(round(tl["total"] * SR))
mix = np.zeros(N)
mix[:min(N, len(voice))] = voice[:N]
# the read's average speech level: RMS over the 20 ms windows that are within 30 dB of its loud windows
w = int(0.02 * SR)
fr = voice[: len(voice) // w * w].reshape(-1, w)
r = np.sqrt(np.mean(fr ** 2, axis=1))
speech = r[r > np.percentile(r, 90) * 10 ** (-30 / 20)]
v_rms = float(np.sqrt(np.mean(speech ** 2)))

cache, report, last = {}, [], {}
for c in tl.get("sfx", []):
    snd = c["snd"]
    if snd in last and abs(c["t"] - last[snd]) < 0.12:
        report.append({**c, "skipped": "duplicate"}); continue
    last[snd] = c["t"]
    if snd not in cache:
        x = read_mono(os.path.join(sfx_dir, snd + ".wav"))
        cache[snd] = (x,) + env_peak(x)
    x, anchor, peak = cache[snd]
    g = v_rms * 10 ** (-UNDER.get(snd, 15) / 20) / max(1e-9, peak)
    i0 = int(round(c["t"] * SR)) - anchor
    a, b = max(0, i0), min(N, i0 + len(x))
    if b > a:
        mix[a:b] += x[a - i0: b - i0] * g
    report.append({**c, "start_s": round(i0 / SR, 3), "anchor_s": round(anchor / SR, 3), "peak_under_voice_db": UNDER.get(snd, 15),
                   "gain_db": round(db(g), 1)})

pre = os.path.join(out, "pre.wav")
pcm = np.clip(mix, -1, 1)
with wave.open(pre, "wb") as wv:
    wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR)
    wv.writeframes((pcm * 32767).astype("<i2").tobytes())

r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", pre, "-af", "pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True)
j = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
af = (f"pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
      f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample=48000")
subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", pre, "-af", af, "-ar", "48000", "-c:a", "pcm_s16le",
                os.path.join(out, "mix.wav")], check=True)
json.dump({"loudnorm_pass1": j, "voice_speech_rms_db": round(db(v_rms), 1), "sfx": report, "alfred_noises_mixed": False,
           "alfred_noise_cues": tl.get("noises", []), "voice_len_s": round(len(voice) / SR, 3), "total_s": tl["total"]},
          open(os.path.join(out, "audio_report.json"), "w"), indent=1)
print("sfx placed:", sum(1 for x in report if "skipped" not in x), "skipped:", sum(1 for x in report if "skipped" in x))
print("pass1 input_i", j["input_i"], "input_tp", j["input_tp"])
