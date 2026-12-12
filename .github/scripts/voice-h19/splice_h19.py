"""H19B voice (12 Dec 2026): read B's P5 name replaced by P7's own spoken name, exactly the H30B round-8 "name4" splice that the owner chose
for the Eiffel reel (voice-r4/splice8.py, copied with only these changes: the H19B request, moderate denoise only, H19B labels and file
names). Assembly only, no synthesis. P1-P4, P6, P7 are byte-identical copies of the denoised pack.

  splice_h19.py PRIVATE_DIR FOLDER BPACK B1PACK OUTDIR RUN_ID

PRIVACY as before: audio, script and transcripts only go to OUTDIR (encrypted by the workflow); the log carries numbers only.
"""
import sys, os, json, pathlib, subprocess
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4"))
import name7 as N
import synth_h19 as H          # the H19B year normalising (applied to V.norm on import)
_load0 = N.load_req
def _load_h19(priv, folder):
    import re
    base = priv / folder
    script = N.V.script_texts(base)
    sent = re.split(r"(?<=[.!?])\s+", script["P5"].strip())
    N.SECOND[0] = N.V.norm(sent[1])[0]; N.LEAD[0] = N.V.norm(sent[2])[0]
    req = json.load(open(base / "request.json")); req.setdefault("beat_window_s", [0.15, 0.30])
    return base, req, script
N.load_req = _load_h19
S, V, SR, KEYS = N.S, N.V, N.SR, N.KEYS


def shift(a, semis, tmp):
    if abs(semis) < 1e-6: return a.copy()
    i, o = str(tmp) + ".in.wav", str(tmp) + ".out.wav"
    sf.write(i, a, SR, subtype="FLOAT")
    subprocess.run(["rubberband", "-q", "-p", "%.3f" % semis, "-F", "--fine", i, o], check=True, capture_output=True)
    b, _ = sf.read(o, dtype="float32"); os.remove(i); os.remove(o)
    return (b[:len(a)] if len(b) >= len(a) else np.pad(b, (0, len(a) - len(b)))).astype(np.float32)


def floor_db(a):
    """background inside a spoken name: the 10th percentile of its 10 ms frame levels"""
    return float(np.percentile(N.env_db(a), 10))


