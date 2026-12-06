"""Reel voiceover with the approved reel voice (6 Dec 2026): Chatterbox Multilingual V3 cloning the CC0 voice-zero peter_yearsley reference.
Usage: synth_v3_reel.py PRIVATE_DIR REQUEST_JSON SCRIPT_JSON OUTDIR

Generation is exactly the approved recipe: ref = ffmpeg -ac 1 -ar 24000 -t 15; ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3");
torch.manual_seed(seed); m.generate(text, language_id="en", audio_prompt_path=ref), no other settings. One paragraph per call, seed 7; the hook also at
the request's alternative seeds. Every take is checked with faster-whisper small.en against the script.
Script text, engine text and transcripts are read from / written to the private checkout and OUTDIR only (OUTDIR is encrypted by the workflow);
this file and its log carry no script text: the log shows durations, peaks, word-error counts and pass/fail.
"""
import sys, json, time, pathlib, subprocess, re, difflib, hashlib
import numpy as np, soundfile as sf

priv, req_p, script_p, out = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
req = json.load(open(req_p)); script = {p["key"]: p["text"] for p in json.load(open(script_p))["paragraphs"]}
ref_src = priv / req["reference"]
sha = hashlib.sha256(ref_src.read_bytes()).hexdigest()
assert sha == req["reference_sha256"], "reference sha256 mismatch"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ref_src), "-ac", "1", "-ar", "24000", "-t", "15", "ref-peter.wav"], check=True)

# ---- text normalisation for the Whisper check (both sides) ----
_U = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_T = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
def say(n):
    if n < 20: return _U[n]
    if n < 100: return _T[n // 10] + ("" if n % 10 == 0 else " " + _U[n % 10])
    if n < 1000: return _U[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + say(n % 100))
    for v, w in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= v:
            r = n % v
            return say(n // v) + " " + w + ("" if r == 0 else (" and " if r < 100 else " ") + say(r))
def norm(t):
    t = t.lower()
    t = re.sub(r"(?<![a-z0-9])a[\s.\-,]*g[\s.\-,]*m[\s.\-,]*m(?![a-z0-9])", " agmm ", t)
    t = re.sub(r"(?<![a-z0-9])u\.k\.?(?![a-z0-9])", "uk", t)               # U.K. -> uk before the dot rule
    t = re.sub(r"(?<![a-z0-9])a[\s.\-]*i(?![a-z0-9])\.?", " ai ", t)
    t = re.sub(r"\.(?=[a-z])", " dot ", t)                                    # agmm.co.uk -> agmm dot co dot uk
    t = re.sub(r"(?<![a-z0-9])u\s+k(?![a-z0-9])", " uk ", t)                  # U K -> uk
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    t = re.sub(r"\d+", lambda m: " " + say(int(m.group())) + " ", t)
    t = re.sub(r"\bone hundred\b", "a hundred", t).replace("-", " ")
    return [w for w in (re.sub(r"[^a-z0-9']", "", x).replace("'", "") for x in t.split()) if w]
def errors(want, got):
    n = 0
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        if op != "equal": n += max(a1 - a0, b1 - b0)
    return n

def trim(a, sr, floor_db=-45.0, head=0.04, tail=0.12):
    hop = int(sr * 0.01); fr = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2) + 1e-12) for i in range(0, max(1, len(a) - hop), hop)])
    on = np.where(20 * np.log10(fr) > floor_db)[0]
    if len(on) == 0: return a, 0
    s = max(0, on[0] * hop - int(head * sr)); e = min(len(a), (on[-1] + 1) * hop + int(tail * sr))
    return a[s:e], s

import torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
from faster_whisper import WhisperModel
t0 = time.perf_counter()
m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3")
asr = WhisperModel("small.en", device="cpu", compute_type="int8")
print("models loaded in %.0f s, sr %d" % (time.perf_counter() - t0, m.sr), flush=True)

rows, takes = [], {}
def make(key, seed):
    text = next(p["engine_text"] for p in req["paragraphs"] if p["key"] == key)
    t1 = time.perf_counter()
    torch.manual_seed(seed)
    wav = m.generate(text, language_id="en", audio_prompt_path="ref-peter.wav")
    a = np.asarray(wav.squeeze(0).numpy(), dtype=np.float32).reshape(-1)
    name = "%s_seed%d" % (key, seed)
    sf.write(out / (name + ".raw.wav"), a, int(m.sr), subtype="FLOAT")       # untouched engine output, float
    segs, _ = asr.transcribe(str(out / (name + ".raw.wav")), beam_size=5, language="en", word_timestamps=True, condition_on_previous_text=False)
    segs = list(segs)
    heard = " ".join(s.text.strip() for s in segs).strip()
    words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for s in segs for w in (s.words or [])]
    want, got = norm(script[key]), norm(heard)
    err = errors(want, got)
    row = {"key": key, "seed": seed, "synth_s": round(time.perf_counter() - t1, 1), "dur_s": round(len(a) / m.sr, 3), "peak": round(float(np.abs(a).max()), 4),
           "script_words": len(want), "heard_words": len(got), "word_errors": err, "whisper_pass": err == 0}
    print(json.dumps(row), flush=True)
    row.update({"engine_text": text, "script_text": script[key], "whisper_small_en": heard, "whisper_words": words})
    rows.append(row); takes[name] = a
    json.dump({"rows": rows}, open(out / "report.json", "w"), indent=1, ensure_ascii=False)
    return name

