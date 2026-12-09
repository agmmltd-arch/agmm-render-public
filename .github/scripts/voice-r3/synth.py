"""H30B voice options round 3, phase 2 (9 Dec 2026). New engines (VoxCPM2, Zonos v0.1, Fun-CosyVoice3), each option clones ONE fixed reference
(a VoxCPM2-designed voice, or the company's own Sam reference) so every paragraph is the same voice; delivery is set per option (style text,
emotion / pitch / rate conditioning). Request: voice-r3/<R3_REQ> in the private repo.

  synth.py synth PRIVATE_DIR FOLDER ENGINE SHARD NSHARDS OUTDIR
      the takes of one shard of ENGINE's jobs (option x paragraph x seed x engine-text variant); trimmed float WAVs, both Whisper models,
      pitch, speaker similarity to the option's reference, rows.json
  synth.py assemble PRIVATE_DIR FOLDER SHARDS_DIR BASE_PACK OUTDIR RUN_ID
      per option: best take per paragraph, the hook beat after "finished", a film pack (build_film.py layout) labelled H30Br3<oid>-<run>,
      the full voiceover and the like-for-like sample (P1, hook pause, P2, "That's... AGMM." cut from P5, P7), loudness-matched copies

PRIVACY: script text, engine text and transcripts only go to OUTDIR (the workflow encrypts it). Engine calls run with stdout/stderr pointed at
/dev/null (some engines log the text they synthesise); exceptions are logged by type name only. The log carries ids and numbers only.
"""
import sys, os, json, hashlib, subprocess, time, pathlib, glob, shutil, contextlib, logging, re
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "voice-top3"))
import v3_h30b as V

_norm0 = V.norm
def _norm1(t):
    t = re.sub(r"(?<![a-z0-9])u(?:[.\s-])+k\.?(?![a-z0-9])", " uk ", t, flags=re.I)     # "U. K.", "U K", "U-K"; a bare "uk" is left alone
    return ["tonnes" if w == "tons" else w for w in _norm0(t)]
V.norm = _norm1

_tr0 = V.transcribe
def _tr1(model, path):
    """decode with soundfile + soxr instead of faster-whisper's PyAV path (some engine environments carry a PyAV without metadata_errors)"""
    if isinstance(path, str):
        import librosa
        a, s = sf.read(path, dtype="float32", always_2d=True); a = a.mean(1)
        if s != 16000: a = librosa.resample(a, orig_sr=s, target_sr=16000, res_type="soxr_hq").astype(np.float32)
        return _tr0(model, a)
    return _tr0(model, path)
V.transcribe = _tr1

SR = 24000
REQ = os.environ.get("R3_REQ", "request-r3.json")
KEYS = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
logging.disable(logging.CRITICAL)


@contextlib.contextmanager
def quiet():
    """point fds 1 and 2 at /dev/null for the duration (engine libraries may print or log the text they synthesise)"""
    sys.stdout.flush(); sys.stderr.flush()
    s1, s2 = os.dup(1), os.dup(2); dn = os.open(os.devnull, os.O_WRONLY)
    os.dup2(dn, 1); os.dup2(dn, 2)
    try:
        yield
    finally:
        sys.stdout.flush(); sys.stderr.flush()
        os.dup2(s1, 1); os.dup2(s2, 2); os.close(dn); os.close(s1); os.close(s2)


def load_req(priv, folder):
    base = priv / folder
    return base, json.load(open(base / "voice-r3" / REQ)), V.script_texts(base)


def variants(req, key, o=None):
    v = ((o or {}).get("engine_text") or {}).get(key) or req["engine_text"][key]
    return v if isinstance(v, list) else [v]


def jobs(req, engine=None):
    out = []
    for oid in sorted(req["options"]):
        o = req["options"][oid]
        if engine and o["engine"] != engine: continue
        for k in o.get("keys", KEYS):
            for vi in range(len(variants(req, k, o))):
                for s in o.get("seeds", req["seeds"]):
                    out.append((oid, k, int(s), vi))
    return out


