"""H30B final voice, round 6 (10 Dec 2026): remove the steady background noise from read B (run 48546730108, label H30Br5B-48546730108)
WITHOUT changing the performance. The B pack's seven paragraph files are one continuous VoxCPM2 pass cut at sample edges, so they are joined
back into that pass, denoised as one signal (DeepFilterNet3, MIT/Apache-2.0) at two strengths, high-passed with a zero-phase filter, and cut
again at the SAME sample edges: every file keeps its length to the sample and the original words.json (word timings) is reused unchanged.

  denoise6.py PRIVATE_DIR FOLDER PACK_DIR OUTDIR RUN_ID

PRIVACY as before: audio, script and transcripts only go to OUTDIR (encrypted by the workflow); the log carries numbers only.
"""
import sys, os, json, glob, shutil, pathlib, re
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import synth4 as Q
S, V = Q.S, Q.V
SR = 24000
KEYS = Q.KEYS
BANDS = [(20, 80), (80, 200), (200, 1000), (1000, 4000), (4000, 8000), (8000, 12000)]


def bands(a):
    """noise floor (quietest 10 % of 43 ms frames) and speech level (loudest 50 %) per band, dB, on the file as it is (no normalising)"""
    n, hop = 1024, 512; w = np.hanning(n)
    F = np.array([a[i:i + n] for i in range(0, len(a) - n, hop)])
    Sp = np.abs(np.fft.rfft(F * w, axis=1)) ** 2; f = np.fft.rfftfreq(n, 1 / SR)
    e = 10 * np.log10(Sp.sum(1) + 1e-20); q = e <= np.percentile(e, 10); sp = e >= np.percentile(e, 50)
    out = {"floor": {}, "speech": {}}
    for lo, hi in BANDS:
        m = (f >= lo) & (f < hi); k = "%d-%d" % (lo, hi)
        out["floor"][k] = round(float(10 * np.log10(Sp[q][:, m].sum(1).mean() + 1e-20)), 2)
        out["speech"][k] = round(float(10 * np.log10(Sp[sp][:, m].sum(1).mean() + 1e-20)), 2)
    m = (f >= 200) & (f < 4000)
    out["speech_200_4000"] = round(float(10 * np.log10(Sp[sp][:, m].sum(1).mean() + 1e-20)), 2)
    out["floor_total"] = round(float(np.median(e[q])), 2); out["speech_total"] = round(float(np.median(e[sp])), 2)
    return out


def lag(a, b, maxlag=0.05):
    """sample lag of b against a (cross-correlation over +-50 ms)"""
    k = int(maxlag * SR); n = min(len(a), len(b))
    x, y = a[:n], b[:n]; best, bl = -1e18, 0
    for L in range(-k, k + 1, 1):
        c = float(np.dot(x[max(0, L):n + min(0, L)], y[max(0, -L):n - max(0, L)]))
        if c > best: best, bl = c, L
    return bl


