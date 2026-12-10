"""H30B final voice, round 5 (10 Dec 2026): option 4 (VoxCPM2 cloning the company's Sam reference) as a NATURAL CONTINUOUS PERFORMANCE.
The owner rejected round 4 (slow hook, long pauses, "forced") and wants a real person delivering the lines. So: long passes (the whole
script in one pass, or story P1-P4 + pay-off P5-P7), normal punctuation, a bold hook at its natural rate, the performance's own gaps
(capped at 0.45 s), three narrations for the owner to choose by ear:
  A  long passes, the round-3 option-4 style (the delivery he liked)
  B  long passes, the most energetic style
  C  the round-3 option-4 takes unchanged, tight gaps, the fastest clean hook take

  synth5.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth5.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OLD_SHARDS_DIR BASE_PACK OUTDIR RUN_ID

PRIVACY as rounds 3-4: script text, engine text, transcripts and audio only go to OUTDIR (encrypted by the workflow); the log carries ids
and numbers only.
"""
import sys, os, json, hashlib, time, pathlib, glob, shutil, re
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import synth4 as Q
S, V = Q.S, Q.V
SR = 24000
KEYS = Q.KEYS
CFG_I = {"A": 5, "B": 6}


def load_req(priv, folder):
    base = priv / folder
    return base, json.load(open(base / "voice-r4" / os.environ.get("R5_REQ", "request-r5.json"))), V.script_texts(base)


def jobs(req):
    return [(ui, tuple(u["keys"]), u["config"], int(s)) for ui, u in enumerate(req["units"]) for s in u["seeds"]]


def pass_id(ui, cfg, seed):
    return 5000000 + CFG_I[cfg] * 100000 + ui * 1000 + int(seed)


def wpm_of(ws, n):
    return round(n * 60.0 / max(0.1, ws[-1]["e"] - ws[0]["s"]), 1) if ws else None


def gaps_energy(a, ws):
    """energy silences (>= 60 ms) between consecutive Whisper words: [(word_index_before, start_s, end_s)]"""
    out = []
    for i in range(len(ws) - 1):
        sil = S._silences(a, ws[i]["e"] - 0.08, ws[i + 1]["s"] + 0.08)
        sil = [x for x in sil if x[1] - x[0] >= 0.06]
        if sil:
            s0, s1 = max(sil, key=lambda x: x[1] - x[0]); out.append((i, s0, s1))
    return out


def cap_gaps(a, ws, cap):
    """remove the middle of every energy silence longer than cap (the performance keeps its own shorter pauses). Returns audio, n changed."""
    cuts = [(s0, s1) for _, s0, s1 in gaps_energy(a, ws) if s1 - s0 > cap]
    if not cuts: return a, 0
    out, pos = [], 0
    for s0, s1 in sorted(cuts):
        mid = (s0 + s1) / 2.0; rm = (s1 - s0) - cap
        c0, c1 = int((mid - rm / 2) * SR), int((mid + rm / 2) * SR)
        out.append(a[pos:c0]); pos = c1
    out.append(a[pos:])
    return np.concatenate(out), len(cuts)