def f0_stats(a, sr):
    try:
        import librosa
        y = librosa.resample(a.astype(np.float32), orig_sr=sr, target_sr=16000)
        f0, vf, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000, frame_length=1024)
        f = f0[np.isfinite(f0)]
        if len(f) < 10: return None, None, None
        st = 12 * np.log2(f / np.median(f))
        return round(float(np.median(f)), 1), round(float(np.std(st)), 2), round(float(np.percentile(st, 95) - np.percentile(st, 5)), 2)
    except Exception as e:
        print("f0 failed: %s" % type(e).__name__, flush=True); return None, None, None


_VENC = None
def embed(a, sr):
    global _VENC
    from resemblyzer import VoiceEncoder, preprocess_wav
    if _VENC is None:
        with quiet(): _VENC = VoiceEncoder("cpu")
    return _VENC.embed_utterance(preprocess_wav(a, source_sr=sr))


def prep_ref(src, dst, models, max_s=14.5):
    """mono 24 kHz; cut at the last word that ends by max_s (Whisper medium.en word edges); the transcript of what is kept (private)"""
    tmp = str(dst) + ".full.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-t", "30", tmp], check=True)
    text, words, _ = V.transcribe(models["medium.en"], tmp)
    keep = [w for w in words if w["e"] <= max_s] or words
    a, _ = sf.read(tmp, dtype="float32")
    end = min(len(a), int((keep[-1]["e"] + 0.15) * SR)) if keep else min(len(a), int(max_s * SR))
    a = a[:end]; f = int(0.02 * SR); a[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    sf.write(dst, a, SR, subtype="PCM_16"); os.remove(tmp)
    return " ".join(w["w"] for w in keep).strip(), round(len(a) / SR, 2)


def synth_mode(priv, folder, engine, shard, nsh, out):
    out.mkdir(parents=True, exist_ok=True)
    base, req, script = load_req(priv, folder)
    mine = jobs(req, engine)[shard::nsh]
    print("shard %s %d/%d: %d of %d takes" % (engine, shard, nsh, len(mine), len(jobs(req, engine))), flush=True)
    if not mine: return
    models = V.load_whisper()
    refs = {}
    for oid in sorted({j[0] for j in mine}):
        o = req["options"][oid]
        if o["ref"].startswith("artifact:"):      # a designed voice from the probe run, kept encrypted as an artifact (no media committed)
            _, rest = o["ref"].split(":", 1); _run, art, fn = rest.split("/", 2)
            src = pathlib.Path(os.environ["PROBE_DIR"]) / art / fn
        else:
            src = priv / o["ref"]
        assert hashlib.sha256(src.read_bytes()).hexdigest() == o["ref_sha256"], "reference sha256 mismatch " + oid
        dst = out / ("ref-%s.wav" % oid)
        rt, rd = prep_ref(src, dst, models)
        ra, _ = sf.read(dst, dtype="float32")
        refs[oid] = {"path": str(dst), "text": rt, "emb": embed(ra, SR)}
        print("ref %s ok: %.2f s" % (oid, rd), flush=True)
    import engines as E
    t0 = time.perf_counter()
    with quiet():
        e = E.ENGINES[engine]()
    print("engine %s loaded in %.0f s" % (engine, time.perf_counter() - t0), flush=True)
    rows = []
    for oid, key, seed, vi in mine:
        o = req["options"][oid]; args = dict(o.get("args", {})); t1 = time.perf_counter()
        if args.pop("ref_text", None) == "auto": args["ref_text"] = refs[oid]["text"]
        text = variants(req, key, o)[vi]
        try:
            with quiet():
                raw = e.gen(text, seed, ref=refs[oid]["path"], **args)
        except Exception as ex:
            extra = (": " + str(ex)[:200]) if isinstance(ex, ImportError) else ""     # import errors name modules, never text
            print("FAIL %s %s s%d v%d %s%s" % (oid, key, seed, vi, type(ex).__name__, extra), flush=True); continue
        a, s0 = V.trim(np.asarray(raw, dtype=np.float32), SR)
        name = "%s_%s_s%d_v%d" % (oid, key, seed, vi)
        sf.write(out / (name + ".wav"), a, SR, subtype="FLOAT")
        pub, pv, segs = V.check(key, str(out / (name + ".wav")), script[key], models)
        row = {"oid": oid, "key": key, "seed": seed, "v": vi, "file": name + ".wav", "dur_s": round(len(a) / SR, 3), "peak": round(float(np.abs(a).max()), 4),
               "clip_n": int(np.sum(np.abs(a) >= 0.99)), "synth_s": round(time.perf_counter() - t1, 1)}
        row["f0_hz"], row["f0_spread_st"], row["f0_range_st"] = f0_stats(a, SR)
        try:
            row["sim_ref"] = round(float(np.dot(embed(a, SR), refs[oid]["emb"])), 4)
        except Exception as ex:
            row["sim_ref"] = None
        row.update(pub)
        print(json.dumps(row), flush=True)
        rows.append(dict(row, private=pv, segs=segs, engine_text=text))
        json.dump({"engine": engine, "shard": shard, "rows": rows, "refs": {k: {"text": v["text"]} for k, v in refs.items()}},
                  open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ assemble ------------------------------------------------------------------
def load_rows(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); out.append(r)
    return out


def measure(r, script_text, a=None, ws=None):
    ws = ws if ws is not None else r["private"]["medium.en"]["words"]; n = len(V.norm(script_text))
    if a is None: a, _ = sf.read(r["path"], dtype="float32")
    span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(a) / SR
    gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)] if ws else []
    toks = script_text.split()
    ell = {i for i, t in enumerate(toks) if t.endswith("...")} if len(toks) == len(ws) else set()
    g_ell = max([gaps[i] for i in ell if i < len(gaps)] or [0.0])
    g_oth = max([g for i, g in enumerate(gaps) if i not in ell] or [0.0])
    return {"span_wpm": round(n * 60.0 / max(0.1, span), 1), "wpm_native": round(n * 60.0 / (len(a) / SR), 1), "max_gap_s": round(g_oth, 3),
            "ellipsis_gap_s": round(g_ell, 3), "words_aligned": len(toks) == len(ws)}


