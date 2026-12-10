"""H30B final voice, round 4 (10 Dec 2026): option 4 of round 3 ONLY (VoxCPM2 cloning the company's hash-locked Sam reference), delivery round.
The owner picked option 4 and asked to "improve the delivery ... hit and miss ... the cadence". This round optimises CONSISTENCY ACROSS the
seven paragraphs and natural rhythm WITHIN each, not the best score per paragraph.

  synth4.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
      one shard of the request's units. A unit is one paragraph, or a natural group (P1+P2, P3+P4, P6+P7) read as ONE pass and split on the
      measured silence between the paragraphs, under one delivery config (b: controllable cloning with a steady-pace style; c / c2: VoxCPM2
      continuation of the Sam reference itself, prompt audio + its transcript, so every paragraph continues the same performance)
  synth4.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OLD_SHARDS_DIR BASE_PACK OUTDIR RUN_ID
      hard gates (both Whisper models word for word, similarity, clipping, pauses), then the SET of takes that minimises paragraph-to-paragraph
      jumps (pace, median pitch, pitch spread, loudness, similarity) by dynamic programming over P1..P7; the round-3 option-4 picks are
      measured the same way for the before/after table. Film pack (build_film.py layout), full narration, the 17 s comparison sample.

PRIVACY as round 3: script text, engine text, transcripts and audio only go to OUTDIR (the workflow encrypts it). Engine calls run with fds 1/2 at
/dev/null; exceptions are logged by type name only; the log carries ids and numbers only.
"""
import sys, os, json, hashlib, time, pathlib, glob, shutil, re
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "voice-r3"), os.path.join(HERE, "..", "voice-top3")]
os.environ.setdefault("R3_REQ", "request-r3b.json")
import synth as S          # round-3 helpers: quiet(), prep_ref(), embed(), f0_stats(), _silences(), beat_after(), hook_beat(), cut_tail(), lufs_match(); V = v3_h30b
V = S.V
SR = 24000
KEYS = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
CFG_I = {"b": 1, "c": 2, "c2": 3}