def main(priv, folder, packd, out, run):
    base = priv / folder; script = V.script_texts(base)
    deliver, packs = out / "deliver", out / "packs"; deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    res = json.load(open(os.path.join(packd, "results.json")))
    tk = {t["key"]: t for t in res["takes"]}
    parts = [sf.read(os.path.join(packd, "%s.t%d.wav" % (k, tk[k]["take"])), dtype="float32") for k in KEYS]
    assert all(s == SR for _, s in parts)
    x = np.concatenate([p for p, _ in parts]); edges = np.cumsum([0] + [len(p) for p, _ in parts])
    print("B pass rebuilt from the pack: %.3f s, %d paragraph edges" % (len(x) / SR, len(edges)), flush=True)
    import torch
    from df.enhance import enhance, init_df
    from scipy.signal import resample_poly, butter, sosfiltfilt
    with S.quiet():
        model, st, _ = init_df()      # DeepFilterNet3 (default model of deepfilternet 0.5.6)
    dsr = st.sr()
    sos = butter(4, 72.0, btype="highpass", fs=SR, output="sos")
    import pyloudnorm as pyln
    meter = pyln.Meter(SR)
    L_orig = meter.integrated_loudness(x.astype(np.float64))
    models = V.load_whisper()
    full_script = " ".join(script[k] for k in KEYS)
    rep = {"run": run, "source_label": res["label"], "dur_s": round(len(x) / SR, 3), "edges": [int(e) for e in edges], "versions": {}}
    rep["before"] = bands(x)
    p = str(out / "orig.wav"); sf.write(p, x, SR, subtype="FLOAT")
    opub, opv, _ = V.check("full", p, full_script, models)
    rep["before"]["whisper"] = {mn: opub[mn]["word_errors"] for mn in models}
    ow = opv["medium.en"]["words"]
    for name, lim in (("B1", 12.0), ("B2", None)):
        y48 = resample_poly(x.astype(np.float64), dsr, SR).astype(np.float32)
        with torch.no_grad(), S.quiet():
            e48 = enhance(model, st, torch.from_numpy(y48).unsqueeze(0), atten_lim_db=lim).squeeze(0).numpy()
        y = resample_poly(e48.astype(np.float64), SR, dsr)
        y = (y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))).astype(np.float64)
        lg = lag(x, y.astype(np.float32))
        if lg > 0:      # y leads x by lg samples: delay it (DeepFilterNet compensates its own delay; this catches any residue)
            y = np.concatenate([np.zeros(lg), y[:-lg]])
        elif lg < 0:    # y lags x: advance it
            y = np.concatenate([y[-lg:], np.zeros(-lg)])
        y = sosfiltfilt(sos, y)      # zero-phase: no time shift
        L = meter.integrated_loudness(y); g = 10 ** ((L_orig - L) / 20.0); y = y * g
        pk = float(np.abs(y).max())
        if pk > 0.95: y *= 0.95 / pk
        y = y.astype(np.float32)
        v = {"atten_lim_db": lim, "highpass": "4th-order Butterworth 72 Hz, zero-phase", "lag_samples_found": int(lg),
             "pack_lufs": round(float(meter.integrated_loudness(y.astype(np.float64))), 2), "orig_pack_lufs": round(float(L_orig), 2),
             "clip_n": int(np.sum(np.abs(y) >= 0.99)), "len_equal": len(y) == len(x)}
        v["after"] = bands(y)
        v["speech_200_4000_change_db"] = round(v["after"]["speech_200_4000"] - rep["before"]["speech_200_4000"], 2)
        v["floor_change_db"] = {k: round(v["after"]["floor"][k] - rep["before"]["floor"][k], 2) for k in v["after"]["floor"]}
        v["speech_change_db"] = {k: round(v["after"]["speech"][k] - rep["before"]["speech"][k], 2) for k in v["after"]["speech"]}
        # ---- full narration, loudness matched to the original B (-17 LUFS), same length ----
        xl, L0, L1, pkdb = S.lufs_match(y, -17.0, -1.5)
        nm = "%s-voxcpm2-sam-energetic-read-%s" % (name, "denoise-moderate" if lim else "denoise-strong")
        sf.write(deliver / (nm + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (nm + ".mp3"))
        fpub, fpv, _ = V.check("full", str(deliver / (nm + ".wav")), full_script, models)
        nw_ = fpv["medium.en"]["words"]
        d = [abs(a_["s"] - b_["s"]) for a_, b_ in zip(ow, nw_)] if len(ow) == len(nw_) else None
        v["full"] = {"file": nm + ".mp3", "dur_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pkdb, "clip_n": int(np.sum(np.abs(xl) >= 0.99)),
                     "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
                     "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models},
                     "asr_word_start_shift_s": {"median": round(float(np.median(d)), 3), "max": round(float(np.max(d)), 3)} if d else "word counts differ"}
        # ---- film pack: the same sample edges, the original words.json ----
        label = "H30Br6%s-%s" % (name, run); pk_ = packs / label; pk_.mkdir(parents=True, exist_ok=True); takes = []
        for i, k in enumerate(KEYS):
            t = dict(tk[k]); stem = "%s.t%d" % (k, t["take"])
            seg = y[edges[i]:edges[i + 1]]
            assert len(seg) == len(parts[i][0])
            sf.write(pk_ / (stem + ".wav"), seg, SR, subtype="PCM_16")
            shutil.copy(os.path.join(packd, stem + ".words.json"), pk_ / (stem + ".words.json"))
            rc = json.load(open(os.path.join(packd, stem + ".receipt.json")))
            pub, pv, _ = V.check(k, str(pk_ / (stem + ".wav")), script[k], models)
            rc.update({"asr_text_after_denoise": pv["medium.en"]["text"], "asr_match_after_denoise": bool(pub["whisper_pass"]),
                       "asr_match_by_after_denoise": {mn: pub[mn]["word_errors"] == 0 for mn in models},
                       "denoise": {"engine": "DeepFilterNet3 (deepfilternet 0.5.6, MIT/Apache-2.0)", "atten_lim_db": lim, "highpass_hz": 72, "source_label": res["label"]},
                       "words_json": "unchanged from %s (same samples, same timing)" % res["label"]})
            json.dump(rc, open(pk_ / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            t["denoise"] = name; takes.append(t)
            v.setdefault("paragraphs", {})[k] = {"samples": int(len(seg)), "same_as_B": len(seg) == len(parts[i][0]), "pass_after": bool(pub["whisper_pass"]),
                                                 "pass_before": bool(tk[k].get("asr_match"))}
        if os.path.exists(os.path.join(packd, "hook_pace.json")): shutil.copy(os.path.join(packd, "hook_pace.json"), pk_ / "hook_pace.json")
        json.dump({"label": label, "takes": takes, "assembled_from": dict(res.get("assembled_from", {}), denoised_from=res["label"], denoise=name)},
                  open(pk_ / "results.json", "w"), indent=1, ensure_ascii=False)
        rep["versions"][name] = v
        print("VERSION %s %s" % (name, json.dumps({kk: v[kk] for kk in ("atten_lim_db", "lag_samples_found", "clip_n", "len_equal", "speech_200_4000_change_db", "floor_change_db", "speech_change_db", "pack_lufs")})), flush=True)
        print("FULL %s %s" % (name, json.dumps({kk: v["full"][kk] for kk in ("dur_s", "lufs_out", "clip_n", "pass", "word_errors", "asr_word_start_shift_s")})), flush=True)
        print("PARAS %s %s" % (name, json.dumps(v["paragraphs"])), flush=True)
    print("BEFORE " + json.dumps({k: rep["before"][k] for k in ("floor", "speech", "floor_total", "speech_total", "whisper")}), flush=True)
    os.remove(out / "orig.wav")
    json.dump(rep, open(deliver / "report-r6.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]), sys.argv[5])
