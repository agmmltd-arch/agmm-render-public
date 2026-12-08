"""H30B ending v2 (8 Dec 2026): a new P6 only. Same engine, reference and recipe as v3_h30b.py / v3_h30b_ab.py (Chatterbox Multilingual V3,
pinned ab55923c, CC0 peter_yearsley reference, generate(text, language_id="en", audio_prompt_path=ref, exaggeration=X); X = 0.5 is the
Chatterbox default, 0.65 the pack B setting). Every other paragraph is copied unchanged from the base film pack (request-p6.json "base").

  v3_h30b_p6.py synth PRIVATE_DIR FOLDER SHARD OUTDIR
      one shard of request-p6.json "shards" ([key, seed, exaggeration]); trimmed float WAVs, both Whisper models, rows.json
  v3_h30b_p6.py assemble PRIVATE_DIR FOLDER SHARDS_DIR BASE_PACK OUTDIR RUN_ID
      one film pack per P6 take that passes both Whisper models word for word (base pack + that take), the pick (pack "H30Bv3C-<run>"),
      and for the owner: the P6 takes and P5+P6+P7 run-throughs as mp3, report.json with transcripts

Script text, engine text and transcripts only go to OUTDIR (encrypted by the workflow). The log carries numbers only.
"""
import sys, os, json, hashlib, subprocess, time, pathlib, glob, shutil
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v3_h30b as V

SR = 24000


def tag(x):
    return "x%03d" % int(round(float(x) * 100))


def take_id(seed, ex):
    return int(round(float(ex) * 100)) * 100 + int(seed)


def synth_mode(priv, folder, shard, out):
    out.mkdir(parents=True, exist_ok=True)
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request-p6.json")); script = V.script_texts(base)
    eng = {p["key"]: p["engine_text"] for p in req["paragraphs"]}
    ref_src = priv / req["reference"]
    assert hashlib.sha256(ref_src.read_bytes()).hexdigest() == req["reference_sha256"], "reference sha256 mismatch"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ref_src), "-ac", "1", "-ar", "24000", "-t", "15", "ref-peter.wav"], check=True)
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    t0 = time.perf_counter()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3"); sr = int(m.sr)
    assert sr == SR, sr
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