def nw(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def load_req(priv, folder):
    base = priv / folder
    return base, json.load(open(base / "voice-r4" / os.environ.get("R4_REQ", "request-r4.json"))), V.script_texts(base)


def jobs(req):
    out = []
    for ui, u in enumerate(req["units"]):
        for s in u["seeds"]:
            out.append((ui, tuple(u["keys"]), u["config"], int(s)))
    return out


def take_id(ui, cfg, seed):
    return 4000000 + CFG_I[cfg] * 100000 + ui * 1000 + int(seed)


# ------------------------------------------------------------------ synth ------------------------------------------------------------------
def split_points(a, words, counts):
    """cut times between paragraphs of a group take: the word where the running count of normalised script tokens reaches each paragraph's
    length, then the middle of the longest energy silence between that word and the next (else the quietest 10 ms there). None if the
    transcript cannot be lined up with the paragraph lengths."""
    run, ends, need = 0, [], list(np.cumsum(counts)[:-1])
    for i, w in enumerate(words):
        run += len(V.norm(w["w"]))
        if need and run == need[0]:
            ends.append(i); need.pop(0)
        elif need and run > need[0]:
            return None
    if need: return None
    cuts = []
    for i in ends:
        if i + 1 >= len(words): return None
        lo, hi = words[i]["e"] - 0.08, words[i + 1]["s"] + 0.08
        sil = S._silences(a, lo, hi)
        if sil:
            s0, s1 = max(sil, key=lambda x: x[1] - x[0]); cuts.append(((s0 + s1) / 2.0, round(s1 - s0, 3)))
        else:
            hop = int(0.01 * SR); k0, k1 = int(words[i]["e"] * SR), max(int(words[i]["e"] * SR) + hop, int(words[i + 1]["s"] * SR))
            en = [float(np.mean(a[k:k + hop] ** 2)) for k in range(k0, k1, hop // 2)] or [0.0]
            cuts.append(((k0 + int(np.argmin(en)) * (hop // 2) + hop // 2) / SR, 0.0))
    return cuts


def fade(x, fi=0.010, fo=0.025):
    x = x.copy(); a, b = int(fi * SR), int(fo * SR)
    if len(x) > a: x[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    if len(x) > b: x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)
    return x


def synth_mode(priv, folder, shard, nsh, out):
    out.mkdir(parents=True, exist_ok=True)
    base, req, script = load_req(priv, folder)
    mine = jobs(req)[shard::nsh]
    print("shard %d/%d: %d of %d units" % (shard, nsh, len(mine), len(jobs(req))), flush=True)
    if not mine: return
    models = V.load_whisper()
    src = priv / req["ref"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == req["ref_sha256"], "reference sha256 mismatch"
    ref = out / "ref-sam.wav"
    rt, rd = S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    print("ref ok: %.2f s" % rd, flush=True)
    import engines as E
    t0 = time.perf_counter()
    with S.quiet():
        e = E.ENGINES["voxcpm2"]()
    print("engine loaded in %.0f s" % (time.perf_counter() - t0), flush=True)
    rows = []
    for ui, keys, cfg, seed in mine:
        args = dict(req["configs"][cfg]); t1 = time.perf_counter()
        if args.pop("ref_text", None) == "auto": args["ref_text"] = rt
        text = " ".join(req["engine_text"][k] for k in keys)
        try:
            with S.quiet():
                raw = e.gen(text, seed, ref=str(ref), **args)
        except Exception as ex:
            extra = (": " + str(ex)[:200]) if isinstance(ex, ImportError) else ""
            print("FAIL u%d %s s%d %s%s" % (ui, cfg, seed, type(ex).__name__, extra), flush=True); continue
        a, _ = V.trim(np.asarray(raw, dtype=np.float32), SR)
        gid = take_id(ui, cfg, seed); synth_s = round(time.perf_counter() - t1, 1)
        parts = [(keys[0], a, None)]
        if len(keys) > 1:
            gname = "g%d.wav" % gid; sf.write(out / gname, a, SR, subtype="FLOAT")
            _, words, _ = V.transcribe(models["medium.en"], str(out / gname))
            cuts = split_points(a, words, [len(V.norm(script[k])) for k in keys])
            if cuts is None:
                print("SPLITFAIL u%d %s s%d" % (ui, cfg, seed), flush=True); os.remove(out / gname); continue
            edges = [0] + [int(c * SR) for c, _ in cuts] + [len(a)]
            parts = []
            for j, k in enumerate(keys):
                p, _ = V.trim(a[edges[j]:edges[j + 1]], SR)
                parts.append((k, fade(p, 0.005, 0.015), cuts[j - 1][1] if j else None))
            os.remove(out / gname)
        for j, (k, p, gap_before) in enumerate(parts):
            name = "t%d_%s" % (gid, k)
            sf.write(out / (name + ".wav"), p, SR, subtype="FLOAT")
            pub, pv, segs = V.check(k, str(out / (name + ".wav")), script[k], models)
            row = {"take": gid, "unit": ui, "keys": list(keys), "key": k, "part": j, "cfg": cfg, "seed": seed, "file": name + ".wav",
                   "dur_s": round(len(p) / SR, 3), "peak": round(float(np.abs(p).max()), 4), "clip_n": int(np.sum(np.abs(p) >= 0.99)),
                   "synth_s": synth_s, "group_gap_before_s": gap_before}
            try:
                row["sim_ref"] = round(float(np.dot(S.embed(p, SR), remb)), 4)
            except Exception:
                row["sim_ref"] = None
            row.update(pub)
            print(json.dumps(row), flush=True)
            rows.append(dict(row, private=pv, segs=segs, engine_text=text))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ measure ------------------------------------------------------------------
def lufs(x):
    import pyloudnorm as pyln
    try:
        v = pyln.Meter(SR, block_size=0.4).integrated_loudness(x.astype(np.float64))
        return round(float(v), 2) if np.isfinite(v) else None
    except Exception:
        return None


def f0_track(a):
    import librosa
    y = librosa.resample(a.astype(np.float32), orig_sr=SR, target_sr=16000)
    f0, _, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000, frame_length=1024, hop_length=256)
    return f0, 256 / 16000.0


def ell_words(text):
    """normalised words that carry the script's '...' (designed pauses)"""
    return [nw(t) for t in text.split() if t.endswith("...")]


def sentence_ends(text):
    return [nw(t) for t in text.split() if t.endswith(".") and not t.endswith("...")]


def measure_take(key, a, ws, script_text, f0=None):
    """consistency numbers for one paragraph take (audio a, Whisper medium.en words ws)"""
    m = {}
    n = len(V.norm(script_text))
    span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(a) / SR
    # designed pauses: the energy silence after each '...' word
    dp = {}
    for w in ell_words(script_text):
        g, _ = S.beat_after(a, ws, w)
        dp[w] = g
    m["designed_pauses_s"] = dp
    m["speech_wpm"] = round(n * 60.0 / max(0.1, span - sum(v for v in dp.values() if v)), 1)
    m["span_wpm"] = round(n * 60.0 / max(0.1, span), 1)
    # other silences inside the speech (energy), away from the '...' words
    ex = []
    for i, w in enumerate(ws[:-1]):
        if nw(w["w"]) in dp: ex.append((w["e"] - 0.4, ws[i + 1]["s"] + 0.4))
    sil = [(s0, s1) for s0, s1 in S._silences(a, ws[0]["s"], ws[-1]["e"]) if not any(s0 < b and s1 > a_ for a_, b in ex)] if ws else []
    m["max_other_pause_s"] = round(max([s1 - s0 for s0, s1 in sil] or [0.0]), 3)
    # word-rate spikes: any 3-word window faster than 1.6x the paragraph's median 3-word rate
    rates = [3 * 60.0 / max(0.05, ws[i + 2]["e"] - ws[i]["s"]) for i in range(len(ws) - 2)]
    med = float(np.median(rates)) if rates else 0.0
    m["rate_med_wpm"] = round(med, 1); m["rate_max_ratio"] = round(max(rates) / med, 2) if rates and med else None
    m["spike"] = bool(rates and med and max(rates) > 1.6 * med)
    # pitch: median, spread, and the fall at each statement's last word
    if f0 is None: f0 = f0_track(a)
    tr, hop = f0
    ok = np.isfinite(tr)
    if ok.sum() >= 10:
        med_hz = float(np.median(tr[ok])); st = 12 * np.log2(tr[ok] / med_hz)
        m["f0_hz"] = round(med_hz, 1); m["f0_spread_st"] = round(float(np.std(st)), 2)
        m["f0_range_st"] = round(float(np.percentile(st, 95) - np.percentile(st, 5)), 2)
        falls, ends = [], sentence_ends(script_text)
        idx = [i for i, w in enumerate(ws) if w["w"].rstrip().endswith((".", "!")) and not w["w"].rstrip().endswith("...")]
        if not idx and ws: idx = [len(ws) - 1]
        for i in idx:
            s, e = ws[i]["s"], ws[i]["e"]
            k0, k1 = int(s / hop), int(e / hop) + 1
            seg = tr[k0:k1]; seg = seg[np.isfinite(seg)]
            pre = tr[max(0, int((s - 1.0) / hop)):k0]; pre = pre[np.isfinite(pre)]
            if len(seg) >= 3:
                tail = seg[-max(2, len(seg) * 2 // 5):]
                refv = np.median(pre) if len(pre) >= 3 else med_hz
                falls.append(round(float(12 * np.log2(np.median(tail) / refv)), 2))
        m["final_drop_st"] = falls
        m["falls_frac"] = round(sum(1 for x in falls if x < 0) / len(falls), 2) if falls else None
    else:
        m.update(f0_hz=None, f0_spread_st=None, f0_range_st=None, final_drop_st=[], falls_frac=None)
    m["lufs_raw"] = lufs(a)
    return m


def set_gap(a, ws, word, lo, hi):
    """bring the energy silence after `word` into [lo, hi]: zeros added in the middle of the silence (or at the quietest 10 ms point with 8 ms
    fades when there is none), or the middle of a too-long silence removed. Returns (audio, before_s, after_s)."""
    g, mid = S.beat_after(a, ws, word)
    if g is None: return a, None, None
    if lo <= g <= hi: return a, g, g
    if g < lo:
        b, add, _ = S.hook_beat(a, ws, word, lo)
        return b, g, round(g + add, 3)
    c = int(mid * SR); rm = int((g - hi) * SR)
    return np.concatenate([a[:c - rm // 2], a[c - rm // 2 + rm:]]), g, hi


# ------------------------------------------------------------------ assemble ------------------------------------------------------------------
def load_rows(d, oid=None):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            if oid and r.get("oid") != oid: continue
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); out.append(r)
    return out


def rescore(r, script):
    for mn in ("small.en", "medium.en"):
        n, ops = V.diff(V.norm(script[r["key"]]), V.norm(r["private"][mn]["text"]))
        r[mn]["word_errors"] = n; r["private"][mn]["diff"] = ops
    r["whisper_pass"] = all(r[mn]["word_errors"] == 0 for mn in ("small.en", "medium.en"))


def stats(seq):
    """paragraph-to-paragraph consistency of a chosen set: per metric the largest adjacent jump, the mean adjacent jump and the SD"""
    out = {}
    for f, sc in (("speech_wpm", 1), ("f0_st", 1), ("f0_spread_st", 1), ("lufs_raw", 1), ("sim_ref", 1)):
        v = [x[f] for x in seq if x.get(f) is not None]
        if len(v) < 2: out[f] = None; continue
        d = [abs(v[i + 1] - v[i]) for i in range(len(v) - 1)]
        out[f] = {"max_jump": round(max(d), 3), "mean_jump": round(float(np.mean(d)), 3), "sd": round(float(np.std(v)), 3),
                  "min": round(min(v), 3), "max": round(max(v), 3)}
    return out


def assemble_mode(priv, folder, shards_dir, old_dir, basep, out, run):
    base, req, script = load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    rows = load_rows(shards_dir)
    old = load_rows(old_dir, "o4") if old_dir and os.path.isdir(old_dir) else []
    for r in old:      # round-3 option-4 takes: same reference, original style (config "a"); take ids as round 3 (400000 + 100*seed + variant)
        r["cfg"] = "a"; r["take"] = 400000 + int(r["seed"]) * 100 + int(r["v"]); r["unit"] = -1; r["keys"] = [r["key"]]; r["part"] = 0
        r["group_gap_before_s"] = None
    allr = rows + old
    for r in allr: rescore(r, script)
    print("takes: new %d, round-3 option 4 %d; passing both Whisper models: new %d, old %d" % (
        len(rows), len(old), sum(r["whisper_pass"] for r in rows), sum(r["whisper_pass"] for r in old)), flush=True)
    G = req["gates"]
    # ---- measure every passing take (and the round-3 picks, pass or not, for the before column) ----
    before_ids = {k: 400000 + int(v[0]) * 100 + int(v[1]) for k, v in req["before"].items()}
    cands = {k: [] for k in KEYS}; meas = {}
    for r in allr:
        is_before = r["cfg"] == "a" and before_ids.get(r["key"]) == r["take"]
        if not (r["whisper_pass"] or is_before): continue
        a, _ = sf.read(r["path"], dtype="float32")
        ws = r["private"]["medium.en"]["words"]
        m = measure_take(r["key"], a, ws, script[r["key"]])
        m["sim_ref"] = r.get("sim_ref"); m["clip_n"] = r["clip_n"]
        meas[(r["take"], r["key"])] = m
        gate = []
        if not r["whisper_pass"]: gate.append("words")
        if (r.get("sim_ref") or 0) < G["min_sim"]: gate.append("sim")
        if r["clip_n"]: gate.append("clip")
        if m["max_other_pause_s"] > G["max_other_pause_s"]: gate.append("pause")
        m["gate_fail"] = gate
        if not gate: cands[r["key"]].append((r, m))
    print("candidates after the hard gates: " + json.dumps({k: len(v) for k, v in cands.items()}), flush=True)
    relaxed = []
    for k in KEYS:      # no take clears every gate: fall back to the word-perfect takes (the words gate is never relaxed) and say so
        if not cands[k]:
            cands[k] = [(r, meas[(r["take"], k)]) for r in allr if r["key"] == k and r["whisper_pass"] and (r["take"], k) in meas]
            if cands[k]: relaxed.append(k)
    if relaxed: print("GATES RELAXED (words kept) for %s" % relaxed, flush=True)
    # pooled medians (targets for the whole read): pace from the request, pitch / spread / loudness from the candidates
    pool = [m for k in KEYS for _, m in cands[k]]
    f0_ref = float(np.median([m["f0_hz"] for m in pool if m.get("f0_hz")])) if pool else 100.0
    for m in meas.values():
        m["f0_st"] = round(12 * np.log2(m["f0_hz"] / f0_ref), 2) if m.get("f0_hz") else None
    spread_ref = float(np.median([m["f0_spread_st"] for m in pool if m.get("f0_spread_st") is not None] or [5.0]))
    lufs_ref = float(np.median([m["lufs_raw"] for m in pool if m.get("lufs_raw") is not None] or [-20.0]))
    W = req["weights"]; tw = req["target_wpm"]; DP = req["designed_pause_s"]

    def unary(k, r, m):
        c = W["wpm"] * ((m["speech_wpm"] - tw.get(k, tw["all"])) / 10.0) ** 2
        c += W["f0"] * (m["f0_st"] or 0) ** 2 / 4.0 + W["spread"] * ((m["f0_spread_st"] or spread_ref) - spread_ref) ** 2 / 4.0
        c += W["lufs"] * ((m["lufs_raw"] or lufs_ref) - lufs_ref) ** 2 / 9.0
        c += W["sim"] * (1.0 - (r.get("sim_ref") or 0)) * 10.0
        c += W["spike"] * (1.0 if m["spike"] else 0.0)
        c += W["fall"] * (1.0 - (m["falls_frac"] if m.get("falls_frac") is not None else 0.5))
        for w, g in m["designed_pauses_s"].items():      # '...' beats outside the window cost (they are corrected afterwards, but a natural one wins)
            lo, hi = DP.get(k, DP["all"])
            if g is None or g < lo or g > hi: c += W["designed_pause"]
        return c

    def pair(k0, x, k1, y):
        (r0, m0), (r1, m1) = x, y
        c = W["j_wpm"] * ((m1["speech_wpm"] - m0["speech_wpm"]) / 10.0) ** 2
        c += W["j_f0"] * ((m1["f0_st"] or 0) - (m0["f0_st"] or 0)) ** 2
        c += W["j_spread"] * ((m1["f0_spread_st"] or 0) - (m0["f0_spread_st"] or 0)) ** 2
        c += W["j_lufs"] * (((m1["lufs_raw"] or 0) - (m0["lufs_raw"] or 0)) / 2.0) ** 2
        c += W["j_sim"] * (((r1.get("sim_ref") or 0) - (r0.get("sim_ref") or 0)) / 0.03) ** 2
        if r0["cfg"] != "a" and r0["take"] == r1["take"]: c -= W["same_pass_bonus"]      # two paragraphs of ONE read
        return c

    # ---- the set: dynamic programming over P1..P7 (unary + adjacent-pair costs) ----
    missing = [k for k in KEYS if not cands[k]]
    if missing:
        print("NO CANDIDATE for %s: the set cannot be built" % missing, flush=True)
    best = [{i: (unary(KEYS[0], *x), None) for i, x in enumerate(cands[KEYS[0]])}]
    for ki in range(1, len(KEYS)):
        k0, k1 = KEYS[ki - 1], KEYS[ki]; cur = {}
        for j, y in enumerate(cands[k1]):
            u = unary(k1, *y)
            opts = [(best[-1][i][0] + pair(k0, cands[k0][i], k1, y) + u, i) for i in best[-1]]
            if opts: cur[j] = min(opts)
        best.append(cur)
    sel = {}
    if best[-1]:
        j = min(best[-1], key=lambda i: best[-1][i][0]); total_cost = best[-1][j][0]
        for ki in range(len(KEYS) - 1, -1, -1):
            sel[KEYS[ki]] = cands[KEYS[ki]][j]; j = best[ki][j][1]
    else:
        total_cost = None
    # ---- the before set (round-3 option-4 picks) ----
    bef = {}
    for k in KEYS:
        r = next((x for x in old if x["key"] == k and x["take"] == before_ids.get(k)), None)
        if r is not None and (r["take"], k) in meas: bef[k] = (r, meas[(r["take"], k)])

    def row_of(k, r, m):
        return {"key": k, "take": r["take"], "cfg": r["cfg"], "seed": r["seed"], "unit": r.get("unit"), "pass": r["whisper_pass"],
                "speech_wpm": m["speech_wpm"], "span_wpm": m["span_wpm"], "f0_hz": m.get("f0_hz"), "f0_st": m.get("f0_st"),
                "f0_spread_st": m.get("f0_spread_st"), "f0_range_st": m.get("f0_range_st"), "lufs_raw": m.get("lufs_raw"), "sim_ref": r.get("sim_ref"),
                "designed_pauses_s": m["designed_pauses_s"], "max_other_pause_s": m["max_other_pause_s"], "rate_max_ratio": m["rate_max_ratio"],
                "spike": m["spike"], "falls_frac": m.get("falls_frac"), "final_drop_st": m.get("final_drop_st"), "dur_s": r["dur_s"], "gate_fail": m.get("gate_fail")}
    after_rows = [row_of(k, *sel[k]) for k in KEYS if k in sel]
    before_rows = [row_of(k, *bef[k]) for k in KEYS if k in bef]

    # ---- the chosen takes: designed pauses into their windows, per-paragraph loudness, fades, re-checked by both Whisper models ----
    final = {}

    def finalize(k, r):
        a, _ = sf.read(r["path"], dtype="float32"); ws = r["private"]["medium.en"]["words"]; edits = []
        lo, hi = DP.get(k, DP["all"])
        for w in ell_words(script[k]):
            a2, g0, g1 = set_gap(a, ws, w, lo, hi)
            if g0 is not None and a2 is not a:
                p = os.path.join(str(out), "fix_%s.wav" % k); sf.write(p, a2, SR, subtype="FLOAT")
                pub, pv, _ = V.check(k, p, script[k], models)
                if pub["whisper_pass"]:
                    a, ws = a2, pv["medium.en"]["words"]; edits.append({"word_idx": ell_words(script[k]).index(w), "from_s": g0, "to_s": g1})
                else:
                    edits.append({"word_idx": ell_words(script[k]).index(w), "from_s": g0, "to_s": None, "rejected": "words"})
        for mode in ("limited+fades", "gain only"):      # the loudness step and the fades must not cost a word; else plain gain, no fades
            if mode == "limited+fades":
                x, L0, L1, pk = S.lufs_match(a, req["para_lufs"], -1.5); x = fade(x)
            else:
                import pyloudnorm as pyln
                L0 = round(pyln.Meter(SR).integrated_loudness(a.astype(np.float64)), 2); g = 10 ** ((req["para_lufs"] - L0) / 20.0)
                g = min(g, 0.89 / max(1e-6, float(np.abs(a).max()))); x = (a * g).astype(np.float32); L1 = lufs(x); pk = round(20 * np.log10(float(np.abs(x).max()) + 1e-9), 2)
            p = os.path.join(str(out), "final_%s.wav" % k); sf.write(p, x, SR, subtype="FLOAT")
            pub, pv, segs = V.check(k, p, script[k], models)
            if pub["whisper_pass"]: break
        mf = measure_take(k, x, pv["medium.en"]["words"], script[k])
        return {"a": x, "words": pv["medium.en"]["words"], "segs": segs, "pv": pv, "pub": pub, "r": r, "edits": edits, "m": mf,
                "lufs_in": L0, "lufs_out": L1, "peak_db": pk, "level_mode": mode}

    for ki, k in enumerate(KEYS):
        if k not in sel: continue
        # the set's pick first; if its final check fails, the other candidates in order of cost against the chosen neighbours
        def local(x):
            c = unary(k, *x)
            if ki > 0 and KEYS[ki - 1] in sel: c += pair(KEYS[ki - 1], sel[KEYS[ki - 1]], k, x)
            if ki + 1 < len(KEYS) and KEYS[ki + 1] in sel: c += pair(k, x, KEYS[ki + 1], sel[KEYS[ki + 1]])
            return c
        order = [sel[k]] + sorted([x for x in cands[k] if x[0] is not sel[k][0]], key=local)
        f = None
        for rank, (r, m) in enumerate(order[:12]):
            f = finalize(k, r); f["rank"] = rank
            if f["pub"]["whisper_pass"]: break
        if rank: sel[k] = order[rank]
        final[k] = f
        print("FINAL %s take %d %s pass=%s rank=%d level=%s wpm=%.1f dur=%.2f edits=%d" % (k, f["r"]["take"], f["r"]["cfg"], f["pub"]["whisper_pass"], f["rank"], f["level_mode"], f["m"]["speech_wpm"], len(f["a"]) / SR, len(f["edits"])), flush=True)
    after_rows = [row_of(k, *sel[k]) for k in KEYS if k in sel]

    # ---- full narration: word-to-word gaps; a pair from ONE read keeps its own measured gap (clamped) ----
    GP = req["gaps_s"]; parts, tl, at, joins = [], {"words": [], "paragraphs": {}}, 0.0, []
    prev = None
    for k in KEYS:
        if k not in final: continue
        f = final[k]; a, ws = f["a"], f["words"]
        if prev is not None:
            pk_, pa, pws = prev
            g = GP.get(k, GP["all"])
            if f["r"]["take"] == final[pk_]["r"]["take"] and f["r"].get("group_gap_before_s") is not None:
                g = min(GP["same_read_max"], max(GP["same_read_min"], f["r"]["group_gap_before_s"]))
            tail = len(parts[-1]) / SR - pws[-1]["e"]; head = ws[0]["s"]
            z = max(0.0, g - tail - head)
            parts.append(np.zeros(int(round(z * SR)), dtype=np.float32)); at += round(z * SR) / SR
            tl["paragraphs"][pk_]["gap_after_s"] = round(g, 3); joins.append(round(at, 3))
        for w in ws:
            tl["words"].append({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + w["e"], 3), "p": k})
        tl["paragraphs"][k] = {"at": round(at, 3), "dur_s": round(len(a) / SR, 3), "take": f["r"]["take"], "cfg": f["r"]["cfg"], "seed": f["r"]["seed"]}
        parts.append(a); at += len(a) / SR; joins.append(round(at, 3)); prev = (k, a, ws)
    full = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    xl, L0, L1, pkdb = S.lufs_match(full, -17.0, -1.5)
    tl["total_s"] = round(len(xl) / SR, 3)
    sf.write(deliver / "H30B-voice-final-full.wav", xl, SR, subtype="PCM_16")
    V.enc_mp3(xl, SR, deliver / "H30B-voice-final-full.mp3")
    fpub, fpv, _ = V.check("full", str(deliver / "H30B-voice-final-full.wav"), " ".join(script[k] for k in KEYS), models)
    fws = fpv["medium.en"]["words"]
    click = max([float(np.max(np.abs(np.diff(xl[max(0, int((j - 0.005) * SR)):int((j + 0.005) * SR)])))) for j in joins if int((j + 0.005) * SR) < len(xl)] or [0.0])
    speech_total = sum(final[k]["m"]["speech_wpm"] and (len(V.norm(script[k])) * 60.0 / final[k]["m"]["speech_wpm"]) for k in final)
    nwords = sum(len(V.norm(script[k])) for k in final)
    full_rep = {"file": "H30B-voice-final-full.wav", "dur_s": tl["total_s"], "lufs_out": L1, "peak_dbfs": pkdb, "pass": fpub["whisper_pass"],
                "word_errors": {mn: fpub[mn]["word_errors"] for mn in models}, "overall_wpm_excl_designed_pauses": round(nwords * 60.0 / max(0.1, speech_total), 1),
                "overall_wpm_incl_everything": round(nwords * 60.0 / max(0.1, tl["total_s"]), 1), "hook_beat_s": S.beat_after(xl, fws, "finished")[0],
                "max_abs_step_at_joins": round(click, 4), "clip_n": int(np.sum(np.abs(xl) >= 0.99)),
                "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models}}
    json.dump(tl, open(deliver / "timeline-full.json", "w"), indent=1, ensure_ascii=False)

    # ---- the 17 s comparison sample (round-3 layout: P1, 0.9 s hook pause, P2, "That's... AGMM." cut from P5, P7) ----
    smp = None
    if all(k in final for k in ("P1", "P2", "P5", "P7")):
        sparts, last_e = [], None
        for k in ("P1", "P2", "P5", "P7"):
            a, ws = final[k]["a"], final[k]["words"]
            if k == "P5":
                b, tcut = S.cut_tail(a, ws)
                a = b; ws = [dict(w, s=w["s"] - tcut, e=w["e"] - tcut) for w in ws if w["s"] >= tcut]
            if sparts:
                g = 0.9 if k == "P2" else 0.45
                z = max(0.0, g - (len(sparts[-1]) / SR - last_e) - (ws[0]["s"] if ws else 0.0)); sparts.append(np.zeros(int(round(z * SR)), dtype=np.float32))
            sparts.append(a); last_e = ws[-1]["e"] if ws else len(a) / SR
        x = np.concatenate(sparts); xl2, _, L2, pk2 = S.lufs_match(x, -17.0, -1.5)
        sf.write(deliver / "H30B-voice-final-sample.wav", xl2, SR, subtype="PCM_16")
        sample_script = " ".join([script["P1"], script["P2"], "That's... AGMM.", script["P7"]])
        spub, spv, _ = V.check("sample", str(deliver / "H30B-voice-final-sample.wav"), sample_script, models)
        smp = {"file": "H30B-voice-final-sample.wav", "dur_s": round(len(xl2) / SR, 3), "lufs_out": L2, "peak_dbfs": pk2, "pass": spub["whisper_pass"],
               "word_errors": {mn: spub[mn]["word_errors"] for mn in models}, "whisper": {mn: {"text": spv[mn]["text"], "diff": spv[mn]["diff"]} for mn in models}}

    # ---- film pack (build_film.py layout) ----
    label = "H30Br4o4-%s" % run; pk = packs / label; pk.mkdir(parents=True, exist_ok=True); res = []
    for k in KEYS:
        if k not in final: continue
        f = final[k]; r = f["r"]; a = f["a"]; stem = "%s.t%d" % (k, r["take"])
        sf.write(pk / (stem + ".wav"), a, SR, subtype="PCM_16")
        json.dump(f["segs"]["medium.en"], open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": f["pv"]["medium.en"]["text"],
                   "asr_variants": {"small.en": f["pv"]["small.en"]["text"]}, "asr_match": bool(f["pub"]["whisper_pass"]),
                   "asr_match_by": {mn: f["pub"][mn]["word_errors"] == 0 for mn in models}, "spot_fail": False, "tempo_applied": 1.0, "gain": 1.0,
                   "lufs_in": f["lufs_in"], "lufs_out": f["lufs_out"], "pause_edits": f["edits"],
                   "engine": req["engine_desc"], "source": "run %s take %d config %s seed %d" % (run, r["take"], r["cfg"], r["seed"])},
                  open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        res.append({"key": k, "take": r["take"], "dur_s": round(len(a) / SR, 3), "wpm_native": round(len(V.norm(script[k])) * 60.0 / (len(a) / SR), 1),
                    "span_wpm": f["m"]["span_wpm"], "asr_match": bool(f["pub"]["whisper_pass"]),
                    "sim_ref": {"sam": r.get("sim_ref")},      # build_film.py reads list(sim_ref.values())[0]: a dict, never a bare number
                    "seed": r["seed"], "config": r["cfg"]})
    hp = os.path.join(basep, "hook_pace.json")
    if basep and os.path.exists(hp): shutil.copy(hp, pk / "hook_pace.json")
    json.dump({"label": label, "takes": res, "assembled_from": {"run": run, "option": "o4 (round 3), delivery round 4", "engine": req["engine_desc"],
               "reference": req["ref"], "reference_sha256": req["ref_sha256"], "configs": req["configs"]}}, open(pk / "results.json", "w"), indent=1, ensure_ascii=False)

    # ---- report ----
    rep = {"run": run, "label": label, "total_cost": total_cost, "gates_relaxed_for": relaxed, "f0_ref_hz": round(f0_ref, 1), "spread_ref_st": round(spread_ref, 2), "lufs_ref": round(lufs_ref, 2),
           "candidates": {k: len(v) for k, v in cands.items()}, "passing": {k: {c: sum(1 for r in allr if r["key"] == k and r["cfg"] == c and r["whisper_pass"]) for c in ("a", "b", "c", "c2")} for k in KEYS},
           "takes": {k: {c: sum(1 for r in allr if r["key"] == k and r["cfg"] == c) for c in ("a", "b", "c", "c2")} for k in KEYS},
           "before": {"rows": before_rows, "stats": stats(before_rows)}, "after_raw": {"rows": after_rows, "stats": stats(after_rows)},
           "after_final": {"rows": [dict(key=k, take=final[k]["r"]["take"], pass_=final[k]["pub"]["whisper_pass"], dur_s=round(len(final[k]["a"]) / SR, 3),
                                         lufs_out=final[k]["lufs_out"], edits=final[k]["edits"], rank=final[k]["rank"], level_mode=final[k]["level_mode"], **{kk: final[k]["m"].get(kk) for kk in ("speech_wpm", "span_wpm", "f0_hz", "f0_spread_st", "designed_pauses_s", "max_other_pause_s", "rate_max_ratio", "spike", "falls_frac")})
                                    for k in KEYS if k in final]},
           "full": full_rep, "sample": smp, "timeline": tl,
           "all_takes": [dict(key=r["key"], take=r["take"], cfg=r["cfg"], seed=r["seed"], part=r.get("part"), pass_=r["whisper_pass"], sim_ref=r.get("sim_ref"),
                              dur_s=r["dur_s"], word_errors={mn: r[mn]["word_errors"] for mn in ("small.en", "medium.en")},
                              diff={mn: r["private"][mn]["diff"] for mn in ("small.en", "medium.en")}, **({kk: meas[(r["take"], r["key"])].get(kk) for kk in ("speech_wpm", "f0_hz", "f0_spread_st", "lufs_raw", "spike", "falls_frac", "max_other_pause_s", "gate_fail")} if (r["take"], r["key"]) in meas else {}))
                         for r in allr]}
    json.dump(rep, open(deliver / "report-r4.json", "w"), indent=1, ensure_ascii=False)
    pubsum = {"label": label, "candidates": rep["candidates"], "full": {k: full_rep[k] for k in ("dur_s", "pass", "word_errors", "overall_wpm_excl_designed_pauses", "hook_beat_s", "clip_n")},
              "sample_pass": smp and smp["pass"], "paras": {k: {"take": final[k]["r"]["take"], "cfg": final[k]["r"]["cfg"], "dur_s": round(len(final[k]["a"]) / SR, 3), "pass": final[k]["pub"]["whisper_pass"]} for k in final},
              "before_stats": stats(before_rows), "after_stats": stats(after_rows)}
    json.dump(pubsum, open(deliver / "summary.json", "w"), indent=1)
    print("SUMMARY " + json.dumps(pubsum), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], pathlib.Path(sys.argv[7]), sys.argv[8])
