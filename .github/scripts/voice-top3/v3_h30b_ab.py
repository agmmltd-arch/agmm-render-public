"""H30B owner pick (6 Dec 2026): pack A = the chosen default-setting takes, pack B = the same seeds a little more enthusiastic.
Same engine, reference and recipe as v3_h30b.py; the ONLY change in pack B is generate(..., exaggeration=X) (Chatterbox default 0.5),
which the owner asked for. cfg_weight, temperature and everything else stay at the defaults; no tempo change anywhere.

  v3_h30b_ab.py synth PRIVATE_DIR FOLDER SHARD OUTDIR
      one shard of request-b.json "shards" ([key, seed, exaggeration]); trimmed float WAVs + both Whisper models, rows.json
  v3_h30b_ab.py assemble PRIVATE_DIR FOLDER A_SHARDS B_SHARDS REUSE_PACK OUTDIR RUN_ID
      pack A and pack B (build_film.py layout), the two full voiceovers and the hook comparison files for the owner

Script text, engine text and transcripts only go to OUTDIR (encrypted by the workflow). The log carries numbers only.
"""
import sys, os, json, hashlib, subprocess, time, pathlib, glob, shutil
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v3_h30b as V

_norm0 = V.norm
V.norm = lambda t: ["tonnes" if w == "tons" else w for w in _norm0(t)]     # same word, Whisper's US spelling; nothing else changes
SR = 24000


def tag(x):
    return "x%03d" % int(round(float(x) * 100))


def synth_mode(priv, folder, shard, out):
    out.mkdir(parents=True, exist_ok=True)
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request-b.json")); script = V.script_texts(base)
    eng = {p["key"]: p["engine_text"] for p in req["paragraphs"]}
    ref_src = priv / req["reference"]
    assert hashlib.sha256(ref_src.read_bytes()).hexdigest() == req["reference_sha256"], "reference sha256 mismatch"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ref_src), "-ac", "1", "-ar", "24000", "-t", "15", "ref-peter.wav"], check=True)
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    t0 = time.perf_counter()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3"); sr = int(m.sr)
    models = V.load_whisper()
    print("models loaded in %.0f s, sr %d, shard %d" % (time.perf_counter() - t0, sr, shard), flush=True)
    rows = []
    for key, seed, ex in req["shards"][shard]:
        t1 = time.perf_counter()
        torch.manual_seed(int(seed))
        wav = m.generate(eng[key], language_id="en", audio_prompt_path="ref-peter.wav", exaggeration=float(ex))
        raw = np.asarray(wav.squeeze(0).numpy(), dtype=np.float32).reshape(-1)
        name = "%s_seed%d_%s" % (key, seed, tag(ex))
        a, s0 = V.trim(raw, sr)
        sf.write(out / (name + ".wav"), a, sr, subtype="FLOAT")
        pub, pv, segs = V.check(key, str(out / (name + ".wav")), script[key], models)
        row = {"key": key, "seed": int(seed), "exag": float(ex), "file": name + ".wav", "dur_s": round(len(a) / sr, 3), "peak": round(float(np.abs(a).max()), 4),
               "clip_n": int(np.sum(np.abs(a) >= 0.99)), "synth_s": round(time.perf_counter() - t1, 1)}
        row.update(pub)
        print(json.dumps(row), flush=True)
        rows.append(dict(row, engine_text=eng[key], script_text=script[key], private=pv))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


def load_rows(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); out.append(r)
    return out


