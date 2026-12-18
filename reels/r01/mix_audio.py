"""mix_audio.py (runner): the voice plus Alfred's signature noises, cued from the timeline, then loudness to -14 LUFS.

    python3 mix_audio.py timeline.json voice.wav out_dir

Only the voiceover speaks. Alfred's noises (alfred_voice.py, the Hail Mary synth: squeaks and chirps) sit at his contact
frames from the timeline. Each is set UNDER_DB (9 dB) under the voice around it (RMS over its own length), so it never masks a word.
Writes mix.wav (48 kHz stereo, -14 LUFS integrated, true peak <= -1 dBTP) and audio_report.json (numbers only).
"""
import json, os, subprocess, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alfred_voice as AV

SR = 48000
UNDER_DB = 9.0     # each noise sits this far under the voice around it: audible as a character beat, never masking a word
tl = json.load(open(sys.argv[1])); voice_path = sys.argv[2]; out = sys.argv[3]
os.makedirs(out, exist_ok=True)


def read_mono(path):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def db(x):
    return 20 * np.log10(max(1e-9, x))


voice = read_mono(voice_path)
N = int(round(tl["total"] * SR))
mix = np.zeros(N, dtype=np.float64)
mix[:min(N, len(voice))] = voice[:N]
vrms_all = float(np.sqrt(np.mean(voice[voice != 0] ** 2))) if np.any(voice) else 1e-3

sfx_dir = os.path.join(out, "sfx"); os.makedirs(sfx_dir, exist_ok=True)
report = []
for n in tl["noises"]:
    p = os.path.join(sfx_dir, n["name"] + ".wav")
    if not os.path.exists(p):
        AV.write(p, AV.BANK[n["name"]])
    s = read_mono(p)
    i0 = int(round(n["t"] * SR))
    seg = voice[max(0, i0 - int(0.05 * SR)): i0 + len(s)] if i0 < len(voice) else np.zeros(1)
    v_rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))) if len(seg) else 0.0
    ref = v_rms if v_rms > vrms_all * 0.1 else vrms_all * 0.6        # in a gap: relative to the read's average level
    s_rms = float(np.sqrt(np.mean(s.astype(np.float64) ** 2)))
    g = (ref * 10 ** (-UNDER_DB / 20)) / max(1e-9, s_rms)
    seg_n = s * g
    end = min(N, i0 + len(seg_n))
    mix[i0:end] += seg_n[: end - i0]
    report.append({**n, "voice_rms_db": round(db(v_rms), 1), "noise_rms_db_after": round(db(s_rms * g), 1),
                   "below_voice_db": round(db(ref) - db(s_rms * g), 1), "noise_len_s": round(len(s) / SR, 3)})

pre = os.path.join(out, "pre.wav")
pcm = np.clip(mix, -1, 1)
with wave.open(pre, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((pcm * 32767).astype("<i2").tobytes())

# two-pass loudnorm to -14 LUFS, -1 dBTP
r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", pre, "-af", "pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True)
j = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
af = (f"pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
      f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample=48000")   # pan first: a mono mix copied to two channels measures 3 LU louder
subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", pre, "-af", af, "-ar", "48000", "-c:a", "pcm_s16le",
                os.path.join(out, "mix.wav")], check=True)
json.dump({"loudnorm_pass1": j, "noises": report, "voice_len_s": round(len(voice) / SR, 3), "total_s": tl["total"]},
          open(os.path.join(out, "audio_report.json"), "w"), indent=1)
print("noises:", [(x["t"], x["name"], x["below_voice_db"]) for x in report])
print("pass1 input_i", j["input_i"], "input_tp", j["input_tp"])
