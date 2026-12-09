"""H30B voice round 3, phase 1 probe (9 Dec 2026). NEUTRAL TEXT ONLY (no reel script): times each new engine on a CPU runner and designs the
reference voices with VoxCPM2 voice design (a description, no reference audio), several seeds each, so the synth phase can clone one fixed
designed voice per option. Then measures every clip (two Whisper models, pace, pitch, English-accent classifier, speaker embedding).

  probe.py gen ENGINE PLAN.json JOB OUTDIR        one job of the plan (the workflow matrix)
  probe.py analyse PLAN.json INDIR OUTDIR         measure every clip, write probe-report.json
"""
import sys, os, json, time, pathlib, glob
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engines as E


def gen_mode(engine, plan, job, out):
    out.mkdir(parents=True, exist_ok=True)
    P = json.load(open(plan)); items = [x for x in P["jobs"] if x["engine"] == engine and x["job"] == job]
    e = E.load(engine); here = os.path.dirname(os.path.abspath(plan)); rows = []
    for it in items:
        ref = it.get("ref"); ref = os.path.expandvars(ref) if ref else ref; ref = os.path.join(here, ref) if ref and not os.path.isabs(ref) else ref
        for seed in it["seeds"]:
            t1 = time.perf_counter()
            try:
                a = e.gen(P["texts"][it["text"]], seed, **{k: v for k, v in it.get("args", {}).items()}, ref=ref)
            except Exception as ex:
                print("FAIL %s %s s%d %s: %s" % (engine, it["id"], seed, type(ex).__name__, str(ex)[:300]), flush=True); continue
            dt = time.perf_counter() - t1
            nm = "%s_s%d.wav" % (it["id"], seed)
            sf.write(out / nm, a, E.SR, subtype="FLOAT")
            r = {"id": it["id"], "engine": engine, "seed": seed, "text": it["text"], "file": nm, "dur_s": round(len(a) / E.SR, 2), "synth_s": round(dt, 1),
                 "rtf": round(dt / max(0.1, len(a) / E.SR), 2), "peak": round(float(np.abs(a).max()), 3)}
            print(json.dumps(r), flush=True); rows.append(r)
            json.dump(rows, open(out / ("rows-%s-%s.json" % (engine, job)), "w"), indent=1)


def f0_stats(a, sr):
    import librosa
    y = librosa.resample(a.astype(np.float32), orig_sr=sr, target_sr=16000)
    f0, vf, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000, frame_length=1024)
    f = f0[np.isfinite(f0)]
    if len(f) < 10: return None, None
    st = 12 * np.log2(f / np.median(f))
    return round(float(np.median(f)), 1), round(float(np.std(st)), 2)


def analyse_mode(plan, ind, out):
    out.mkdir(parents=True, exist_ok=True)
    P = json.load(open(plan))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "voice-top3"))
    import v3_h30b as V
    models = V.load_whisper()
    acc = None
    try:
        from speechbrain.inference.classifiers import EncoderClassifier
        acc = EncoderClassifier.from_hparams(source="Jzuluaga/accent-id-commonaccent_ecapa", savedir=os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "acc"))
    except Exception as ex:
        print("accent model unavailable: %s %s" % (type(ex).__name__, str(ex)[:200]), flush=True)
    from resemblyzer import VoiceEncoder, preprocess_wav
    venc = VoiceEncoder("cpu")
    rows = []
    for f in sorted(glob.glob(os.path.join(ind, "**", "rows-*.json"), recursive=True)):
        for r in json.load(open(f)):
            p = os.path.join(os.path.dirname(f), r["file"]); a, sr = sf.read(p, dtype="float32")
            pub, pv, _ = V.check("probe", p, P["texts"][r["text"]], models)
            ws = pv["medium.en"]["words"]; n = len(V.norm(P["texts"][r["text"]]))
            span = (ws[-1]["e"] - ws[0]["s"]) if ws else len(a) / sr
            gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)]
            r.update({"pass": pub["whisper_pass"], "word_errors": {m: pub[m]["word_errors"] for m in models}, "span_wpm": round(n * 60 / max(0.1, span), 1),
                      "max_gap_s": round(max(gaps or [0]), 2), "heard": {m: pv[m]["text"] for m in models}})
            r["f0_hz"], r["f0_spread_st"] = f0_stats(a, sr)
            if acc is not None:
                try:
                    import torch
                    y16 = __import__("librosa").resample(a, orig_sr=sr, target_sr=16000)
                    pr, score, idx, lab = acc.classify_batch(torch.tensor(y16).unsqueeze(0))
                    probs = torch.softmax(pr[0], -1) if pr[0].min() < 0 else pr[0]
                    labs = acc.hparams.label_encoder.decode_ndim(torch.arange(len(probs)))
                    top = sorted(zip(labs, probs.tolist()), key=lambda x: -x[1])[:3]
                    r["accent_top3"] = [[str(l), round(float(v), 3)] for l, v in top]
                except Exception as ex:
                    r["accent_top3"] = "err %s" % type(ex).__name__
            emb = venc.embed_utterance(preprocess_wav(a, source_sr=sr)); np.save(os.path.join(out, r["file"].replace(".wav", ".emb.npy")), emb)
            r["emb"] = r["file"].replace(".wav", ".emb.npy")
            print(json.dumps({k: v for k, v in r.items() if k not in ("heard",)}), flush=True)
            rows.append(r)
            import shutil; shutil.copy(p, out / r["file"])
    json.dump({"texts": P["texts"], "rows": rows}, open(out / "probe-report.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen_mode(sys.argv[2], sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]))
    else:
        analyse_mode(sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]))