# ------------------------------------------------------------------ synth ------------------------------------------------------------------
def synth_mode(priv, folder, shard, nsh, out):
    out.mkdir(parents=True, exist_ok=True)
    base, req, script = load_req(priv, folder)
    mine = jobs(req)[shard::nsh]
    print("shard %d/%d: %d of %d passes" % (shard, nsh, len(mine), len(jobs(req))), flush=True)
    if not mine: return
    models = V.load_whisper()
    src = priv / req["ref"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == req["ref_sha256"], "reference sha256 mismatch"
    ref = out / "ref-sam.wav"; rt, rd = S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    import engines as E
    t0 = time.perf_counter()
    with S.quiet():
        e = E.ENGINES["voxcpm2"]()
    print("ref %.2f s, engine loaded in %.0f s" % (rd, time.perf_counter() - t0), flush=True)
    rows = []
    for ui, keys, cfg, seed in mine:
        args = dict(req["configs"][cfg]); t1 = time.perf_counter()
        text = " ".join(req["engine_text"][k] for k in keys)
        try:
            with S.quiet():
                raw = e.gen(text, seed, ref=str(ref), **args)
        except Exception as ex:
            print("FAIL u%d %s s%d %s" % (ui, cfg, seed, type(ex).__name__), flush=True); continue
        a, _ = V.trim(np.asarray(raw, dtype=np.float32), SR)
        pid = pass_id(ui, cfg, seed); name = "p%d" % pid
        sf.write(out / (name + ".wav"), a, SR, subtype="FLOAT")
        want = " ".join(script[k] for k in keys)
        pub, pv, segs = V.check("pass", str(out / (name + ".wav")), want, models)
        ws = pv["medium.en"]["words"]
        cuts = Q.split_points(a, ws, [len(V.norm(script[k])) for k in keys]) if len(keys) > 1 else []
        f0, spread, rng = S.f0_stats(a, SR)
        row = {"pass": pid, "unit": ui, "keys": list(keys), "cfg": cfg, "seed": seed, "file": name + ".wav", "dur_s": round(len(a) / SR, 3),
               "clip_n": int(np.sum(np.abs(a) >= 0.99)), "synth_s": round(time.perf_counter() - t1, 1), "f0_hz": f0, "f0_spread_st": spread, "f0_range_st": rng,
               "span_wpm": wpm_of(ws, len(V.norm(want))), "split_ok": cuts is not None}
        try:
            row["sim_ref"] = round(float(np.dot(S.embed(a, SR), remb)), 4)
        except Exception:
            row["sim_ref"] = None
        row.update(pub)
        print(json.dumps(row), flush=True)
        rows.append(dict(row, private=pv, segs=segs, cuts=cuts, engine_text=text))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ assemble ------------------------------------------------------------------
def starts(ws, keys, script):
    """index of the first Whisper word of each paragraph: the script's normalised tokens are aligned to the Whisper tokens (difflib), and a
    paragraph starts at the first word matched to one of its tokens (so a name Whisper splits, "AG" "MM", stays with its own paragraph)"""
    import difflib
    st, wt = [], []
    for k in keys:
        for t in V.norm(script[k]): st.append((t, k))
    for i, w in enumerate(ws):
        for t in V.norm(w["w"]): wt.append((t, i))
    sm = difflib.SequenceMatcher(None, [t for t, _ in st], [t for t, _ in wt], autojunk=False)
    first = {}
    for blk in sm.get_matching_blocks():
        for j in range(blk.size):
            k = st[blk.a + j][1]; wi = wt[blk.b + j][1]
            if k not in first or wi < first[k]: first[k] = wi
    out, prev = [], 0
    for n, k in enumerate(keys):
        v = 0 if n == 0 else first.get(k)
        if v is None or v < prev: v = prev
        out.append(v); prev = v
    return out


def para_words(ws, keys, script):
    """split a pass's Whisper words into paragraphs (see starts)"""
    b = starts(ws, keys, script) + [len(ws)]
    return {k: ws[b[i]:b[i + 1]] for i, k in enumerate(keys)}


def score_pass(r, script, mode):
    """A: most Sam-like natural read (similarity, then a hook that is not slow); B: most expressive (pitch spread, then hook pace)"""
    ws = r["private"]["medium.en"]["words"]; pw = para_words(ws, r["keys"], script)
    hook = wpm_of(pw.get("P1"), len(V.norm(script["P1"]))) if "P1" in pw else None
    r["hook_wpm"] = hook
    if mode == "A": return (r.get("sim_ref") or 0) * 10 - abs((r.get("span_wpm") or 0) - 182) / 10.0 + (0.2 if hook and hook >= 190 else 0)      # natural brisk read, not a slow one
    return (r.get("f0_spread_st") or 0) + (r.get("f0_range_st") or 0) / 10.0 + (0.3 if hook and hook >= 190 else 0)


def build_option(oid, segs_in, script, models, out, deliver, packs, run, req, basep, desc, gap_between, cap):
    """segs_in: list of (audio, keys, ws_medium, source_dict). Gaps capped at cap inside each piece; between pieces gap_between word to word.
    Returns the report entry. Writes the narration (wav + mp3), the film pack (per-paragraph files cut at the natural silences)."""
    pieces, tl_words, at, notes = [], [], 0.0, []
    for j, (a, keys, ws, src) in enumerate(segs_in):
        a2, nc = cap_gaps(a, ws, cap)
        if nc:
            p = os.path.join(str(out), "cap_%s_%d.wav" % (oid, j)); sf.write(p, a2, SR, subtype="FLOAT")
            pub, pv, _ = V.check("piece", p, " ".join(script[k] for k in keys), models)
            errs = sum(pub[mn]["word_errors"] for mn in models)
            if pub["whisper_pass"] or errs <= (src or {}).get("errs", 0): a, ws = a2, pv["medium.en"]["words"]; notes.append("piece %d: %d pause(s) over %.2f s shortened (word errors %d, as before or fewer)" % (j, nc, cap, errs))
            else: notes.append("piece %d: shortening %d pause(s) cost a word, kept as performed" % (j, nc))
        if pieces:
            prev_a, prev_ws = pieces[-1][0], pieces[-1][2]
            z = max(0.0, gap_between(keys[0]) - (len(prev_a) / SR - prev_ws[-1]["e"]) - ws[0]["s"])
            pieces.append((np.zeros(int(round(z * SR)), dtype=np.float32), [], [{"w": "", "s": 0, "e": 0}], None)); at += round(z * SR) / SR
        for w in ws: tl_words.append(dict(w, s=round(at + w["s"], 3), e=round(at + w["e"], 3)))
        pieces.append((a, keys, ws, src)); at += len(a) / SR
    full = np.concatenate([p[0] for p in pieces])
    xl, L0, L1, pk = S.lufs_match(full, -17.0, -1.5)
    g = min(10 ** ((-20.0 - L0) / 20.0), 0.89 / max(1e-6, float(np.abs(full).max())))      # the pack: one gain for the whole performance, -20 LUFS, never clipped
    nm = "%s-%s" % (oid, desc)
    sf.write(deliver / (nm + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (nm + ".mp3"))
    fpub, fpv, _ = V.check("full", str(deliver / (nm + ".wav")), " ".join(script[k] for k in KEYS), models)
    fws = fpv["medium.en"]["words"]
    gl = [s1 - s0 for _, s0, s1 in gaps_energy(xl, fws)]
    pw = para_words(fws, KEYS, script)
    rep = {"file": nm + ".mp3", "dur_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pk, "clip_n": int(np.sum(np.abs(xl) >= 0.99)),
           "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
           "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models},
           "longest_gap_s": round(max(gl or [0.0]), 3), "gaps_over_0_45": sum(1 for x in gl if x > 0.45 + 1e-3),
           "hook_wpm": wpm_of(pw.get("P1"), len(V.norm(script["P1"]))), "overall_wpm": wpm_of(fws, sum(len(V.norm(script[k])) for k in KEYS)),
           "hook_to_p2_gap_s": round(pw["P2"][0]["s"] - pw["P1"][-1]["e"], 3) if pw.get("P1") and pw.get("P2") else None,
           "para_wpm": {k: wpm_of(pw.get(k), len(V.norm(script[k]))) for k in KEYS}, "notes": notes,
           "sources": [p[3] for p in pieces if p[3]]}
    f0, sp, rg = S.f0_stats(xl, SR); rep.update(f0_hz=f0, f0_spread_st=sp, f0_range_st=rg)
    # ---- film pack: each piece cut into its paragraphs at the middle of the natural silence between them (lengths unchanged) ----
    label = "H30Br5%s-%s" % (oid, run); pkd = packs / label; pkd.mkdir(parents=True, exist_ok=True); res = []
    for j, (a, keys, ws, src) in enumerate(pieces):
        if not keys: continue
        a = a * g
        pw2 = para_words(ws, keys, script); edges = [0]
        for k0, k1 in zip(keys[:-1], keys[1:]):
            e0, s1 = pw2[k0][-1]["e"], pw2[k1][0]["s"]
            sil = S._silences(a, e0 - 0.05, s1 + 0.05)
            edges.append(int(((sum(max(sil, key=lambda x: x[1] - x[0])) / 2.0) if sil else (e0 + s1) / 2.0) * SR))
        edges.append(len(a))
        for i, k in enumerate(keys):
            part = a[edges[i]:edges[i + 1]].astype(np.float32)
            take = int(src["take_base"]) * 10 + KEYS.index(k) if src.get("take_base") else int(src["take"])
            stem = "%s.t%d" % (k, take)
            sf.write(pkd / (stem + ".wav"), part, SR, subtype="PCM_16")
            pub, pv, sg = V.check(k, str(pkd / (stem + ".wav")), script[k], models)
            json.dump(sg["medium.en"], open(pkd / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
            json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]},
                       "asr_match": bool(pub["whisper_pass"]), "asr_match_by": {mn: pub[mn]["word_errors"] == 0 for mn in models}, "spot_fail": False, "tempo_applied": 1.0,
                       "gain": round(g, 4), "engine": req["engine_desc"], "source": src}, open(pkd / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            ws_k = pv["medium.en"]["words"]
            res.append({"key": k, "take": take, "dur_s": round(len(part) / SR, 3), "wpm_native": round(len(V.norm(script[k])) * 60.0 / (len(part) / SR), 1),
                        "span_wpm": wpm_of(ws_k, len(V.norm(script[k]))), "asr_match": bool(pub["whisper_pass"]), "sim_ref": {"sam": src.get("sim_ref")}, "source": src})
    hp = os.path.join(basep, "hook_pace.json")
    if basep and os.path.exists(hp): shutil.copy(hp, pkd / "hook_pace.json")
    json.dump({"label": label, "takes": res, "assembled_from": {"run": run, "option": oid, "engine": req["engine_desc"], "reference": req["ref"]}},
              open(pkd / "results.json", "w"), indent=1, ensure_ascii=False)
    rep["label"] = label; rep["pack"] = [{k: t[k] for k in ("key", "take", "dur_s", "asr_match", "span_wpm")} for t in res]
    rep["pack_all_match"] = all(t["asr_match"] for t in res) and len(res) == 7
    print("OPTION %s %s" % (oid, json.dumps({k: rep[k] for k in ("label", "dur_s", "pass", "word_errors", "longest_gap_s", "gaps_over_0_45", "hook_wpm", "overall_wpm", "hook_to_p2_gap_s", "pack_all_match", "f0_spread_st")})), flush=True)
    return rep


def assemble_mode(priv, folder, shards_dir, old_dir, basep, out, run):
    base, req, script = load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    rows = []
    for f in sorted(glob.glob(os.path.join(shards_dir, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); rows.append(r)
    for r in rows:      # re-score with the current checker
        want = " ".join(script[k] for k in r["keys"])
        for mn in ("small.en", "medium.en"):
            n, ops = V.diff(V.norm(want), V.norm(r["private"][mn]["text"])); r[mn]["word_errors"] = n; r["private"][mn]["diff"] = ops
        r["whisper_pass"] = all(r[mn]["word_errors"] == 0 for mn in ("small.en", "medium.en"))
    full_keys = tuple(KEYS); story, payoff = tuple(KEYS[:4]), tuple(KEYS[4:])
    tally = {}
    for r in rows:
        t = tally.setdefault("%s %s" % (r["cfg"], "+".join(r["keys"])), [0, 0]); t[0] += 1; t[1] += int(r["whisper_pass"])
    print("passes (total, word-perfect on both models): " + json.dumps(tally), flush=True)
    rep = {"run": run, "tally": tally, "options": {}, "passes": [dict({k: r.get(k) for k in ("pass", "cfg", "keys", "seed", "dur_s", "sim_ref", "f0_spread_st", "f0_range_st", "span_wpm", "clip_n", "whisper_pass", "hook_wpm")},
                                                                       diff={mn: r["private"][mn]["diff"] for mn in ("small.en", "medium.en")}) for r in rows]}
    cap = req["gap_cap_s"]

    def piece(r):
        a, _ = sf.read(r["path"], dtype="float32")
        return (a, list(r["keys"]), r["private"]["medium.en"]["words"], {"run": run, "pass": r["pass"], "cfg": r["cfg"], "seed": r["seed"], "take_base": r["pass"], "sim_ref": r.get("sim_ref"),
                                                                "errs": sum(r[mn]["word_errors"] for mn in ("small.en", "medium.en"))})

    def gb(_k):
        return req["gap_between_passes_s"]

    for oid, mode, desc in (("A", "A", "voxcpm2-sam-natural-read"), ("B", "B", "voxcpm2-sam-energetic-read")):
        ok = [r for r in rows if r["cfg"] == oid and r["whisper_pass"] and not r["clip_n"] and (r.get("sim_ref") or 0) >= req["min_sim"]]
        for r in ok: r["_score"] = score_pass(r, script, mode)
        whole = sorted([r for r in ok if tuple(r["keys"]) == full_keys], key=lambda r: -r["_score"])
        flag = None
        if not whole:
            def only_youve(r):
                return all(all(d["script"] == "youve" and d["heard"] == "you" for d in r["private"][mn]["diff"]) for mn in ("small.en", "medium.en"))
            near = [r for r in rows if r["cfg"] == oid and tuple(r["keys"]) == full_keys and not r["clip_n"] and (r.get("sim_ref") or 0) >= req["min_sim"] and only_youve(r)]
            for r in near: r["_score"] = score_pass(r, script, mode)
            whole = sorted(near, key=lambda r: -r["_score"])
            if whole: flag = "no word-perfect pass in this config: the chosen whole-script pass's only miss is you've heard as you"
        if whole:
            chosen = [whole[0]]; how = "one pass (whole script)"
        else:
            s1 = sorted([r for r in ok if tuple(r["keys"]) == story], key=lambda r: -r["_score"])
            s2 = sorted([r for r in ok if tuple(r["keys"]) == payoff], key=lambda r: -r["_score"])
            if s1 and s2:
                chosen = [s1[0], s2[0]]; how = "two passes (P1-P4, P5-P7)"
            else:
                print("OPTION %s: no word-perfect pass" % oid, flush=True); rep["options"][oid] = {"error": "no word-perfect pass"}; continue
        o = build_option(oid, [piece(r) for r in chosen], script, models, out, deliver, packs, run, req, basep, desc, gb, cap)
        o["how"] = how; o["flag"] = flag; o["passes"] = [{k: r.get(k) for k in ("pass", "cfg", "seed", "keys", "sim_ref", "f0_spread_st", "span_wpm", "hook_wpm", "_score")} for r in chosen]
        rep["options"][oid] = o
    # ---- C: the round-3 option-4 takes, unchanged; the fastest clean hook take; tight gaps ----
    old = Q.load_rows(old_dir, "o4") if old_dir and os.path.isdir(old_dir) else []
    for r in old: Q.rescore(r, script)
    picks = {k: tuple(v) for k, v in req["c_picks"].items()}
    segs = []
    for k in KEYS:
        cand = [r for r in old if r["key"] == k and r["whisper_pass"]]
        if k == "P1":
            for r in cand: r["_hook"] = wpm_of(r["private"]["medium.en"]["words"], len(V.norm(script["P1"])))
            r = max(cand, key=lambda r: r["_hook"] or 0) if cand else None
        else:
            r = next((x for x in cand if (x["seed"], x["v"]) == picks[k]), None) or (cand[0] if cand else None)
        if r is None: print("C: no word-perfect round-3 take for %s" % k, flush=True); continue
        a, _ = sf.read(r["path"], dtype="float32")
        x, _, _, _ = S.lufs_match(a, -20.0, -1.5)      # separate takes: level each to the same loudness first
        segs.append((x, [k], r["private"]["medium.en"]["words"], {"run": "round 3", "seed": r["seed"], "variant": r["v"], "take": 400000 + int(r["seed"]) * 100 + int(r["v"]), "sim_ref": r.get("sim_ref")}))
    if len(segs) == 7:
        o = build_option("C", segs, script, models, out, deliver, packs, run, req, basep, "voxcpm2-sam-round3-takes-tight", lambda k: req["c_gaps_s"].get(k, req["c_gaps_s"]["all"]), cap)
        o["how"] = "round-3 option-4 takes unchanged, fastest word-perfect hook take, tight gaps"; rep["options"]["C"] = o
    json.dump(rep, open(deliver / "report-r5.json", "w"), indent=1, ensure_ascii=False)
    summ = {oid: {k: o.get(k) for k in ("label", "how", "dur_s", "pass", "word_errors", "longest_gap_s", "gaps_over_0_45", "hook_wpm", "overall_wpm", "hook_to_p2_gap_s", "pack_all_match", "f0_spread_st", "lufs_out", "clip_n", "para_wpm", "flag")} for oid, o in rep["options"].items()}
    json.dump(summ, open(deliver / "summary.json", "w"), indent=1)
    print("SUMMARY " + json.dumps(summ), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], pathlib.Path(sys.argv[7]), sys.argv[8])
