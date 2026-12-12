"""H19B voice, round 1 (12 Dec 2026): the H30B round-6 denoise (DeepFilterNet3 moderate, 12 dB attenuation limit, 72 Hz zero-phase high-pass)
on each of the three whole-pass reads. Every pack's seven files are one continuous pass cut at sample edges: they are joined back, denoised as
one signal and cut at the SAME edges, so every file keeps its length to the sample and words.json is reused unchanged. Reuses
voice-r4/denoise6.py's measurement helpers unchanged.

  denoise_h19.py PRIVATE_DIR FOLDER PACKS_DIR OUTDIR RUN_ID

PRIVACY as before: audio, script and transcripts only go to OUTDIR (encrypted by the workflow); the log carries numbers only.
"""
import sys, os, json, glob, shutil, pathlib
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4"))
sys.path.insert(0, HERE)
import denoise6 as D6
import synth_h19 as H
S, V = D6.S, D6.V
SR = 24000
KEYS = D6.KEYS
LIM = 12.0


def main(priv, folder, packs_dir, out, run):
    base = priv / folder; script = V.script_texts(base); req = json.load(open(base / "request.json"))
    deliver, packs = out / "deliver", out / "packs"; deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    import torch
    from df.enhance import enhance, init_df
    from scipy.signal import resample_poly, butter, sosfiltfilt
    import pyloudnorm as pyln
    with S.quiet():
        model, st, _ = init_df()
    dsr = st.sr(); sos = butter(4, 72.0, btype="highpass", fs=SR, output="sos"); meter = pyln.Meter(SR)
    models = V.load_whisper(); full_script = " ".join(script[k] for k in KEYS)
    rep = {"run": run, "reads": {}}
    for pk in sorted(glob.glob(os.path.join(packs_dir, "*", "results.json"))):
        packd = os.path.dirname(pk); res = json.load(open(pk)); oid = res["assembled_from"]["option"]
        tk = {t["key"]: t for t in res["takes"]}
        parts = [sf.read(os.path.join(packd, "%s.t%d.wav" % (k, tk[k]["take"])), dtype="float32") for k in KEYS]
        x = np.concatenate([p for p, _ in parts]); edges = np.cumsum([0] + [len(p) for p, _ in parts])
        L_orig = meter.integrated_loudness(x.astype(np.float64))
        v = {"source_label": res["label"], "atten_lim_db": LIM, "highpass": "4th-order Butterworth 72 Hz, zero-phase", "before": D6.bands(x)}
        y48 = resample_poly(x.astype(np.float64), dsr, SR).astype(np.float32)
        with torch.no_grad(), S.quiet():
            e48 = enhance(model, st, torch.from_numpy(y48).unsqueeze(0), atten_lim_db=LIM).squeeze(0).numpy()
        y = resample_poly(e48.astype(np.float64), SR, dsr)
        y = (y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))).astype(np.float64)
        lg = D6.lag(x, y.astype(np.float32))
        if lg > 0: y = np.concatenate([np.zeros(lg), y[:-lg]])
        elif lg < 0: y = np.concatenate([y[-lg:], np.zeros(-lg)])
        y = sosfiltfilt(sos, y)
        L = meter.integrated_loudness(y); y = y * 10 ** ((L_orig - L) / 20.0)
        p_ = float(np.abs(y).max())
        if p_ > 0.95: y *= 0.95 / p_
        y = y.astype(np.float32)
        v["after"] = D6.bands(y); v["lag_samples_found"] = int(lg); v["len_equal"] = len(y) == len(x)
        v["floor_rel_speech_db"] = {"before": round(v["before"]["floor_total"] - v["before"]["speech_total"], 2), "after": round(v["after"]["floor_total"] - v["after"]["speech_total"], 2)}
        v["speech_200_4000_change_db"] = round(v["after"]["speech_200_4000"] - v["before"]["speech_200_4000"], 2)
        v["floor_change_db"] = {k: round(v["after"]["floor"][k] - v["before"]["floor"][k], 2) for k in v["after"]["floor"]}
        xl, L0, L1, pkdb = S.lufs_match(y, -17.0, -1.5)
        nm = "H19B-read-%s" % oid
        sf.write(deliver / (nm + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (nm + ".mp3"))
        fpub, fpv, _ = V.check("full", str(deliver / (nm + ".wav")), full_script, models)
        fws = fpv["medium.en"]["words"]; fell = H.ell_word_idx(fws, KEYS, script); gl, el = H.gap_list(xl, fws, fell)
        nwords = sum(len(V.norm(script[k])) for k in KEYS)
        v["full"] = {"file": nm + ".mp3", "dur_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pkdb, "clip_n": int(np.sum(np.abs(xl) >= 0.99)),
                     "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
                     "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models},
                     "name_check": {mn: H.name_check(fpv[mn]["text"]) for mn in models}, "words": fws,
                     "longest_gap_s": max(gl or [0.0]), "ellipsis_gaps_s": el, "gaps_over_0_45": sum(1 for g in gl if g > 0.451),
                     "words_per_s": round(nwords / (len(xl) / SR), 2), "script_words": nwords}
        label = req["labels"]["denoised"] % oid + "-" + run; pk_ = packs / label; pk_.mkdir(parents=True, exist_ok=True); takes = []
        for i, k in enumerate(KEYS):
            t = dict(tk[k]); stem = "%s.t%d" % (k, t["take"]); seg = y[edges[i]:edges[i + 1]]
            assert len(seg) == len(parts[i][0])
            sf.write(pk_ / (stem + ".wav"), seg, SR, subtype="PCM_16")
            shutil.copy(os.path.join(packd, stem + ".words.json"), pk_ / (stem + ".words.json"))
            rc = json.load(open(os.path.join(packd, stem + ".receipt.json")))
            pub, pv, _ = V.check(k, str(pk_ / (stem + ".wav")), script[k], models)
            rc.update({"asr_text_after_denoise": pv["medium.en"]["text"], "asr_match_after_denoise": bool(pub["whisper_pass"]),
                       "denoise": {"engine": "DeepFilterNet3 (deepfilternet 0.5.6, MIT/Apache-2.0)", "atten_lim_db": LIM, "highpass_hz": 72, "source_label": res["label"]},
                       "words_json": "unchanged from %s (same samples, same timing)" % res["label"]})
            json.dump(rc, open(pk_ / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
            t["denoise"] = "moderate"; takes.append(t)
            v.setdefault("paragraphs", {})[k] = {"samples": int(len(seg)), "pass_after": bool(pub["whisper_pass"]), "pass_before": bool(tk[k].get("asr_match")),
                                                 "names": {mn: H.name_check(pv[mn]["text"]) for mn in models} if k in ("P5", "P7") else None}
        json.dump({"label": label, "takes": takes, "assembled_from": dict(res.get("assembled_from", {}), denoised_from=res["label"], denoise="moderate")},
                  open(pk_ / "results.json", "w"), indent=1, ensure_ascii=False)
        rep["reads"][oid] = dict(v, label=label)
        print("READ %s %s" % (oid, json.dumps({"label": label, "dur_s": v["full"]["dur_s"], "lufs": L1, "peak": pkdb, "clip_n": v["full"]["clip_n"], "pass": v["full"]["pass"],
                                                "word_errors": v["full"]["word_errors"], "longest_gap_s": v["full"]["longest_gap_s"], "ellipsis_gaps_s": el,
                                                "words_per_s": v["full"]["words_per_s"], "floor_rel_speech_db": v["floor_rel_speech_db"], "speech_200_4000_change_db": v["speech_200_4000_change_db"],
                                                "names_good": {mn: [n["good"] for n in v["full"]["name_check"][mn]] for mn in models},
                                                "paras_pass_after": [v["paragraphs"][k]["pass_after"] for k in KEYS]})), flush=True)
    json.dump(rep, open(deliver / "report-h19-r1-denoise.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]), sys.argv[5])