def choose(cands, P, key):
    tw = P.get("target_wpm_by_key", {}).get(key, P["target_wpm"])
    def sc(x):
        r, m = x
        long_gap = m["max_gap_s"] > P["max_gap_s"] or m["ellipsis_gap_s"] > P["max_ellipsis_gap_s"]
        low_sim = 1 if (r.get("sim_ref") is not None and r["sim_ref"] < P["min_sim"]) else 0
        return (0 if r["whisper_pass"] else 1, r["medium.en"]["word_errors"] + r["small.en"]["word_errors"], low_sim, 1 if long_gap else 0,
                1 if r["clip_n"] else 0, round(abs(m["span_wpm"] - tw) / 10.0), -(r.get("f0_spread_st") or 0))
    return sorted(cands, key=sc)


def _silences(a, lo_s, hi_s, rel_db=-38.0):
    """runs of 10 ms frames quieter than rel_db below the clip peak, inside [lo_s, hi_s]; [(start_s, end_s)]"""
    hop = int(0.01 * SR); ref = float(np.max(np.abs(a))) + 1e-9; out = []; cur = None
    for k in range(max(0, int(lo_s * SR)), min(len(a) - hop, int(hi_s * SR)), hop):
        q = 20 * np.log10(np.sqrt(np.mean(a[k:k + hop] ** 2)) / ref + 1e-9) < rel_db
        if q and cur is None: cur = k
        if not q and cur is not None: out.append((cur / SR, k / SR)); cur = None
    if cur is not None: out.append((cur / SR, min(len(a), int(hi_s * SR)) / SR))
    return out