def make(Pd, b5, b7, semis, fade_out, tmp):
    """P7's name from 5 ms before its onset (5 ms fade-in: no trace of the word before it in P7) to its end (fade_out s fade into B's own
    silence after the old name), level-matched to the name it replaces, optionally pitch-shifted, after B's lead-in word and a 0.22 s pause"""
    a5 = Pd["P5"]["a"]; a7 = Pd["P7"]["a"]; pre = int(0.005 * SR)
    nm = a7[max(0, b7["name_onset"] - pre):b7["name_end"]].copy()
    old = a5[b5["name_onset"]:b5["name_end"]]
    nm = shift(nm, semis, tmp)
    g = 10 ** ((N.level_db(old) - N.level_db(nm[pre:])) / 20.0); nm = nm * g
    nm[:pre] *= np.linspace(0, 1, pre, dtype=np.float32)
    fo = int(fade_out * SR); nm[-fo:] *= np.cos(np.linspace(0, np.pi / 2, fo)).astype(np.float32)
    beat = 0.22
    head = a5[b5["lead_onset"] - int(0.03 * SR):b5["lead_end"] + int(beat * SR)]
    head = head[:N.zc(head, len(head) - 1)]
    e5 = N.env_db(a5); fl = float(np.percentile(e5, 10)); k = b5["name_end"] // N.HOP
    while k < min(len(e5), b5["name_end"] // N.HOP + 25) and e5[k] > fl + 3.0: k += 1        # past the old name's own decay
    t0 = N.zc(a5, k * N.HOP)
    tail = a5[t0:t0 + int(0.2 * SR)]
    piece = np.concatenate([head, nm, tail]).astype(np.float32)          # nm starts and ends at zero: plain butt joins, no crossfade needed
    h0 = int(0.03 * SR)
    lm = {"lead_onset": h0, "lead_end": b5["lead_end"] - (b5["lead_onset"] - h0), "name_onset": len(head) + pre, "name_end": len(head) + len(nm)}
    pk = float(np.abs(nm).max()) + 1e-9
    def click(j):      # the sample step across the join, dB below the name's peak (a click is a step; fades and zero crossings remove it)
        return float(20 * np.log10(abs(float(piece[j]) - float(piece[j - 1])) / pk + 1e-9))
    jn, je = len(head), len(head) + len(nm)
    sil_a = piece[jn - int(0.05 * SR):jn]; sil_b = piece[je:je + int(0.05 * SR)]
    tone_around = float(20 * np.log10((np.sqrt((sil_b ** 2).mean()) + 1e-9) / (np.sqrt((sil_a ** 2).mean()) + 1e-9)))
    tone_in = floor_db(nm[pre:]) - floor_db(old)
    # the same two silences in B's own P5 (the pause before its old name, the silence after it): B's own variation, the baseline
    ob = a5[b5["name_onset"] - int(0.05 * SR):b5["name_onset"]]; oa = a5[t0:t0 + int(0.05 * SR)]
    base = float(20 * np.log10((np.sqrt((oa ** 2).mean()) + 1e-9) / (np.sqrt((ob ** 2).mean()) + 1e-9)))
    f_th = N.pyin(a5[b5["lead_onset"]:b5["lead_end"]]); f_th = f_th[np.isfinite(f_th)]
    f_nm = N.pyin(nm[pre:pre + int(0.12 * SR)]); f_nm = f_nm[np.isfinite(f_nm)]
    pstep = N.st(float(np.median(f_nm[:5])), float(np.median(f_th[-5:]))) if len(f_th) >= 3 and len(f_nm) >= 3 else None
    lvl = N.level_db(nm[pre:]) - N.level_db(old)
    chk = {"semitones": semis, "fade_out_s": fade_out, "step_db_start": round(click(jn), 1), "step_db_end": round(click(je), 1), "old_decay_skipped_s": round((t0 - b5["name_end"]) / SR, 3),
           "background_in_name_step_db": round(tone_in, 2), "silence_before_vs_after_name_db": round(tone_around, 2), "same_in_B_db": round(base, 2), 
           "pitch_step_st": round(pstep, 2) if pstep is not None else None, "name_level_step_db": round(lvl, 2), "gain_db": round(float(20 * np.log10(g)), 2)}
    chk["clean"] = bool(chk["step_db_start"] < -40 and chk["step_db_end"] < -40 and abs(tone_in) < 1.0 and pstep is not None and abs(pstep) < 2.0 and abs(lvl) < 1.0)
    return piece, lm, chk


def main(priv, folder, packd, b1d, out, run):
    base, req, script = N.load_req(priv, folder)
    deliver = out / "deliver"; deliver.mkdir(parents=True, exist_ok=True); (out / "packs").mkdir(parents=True, exist_ok=True)
    res, tk, P = N.bpack(packd)
    b5, b7 = N.b_landmarks(P)           # sample positions from B; the denoised packs have the same samples (lag 0 in round 6)
    models = V.load_whisper()
    src = priv / req["ref"]; ref = out / "ref-sam.wav"; S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    rep = {"run": run, "variants": {}, "deliveries": []}
    for nm_, d, word, lim in (("B1", b1d, "moderate", True),):
        rres, rtk, Pd = N.bpack(d)
        bemb = S.embed(Pd["P5"]["a"][b5["lead_onset"]:b5["name_end"]], SR)
        tried = []
        for semis in (0.0, 0.25, 0.5, 0.75, 1.0):
            for fo in (0.02, 0.04):
                piece, lm, chk = make(Pd, b5, b7, semis, fo, out / "tmp")
                tried.append((chk, piece, lm)); print("TRY %s %s" % (nm_, json.dumps(chk)), flush=True)
        # cleanest: clean first, then the smallest pitch shift, then the smallest summed join faults
        # the silences either side are both B's own audio (pause after the lead-in, silence after the old name), so they are reported, not
        # gated (run 48562281707: the B baseline window caught the old name's onset). Pick: clean, then the smallest shift leaving a pitch
        # step within 1.5 st (margin under the 2 st limit), then the smallest background step inside the name.
        def cost(c): return (not c["clean"], abs(c["pitch_step_st"] or 9) > 1.5, c["semitones"], abs(c["background_in_name_step_db"]))
        tried.sort(key=lambda t: cost(t[0])); chk, piece, lm = tried[0]
        rep["variants"][nm_] = [t[0] for t in tried]
        new, lmn, info = N.build_p5(Pd, b5, piece, lm)
        gate = {"p7_letters": N.letters(Pd["P7"]["a"][b7["name_onset"]:b7["name_end"]])["n"], "beat": req["beat_window_s"], "min_sim": req["min_sim"], "beat_s": info["beat_s"]}
        r, pv, _ = N.measure_p5(new, lmn, Pd, b5, b7, script, models, str(out / ("c-%s.wav" % nm_)), remb, bemb, gate)
        # joins of the new P5 into B's own P5 head and tail (sample steps at the snapped cuts)
        take = 80004000 + (1 if lim else 2)
        label = "H19Br2%sn-%s" % (os.environ.get("READ", "B"), run)
        extra = {"candidate": "splice-P7-name", "variant": "splice", "seed": None, "sim_sam": r["sim_sam"], "denoise": word, "source_label": res["label"],
                 "denoised_like": rres["label"], "kind": "splice of P7's own name into the denoised B, joins: %s" % json.dumps(chk)}
        pk = N.write_pack(label, d, rtk, rres, new, take, script, models, out, extra)
        xs, edges, _ = N.pack_concat(pk)
        xl, L0, L1, pkdb = S.lufs_match(xs, -17.0, -1.5)
        fn = "H19B-read-%s-namefix" % os.environ.get("READ", "B")
        sf.write(deliver / (fn + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (fn + ".mp3"))
        full_script = " ".join(script[k] for k in KEYS)
        fpub, fpv, _ = V.check("full", str(deliver / (fn + ".wav")), full_script, models)
        w5 = N.wlist(json.load(open(pk / ("P5.t%d.words.json" % take))))
        iy = N.find(w5, lambda t: bool(t) and t[0] == N.SECOND[0])
        s0 = edges[4] + int(((w5[iy]["s"] if iy is not None else 1.3) - 0.25) * SR)
        w6 = N.wlist(P["P6"]["words"]); p6on = edges[5] + int(max(0.0, w6[0]["s"] - 0.06) * SR)
        clip = xl[s0:min(s0 + 4 * SR, len(xl))].copy(); stop = p6on - s0
        if stop < len(clip):
            fo = int(0.06 * SR); clip[max(0, stop - fo):stop] *= np.linspace(1, 0, min(fo, stop)); clip[stop:] = 0
        clip[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR)); clip = np.pad(clip, (0, 4 * SR - len(clip)))
        cn = "H19B-read-%s-namefix-clip-4s" % os.environ.get("READ", "B")
        sf.write(deliver / (cn + ".wav"), clip, SR, subtype="PCM_16"); V.enc_mp3(clip, SR, deliver / (cn + ".mp3"))
        dd = {"strength": word, "label": label, "voice_run_id": run, "voice_label": label, "file": fn + ".mp3", "clip": cn + ".mp3", "join": chk, **info,
              "new_p5_s": round(len(new) / SR, 3), "old_p5_s": round(len(P["P5"]["a"]) / SR, 3), "full_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pkdb,
              "clip_n": int(np.sum(np.abs(xl) >= 0.99)), "p4_p5_step": round(float(abs(xs[edges[4]] - xs[edges[4] - 1])), 5),
              "p5_p6_step": round(float(abs(xs[edges[5]] - xs[edges[5] - 1])), 5), "full_word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
              "full_whisper_private": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models},
              "p5_measures": r, "p5_whisper_private": pv, "name_check": {mn: H.name_check(fpv[mn]["text"]) for mn in models},
              "words_per_s": round(sum(len(V.norm(script[k])) for k in KEYS) / (len(xl) / SR), 2)}
        rep["deliveries"].append(dd)
        print("DELIVER %s" % json.dumps({"names_good": {mn: [x["good"] for x in dd["name_check"][mn]] for mn in models}} | {k: dd[k] for k in ("strength", "label", "join", "beat_s", "new_p5_s", "old_p5_s", "full_s", "lufs_out", "clip_n", "p4_p5_step", "p5_p6_step", "full_word_errors")}), flush=True)
        print("P5 %s %s" % (word, json.dumps({k: r[k] for k in ("word_errors", "first_letter_as_article", "level_db_vs_B", "f0_st_vs_B", "sim_B_P5", "gates_passed")} | {"letters": r["name"]["letters"]["n"], "fall": r["name"]["final_fall_st"]})), flush=True)
    json.dump(rep, open(deliver / "report-h19-r2-namefix.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
