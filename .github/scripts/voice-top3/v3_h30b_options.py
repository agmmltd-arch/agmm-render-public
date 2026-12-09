"""H30B voice options (9 Dec 2026): the owner rejected the Peter voice and asked for five new voice options. Same engine as the approved
recipe (Chatterbox Multilingual V3, resemble-ai/chatterbox pinned ab55923c, t3_model v3, language_id en); only the cloned reference speaker
and the delivery settings (exaggeration, cfg_weight) change per candidate. References: CC0 Voice-Zero clips (LibriVox public-domain readers)
fetched from github.com/OwenTyme/voice-zero at a pinned commit and checked against their git blob ids.

  v3_h30b_options.py synth PRIVATE_DIR FOLDER SHARD OUTDIR
      the takes of one shard (round-robin over candidate x paragraph x seed); trimmed float WAVs, both Whisper models, rows.json
  v3_h30b_options.py assemble PRIVATE_DIR FOLDER SHARDS_DIR BASE_PACK OUTDIR RUN_ID
      per candidate: the best take per paragraph, a film pack (build_film.py layout) labelled H30Bopt<cid>-<run>, the full voiceover,
      and the like-for-like sample (P1, hook pause, P2, "That's... AGMM." cut from P5, P7) for the owner

Script text, engine text and transcripts only go to OUTDIR (the workflow encrypts it). The log carries ids and numbers only.
"""
import sys, os, json, hashlib, subprocess, time, pathlib, glob, shutil, urllib.request
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v3_h30b as V

_norm0 = V.norm
def _norm1(t):
    """as v3_h30b_ab.py (Whisper's US spelling 'tons'), plus the spelled-out letters 'U. K.' (Whisper's punctuation) read as 'uk'"""
    import re
    t = re.sub(r"(?<![a-z0-9])u\.\s+k\.?(?![a-z0-9])", " uk ", t, flags=re.I)
    return ["tonnes" if w == "tons" else w for w in _norm0(t)]


V.norm = _norm1
SR = 24000
REQ = os.environ.get("OPT_REQ", "request-options.json")
KEYS = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]


def load_req(priv, folder):
    base = priv / folder
    return base, json.load(open(base / "voice-v3" / REQ)), V.script_texts(base)


def jobs(req):
    return [(c, k, s) for c in sorted(req["candidates"]) for k in KEYS for s in req["seeds"]]


def blob_id(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def fetch_refs(req, d):
    """download each candidate reference at the pinned commit, check its git blob id, convert as the recipe does (mono, 24 kHz, 15 s)"""
    d.mkdir(parents=True, exist_ok=True); out = {}
    for cid, c in sorted(req["candidates"].items()):
        url = "https://raw.githubusercontent.com/%s/%s/%s" % (req["voicezero_repo"], req["voicezero_commit"], c["file"])
        for i in range(5):
            try:
                b = urllib.request.urlopen(url, timeout=60).read(); break
            except Exception as e:
                print("fetch retry %s %d: %s" % (cid, i, type(e).__name__), flush=True); time.sleep(5 * (i + 1))
        else:
            raise SystemExit("reference fetch failed: " + cid)
        assert blob_id(b) == c["blob"], "blob id mismatch " + cid
        src = d / (cid + ".flac"); src.write_bytes(b)
        dst = d / (cid + ".wav")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-t", "15", str(dst)], check=True)
        a, s = sf.read(dst, dtype="float32")
        out[cid] = str(dst)
        print("ref %s ok: %.2f s, sha256 %s" % (cid, len(a) / s, hashlib.sha256(b).hexdigest()[:16]), flush=True)
    return out


def f0_stats(a, sr):
    """median F0 (Hz) and F0 spread (semitone std over voiced frames): a rough number for pitch and liveliness, not a judgement by ear"""
    try:
        import librosa
        y = librosa.resample(a.astype(np.float32), orig_sr=sr, target_sr=16000)
        f0, vf, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000, frame_length=1024)
        f = f0[np.isfinite(f0)]
        if len(f) < 10: return None, None
        st = 12 * np.log2(f / np.median(f))
        return round(float(np.median(f)), 1), round(float(np.std(st)), 2)
    except Exception as e:
        print("f0 failed: %s" % type(e).__name__, flush=True); return None, None