def beat_after(a, words, after_word):
    """the longest silence (energy, not Whisper edges) between after_word and the next word, searched 0.35 s either side"""
    i = next((j for j, w in enumerate(words) if re.sub(r"[^a-z]", "", w["w"].lower()) == after_word), None)
    if i is None or i + 1 >= len(words): return None, None
    sil = _silences(a, words[i]["e"] - 0.35, words[i + 1]["s"] + 0.35)
    if not sil: return 0.0, (words[i]["e"] + words[i + 1]["s"]) / 2.0
    s0, s1 = max(sil, key=lambda x: x[1] - x[0])
    return round(s1 - s0, 3), (s0 + s1) / 2.0


def hook_beat(a, words, after_word, target_s):
    """make the silence after `after_word` at least target_s by adding zeros in the middle of the existing silence (energy-detected);
    with no silence, at the quietest 10 ms point near the word boundary, with 8 ms fades. Returns (audio, inserted_s, gap_before_s)."""
    gap, mid = beat_after(a, words, after_word)
    if gap is None: return a, 0.0, None
    if gap >= target_s: return a, 0.0, gap
    cut = int(mid * SR)
    if gap == 0.0:
        hop = int(0.01 * SR); lo, hi = max(0, cut - int(0.06 * SR)), min(len(a) - hop, cut + int(0.06 * SR))
        en = [float(np.mean(a[k:k + hop] ** 2)) for k in range(lo, hi, hop // 2)] or [0.0]
        cut = lo + int(np.argmin(en)) * (hop // 2) + hop // 2
    add = target_s - gap; f = int(0.008 * SR)
    x, y = a[:cut].copy(), a[cut:].copy()
    if gap == 0.0:
        if len(x) > f: x[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
        if len(y) > f: y[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    return np.concatenate([x, np.zeros(int(add * SR), dtype=np.float32), y]), round(add, 3), gap


def cut_tail(a, words):
    i = next((j for j, w in enumerate(words) if w["w"].lower().strip(" .,!?").startswith("that")), None)
    if i is None or i == 0: return None, None
    t = (words[i - 1]["e"] + words[i]["s"]) / 2.0
    s = int(t * SR); b = a[s:].copy(); f = int(0.015 * SR); b[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    return b, round(t, 3)


def lufs_match(x, target=-17.0, peak_db=-1.5):
    import pyloudnorm as pyln
    L = pyln.Meter(SR).integrated_loudness(x.astype(np.float64)); y = x * (10 ** ((target - L) / 20.0))
    pk = float(np.abs(y).max()); lim = 10 ** (peak_db / 20.0)
    if pk > lim:     # gentle look-ahead-free soft clip above the ceiling would colour the sound; use a short-window gain envelope instead
        env = np.maximum(np.abs(y) / lim, 1.0)
        k = int(0.005 * SR); env = np.convolve(env, np.ones(k) / k, mode="same"); env = np.maximum(env, np.abs(y) / lim)
        import scipy.ndimage as nd
        env = nd.maximum_filter1d(env, size=int(0.01 * SR)); env = nd.uniform_filter1d(env, size=int(0.01 * SR)); env = np.maximum(env, np.abs(y) / lim)
        y = y / env
    L2 = pyln.Meter(SR).integrated_loudness(y.astype(np.float64))
    return y.astype(np.float32), round(L, 2), round(L2, 2), round(20 * np.log10(float(np.abs(y).max()) + 1e-9), 2)


def assemble_mode(priv, folder, shards_dir, basep, out, run):
    base, req, script = load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    rows = load_rows(shards_dir)
    for r in rows:      # re-score every take with the current checker (run 48411857956 scored "agmm.co.uk" one word short)
        for mn in ("small.en", "medium.en"):
            n, ops = V.diff(V.norm(script[r["key"]]), V.norm(r["private"][mn]["text"]))
            r[mn]["word_errors"] = n; r["private"][mn]["diff"] = ops
        r["whisper_pass"] = all(r[mn]["word_errors"] == 0 for mn in ("small.en", "medium.en"))
    want = set(jobs(req)); have = {(r["oid"], r["key"], r["seed"], r["v"]) for r in rows}
    print("takes %d of %d (missing %d)" % (len(have & want), len(want), len(want - have)), flush=True)
    models = V.load_whisper()
    P = req["pick"]; F = req["full"]; HB = req.get("hook_beat")
    tail_text = "That's... AGMM."
    sample_script = " ".join([script["P1"], script["P2"], tail_text, script["P7"]])
    report = {"run": run, "options": {}, "rule": "per paragraph: passes small.en and medium.en word for word; speaker similarity to the option's reference >= %.2f; no pause over %.1f s (%.1f s at '...'); no clipping; nearest target pace (%s); then the wider pitch spread" % (P["min_sim"], P["max_gap_s"], P["max_ellipsis_gap_s"], json.dumps(P.get("target_wpm_by_key", {"all": P["target_wpm"]})))}
    summary = {}
    for oid in sorted(req["options"]):
        o = req["options"][oid]; label = "H30Br3%s-%s" % (oid, run)
        sel, allt = {}, []
        for k in KEYS:
            rs = [r for r in rows if r["oid"] == oid and r["key"] == k]
            ms = []
            for r in rs:
                m = measure(r, script[k]); ms.append((r, m))
                allt.append({"key": k, "seed": r["seed"], "v": r["v"], "pass": r["whisper_pass"], "dur_s": r["dur_s"], "peak": r["peak"], "clip_n": r["clip_n"],
                             "f0_hz": r.get("f0_hz"), "f0_spread_st": r.get("f0_spread_st"), "f0_range_st": r.get("f0_range_st"), "sim_ref": r.get("sim_ref"),
                             "synth_s": r.get("synth_s"), **m, "word_errors": {mn: r[mn]["word_errors"] for mn in models}, "engine_text": r.get("engine_text"),
                             "whisper": {mn: {"text": r["private"][mn]["text"], "diff": r["private"][mn]["diff"]} for mn in models}})
            sel[k] = choose(ms, P, k)[0] if ms else None
        # ---- the hook beat: a real pause after "finished" in P1 (re-checked by both Whisper models) ----
        p1 = None
        if sel["P1"] is not None and HB:
            r, m = sel["P1"]; a, _ = sf.read(r["path"], dtype="float32")
            b, add, gap0 = hook_beat(a, r["private"]["medium.en"]["words"], HB["after_word"], HB["target_s"])
            pth = os.path.join(str(out), "%s_P1_hook.wav" % oid); sf.write(pth, b, SR, subtype="FLOAT")
            pub, pv, segs = V.check("P1", pth, script["P1"], models)
            p1 = {"path": pth, "added_s": add, "gap_before_s": gap0, "pass": pub["whisper_pass"], "pv": pv, "segs": segs, "a": b}
            p1["gap_after_s"] = beat_after(b, pv["medium.en"]["words"], HB["after_word"])[0]
            if not pub["whisper_pass"] and r["whisper_pass"]: p1 = dict(p1, rejected=True)
        def take_audio(k):
            r, m = sel[k]
            if k == "P1" and p1 and not p1.get("rejected"):
                return p1["a"], p1["pv"]["medium.en"]["words"], p1["segs"], p1["pv"]
            a, _ = sf.read(r["path"], dtype="float32"); return a, r["private"]["medium.en"]["words"], r["segs"], r["private"]
        npass = {k: sum(1 for t in allt if t["key"] == k and t["pass"]) for k in KEYS}
        ok_all = all(sel[k] is not None and sel[k][0]["whisper_pass"] for k in KEYS)
        # ---- film pack (build_film.py layout); take id = 100000*option + 100*seed + variant ----
        pk = packs / label; pk.mkdir(parents=True, exist_ok=True); res = []; tl_parts, last_e = [], None
        onum = int(re.sub(r"\D", "", oid) or 0)
        for k in KEYS:
            if sel[k] is None: continue
            r, m = sel[k]; a, ws, segs, pv = take_audio(k)
            m = measure(r, script[k], a, ws)
            p_ = float(np.abs(a).max()); g = min(1.0, 0.95 / p_) if p_ > 0 else 1.0
            take = onum * 100000 + int(r["seed"]) * 100 + int(r["v"]); stem = "%s.t%d" % (k, take)
            sf.write(pk / (stem + ".wav"), a * g, SR, subtype="PCM_16")
            json.dump(segs["medium.en"], open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
            json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"],
                       "asr_variants": {"small.en": pv["small.en"]["text"]}, "asr_match": bool(r["whisper_pass"]),
                       "asr_match_by": {mn: r[mn]["word_errors"] == 0 for mn in models}, "spot_fail": False, "tempo_applied": 1.0, "gain": round(g, 4),
                       "hook_beat_added_s": (p1 or {}).get("added_s") if k == "P1" else None,
                       "engine": o["engine_desc"], "source": "run %s option %s seed %d variant %d" % (run, oid, r["seed"], r["v"])},
                      open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            res.append({"key": k, "take": take, "dur_s": round(len(a) / SR, 3), "wpm_native": m["wpm_native"], "span_wpm": m["span_wpm"],
                        "asr_match": bool(r["whisper_pass"]), "sim_ref": r.get("sim_ref"), "seed": r["seed"], "variant": r["v"]})
            if tl_parts:
                gs = F["gap_s"]
                if k == "P2": gs = max(0.0, F["hook_pause_s"] - (len(tl_parts[-1]) / SR - last_e) - (ws[0]["s"] if ws else 0.0))
                tl_parts.append(np.zeros(int(round(gs * SR)), dtype=np.float32))
            last_e = ws[-1]["e"] if ws else len(a) / SR
            tl_parts.append(a * g)
        hp = os.path.join(basep, "hook_pace.json")
        if os.path.exists(hp): shutil.copy(hp, pk / "hook_pace.json")
        json.dump({"label": label, "takes": res, "assembled_from": {"run": run, "option": oid, "engine": o["engine_desc"], "reference": o["ref"],
                   "reference_sha256": o["ref_sha256"], "args": {k: v for k, v in o.get("args", {}).items()}}}, open(pk / "results.json", "w"), indent=1, ensure_ascii=False)
        # ---- the owner's sample ----
        smp = None
        if all(sel[k] is not None for k in ("P1", "P2", "P5", "P7")):
            parts, sw = [], []
            for k in ("P1", "P2", "P5", "P7"):
                a, ws, _, _ = take_audio(k)
                if k == "P5":
                    b, tcut = cut_tail(a, ws)
                    if b is None: parts = None; break
                    a = b; ws = [dict(w, s=w["s"] - tcut, e=w["e"] - tcut) for w in ws if w["s"] >= tcut]
                if parts:
                    gs = F["gap_s"]
                    if k == "P2": gs = max(0.0, F["hook_pause_s"] - (len(parts[-1]) / SR - sw[-1]) - (ws[0]["s"] if ws else 0.0))
                    parts.append(np.zeros(int(round(gs * SR)), dtype=np.float32))
                parts.append(a); sw.append(ws[-1]["e"] if ws else len(a) / SR)
            if parts:
                x0 = np.concatenate(parts); clip0 = int(np.sum(np.abs(x0) >= 0.99)); pkv = float(np.abs(x0).max()); x = x0 * (min(1.0, 0.95 / pkv) if pkv > 0 else 1.0)
                nm = "sample-%s-%s" % (oid, o["name"])
                sf.write(deliver / (nm + ".asgen.wav"), x, SR, subtype="PCM_16")
                pub, pv, _ = V.check("sample", str(deliver / (nm + ".asgen.wav")), sample_script, models)
                xl, L0, L1, pkdb = lufs_match(x0)
                sf.write(deliver / (nm + ".wav"), xl, SR, subtype="PCM_16")
                ws = pv["medium.en"]["words"]; n = len(V.norm(sample_script))
                gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)] if ws else []
                f0, spread, rng = f0_stats(x, SR)
                # P1 pace and the hook beat as heard in the sample
                p1n = len(V.norm(script["P1"])); p1w = ws[:p1n]
                p1_wpm = round(p1n * 60.0 / max(0.1, p1w[-1]["e"] - p1w[0]["s"]), 1) if len(p1w) == p1n else None
                smp = {"file": nm + ".wav", "dur_s": round(len(x) / SR, 3), "words": n, "wpm_overall": round(n * 60.0 / (len(x) / SR), 1),
                       "span_wpm": round(n * 60.0 / max(0.1, (ws[-1]["e"] - ws[0]["s"]) if ws else len(x) / SR), 1), "longest_gap_s": round(max(gaps or [0.0]), 3),
                       "p1_span_wpm": p1_wpm, "beat_after_finished_s": beat_after(x, ws, (HB or {}).get("after_word", "finished"))[0],
                       "clip_n_before_limit": clip0, "f0_hz": f0, "f0_spread_st": spread, "f0_range_st": rng,
                       "lufs_in": L0, "lufs_out": L1, "peak_dbfs_out": pkdb,
                       "pass": pub["whisper_pass"], "word_errors": {mn: pub[mn]["word_errors"] for mn in models},
                       "whisper": {mn: {"text": pv[mn]["text"], "diff": pv[mn]["diff"]} for mn in models}}
        full = None
        if tl_parts:
            xf = np.concatenate(tl_parts); fn = "full-%s-%s" % (oid, o["name"])
            sf.write(deliver / (fn + ".chk.wav"), xf, SR, subtype="PCM_16")
            fpub, fpv, _ = V.check("full", str(deliver / (fn + ".chk.wav")), " ".join(script[k] for k in KEYS), models)
            os.remove(deliver / (fn + ".chk.wav"))
            xl, L0, L1, pkdb = lufs_match(xf)
            V.enc_mp3(xl, SR, deliver / (fn + ".mp3"))
            full = {"file": fn + ".mp3", "dur_s": round(len(xf) / SR, 3), "lufs_out": L1, "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
                    "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models}}
        picks = {k: ({"seed": sel[k][0]["seed"], "v": sel[k][0]["v"], "pass": sel[k][0]["whisper_pass"], "sim_ref": sel[k][0].get("sim_ref"), **sel[k][1],
                      "f0_spread_st": sel[k][0].get("f0_spread_st"), "f0_range_st": sel[k][0].get("f0_range_st")} if sel[k] else None) for k in KEYS}
        if p1: picks["P1_hook"] = {kk: p1.get(kk) for kk in ("added_s", "gap_before_s", "gap_after_s", "pass", "rejected")}
        report["options"][oid] = {"option": o, "label": label, "all_paragraphs_pass": ok_all, "passing_takes": npass, "picks": picks, "sample": smp, "full": full, "takes": allt}
        summary[oid] = {"label": label, "all_pass": ok_all, "passing": npass,
                        "sample": {k: smp[k] for k in ("dur_s", "wpm_overall", "span_wpm", "p1_span_wpm", "beat_after_finished_s", "longest_gap_s", "clip_n_before_limit",
                                                        "f0_hz", "f0_spread_st", "f0_range_st", "lufs_out", "peak_dbfs_out", "pass", "word_errors")} if smp else None,
                        "full": {k: full[k] for k in ("dur_s", "pass", "word_errors")} if full else None,
                        "sim_min": min([p["sim_ref"] for p in picks.values() if p and p.get("sim_ref") is not None] or [None]) if any(p and p.get("sim_ref") for p in picks.values()) else None}
        print("OPT %s %s" % (oid, json.dumps(summary[oid])), flush=True)
        json.dump(report, open(deliver / "report-r3.json", "w"), indent=1, ensure_ascii=False)
    json.dump(summary, open(deliver / "summary.json", "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]), pathlib.Path(sys.argv[7]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], pathlib.Path(sys.argv[6]), sys.argv[7])