def assemble_mode(priv, folder, shards_dir, basep, out, run):
    base = priv / folder
    req = json.load(open(base / "voice-v3" / "request-p6.json")); script = V.script_texts(base)
    deliver = out / "deliver"; deliver.mkdir(parents=True, exist_ok=True)
    packs = out / "packs"; packs.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    bres = json.load(open(os.path.join(basep, "results.json")))
    btake = {r["key"]: r for r in bres["takes"]}
    print("base pack %s: %s" % (req["base"]["label"], json.dumps({k: v["take"] for k, v in btake.items()})), flush=True)
    rows = load_rows(shards_dir)
    print("P6 takes found: %d" % len(rows), flush=True)
    n = len(script["P6"].split())
    cands = []
    report = {"base": req["base"], "takes": [], "pick": None}
    for r in sorted(rows, key=lambda x: (x["seed"], x["exag"])):
        a, s = sf.read(r["path"], dtype="float32"); assert s == SR
        p_ = float(np.abs(a).max()); g = min(1.0, 0.95 / p_) if p_ > 0 else 1.0
        tid = take_id(r["seed"], r["exag"])
        tmp = out / ("P6.t%d.wav" % tid)
        sf.write(tmp, a * g, SR, subtype="PCM_16")
        b, _ = sf.read(tmp, dtype="float32")
        pub, pv, segs = V.check("P6", str(tmp), script["P6"], models)
        ws = pv["medium.en"]["words"]; span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(b) / SR
        gaps = [round(ws[i + 1]["s"] - ws[i]["e"], 3) for i in range(len(ws) - 1)] if ws else []
        info = {"key": "P6", "seed": r["seed"], "exag": r["exag"], "take": tid, "dur_s": round(len(b) / SR, 3), "wpm_native": round(n * 60.0 / (len(b) / SR), 1),
                "span_wpm": round(n * 60.0 / max(0.1, span), 1), "max_gap_s": max(gaps) if gaps else 0.0, "pass": pub["whisper_pass"],
                "word_errors": {m: pub[m]["word_errors"] for m in models}, "clip_n": int(np.sum(np.abs(b) >= 0.99))}
        print("TAKE " + json.dumps(info), flush=True)
        report["takes"].append(dict(info, script=script["P6"], whisper={m: {"text": pv[m]["text"], "diff": pv[m]["diff"], "words": pv[m]["words"]} for m in models}))
        if pub["whisper_pass"]:
            cands.append(dict(info, tmp=str(tmp), segs=segs, pv=pv, gain=round(g, 4), a=b))
    if not cands:
        json.dump(report, open(deliver / "report-p6.json", "w"), indent=1, ensure_ascii=False)
        print("NO P6 TAKE PASSED WHISPER", flush=True)
        sys.exit(1)
    tw, px = float(req.get("target_wpm", 175)), float(req.get("prefer_exag", 0.65))
    best = min(cands, key=lambda c: (0 if abs(c["exag"] - px) < 1e-6 else 1, abs(c["span_wpm"] - tw)))
    report["pick"] = {"seed": best["seed"], "exag": best["exag"], "take": best["take"], "label": "H30Bv3C-%s" % run,
                      "rule": "passes small.en and medium.en word for word; exaggeration %.2f preferred (pack B); voiced pace closest to %.0f wpm" % (px, tw)}
    labels = {}
    for c in cands:
        lab = "H30Bv3C-s%dx%03d-%s" % (c["seed"], int(round(c["exag"] * 100)), run)
        names = [lab] + (["H30Bv3C-%s" % run] if c is best else [])
        for nm in names:
            pk = packs / nm; pk.mkdir(parents=True, exist_ok=True)
            for f in os.listdir(basep):
                if f.startswith("P6.") or f == "results.json":
                    continue
                shutil.copy(os.path.join(basep, f), pk / f)
            stem = "P6.t%d" % c["take"]
            shutil.copy(c["tmp"], pk / (stem + ".wav"))
            json.dump(c["segs"]["medium.en"], open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
            json.dump({"paragraph": "P6", "text": script["P6"], "asr_engine": "medium.en", "asr_text": c["pv"]["medium.en"]["text"],
                       "asr_variants": {"small.en": c["pv"]["small.en"]["text"]}, "asr_match": True, "asr_match_by": {"medium.en": True, "small.en": True},
                       "spot_fail": False, "tempo_applied": 1.0, "gain": c["gain"],
                       "engine": "Chatterbox Multilingual V3 ab55923c, peter_yearsley CC0, approved recipe, exaggeration %.2f" % c["exag"],
                       "source": "run %s seed %d exaggeration %.2f" % (run, c["seed"], c["exag"])},
                      open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            takes = [t for t in bres["takes"] if t["key"] != "P6"] + [{"key": "P6", "take": c["take"], "dur_s": c["dur_s"], "wpm_native": c["wpm_native"],
                                                                        "span_wpm": c["span_wpm"], "asr_match": True, "sim_ref": None, "seed": c["seed"], "exag": c["exag"]}]
            json.dump({"label": nm, "takes": takes, "assembled_from": {"base": req["base"], "P6": "run %s seed %d exaggeration %.2f" % (run, c["seed"], c["exag"])}},
                      open(pk / "results.json", "w"), indent=1)
            labels[nm] = {"seed": c["seed"], "exag": c["exag"], "take": c["take"]}
        # for the owner: P6 alone and P5 + P6 + P7 as they sit in the pack (0.3 s gaps; the film's own gaps differ a little)
        V.enc_mp3(c["a"], SR, deliver / ("P6-seed%d-exag%03d.mp3" % (c["seed"], int(round(c["exag"] * 100)))))
        parts = []
        for k in ("P5", "P6", "P7"):
            f = c["tmp"] if k == "P6" else os.path.join(basep, "%s.t%d.wav" % (k, btake[k]["take"]))
            x, s2 = sf.read(f, dtype="float32")
            if x.ndim > 1: x = x.mean(axis=1)
            assert s2 == SR, (k, s2)
            if parts: parts.append(np.zeros(int(0.3 * SR), dtype=np.float32))
            parts.append(x)
        V.enc_mp3(np.concatenate(parts), SR, deliver / ("P5-P6-P7-seed%d-exag%03d.mp3" % (c["seed"], int(round(c["exag"] * 100)))))
    report["packs"] = labels
    json.dump(report, open(deliver / "report-p6.json", "w"), indent=1, ensure_ascii=False)
    json.dump(sorted(labels), open(out / "labels.json", "w"))
    print("PICK " + json.dumps({k: v for k, v in report["pick"].items() if k != "rule"}), flush=True)
    print("PACKS " + json.dumps(labels), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), pathlib.Path(sys.argv[5]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], pathlib.Path(sys.argv[6]), sys.argv[7])