def synth_mode(priv, folder, shard, out):
    out.mkdir(parents=True, exist_ok=True)
    base, req, script = load_req(priv, folder)
    refs = fetch_refs(req, pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "refs")
    mine = jobs(req)[shard::int(req["n_shards"])]
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    t0 = time.perf_counter()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3"); sr = int(m.sr)
    assert sr == SR, sr
    models = V.load_whisper()
    print("models loaded in %.0f s, shard %d, %d takes" % (time.perf_counter() - t0, shard, len(mine)), flush=True)
    rows = []
    for cid, key, seed in mine:
        c = req["candidates"][cid]; t1 = time.perf_counter()
        torch.manual_seed(int(seed))
        wav = m.generate(req["engine_text"][key], language_id="en", audio_prompt_path=refs[cid],
                         exaggeration=float(c["exag"]), cfg_weight=float(c["cfg"]), temperature=float(c.get("temp", 0.8)))
        raw = np.asarray(wav.squeeze(0).numpy(), dtype=np.float32).reshape(-1)
        a, s0 = V.trim(raw, sr)
        name = "%s_%s_s%d" % (cid, key, seed)
        sf.write(out / (name + ".wav"), a, sr, subtype="FLOAT")
        pub, pv, segs = V.check(key, str(out / (name + ".wav")), script[key], models)
        row = {"cid": cid, "key": key, "seed": int(seed), "file": name + ".wav", "dur_s": round(len(a) / sr, 3), "peak": round(float(np.abs(a).max()), 4),
               "clip_n": int(np.sum(np.abs(a) >= 0.99)), "synth_s": round(time.perf_counter() - t1, 1)}
        row["f0_hz"], row["f0_spread_st"] = f0_stats(a, sr)
        row.update(pub)
        print(json.dumps(row), flush=True)
        rows.append(dict(row, private=pv, segs=segs))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)
    for cid in sorted({j[0] for j in mine}):     # reference pitch numbers, once per shard (cheap)
        a, s = sf.read(refs[cid], dtype="float32")
        f0, spread = f0_stats(a, s)
        json.dump({"cid": cid, "f0_hz": f0, "f0_spread_st": spread}, open(out / ("ref-%s.json" % cid), "w"))


def load_rows(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); out.append(r)
    return out


def measure(r, script_text):
    """pace and pauses from the medium.en words of a passing take"""
    ws = r["private"]["medium.en"]["words"]; n = len(V.norm(script_text))
    a, _ = sf.read(r["path"], dtype="float32")
    span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(a) / SR
    gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)] if ws else []
    toks = script_text.split()
    ell = {i for i, t in enumerate(toks) if t.endswith("...")} if len(toks) == len(ws) else set()
    g_ell = max([gaps[i] for i in ell if i < len(gaps)] or [0.0])
    g_oth = max([g for i, g in enumerate(gaps) if i not in ell] or [0.0])
    return {"span_wpm": round(n * 60.0 / max(0.1, span), 1), "wpm_native": round(n * 60.0 / (len(a) / SR), 1), "max_gap_s": round(g_oth, 3),
            "ellipsis_gap_s": round(g_ell, 3), "words_aligned": len(toks) == len(ws)}


def choose(cands, P):
    """passing takes first; then no long pause; then no clipping; then nearest the target pace (10 wpm steps); then the livelier pitch"""
    def sc(x):
        r, m = x
        long_gap = m["max_gap_s"] > P["max_gap_s"] or m["ellipsis_gap_s"] > P["max_ellipsis_gap_s"]
        return (0 if r["whisper_pass"] else 1, r["medium.en"]["word_errors"] + r["small.en"]["word_errors"], 1 if long_gap else 0,
                1 if r["clip_n"] else 0, round(abs(m["span_wpm"] - P["target_wpm"]) / 10.0), -(r.get("f0_spread_st") or 0))
    return sorted(cands, key=sc)


