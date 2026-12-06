"""H03B V3 name fix (6 Dec 2026): the approved reel voice (Chatterbox Multilingual V3, CC0 peter_yearsley reference, approved recipe), with only the
engine-text spelling of the name and the seed varied, checked by a strict two-model test, then the V3b voiceover and a film pack for build_film.py.

  v3_grid.py synth PRIVATE_DIR FOLDER PARA SPELL_INDEX OUTDIR
      one grid shard: every seed in grid.json for one spelling of one paragraph; trimmed float WAVs + rows.json (OUTDIR is encrypted by the workflow)
  v3_grid.py assemble PRIVATE_DIR FOLDER GRID_DIR V3_PACK_DIR HV1_PACK_DIR OUTDIR LABEL
      ranks the grid, checks P7 seed 7 first, builds deliver/ (V3b mp3, timeline, fix mp3s, table) and pack/ (build_film.py layout)

Strict test, per take: (a) faster-whisper small.en AND medium.en: zero word errors outside the name, and the name written as the four letters
(AGMM, A.G.M.M., A-G-M-M or A G M M; "a GMM", "GMMM", "AGM" etc. fail); (b) P5 only, on the energy envelope: a pause >= 0.15 s after "into",
name span 0.9-1.8 s, exactly four letter onsets; (c) no clipping. The log carries numbers and spelling ids only, never text or transcripts.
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


def name_ok(s):
    """the four letters and nothing else: one token AGMM / A.G.M.M. / A-G-M-M, or four one-letter tokens"""
    t = [x for x in (re.sub(r"[^a-z]", "", y.lower()) for y in re.split(r"[\s,]+", s.strip())) if x]
    return t == ["agmm"] or t == ["a", "g", "m", "m"]


DOM = re.compile(r"(?:\.|\bdot\b)\s*co\b[\s,.]*(?:\.|\bdot\b)\s*u\.?\s*k\b\.?\s*$")


def transcribe(model, path):
    segs, _ = model.transcribe(path, beam_size=5, language="en", word_timestamps=True, condition_on_previous_text=False)
    segs = list(segs)
    text = " ".join(s.text.strip() for s in segs).strip()
    words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for s in segs for w in (s.words or [])]
    seg = {"model": None, "text": text, "segments": [{"text": s.text, "start": round(s.start, 3), "end": round(s.end, 3),
           "words": [{"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3), "probability": round(w.probability, 3)} for w in (s.words or [])]} for s in segs]}
    return text, words, seg


def check_p5(script, words):
    toks = [re.sub(r"[^a-z]", "", w["w"].lower()) for w in words]
    idx = [i for i, t in enumerate(toks) if t == "into"]
    if not idx:
        return {"outside_err": 99, "name_ok": False, "name": "", "into_s": None, "into_e": None, "name_p": 0.0, "name_n": 0}
    i = idx[-1]
    head = " ".join(w["w"] for w in words[:i + 1]); tail = words[i + 1:]
    want = norm(re.sub(r"\bAGMM\.?\s*$", "", script.strip(), flags=re.I))
    nm = " ".join(w["w"] for w in tail)
    return {"outside_err": errors(want, norm(head)), "name_ok": name_ok(nm), "name": nm, "into_s": words[i]["s"], "into_e": words[i]["e"],
            "name_s": tail[0]["s"] if tail else None,
            "name_p": round(float(np.mean([w["p"] for w in tail])), 3) if tail else 0.0, "name_n": len(tail)}


def check_p7(script, text, words):
    t = text.lower().strip()
    ms = list(re.finditer(r"\bat\b", t))
    if not ms:
        return {"outside_err": 99, "name_ok": False, "domain_ok": False, "name": "", "name_p": 0.0}
    a = ms[-1]; head, rest = t[:a.end()], t[a.end():]
    d = DOM.search(rest)
    want = norm(re.sub(r"\bagmm\b.*$", "", script.strip(), flags=re.I))
    nm = rest[:d.start()] if d else rest
    return {"outside_err": errors(want, norm(head)), "domain_ok": bool(d), "name_ok": bool(d) and name_ok(nm), "name": nm.strip(),
            "name_p": round(float(np.mean([w["p"] for w in words])), 3) if words else 0.0}


def envelope(a, sr, into_s, into_e, name_s=None):
    """(b) on the take's own energy: the pause is the longest silence (frames below peak-30 dB, measured over its whole extent, not clipped to the
    search window) that touches the stretch from the start of "into" to 0.15 s after Whisper's start of the name; the name runs from the end of
    that silence to the last voiced frame; letter onsets = envelope peaks inside the name at least 3 dB above the dip before them and 0.10 s apart.
    (namefix run 47642990881 searched only from "into" start + 0.12 s, which cut short any pause that Whisper's late "into" start fell inside.)"""
    hop, win = int(sr * 0.01), int(sr * 0.02)
    n = max(1, (len(a) - win) // hop)
    env = np.array([20 * np.log10(np.sqrt(np.mean(a[i * hop:i * hop + win] ** 2)) + 1e-9) for i in range(n)])
    thr = env.max() - 30.0
    last = int(np.where(env >= thr)[0][-1])
    sil = env < thr
    w0 = max(0, int(round(into_s / 0.01)))
    w1 = min(last, int(round(((name_s if name_s is not None else into_e + 0.4) + 0.15) / 0.01)))
    runs, i = [], w0
    while i <= w1:
        if sil[i]:
            j = i
            while j > 0 and sil[j - 1]: j -= 1
            k = i
            while k + 1 < last and sil[k + 1]: k += 1
            runs.append((j, k + 1)); i = k + 1
        else:
            i += 1
    runs = [r for r in runs if r[1] - r[0] >= 3]
    if runs:
        j, k = max(runs, key=lambda r: r[1] - r[0]); pause, ns = (k - j) * 0.01, k
    else:
        pause, ns = 0.0, min(last, int(round(into_e / 0.01)) + 1)
    ne = last + 1
    seg = env[ns:ne]
    if len(seg) < 5:
        return {"pause_s": round(pause, 3), "name_start": round(ns * 0.01, 3), "name_span_s": round((ne - ns) * 0.01, 3), "onsets": 0, "onset_t": [], "min_prom_db": 0.0}
    sm = np.convolve(seg, np.ones(3) / 3, mode="same"); top = sm.max()
    peaks = [k for k in range(1, len(sm) - 1) if sm[k] >= sm[k - 1] and sm[k] > sm[k + 1] and sm[k] >= top - 20]
    kept = []
    for k in peaks:
        if kept:
            dip = sm[kept[-1]:k + 1].min()
            if min(sm[kept[-1]], sm[k]) - dip < 3.0 or k - kept[-1] < 10:
                if sm[k] > sm[kept[-1]]: kept[-1] = k
                continue
        kept.append(k)
    proms = [float(min(sm[kept[x]], sm[kept[x + 1]]) - sm[kept[x]:kept[x + 1] + 1].min()) for x in range(len(kept) - 1)]
    return {"pause_s": round(pause, 3), "name_start": round(ns * 0.01, 3), "name_span_s": round((ne - ns) * 0.01, 3), "onsets": len(kept),
            "onset_t": [round((ns + k) * 0.01, 3) for k in kept], "min_prom_db": round(min(proms), 1) if proms else 0.0}


def evaluate(key, a, sr, path, script, models):
    """full strict test of one trimmed take (float array a, written at path)"""
    r = {"dur_s": round(len(a) / sr, 3), "peak": round(float(np.abs(a).max()), 4), "clip_n": int(np.sum(np.abs(a) >= 0.99))}
    r["c_pass"] = r["clip_n"] == 0
    priv, segs = {}, {}
    for mn, mod in models.items():
        text, words, seg = transcribe(mod, path); seg["model"] = mn; segs[mn] = seg
        if key == "P5": c = check_p5(script, words)
        elif key == "P7": c = check_p7(script, text, words)
        else: c = {"outside_err": errors(norm(script), norm(text)), "name_ok": True}
        priv[mn] = {"text": text, "words": words, "name": c.pop("name", "")}
        r[mn] = c
    r["a_pass"] = all(r[m]["outside_err"] == 0 and r[m]["name_ok"] for m in models)
    finish(key, r, a, sr, priv)
    return r, priv, segs


def finish(key, r, a, sr, priv):
    """(b), the overall pass and the rank score; also re-run on stored grid rows (their Whisper words are kept in the private part)"""
    if key == "P5":
        m = "medium.en" if r.get("medium.en", {}).get("into_s") is not None else "small.en"
        ref = r.get(m)
        if ref and ref.get("into_s") is not None:
            ws = priv[m]["words"]; toks = [re.sub(r"[^a-z]", "", w["w"].lower()) for w in ws]
            i = max(k for k, t in enumerate(toks) if t == "into")
            e = envelope(a, sr, ref["into_s"], ref["into_e"], ws[i + 1]["s"] if i + 1 < len(ws) else None)
        else:
            e = {"pause_s": 0.0, "name_start": None, "name_span_s": 0.0, "onsets": 0, "onset_t": [], "min_prom_db": 0.0}
        r["env"] = e
        r["b_pass"] = e["pause_s"] >= 0.15 and 0.9 <= e["name_span_s"] <= 1.8 and e["onsets"] == 4
    else:
        r["b_pass"] = True
    r["pass"] = bool(r["a_pass"] and r["b_pass"] and r["c_pass"])
    np_ = [r[m].get("name_p", 0.0) for m in ("small.en", "medium.en") if m in r]
    r["score"] = round(float(np.mean(np_)) + (0.02 * min(10.0, r["env"]["min_prom_db"]) - 0.3 * abs(r["env"]["name_span_s"] - 1.3)
                                               - 0.3 * abs(min(r["env"]["pause_s"], 0.6) - 0.3) if key == "P5" else 0.0), 4)


def public_row(r):
    """the numbers that may go to the log"""
    o = {k: r[k] for k in ("key", "spell", "seed", "dur_s", "peak", "clip_n", "a_pass", "b_pass", "c_pass", "pass", "score") if k in r}
    for m in ("small.en", "medium.en"):
        if m in r: o[m] = {k: r[m][k] for k in ("outside_err", "name_ok", "name_p") if k in r[m]}
    if "env" in r: o["env"] = {k: r["env"][k] for k in ("pause_s", "name_span_s", "onsets", "min_prom_db")}
    return o


def load_whisper():
    from faster_whisper import WhisperModel
    return {m: WhisperModel(m, device="cpu", compute_type="int8") for m in ("small.en", "medium.en")}


def synth_mode(priv, folder, para, si, out):
    out.mkdir(parents=True, exist_ok=True)
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request.json")); grid = json.load(open(base / "voice-v3" / "grid.json"))
    script = {p["key"]: p["text"] for p in json.load(open(base / "script.json"))["paragraphs"]}
    ref_src = priv / req["reference"]
    assert hashlib.sha256(ref_src.read_bytes()).hexdigest() == req["reference_sha256"], "reference sha256 mismatch"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ref_src), "-ac", "1", "-ar", "24000", "-t", "15", "ref-peter.wav"], check=True)
    sp = grid[para][si]
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    t0 = time.perf_counter()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3"); sr = int(m.sr)
    models = load_whisper()
    print("models loaded in %.0f s, sr %d; %s %s" % (time.perf_counter() - t0, sr, para, sp["id"]), flush=True)
    rows = []
    for seed in grid["seeds"]:
        t1 = time.perf_counter()
        torch.manual_seed(seed)
        wav = m.generate(sp["text"], language_id="en", audio_prompt_path="ref-peter.wav")
        raw = np.asarray(wav.squeeze(0).numpy(), dtype=np.float32).reshape(-1)
        name = "%s_%s_seed%d" % (para, sp["id"], seed)
        sf.write(out / (name + ".raw.wav"), raw, sr, subtype="FLOAT")
        a, s0 = trim(raw, sr)
        sf.write(out / (name + ".wav"), a, sr, subtype="FLOAT")
        r, pv, segs = evaluate(para, a, sr, str(out / (name + ".wav")), script[para], models)
        r.update({"key": para, "spell": sp["id"], "seed": seed, "file": name + ".wav", "trim_head_s": round(s0 / sr, 3), "synth_s": round(time.perf_counter() - t1, 1),
                  "raw_peak": round(float(np.abs(raw).max()), 4)})
        print(json.dumps(public_row(r)), flush=True)
        rows.append(dict(r, private=pv, segs=segs))
        json.dump({"para": para, "spell": sp, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


def mp3(a, sr, path):
    pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0
    tmp = str(path) + ".tmp.wav"
    sf.write(tmp, a * g, sr, subtype="FLOAT")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", tmp, "-c:a", "libmp3lame", "-b:a", "192k", str(path)], check=True)
    os.remove(tmp)
    return {"file": os.path.basename(str(path)), "dur_s": round(len(a) / sr, 3), "peak_in": round(pk, 4), "gain": round(g, 4)}


def assemble_mode(priv, folder, grid_dir, v3, hv1, out, label):
    base = priv / folder
    grid = json.load(open(base / "voice-v3" / "grid.json"))
    script = {p["key"]: p["text"] for p in json.load(open(base / "script.json"))["paragraphs"]}
    deliver, pack, pdir = out / "deliver", out / "pack", out / "private"
    for d in (deliver, pack, pdir): d.mkdir(parents=True, exist_ok=True)
    models = load_whisper()
    cand = {"P5": [], "P7": []}
    for f in sorted(glob.glob(os.path.join(grid_dir, "**", "rows.json"), recursive=True)):
        g = json.load(open(f))
        for r in g["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); cand[g["para"]].append(r)
    print("GRID takes: P5 %d, P7 %d" % (len(cand["P5"]), len(cand["P7"])), flush=True)
    sr = 24000
    for r in cand["P5"]:                 # (b) again with the current envelope(), from the stored Whisper words (no new synthesis or transcription)
        a, s = sf.read(r["path"], dtype="float32"); assert s == sr, s
        finish("P5", r, a, sr, r["private"])
        print("P5ROW " + json.dumps(public_row(r)), flush=True)
    takes, src, table = {}, {}, {}
    # ---- kept paragraphs (the approved takes of run 47639914988) and P7 seed 7, through the same strict test ----
    keep_rows = {}
    for k, kv in grid["keep"].items():
        a, s = sf.read(os.path.join(v3, kv["file"]), dtype="float32"); assert s == sr, s
        if kv.get("trim"): a, _ = trim(a, sr)
        p = str(pdir / ("keep_%s.wav" % k)); sf.write(p, a, sr, subtype="FLOAT")
        r, pv, segs = evaluate(k, a, sr, p, script[k], models)
        r.update({"key": k, "spell": "approved" if k != "P7" else "s0", "seed": kv["seed"]})
        print("KEEP " + json.dumps(public_row(r)), flush=True)
        keep_rows[k] = dict(r, private=pv, a=a)
    def rank(lst):
        ok = [r for r in lst if r["pass"]]
        return sorted(ok, key=lambda r: -r["score"])
    stop = []
    # ---- P5: best passing grid take ----
    p5 = rank(cand["P5"])
    table["P5"] = [public_row(r) for r in sorted(cand["P5"], key=lambda r: (not r["pass"], -r["score"]))]
    print("P5: %d of %d grid takes pass" % (len(p5), len(cand["P5"])), flush=True)
    tier = "full"
    if not p5 and os.environ.get("ALLOW_PAUSE_FAIL") == "1":
        # every take that passes (a) and (c) has 4 onsets in a 0.9-1.8 s name but a silence under 0.15 s after "into": the film edit pads that turn
        # gap to 0.25 s itself (build_film.py HOLD P5 "into" -0.25 -> TURN GAP), so rank those, flagged, instead of stopping
        p5 = sorted([r for r in cand["P5"] if r["a_pass"] and r["c_pass"] and r["env"]["onsets"] == 4 and 0.9 <= r["env"]["name_span_s"] <= 1.8],
                    key=lambda r: -r["score"])
        tier = "pause-fail (all other tests pass)"
        print("P5 FALLBACK: %d takes pass (a), (c), 4 onsets and the 0.9-1.8 s span, none has the 0.15 s pause; ranking those" % len(p5), flush=True)
    table["P5_tier"] = tier
    fp = os.environ.get("FORCE_P5", "").strip()      # the owner's pick by ear, "spell:seed" (6 Dec: fix B = s1:3)
    if fp:
        sp_, sd_ = fp.split(":"); forced = [r for r in cand["P5"] if r["spell"] == sp_ and r["seed"] == int(sd_)]
        assert forced, "FORCE_P5 %s not in the grid" % fp
        p5 = forced + [r for r in p5 if r is not forced[0]]; table["P5_forced"] = fp
        print("P5 FORCED (owner pick): %s, strict a=%s c=%s onsets=%s" % (fp, forced[0]["a_pass"], forced[0]["c_pass"], forced[0]["env"]["onsets"]), flush=True)
    if not p5: stop.append("P5: no grid take passes the strict test")
    # ---- P7: seed 7 first, else the grid ----
    p7k = keep_rows["P7"]
    p7 = rank(cand["P7"])
    table["P7_seed7"] = public_row(p7k)
    table["P7"] = [public_row(r) for r in sorted(cand["P7"], key=lambda r: (not r["pass"], -r["score"]))]
    print("P7 seed 7 strict: %s; P7 grid: %d of %d pass" % ("PASS" if p7k["pass"] else "FAIL", len(p7), len(cand["P7"])), flush=True)
    if not p7k["pass"] and not p7: stop.append("P7: seed 7 fails and no grid take passes")
    # fix mp3s for Adam (top three, even when only some are needed)
    files = []
    for key, lst in (("P5", p5), ("P7", [] if p7k["pass"] else p7)):
        for tag, r in zip("ABC", lst[:3]):
            a, _ = sf.read(r["path"], dtype="float32")
            fi = mp3(a, sr, deliver / ("H03B-%s-fix-%s.mp3" % (key, tag))); fi.update({"spell": r["spell"], "seed": r["seed"]}); files.append(fi)
            table.setdefault(key + "_fix", []).append(dict(public_row(r), tag=tag, heard={m: r["private"][m]["name"] for m in r["private"]}))
    if stop:
        json.dump({"stop": stop, "table": table, "files": files}, open(deliver / "report-v3b.json", "w"), indent=1, ensure_ascii=False)
        print("STOP: " + "; ".join(stop), flush=True)
        sys.exit(2)
    choice = {"P5": p5[0], "P7": p7k if p7k["pass"] else p7[0]}
    # ---- the V3b voiceover ----
    order = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
    for k in order:
        if k in choice and not (k == "P7" and choice[k] is p7k):
            a, _ = sf.read(choice[k]["path"], dtype="float32"); src[k] = {"from": "grid", "spell": choice[k]["spell"], "seed": choice[k]["seed"], "take": 100 * (int(choice[k]["spell"][1:]) + 1) + choice[k]["seed"]}
        else:
            a = keep_rows[k]["a"]; src[k] = {"from": "run 47639914988", "spell": keep_rows[k]["spell"], "seed": keep_rows[k]["seed"], "take": keep_rows[k]["seed"]}
        takes[k] = a
    gap = float(grid.get("gap_s", 0.30)); parts, tl, at = [], {"words": [], "paragraphs": {}, "gap_s": gap, "sr": sr}, 0.0
    # ---- film pack: PCM 16 (as synth.py packs), checked again as written ----
    rows, pk_rows = [], {}
    for k in order:
        a = takes[k]; pk = float(np.abs(a).max()); g = min(1.0, 0.95 / pk) if pk > 0 else 1.0
        stem = "%s.t%d" % (k, src[k]["take"])
        sf.write(pack / (stem + ".wav"), a * g, sr, subtype="PCM_16")
        b, _ = sf.read(pack / (stem + ".wav"), dtype="float32")
        r, pv, segs = evaluate(k, b, sr, str(pack / (stem + ".wav")), script[k], models)
        r.update({"key": k, "spell": src[k]["spell"], "seed": src[k]["seed"]}); pk_rows[k] = public_row(r)
        print("PACK " + json.dumps(pk_rows[k]), flush=True)
        json.dump(segs["medium.en"], open(pack / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        ok = r["medium.en"]["outside_err"] == 0 and r["medium.en"]["name_ok"]; oks = r["small.en"]["outside_err"] == 0 and r["small.en"]["name_ok"]
        n = len(script[k].split()); ws = pv["medium.en"]["words"]; span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(b) / sr
        json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]},
                   "asr_match": bool(ok and oks), "asr_match_by": {"medium.en": bool(ok), "small.en": bool(oks)}, "spot_fail": False, "tempo_applied": 1.0,
                   "engine": "Chatterbox Multilingual V3 ab55923c, peter_yearsley CC0, approved recipe", "source": src[k], "strict": pk_rows[k], "gain": round(g, 4)},
                  open(pack / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        rows.append({"key": k, "take": src[k]["take"], "dur_s": round(len(b) / sr, 3), "wpm_native": round(n * 60.0 / (len(b) / sr), 1), "span_wpm": round(n * 60.0 / max(0.1, span), 1),
                     "asr_match": bool(ok and oks), "sim_ref": None, "seed": src[k]["seed"], "spell": src[k]["spell"]})
        # timeline of the V3b listening file (the float take, same words)
        for w in ws:
            tl["words"].append({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + w["e"], 3), "p": k})
        tl["paragraphs"][k] = {"at": round(at, 3), "dur": round(len(a) / sr, 3), "seed": src[k]["seed"], "spell": src[k]["spell"], "source": src[k]["from"]}
        parts.append(a); at += len(a) / sr
        if k != order[-1]: parts.append(np.zeros(int(gap * sr), dtype=np.float32)); at += gap
    full = np.concatenate(parts); tl["total"] = round(len(full) / sr, 3)
    sf.write(pdir / "H03B-full-v3b.wav", full, sr, subtype="FLOAT")
    files.insert(0, mp3(full, sr, deliver / (os.environ.get("FULL_NAME", "H03B-full-v3b") + ".mp3")))
    json.dump(tl, open(deliver / "timeline-v3b.json", "w"), indent=1, ensure_ascii=False)
    hp = os.path.join(hv1, "hook_pace.json") if hv1 else ""
    if hp and os.path.exists(hp):
        shutil.copy(hp, pack / "hook_pace.json"); print("hook_pace.json carried from the H03Bv1 pack: " + json.dumps(json.load(open(hp))), flush=True)
    else:
        print("hook_pace.json: none (V4/V5 hook defaults)", flush=True)
    json.dump({"label": label, "takes": rows, "assembled_from": src}, open(pack / "results.json", "w"), indent=1)
    rep = {"label": label, "total_s": tl["total"], "paragraph_at": {k: v["at"] for k, v in tl["paragraphs"].items()}, "source": src, "files": files,
           "pack_strict": pk_rows, "table": table, "choice": {k: {"spell": src[k]["spell"], "seed": src[k]["seed"]} for k in ("P5", "P7")}}
    json.dump(rep, open(deliver / "report-v3b.json", "w"), indent=1, ensure_ascii=False)
    print("SUMMARY " + json.dumps({k: rep[k] for k in ("label", "total_s", "paragraph_at", "source", "choice")}), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], pathlib.Path(sys.argv[7]), sys.argv[8])
