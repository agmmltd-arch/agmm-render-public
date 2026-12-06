"""H30B reel voiceover with the approved reel voice (Chatterbox Multilingual V3, pinned ab55923c, CC0 peter_yearsley reference, approved
recipe: ref = ffmpeg -ac 1 -ar 24000 -t 15; from_pretrained(device="cpu", t3_model="v3"); torch.manual_seed(seed);
generate(text, language_id="en", audio_prompt_path=ref), no other settings). One paragraph per call.

  v3_h30b.py synth PRIVATE_DIR FOLDER SHARD OUTDIR
      the takes of one shard of request.json "shards"; raw + trimmed float WAVs, small.en AND medium.en transcripts, rows.json
  v3_h30b.py assemble PRIVATE_DIR FOLDER SHARDS_DIR REUSE_PACK_DIR OUTDIR LABEL
      mp3s for the owner, the full voiceover (P1, hook pause, P2-P5, the reused approved P6/P7), a film pack in the build_film.py layout

Script text, engine text and transcripts only ever go to OUTDIR (the workflow encrypts it). The log carries numbers only.
"""
import sys, os, json, re, difflib, hashlib, subprocess, time, pathlib, glob, shutil
import numpy as np, soundfile as sf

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
    t = re.sub(r"(?<![a-z0-9])u\.k\.?(?![a-z0-9])", "uk", t)
    t = re.sub(r"(?<![a-z0-9])a[\s.\-]*i(?![a-z0-9])\.?", " ai ", t)
    t = re.sub(r"\.(?=[a-z])", " dot ", t)
    t = re.sub(r"(?<![a-z0-9])u\s+k(?![a-z0-9])", " uk ", t)
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    t = re.sub(r"\d+", lambda m: " " + say(int(m.group())) + " ", t)
    t = re.sub(r"\bone hundred\b", "a hundred", t).replace("-", " ")
    return [w for w in (re.sub(r"[^a-z0-9']", "", x).replace("'", "") for x in t.split()) if w]


def diff(want, got):
    """word errors and the word-for-word differences (private)"""
    n, ops = 0, []
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        if op != "equal":
            n += max(a1 - a0, b1 - b0); ops.append({"op": op, "script": " ".join(want[a0:a1]), "heard": " ".join(got[b0:b1])})
    return n, ops


def trim(a, sr, floor_db=-45.0, head=0.04, tail=0.12):
    hop = int(sr * 0.01); fr = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2) + 1e-12) for i in range(0, max(1, len(a) - hop), hop)])
    on = np.where(20 * np.log10(fr) > floor_db)[0]
    if len(on) == 0: return a, 0
    s = max(0, on[0] * hop - int(head * sr)); e = min(len(a), (on[-1] + 1) * hop + int(tail * sr))
    return a[s:e], s