def build(name, sel, pack, deliver_mp3, script, req, reuse, models, label):
    """sel[k] = {"a": float array, "words": medium.en words, "take": id, "reuse": bool, "seed", "exag", "src"}; writes the pack and the full mp3"""
    pack.mkdir(parents=True, exist_ok=True)
    order = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
    res, pk = [], {}
    for k in order:
        s = sel[k]
        stem = "%s.t%d" % (k, s["take"])
        if s["reuse"]:
            for ext in (".wav", ".words.json", ".receipt.json"):
                shutil.copy(os.path.join(reuse, "%s.t%d%s" % (k, s["take"], ext)), pack / (stem + ext))
            rp = json.load(open(os.path.join(reuse, "results.json")))
            res.append(dict(next(x for x in rp["takes"] if x["key"] == k and x["take"] == s["take"]), source=req["reuse"][k]["label"]))
            continue
        a = s["a"]; p_ = float(np.abs(a).max()); g = min(1.0, 0.95 / p_) if p_ > 0 else 1.0
        sf.write(pack / (stem + ".wav"), a * g, SR, subtype="PCM_16")
        b, _ = sf.read(pack / (stem + ".wav"), dtype="float32")
        pub, pv, segs = V.check(k, str(pack / (stem + ".wav")), script[k], models)
        pk[k] = pub
        print("PACK %s %s" % (name, json.dumps(dict(key=k, take=s["take"], seed=s["seed"], exag=s["exag"], dur_s=round(len(b) / SR, 3), **pub))), flush=True)
        json.dump(segs["medium.en"], open(pack / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        ok = pub["medium.en"]["word_errors"] == 0; oks = pub["small.en"]["word_errors"] == 0
        n = len(script[k].split()); ws = pv["medium.en"]["words"]; span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(b) / SR
        json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]},
                   "asr_match": bool(ok and oks), "asr_match_by": {"medium.en": bool(ok), "small.en": bool(oks)}, "spot_fail": False, "tempo_applied": 1.0,
                   "engine": "Chatterbox Multilingual V3 ab55923c, peter_yearsley CC0, approved recipe, exaggeration %.2f" % s["exag"], "source": s["src"], "gain": round(g, 4)},
                  open(pack / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        res.append({"key": k, "take": s["take"], "dur_s": round(len(b) / SR, 3), "wpm_native": round(n * 60.0 / (len(b) / SR), 1), "span_wpm": round(n * 60.0 / max(0.1, span), 1),
                    "asr_match": bool(ok and oks), "sim_ref": None, "seed": s["seed"], "exag": s["exag"]})
    hp = os.path.join(reuse, "hook_pace.json")
    if os.path.exists(hp): shutil.copy(hp, pack / "hook_pace.json")
    json.dump({"label": label, "takes": res, "assembled_from": {k: sel[k]["src"] for k in order}}, open(pack / "results.json", "w"), indent=1)
    # the full voiceover: hook, 0.9 s word to word, then 0.3 s gaps; no tempo change
    F = req["full"]; parts, words, at, last_e, paras = [], [], 0.0, None, {}
    for i, k in enumerate(order):
        a, ws = sel[k]["a"], sel[k]["words"]
        if i:
            g = F["gap_s"]
            if k == "P2": g = max(0.0, F["hook_pause_s"] - (len(parts[-1]) / SR - last_e) - (ws[0]["s"] if ws else 0.0))
            parts.append(np.zeros(int(round(g * SR)), dtype=np.float32)); at += round(g * SR) / SR
        for w in ws: words.append({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + w["e"], 3), "p": k})
        paras[k] = {"at": round(at, 3), "dur": round(len(a) / SR, 3), "src": sel[k]["src"]}
        last_e = ws[-1]["e"] if ws else len(a) / SR
        parts.append(a); at += len(a) / SR
    full = np.concatenate(parts)
    p1 = [w for w in words if w["p"] == "P1"]; p2 = [w for w in words if w["p"] == "P2"]
    tmpw = str(deliver_mp3) + ".wav"; sf.write(tmpw, full, SR, subtype="FLOAT")
    fpub, fpv, _ = V.check("full", tmpw, " ".join(script[k] for k in order), models); os.remove(tmpw)
    fi = V.enc_mp3(full, SR, deliver_mp3)
    info = {"file": fi, "total_s": round(len(full) / SR, 3), "hook_pause_measured_s": round(p2[0]["s"] - p1[-1]["e"], 3), "paragraphs": paras,
            "whisper": {m: {"text": fpv[m]["text"], "word_errors": fpub[m]["word_errors"], "diff": fpv[m]["diff"]} for m in models}}
    print("FULL %s %s" % (name, json.dumps(dict(total_s=info["total_s"], hook_pause_measured_s=info["hook_pause_measured_s"], mp3=fi, **fpub))), flush=True)
    return info