def cut_tail(a, words):
    """from the P5 take keep 'That's... AGMM.': cut in the silence before 'That's' (medium.en word edges), 15 ms fade-in"""
    i = next((j for j, w in enumerate(words) if w["w"].lower().strip(" .,!?").startswith("that")), None)
    if i is None or i == 0: return None, None
    t = (words[i - 1]["e"] + words[i]["s"]) / 2.0
    s = int(t * SR); b = a[s:].copy(); f = int(0.015 * SR); b[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    return b, round(t, 3)


def assemble_mode(priv, folder, shards_dir, basep, out, run):
    base, req, script = load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    rows = load_rows(shards_dir)
    refinfo = {}
    for f in glob.glob(os.path.join(shards_dir, "**", "ref-*.json"), recursive=True):
        j = json.load(open(f)); refinfo[j["cid"]] = j
    want = set(jobs(req)); have = {(r["cid"], r["key"], r["seed"]) for r in rows}
    print("takes %d of %d (missing %d)" % (len(have & want), len(want), len(want - have)), flush=True)
    models = V.load_whisper()
    P = req["pick"]; F = req["full"]
    tail_text = "That's... AGMM."
    sample_script = " ".join([script["P1"], script["P2"], tail_text, script["P7"]])
    report = {"run": run, "candidates": {}, "rule": "per paragraph: passes small.en and medium.en word for word; no pause over %.1f s (%.1f s at '...'); no clipping; nearest %d wpm; then the wider pitch spread" % (P["max_gap_s"], P["max_ellipsis_gap_s"], P["target_wpm"])}
    summary = {}
    for cid in sorted(req["candidates"]):
        c = req["candidates"][cid]; label = "H30Bopt%s-%s" % (cid, run)
        sel, allt = {}, []
        for k in KEYS:
            rs = [r for r in rows if r["cid"] == cid and r["key"] == k]
            ms = []
            for r in rs:
                f0, spread = r.get("f0_hz"), r.get("f0_spread_st")
                m = measure(r, script[k]); ms.append((r, m))
                allt.append({"key": k, "seed": r["seed"], "pass": r["whisper_pass"], "dur_s": r["dur_s"], "peak": r["peak"], "clip_n": r["clip_n"], "f0_hz": f0,
                             "f0_spread_st": spread, **m, "word_errors": {mn: r[mn]["word_errors"] for mn in models},
                             "whisper": {mn: {"text": r["private"][mn]["text"], "diff": r["private"][mn]["diff"]} for mn in models}})
            if not ms:
                sel[k] = None; continue
            best = choose(ms, P)[0]; sel[k] = best
        npass = {k: sum(1 for t in allt if t["key"] == k and t["pass"]) for k in KEYS}
        ok_all = all(sel[k] is not None and sel[k][0]["whisper_pass"] for k in KEYS)
        # ---- film pack (build_film.py layout); take id = 1000 * candidate number + seed ----
        pk = packs / label; pk.mkdir(parents=True, exist_ok=True); res = []
        tl_parts, words_all, at, last_e = [], [], 0.0, None
        for i, k in enumerate(KEYS):
            if sel[k] is None: continue
            r, m = sel[k]
            a, _ = sf.read(r["path"], dtype="float32")
            p_ = float(np.abs(a).max()); g = min(1.0, 0.95 / p_) if p_ > 0 else 1.0
            take = int(cid[1:]) * 1000 + int(r["seed"]); stem = "%s.t%d" % (k, take)
            sf.write(pk / (stem + ".wav"), a * g, SR, subtype="PCM_16")
            json.dump(r["segs"]["medium.en"], open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
            json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": r["private"]["medium.en"]["text"],
                       "asr_variants": {"small.en": r["private"]["small.en"]["text"]}, "asr_match": bool(r["whisper_pass"]),
                       "asr_match_by": {mn: r[mn]["word_errors"] == 0 for mn in models}, "spot_fail": False, "tempo_applied": 1.0, "gain": round(g, 4),
                       "engine": "Chatterbox Multilingual V3 ab55923c, Voice-Zero %s (CC0), exaggeration %.2f, cfg_weight %.2f" % (c["name"], c["exag"], c["cfg"]),
                       "source": "run %s candidate %s seed %d" % (run, cid, r["seed"])}, open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            res.append({"key": k, "take": take, "dur_s": round(len(a) / SR, 3), "wpm_native": m["wpm_native"], "span_wpm": m["span_wpm"],
                        "asr_match": bool(r["whisper_pass"]), "sim_ref": None, "seed": r["seed"], "exag": c["exag"], "cfg": c["cfg"]})
            # full voiceover, same spacing as the film packs: hook pause word to word, then 0.3 s
            ws = r["private"]["medium.en"]["words"]
            if tl_parts:
                gs = F["gap_s"]
                if k == "P2": gs = max(0.0, F["hook_pause_s"] - (len(tl_parts[-1]) / SR - last_e) - (ws[0]["s"] if ws else 0.0))
                tl_parts.append(np.zeros(int(round(gs * SR)), dtype=np.float32)); at += round(gs * SR) / SR
            last_e = ws[-1]["e"] if ws else len(a) / SR
            tl_parts.append(a * g); at += len(a) / SR
        hp = os.path.join(basep, "hook_pace.json")
        if os.path.exists(hp): shutil.copy(hp, pk / "hook_pace.json")
        json.dump({"label": label, "takes": res, "assembled_from": {"run": run, "candidate": cid, "reference": c["file"], "voicezero_commit": req["voicezero_commit"],
                   "exag": c["exag"], "cfg": c["cfg"]}}, open(pk / "results.json", "w"), indent=1)
        # ---- the owner's sample: P1, hook pause, P2, "That's... AGMM.", P7 ----
        smp = None
        if all(sel[k] is not None for k in ("P1", "P2", "P5", "P7")):
            parts = []; sw = []
            for k in ("P1", "P2", "P5", "P7"):
                r, m = sel[k]; a, _ = sf.read(r["path"], dtype="float32"); ws = r["private"]["medium.en"]["words"]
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
                x = np.concatenate(parts); pkv = float(np.abs(x).max()); x = x * (min(1.0, 0.95 / pkv) if pkv > 0 else 1.0)
                nm = "sample-%s-%s" % (cid, c["name"])
                sf.write(deliver / (nm + ".wav"), x, SR, subtype="PCM_16")
                pub, pv, _ = V.check("sample", str(deliver / (nm + ".wav")), sample_script, models)
                mp = V.enc_mp3(x, SR, deliver / (nm + ".mp3"))
                ws = pv["medium.en"]["words"]; n = len(V.norm(sample_script))
                gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)] if ws else []
                f0, spread = f0_stats(x, SR)
                smp = {"file": nm + ".wav", "dur_s": round(len(x) / SR, 3), "words": n, "wpm_overall": round(n * 60.0 / (len(x) / SR), 1),
                       "span_wpm": round(n * 60.0 / max(0.1, (ws[-1]["e"] - ws[0]["s"]) if ws else len(x) / SR), 1), "longest_gap_s": round(max(gaps or [0.0]), 3),
                       "clip_n_before_limit": int(np.sum(np.abs(np.concatenate(parts)) >= 0.99)), "f0_hz": f0, "f0_spread_st": spread,
                       "pass": pub["whisper_pass"], "word_errors": {mn: pub[mn]["word_errors"] for mn in models},
                       "whisper": {mn: {"text": pv[mn]["text"], "diff": pv[mn]["diff"]} for mn in models}, "mp3": mp}
        full = None
        if tl_parts:
            xf = np.concatenate(tl_parts); fn = "full-%s-%s" % (cid, c["name"])
            sf.write(deliver / (fn + ".wav"), xf, SR, subtype="PCM_16")
            fpub, fpv, _ = V.check("full", str(deliver / (fn + ".wav")), " ".join(script[k] for k in KEYS), models)
            V.enc_mp3(xf, SR, deliver / (fn + ".mp3")); os.remove(deliver / (fn + ".wav"))
            full = {"file": fn + ".mp3", "dur_s": round(len(xf) / SR, 3), "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
                    "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models}}
        picks = {k: ({"seed": sel[k][0]["seed"], "take": int(cid[1:]) * 1000 + sel[k][0]["seed"], "pass": sel[k][0]["whisper_pass"], **sel[k][1],
                      "f0_spread_st": sel[k][0].get("f0_spread_st")} if sel[k] else None) for k in KEYS}
        report["candidates"][cid] = {"candidate": c, "ref_pitch": refinfo.get(cid), "label": label, "all_paragraphs_pass": ok_all, "passing_takes": npass,
                                     "picks": picks, "sample": smp, "full": full, "takes": allt}
        summary[cid] = {"label": label, "all_pass": ok_all, "passing": npass, "ref_f0": (refinfo.get(cid) or {}).get("f0_hz"),
                        "sample": {k: smp[k] for k in ("dur_s", "wpm_overall", "span_wpm", "longest_gap_s", "clip_n_before_limit", "f0_hz", "f0_spread_st", "pass", "word_errors")} if smp else None,
                        "full": {k: full[k] for k in ("dur_s", "pass", "word_errors")} if full else None}
        print("CAND %s %s" % (cid, json.dumps(summary[cid])), flush=True)
        json.dump(report, open(deliver / "report-options.json", "w"), indent=1, ensure_ascii=False)
    json.dump(summary, open(deliver / "summary.json", "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), pathlib.Path(sys.argv[5]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], pathlib.Path(sys.argv[6]), sys.argv[7])