def transcribe(model, path):
    segs, _ = model.transcribe(path, beam_size=5, language="en", word_timestamps=True, condition_on_previous_text=False)
    segs = list(segs)
    text = " ".join(s.text.strip() for s in segs).strip()
    words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for s in segs for w in (s.words or [])]
    seg = {"model": None, "text": text, "segments": [{"text": s.text, "start": round(s.start, 3), "end": round(s.end, 3),
           "words": [{"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3), "probability": round(w.probability, 3)} for w in (s.words or [])]} for s in segs]}
    return text, words, seg


def load_whisper():
    from faster_whisper import WhisperModel
    return {m: WhisperModel(m, device="cpu", compute_type="int8") for m in ("small.en", "medium.en")}


def script_texts(base):
    s = json.load(open(base / "script.json"))
    t = {p["key"]: p["text"] for p in s["paragraphs"]}
    t["ALT"] = s["alt_hook"]
    return t


def check(key, path, want_text, models):
    """both Whisper models against the script; returns (public numbers, private detail)"""
    pub, priv, segs = {}, {}, {}
    for mn, mod in models.items():
        text, words, seg = transcribe(mod, path); seg["model"] = mn; segs[mn] = seg
        n, ops = diff(norm(want_text), norm(text))
        pub[mn] = {"word_errors": n, "heard_words": len(norm(text))}
        priv[mn] = {"text": text, "words": words, "diff": ops}
    pub["script_words"] = len(norm(want_text))
    pub["whisper_pass"] = all(pub[m]["word_errors"] == 0 for m in models)
    return pub, priv, segs


def synth_mode(priv, folder, shard, out):
    out.mkdir(parents=True, exist_ok=True)
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request.json")); script = script_texts(base)
    eng = {p["key"]: p["engine_text"] for p in req["paragraphs"]}
    ref_src = priv / req["reference"]
    assert hashlib.sha256(ref_src.read_bytes()).hexdigest() == req["reference_sha256"], "reference sha256 mismatch"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ref_src), "-ac", "1", "-ar", "24000", "-t", "15", "ref-peter.wav"], check=True)
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    t0 = time.perf_counter()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3"); sr = int(m.sr)
    models = load_whisper()
    print("models loaded in %.0f s, sr %d, shard %d" % (time.perf_counter() - t0, sr, shard), flush=True)
    rows = []
    for key, seed in req["shards"][shard]:
        t1 = time.perf_counter()
        torch.manual_seed(int(seed))
        wav = m.generate(eng[key], language_id="en", audio_prompt_path="ref-peter.wav")
        raw = np.asarray(wav.squeeze(0).numpy(), dtype=np.float32).reshape(-1)
        name = "%s_seed%d" % (key, seed)
        sf.write(out / (name + ".raw.wav"), raw, sr, subtype="FLOAT")
        a, s0 = trim(raw, sr)
        sf.write(out / (name + ".wav"), a, sr, subtype="FLOAT")
        pub, pv, segs = check(key, str(out / (name + ".wav")), script[key], models)
        row = {"key": key, "seed": int(seed), "file": name + ".wav", "dur_s": round(len(a) / sr, 3), "raw_dur_s": round(len(raw) / sr, 3),
               "trim_head_s": round(s0 / sr, 3), "peak": round(float(np.abs(a).max()), 4), "clip_n": int(np.sum(np.abs(a) >= 0.99)),
               "synth_s": round(time.perf_counter() - t1, 1)}
        row.update(pub)
        print(json.dumps(row), flush=True)
        rows.append(dict(row, engine_text=eng[key], script_text=script[key], private=pv, segs=segs))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


def enc_mp3(a, sr, path):
    pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0        # peak-limit before the encode (recipe rule 5)
    tmp = str(path) + ".tmp.wav"
    sf.write(tmp, a * g, sr, subtype="FLOAT")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", tmp, "-c:a", "libmp3lame", "-b:a", "192k", str(path)], check=True)
    os.remove(tmp)
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip() or 0)
    return {"file": os.path.basename(str(path)), "dur_s": round(len(a) / sr, 3), "mp3_dur_s": round(d, 3), "peak_in": round(pk, 4), "gain": round(g, 4)}


def assemble_mode(priv, folder, shards_dir, reuse, out, label):
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request.json")); script = script_texts(base)
    deliver, pack, pdir = out / "deliver", out / "pack", out / "private"
    for d in (deliver, pack, pdir): d.mkdir(parents=True, exist_ok=True)
    rows = {}
    for f in sorted(glob.glob(os.path.join(shards_dir, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); rows[(r["key"], r["seed"])] = r
    want = [tuple(x) for sh in req["shards"] for x in sh]
    missing = [k for k in want if k not in rows]
    print("takes: %d of %d (missing %s)" % (len(want) - len(missing), len(want), missing), flush=True)
    if missing: sys.exit(2)
    sr = 24000
    models = load_whisper()
    files, readme = [], []
    # ---- owner's listening files ----
    for nm, k in (("hook-seed7", ("P1", 7)), ("hook-seed11", ("P1", 11)), ("hook-seed3", ("P1", 3)), ("hook-alt-short", ("ALT", 7)),
                  ("P5-seed3", ("P5", 3)), ("P5-seed7", ("P5", 7))):
        a, s = sf.read(rows[k]["path"], dtype="float32"); assert s == sr
        fi = enc_mp3(a, sr, deliver / (nm + ".mp3")); fi.update({"key": k[0], "seed": k[1]}); files.append(fi)
    # ---- the reused approved H03B P6/P7 (pack files, unchanged) ----
    rp = json.load(open(os.path.join(reuse, "results.json")))
    reuse_rows = {}
    for k in ("P6", "P7"):
        t = req["reuse"][k]["take"]
        r = next(x for x in rp["takes"] if x["key"] == k and x["take"] == t)
        src = os.path.join(reuse, "%s.t%d.wav" % (k, t))
        a, s = sf.read(src, dtype="float32"); assert s == sr
        pub, pv, segs = check(k, src, script[k], models)
        print("REUSE " + json.dumps(dict(key=k, take=t, dur_s=round(len(a) / sr, 3), sha256=hashlib.sha256(open(src, "rb").read()).hexdigest()[:16], **pub)), flush=True)
        reuse_rows[k] = {"a": a, "pub": pub, "private": pv, "take": t, "r": r}
        for ext in (".wav", ".words.json", ".receipt.json"):
            shutil.copy(os.path.join(reuse, "%s.t%d%s" % (k, t, ext)), pack / ("%s.t%d%s" % (k, t, ext)))
    # ---- the full voiceover: P1 seed 7, the hook pause (word to word), P2-P5, P6, P7; no tempo change anywhere ----
    F = req["full"]; order = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
    parts, tl, at = [], {"words": [], "paragraphs": {}, "sr": sr, "hook_pause_s": F["hook_pause_s"], "gap_s": F["gap_s"]}, 0.0
    pk_rows, res = {}, []
    for i, k in enumerate(order):
        if k in ("P6", "P7"):
            a = reuse_rows[k]["a"]; words = reuse_rows[k]["private"]["medium.en"]["words"]; seed = 7; src = "H03B pack %s take %d" % (req["reuse"][k]["label"], reuse_rows[k]["take"])
        else:
            r = rows[(k, F[k])]; a, _ = sf.read(r["path"], dtype="float32"); words = r["private"]["medium.en"]["words"]; seed = F[k]; src = "new (this run)"
        if i:
            g = F["gap_s"]
            if k == "P2":      # 0.9 s from the end of the hook's last word to the first word of P2 (Whisper medium.en word edges)
                prev_tail = len(parts[-1]) / sr - tl["_last_e"]; g = max(0.0, F["hook_pause_s"] - prev_tail - (words[0]["s"] if words else 0.0))
            parts.append(np.zeros(int(round(g * sr)), dtype=np.float32)); at += round(g * sr) / sr
            tl["paragraphs"][order[i - 1]]["gap_after_s"] = round(g, 3)
        for w in words:
            tl["words"].append({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + w["e"], 3), "p": k})
        tl["paragraphs"][k] = {"at": round(at, 3), "dur": round(len(a) / sr, 3), "seed": seed, "source": src}
        tl["_last_e"] = words[-1]["e"] if words else len(a) / sr
        parts.append(a); at += len(a) / sr
    tl.pop("_last_e")
    full = np.concatenate(parts); tl["total"] = round(len(full) / sr, 3)
    p1w = [w for w in tl["words"] if w["p"] == "P1"]; p2w = [w for w in tl["words"] if w["p"] == "P2"]
    tl["hook_pause_measured_s"] = round(p2w[0]["s"] - p1w[-1]["e"], 3)
    sf.write(pdir / "H30B-voiceover-full.wav", full, sr, subtype="FLOAT")
    fi = enc_mp3(full, sr, deliver / "H30B-voiceover-full.mp3"); fi.update({"key": "full", "seed": "P1 7, P2-P4 7, P5 3, P6/P7 H03B 7"}); files.insert(0, fi)
    json.dump(tl, open(deliver / "timeline-full-mp3.json", "w"), indent=1, ensure_ascii=False)
    # whisper the full file too (both models) against the whole script P1..P7
    fpub, fpv, _ = check("full", str(pdir / "H30B-voiceover-full.wav"), " ".join(script[k] for k in order), models)
    print("FULL " + json.dumps(dict(total_s=tl["total"], hook_pause_measured_s=tl["hook_pause_measured_s"], **fpub)), flush=True)
    # ---- film pack (build_film.py layout): PCM 16 as synth.py packs, take id = seed; P6/P7 copied unchanged above ----
    for k in ("P1", "P2", "P3", "P4", "P5"):
        r = rows[(k, F[k])]; a, _ = sf.read(r["path"], dtype="float32")
        pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0
        stem = "%s.t%d" % (k, F[k])
        sf.write(pack / (stem + ".wav"), a * g, sr, subtype="PCM_16")
        b, _ = sf.read(pack / (stem + ".wav"), dtype="float32")
        pub, pv, segs = check(k, str(pack / (stem + ".wav")), script[k], models)
        pk_rows[k] = pub
        print("PACK " + json.dumps(dict(key=k, take=F[k], dur_s=round(len(b) / sr, 3), **pub)), flush=True)
        json.dump(segs["medium.en"], open(pack / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        ok = pub["medium.en"]["word_errors"] == 0; oks = pub["small.en"]["word_errors"] == 0
        n = len(script[k].split()); ws = pv["medium.en"]["words"]; span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(b) / sr
        json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]},
                   "asr_match": bool(ok and oks), "asr_match_by": {"medium.en": bool(ok), "small.en": bool(oks)}, "spot_fail": False, "tempo_applied": 1.0,
                   "engine": "Chatterbox Multilingual V3 ab55923c, peter_yearsley CC0, approved recipe", "source": {"from": "new", "seed": F[k], "take": F[k]},
                   "gain": round(g, 4)}, open(pack / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        res.append({"key": k, "take": F[k], "dur_s": round(len(b) / sr, 3), "wpm_native": round(n * 60.0 / (len(b) / sr), 1), "span_wpm": round(n * 60.0 / max(0.1, span), 1),
                    "asr_match": bool(ok and oks), "sim_ref": None, "seed": F[k]})
    for k in ("P6", "P7"):
        res.append(dict(reuse_rows[k]["r"], source="H03Bv3-47645330118"))
    hp = os.path.join(reuse, "hook_pace.json")
    if os.path.exists(hp):
        shutil.copy(hp, pack / "hook_pace.json"); print("hook_pace.json carried from the H03B pack: " + json.dumps(json.load(open(hp))), flush=True)
    json.dump({"label": label, "takes": res, "assembled_from": {k: v for k, v in F.items() if k.startswith("P")}}, open(pack / "results.json", "w"), indent=1)
    # ---- the owner's report (private: transcripts and diffs) ----
    takes = []
    for (k, sd), r in sorted(rows.items()):
        takes.append({"key": k, "seed": sd, "dur_s": r["dur_s"], "peak": r["peak"], "clip_n": r["clip_n"], "script": r["script_text"], "engine_text": r["engine_text"],
                      "whisper": {m: {"text": r["private"][m]["text"], "word_errors": r[m]["word_errors"], "diff": r["private"][m]["diff"]} for m in ("small.en", "medium.en")}})
    for k in ("P6", "P7"):
        rr = reuse_rows[k]
        takes.append({"key": k, "seed": 7, "reused": req["reuse"][k]["label"], "dur_s": round(len(rr["a"]) / sr, 3), "script": script[k],
                      "whisper": {m: {"text": rr["private"][m]["text"], "word_errors": rr["pub"][m]["word_errors"], "diff": rr["private"][m]["diff"]} for m in ("small.en", "medium.en")}})
    rep = {"label": label, "files": files, "takes": takes, "full": {"total_s": tl["total"], "hook_pause_measured_s": tl["hook_pause_measured_s"],
           "paragraphs": tl["paragraphs"], "whisper": {m: {"text": fpv[m]["text"], "word_errors": fpub[m]["word_errors"], "diff": fpv[m]["diff"]} for m in ("small.en", "medium.en")}},
           "pack": pk_rows}
    json.dump(rep, open(deliver / "report.json", "w"), indent=1, ensure_ascii=False)
    print("FILES " + json.dumps([{k: f[k] for k in ("file", "dur_s", "mp3_dur_s", "peak_in", "gain")} for f in files]), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), pathlib.Path(sys.argv[5]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], pathlib.Path(sys.argv[6]), sys.argv[7])