import os
RETAKE = os.environ.get("RETAKE", "").strip()          # "P5:11,23" = seed-only retakes of one paragraph: same text and settings, no join
if RETAKE:
    rk, rs = RETAKE.split(":"); sr = int(m.sr); files = []
    for sd in (int(x) for x in rs.split(",")):
        name = make(rk, sd); a, s0 = trim(takes[name], sr)
        sf.write(out / ("%s_seed%d.wav" % (rk, sd)), a, sr, subtype="FLOAT")
        row = rows[-1]; row["trim_head_s"] = round(s0 / sr, 3)
        row["whisper_words_trimmed"] = [{"w": w["w"], "s": round(w["s"] - s0 / sr, 3), "e": round(w["e"] - s0 / sr, 3)} for w in row["whisper_words"]]
        pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0
        sf.write("tmp_rt.wav", a * g, sr, subtype="FLOAT")
        nm = "H03B-%s-seed%d.mp3" % (rk, sd)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "tmp_rt.wav", "-c:a", "libmp3lame", "-b:a", "192k", str(out / nm)], check=True)
        files.append({"file": nm, "dur_s": round(len(a) / sr, 3), "peak_in": round(pk, 4), "gain": round(g, 4)})
    summary = {"retake": RETAKE, "files": files, "takes": [{k: r[k] for k in ("key", "seed", "dur_s", "peak", "script_words", "heard_words", "word_errors", "whisper_pass", "synth_s")} for r in rows]}
    json.dump(dict(summary, rows=rows), open(out / "report.json", "w"), indent=1, ensure_ascii=False)
    print("SUMMARY " + json.dumps(summary), flush=True)
    sys.exit(0)
for p in req["paragraphs"]:
    make(p["key"], int(req["seed"]))
for s in req.get("hook_alt_seeds") or []:
    make("P1", int(s))

# ---- join P1..P7 (seed 7), trimmed, with gaps; per-paragraph float WAVs; word timings on the joined timeline ----
sr = int(m.sr); gap = float(req.get("gap_s", 0.30)); seed = int(req["seed"])
parts, timeline, at = [], {"words": [], "paragraphs": {}, "gap_s": gap, "sr": sr}, 0.0
for p in req["paragraphs"]:
    k = p["key"]; raw = takes["%s_seed%d" % (k, seed)]; a, s0 = trim(raw, sr)
    sf.write(out / ("%s.wav" % k), a, sr, subtype="FLOAT")
    # Whisper timed the raw take: shift by the trimmed head to land on the joined timeline
    off = s0 / sr
    row = next(r for r in rows if r["key"] == k and r["seed"] == seed)
    for w in row["whisper_words"]:
        timeline["words"].append({"w": w["w"], "s": round(at + w["s"] - off, 3), "e": round(at + w["e"] - off, 3), "p": k})
    timeline["paragraphs"][k] = {"at": round(at, 3), "dur": round(len(a) / sr, 3), "seed": seed}
    parts.append(a); at += len(a) / sr
    if k != req["paragraphs"][-1]["key"]:
        parts.append(np.zeros(int(gap * sr), dtype=np.float32)); at += gap
full = np.concatenate(parts)
timeline["total"] = round(len(full) / sr, 3)
json.dump(timeline, open(out / "timeline.json", "w"), indent=1, ensure_ascii=False)
sf.write(out / "H03B-full-v3.wav", full, sr, subtype="FLOAT")

def mp3(a, name):
    pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0     # peak-limit to -0.45 dBFS before the 16-bit/mp3 encode
    sf.write("tmp_" + name + ".wav", a * g, sr, subtype="FLOAT")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "tmp_" + name + ".wav", "-c:a", "libmp3lame", "-b:a", "192k", str(out / (name + ".mp3"))], check=True)
    return {"file": name + ".mp3", "dur_s": round(len(a) / sr, 3), "peak_in": round(pk, 4), "gain": round(g, 4)}
files = [mp3(full, "H03B-full-v3")]
for s in [seed] + list(req.get("hook_alt_seeds") or []):
    files.append(mp3(trim(takes["P1_seed%d" % s], sr)[0], "H03B-hook-P1-seed%d" % s))
summary = {"total_s": timeline["total"], "files": files, "paragraph_at": {k: v["at"] for k, v in timeline["paragraphs"].items()},
           "takes": [{k: r[k] for k in ("key", "seed", "dur_s", "peak", "script_words", "heard_words", "word_errors", "whisper_pass", "synth_s")} for r in rows]}
json.dump(dict(summary, rows=rows), open(out / "report.json", "w"), indent=1, ensure_ascii=False)
print("SUMMARY " + json.dumps(summary), flush=True)