def assemble_mode(priv, folder, a_dir, b_dir, reuse, out, run):
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request-b.json")); script = V.script_texts(base)
    deliver = out / "deliver"; deliver.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    A = {(r["key"], r["seed"]): r for r in load_rows(a_dir)}
    B = {(r["key"], r["seed"], r["exag"]): r for r in load_rows(b_dir)}
    print("A takes %d, B takes %d" % (len(A), len(B)), flush=True)
    report = {"takes": [], "fallback": {}}
    def checked(path, key, src, seed, ex):
        a, s = sf.read(path, dtype="float32"); assert s == SR
        pub, pv, _ = V.check(key, path, script[key], models)
        report["takes"].append({"key": key, "seed": seed, "exag": ex, "src": src, "dur_s": round(len(a) / SR, 3), "peak": round(float(np.abs(a).max()), 4),
                                "script": script[key], "pass": pub["whisper_pass"],
                                "whisper": {m: {"text": pv[m]["text"], "word_errors": pub[m]["word_errors"], "diff": pv[m]["diff"]} for m in models}})
        print("TAKE " + json.dumps(dict(key=key, seed=seed, exag=ex, src=src, dur_s=round(len(a) / SR, 3), **pub)), flush=True)
        return {"a": a, "words": pv["medium.en"]["words"], "pass": pub["whisper_pass"]}
    # reused approved H03B P6/P7 (pack A)
    reuse_sel = {}
    for k in ("P6", "P7"):
        t = req["reuse"][k]["take"]
        c = checked(os.path.join(reuse, "%s.t%d.wav" % (k, t)), k, req["reuse"][k]["label"], 7, 0.5)
        reuse_sel[k] = dict(c, take=t, reuse=True, seed=7, exag=0.5, src="pack %s take %d (approved H03B)" % (req["reuse"][k]["label"], t))
    # pack A
    selA = {}
    for k, sd in req["pick_a"].items():
        c = checked(A[(k, sd)]["path"], k, "run %s" % req["a_run"], sd, 0.5)
        selA[k] = dict(c, take=sd, reuse=False, seed=sd, exag=0.5, src="run %s seed %d default settings" % (req["a_run"], sd))
    selA.update(reuse_sel)
    # pack B (+ the extra hook take); a take that fails Whisper falls back to its pack A take
    X = float(req["b_exag"]); selB = {}
    for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7"):
        sd = req["pick_a"].get(k, 7)
        r = B.get((k, sd, X))
        c = checked(r["path"], k, "run %s" % run, sd, X) if r else None
        if c and c["pass"]:
            selB[k] = dict(c, take=int(round(X * 100)) * 100 + sd, reuse=False, seed=sd, exag=X, src="run %s seed %d exaggeration %.2f" % (run, sd, X))
        else:
            selB[k] = selA[k]; report["fallback"][k] = "missing" if not r else "whisper fail"
            print("FALLBACK %s: pack A take (%s)" % (k, report["fallback"][k]), flush=True)
    hx = B.get(("P1", req["pick_a"]["P1"], float(req["hook_extra_exag"])))
    files = {}
    for nm, k in (("hook-seed3-exag065", ("P1", req["pick_a"]["P1"], X)), ("hook-seed3-exag080", ("P1", req["pick_a"]["P1"], float(req["hook_extra_exag"])))):
        r = B.get(k)
        if r:
            if k[2] != X: checked(r["path"], "P1", "run %s" % run, k[1], k[2])
            a, _ = sf.read(r["path"], dtype="float32"); files[nm] = V.enc_mp3(a, SR, deliver / (nm + ".mp3"))
    infoA = build("A", selA, out / "packA", deliver / "H30B-voiceover-A-chosen.mp3", script, req, reuse, models, "H30Bv3A-%s" % run)
    infoB = build("B", selB, out / "packB", deliver / "H30B-voiceover-B-enthusiastic.mp3", script, req, reuse, models, "H30Bv3B-%s" % run)
    report.update({"A": infoA, "B": infoB, "files": files, "labels": {"A": "H30Bv3A-%s" % run, "B": "H30Bv3B-%s" % run}})
    json.dump(report, open(deliver / "report-ab.json", "w"), indent=1, ensure_ascii=False)
    print("SUMMARY " + json.dumps({"fallback": report["fallback"], "files": files, "A_total": infoA["total_s"], "B_total": infoB["total_s"]}), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), pathlib.Path(sys.argv[5]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], pathlib.Path(sys.argv[7]), sys.argv[8])
