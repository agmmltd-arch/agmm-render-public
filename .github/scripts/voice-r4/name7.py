"""H30B final voice, round 7 (10 Dec 2026): the owner hears the name at the end of read B's P5 as odd, while the same name in P7 (the
web address) sounds right. This re-reads ONLY the end of P5 by VoxCPM2 continuation from read B's own audio (P4 and the first two sentences
of P5 as prompt_wav_path + prompt_text, the Sam reference as reference_wav_path, B's style, cfg and steps), many seeds and five texts, then
splices the best takes into B at the onset of the lead-in word before the name (LEAD) so every other sample of B is unchanged. A splice of P7's own name is the fallback.
The new read is denoised exactly like round 6 (DeepFilterNet3 + 72 Hz zero-phase high-pass) and only the new P5 is taken from that run:
P1-P4, P6 and P7 are byte-identical copies of the round-6 B1 / B2 pack files.

  name7.py synth    PRIVATE_DIR FOLDER SHARD NSHARDS BPACK OUTDIR
  name7.py assemble PRIVATE_DIR FOLDER SHARDS_DIR BPACK B1PACK B2PACK OUTDIR RUN_ID

PRIVACY as in rounds 3-6: script text, engine text, transcripts and audio go only to OUTDIR (encrypted by the workflow); the log carries
ids and numbers only.
"""
import sys, os, json, glob, shutil, pathlib, hashlib, time
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import synth4 as Q
S, V = Q.S, Q.V
SR = 24000
KEYS = Q.KEYS
HOP = 240          # 10 ms
XF = 0.008         # crossfade at every join, s


# ------------------------------------------------------------------ helpers ------------------------------------------------------------------
def load_req(priv, folder):
    base = priv / folder
    script = V.script_texts(base)
    import re
    sent = re.split(r"(?<=[.!?])\s+", script["P5"].strip())
    SECOND[0] = V.norm(sent[1])[0]; LEAD[0] = V.norm(sent[2])[0]
    return base, json.load(open(base / "voice-r4" / "request-r7.json")), script


def bpack(packd):
    res = json.load(open(os.path.join(packd, "results.json")))
    tk = {t["key"]: t for t in res["takes"]}
    P = {}
    for k in KEYS:
        stem = "%s.t%d" % (k, tk[k]["take"])
        a, s = sf.read(os.path.join(packd, stem + ".wav"), dtype="float32"); assert s == SR
        P[k] = {"a": a, "stem": stem, "words": json.load(open(os.path.join(packd, stem + ".words.json"))),
                "receipt": json.load(open(os.path.join(packd, stem + ".receipt.json")))}
    return res, tk, P


def wlist(seg):
    return [{"w": w["word"].strip(), "s": float(w["start"]), "e": float(w["end"])} for s in seg["segments"] for w in s["words"]]


def env_db(a):
    n = len(a) // HOP
    fr = a[:n * HOP].reshape(n, HOP).astype(np.float64)
    return 10 * np.log10((fr ** 2).mean(1) + 1e-12)


def active(a):
    e = env_db(a); thr = max(e.max() - 14.0, np.percentile(e, 10) + 5.0)
    return e > thr, e


def runs(mask, lo, hi, val=False):
    """(start_frame, end_frame) runs of mask == val inside [lo, hi) frames"""
    out, i = [], max(0, lo)
    hi = min(hi, len(mask))
    while i < hi:
        if mask[i] == val:
            j = i
            while j < hi and mask[j] == val: j += 1
            out.append((i, j)); i = j
        else:
            i += 1
    return out


def zc(a, i, w=0.002):
    """nearest zero crossing to sample i within +-w s"""
    k = int(w * SR); lo, hi = max(1, i - k), min(len(a) - 1, i + k)
    s = np.where(np.signbit(a[lo - 1:hi - 1]) != np.signbit(a[lo:hi]))[0]
    return int(lo + s[np.argmin(np.abs(lo + s - i))]) if len(s) else int(i)


def join(parts):
    """concatenate with equal-power crossfades of XF s (each join sits in a pause)"""
    n = int(XF * SR); out = parts[0].astype(np.float64)
    for p in parts[1:]:
        p = p.astype(np.float64); t = np.linspace(0, np.pi / 2, n)
        mid = out[-n:] * np.cos(t) + p[:n] * np.sin(t)
        out = np.concatenate([out[:-n], mid, p[n:]])
    return out.astype(np.float32)


def find(ws, pred, start=0):
    for i in range(start, len(ws)):
        if pred(V.norm(ws[i]["w"])): return i
    return None


LEAD, SECOND = [None], [None]      # first tokens of P5's third and second sentences, set from the private script at run time


def is_lead(t):
    return bool(t) and t[0] == LEAD[0]


def pyin(a):
    import librosa
    f0, vf, _ = librosa.pyin(a.astype(np.float32), fmin=60, fmax=300, sr=SR, frame_length=1024, hop_length=HOP)
    return f0


def st(a, b):
    return float(12 * np.log2(a / b)) if a and b else None


def mfcc(a):
    import librosa
    m = librosa.feature.mfcc(y=a.astype(np.float32), sr=SR, n_mfcc=14, n_fft=1024, hop_length=HOP)[1:]
    return m - m.mean(1, keepdims=True)


def dtw(a, b):
    import librosa
    D, wp = librosa.sequence.dtw(X=mfcc(a), Y=mfcc(b), metric="euclidean")
    return round(float(D[-1, -1] / len(wp)), 3)


def letters(seg):
    """syllable nuclei of a spelled name (one per letter): peaks of the 300-3000 Hz band energy, 10 ms frames, 30 ms smoothing,
    prominence >= 3 dB, >= 80 ms apart, within 20 dB of the loudest; per-letter spans cut at the minima between peaks"""
    from scipy.signal import find_peaks, stft
    f, t, Z = stft(seg.astype(np.float64), fs=SR, nperseg=512, noverlap=512 - HOP)
    m = (f >= 300) & (f <= 3000)
    e = 10 * np.log10((np.abs(Z[m]) ** 2).sum(0) + 1e-12)
    e = np.convolve(e, np.ones(3) / 3, mode="same")
    pk, _ = find_peaks(e, prominence=3.0, distance=8, height=e.max() - 20)
    bounds = [0] + [int(pk[i] + np.argmin(e[pk[i]:pk[i + 1]])) for i in range(len(pk) - 1)] + [len(e)]
    spans = [round((bounds[i + 1] - bounds[i]) * HOP / SR, 3) for i in range(len(bounds) - 1)]
    dips = [round(float(min(e[pk[i]], e[pk[i + 1]]) - e[bounds[i + 1]]), 1) for i in range(len(pk) - 1)]
    return {"n": int(len(pk)), "spans_s": spans, "dip_db": dips, "peak_t": [round(float(p * HOP / SR), 3) for p in pk],
            "bounds_s": [round(b * HOP / SR, 3) for b in bounds]}


def name_measures(seg, ref_name):
    """everything about one spoken name segment (onset to end)"""
    L = letters(seg)
    f0 = pyin(seg)
    per = []
    for i in range(len(L["bounds_s"]) - 1):
        a0, a1 = int(L["bounds_s"][i] * SR / HOP), int(L["bounds_s"][i + 1] * SR / HOP)
        v = f0[a0:a1]; v = v[np.isfinite(v)]
        per.append(round(float(np.median(v)), 1) if len(v) else None)
    last = f0[int(L["bounds_s"][-2] * SR / HOP):] if len(L["bounds_s"]) >= 2 else f0
    v = last[np.isfinite(last)]
    fall = None
    if len(v) >= 6:
        q = max(2, len(v) // 4); fall = round(st(float(np.median(v[-q:])), float(np.median(v[:q]))), 2)
    vv = f0[np.isfinite(f0)]
    return {"dur_s": round(len(seg) / SR, 3), "letters": L, "f0_per_letter_hz": per, "final_fall_st": fall,
            "f0_median_hz": round(float(np.median(vv)), 1) if len(vv) else None,
            "voiced_frac": round(float(np.isfinite(f0).mean()), 2),
            "dtw_to_p7_name": dtw(seg, ref_name) if ref_name is not None else 0.0}


def level_db(a):
    m, e = active(a)
    return round(float(10 * np.log10((10 ** (e[m] / 10)).mean())), 2) if m.any() else None


def f0_med(a):
    f = pyin(a); f = f[np.isfinite(f)]
    return float(np.median(f)) if len(f) else None


# ------------------------------------------------------------------ B's own landmarks ------------------------------------------------------------------
def b_landmarks(P):
    """in B's P5: the onset of LEAD (end of the pause after the second sentence), the end of LEAD, the name's onset and end;
    in B's P7: the name's onset and end"""
    a = P["P5"]["a"]; ws = wlist(P["P5"]["words"]); m, e = active(a)
    it = find(ws, is_lead); assert it is not None and it > 0
    lo, hi = int((ws[it - 1]["e"] - 0.05) * 100), int((ws[it]["s"] + 0.15) * 100)
    r = max(runs(m, lo, hi), key=lambda x: x[1] - x[0]); onset = r[1]
    nm = runs(m, onset + 8, int((ws[-1]["e"] + 0.2) * 100))          # pauses after LEAD
    nm = [x for x in nm if x[1] - x[0] >= 3]
    beat = max(nm, key=lambda x: x[1] - x[0]) if nm else (onset + 30, onset + 30)
    act = np.where(m)[0]; end = int(act[act >= beat[1]].max()) + 1
    b5 = {"lead_onset": onset * HOP, "lead_end": beat[0] * HOP, "name_onset": beat[1] * HOP, "name_end": end * HOP,
          "beat_s": round((beat[1] - beat[0]) / 100, 3)}
    a7 = P["P7"]["a"]; w7 = wlist(P["P7"]["words"]); m7, _ = active(a7)
    i7 = find(w7, lambda t: "agmm" in t); assert i7 is not None
    lo = int((w7[i7]["s"] - 0.25) * 100); hi = int((w7[i7]["s"] + 0.05) * 100)
    rr = [x for x in runs(m7, lo, hi) if x[1] - x[0] >= 2]
    on7 = rr[-1][1] if rr else int(w7[i7]["s"] * 100)
    nx = w7[i7 + 1]["s"] if i7 + 1 < len(w7) else w7[i7]["e"] + 0.1
    e7 = env_db(a7); lo, hi = int((nx - 0.10) * 100), int((nx + 0.06) * 100)
    end7 = lo + int(np.argmin(e7[lo:hi]))
    b7 = {"name_onset": on7 * HOP, "name_end": end7 * HOP}
    return b5, b7


# ------------------------------------------------------------------ build and measure one new P5 ------------------------------------------------------------------
def build_p5(P, b5, piece, piece_lm, beat_to=None, beat_win=(0.15, 0.30)):
    """B's P5 up to the onset of LEAD + piece (LEAD, pause, name; piece_lm gives its landmarks in samples) + B's own tail after
    its name. All joins snap to zero crossings and crossfade; the pause after LEAD is shortened to beat_to if longer than the window."""
    a = P["P5"]["a"]; pre = 0.03
    c_in = zc(a, b5["lead_onset"] - int(pre * SR))
    p0 = zc(piece, max(0, piece_lm["lead_onset"] - int(pre * SR)))
    p1 = zc(piece, min(len(piece) - 1, piece_lm["name_end"] + int(0.06 * SR)))
    tail0 = zc(a, min(len(a) - 1, b5["name_end"] + int(0.06 * SR)))
    seg = piece[p0:p1].copy(); lm = {k: v - p0 for k, v in piece_lm.items()}
    beat_raw = (lm["name_onset"] - lm["lead_end"]) / SR; trimmed = False
    if beat_to is not None and beat_raw > beat_win[1]:
        cut = int((beat_raw - beat_to) * SR) - int(XF * SR); mid = (lm["lead_end"] + lm["name_onset"]) // 2
        c0 = zc(seg, mid - cut // 2); c1 = zc(seg, c0 + cut)
        seg = join([seg[:c0], seg[c1:]]); d = c1 - c0 + int(XF * SR)
        for k in ("name_onset", "name_end"): lm[k] -= d
        trimmed = True
    new = join([a[:c_in], seg, a[tail0:]])
    off = c_in - int(XF * SR)
    lm_new = {k: v + off for k, v in lm.items()}
    beat = (lm_new["name_onset"] - lm_new["lead_end"]) / SR
    return new, lm_new, {"c_in_s": round(c_in / SR, 3), "tail_from_s": round(tail0 / SR, 3), "beat_raw_s": round(beat_raw, 3),
                         "beat_s": round(beat, 3), "beat_trimmed": trimmed}


def piece_landmarks(g, ws, variant):
    """landmarks in a generated continuation: onset of LEAD, end of LEAD (start of the pause), name onset, name end"""
    m, e = active(g)
    it = find(ws, is_lead)
    if it is None: return None, "no_lead"
    rr = [x for x in runs(m, 0, int((ws[it]["s"] + 0.12) * 100)) if x[1] - x[0] >= 4]
    onset = rr[-1][1] if rr and rr[-1][1] <= (ws[it]["s"] + 0.12) * 100 else int(np.where(m)[0][0])
    if variant == "T4":         # the name runs on into the address: it ends at the energy minimum before the next word
        nxt = find(ws, lambda t: bool(t) and ("dot" in t or "co" in t) and "agmm" not in t, it + 1)
        if nxt is None: return None, "no_address_word"
        lo, hi = int((ws[nxt]["s"] - 0.10) * 100), int((ws[nxt]["s"] + 0.06) * 100)
        end = lo + int(np.argmin(e[lo:hi]))
    else:
        act = np.where(m)[0]; end = int(act.max()) + 1
    nm = [x for x in runs(m, onset + 8, end) if x[1] - x[0] >= 3]
    if nm:
        beat = max(nm, key=lambda x: x[1] - x[0])
    else:                       # no pause: the name starts where LEAD ends
        b = int(ws[it]["e"] * 100); beat = (b, b)
    return {"lead_onset": onset * HOP, "lead_end": beat[0] * HOP, "name_onset": beat[1] * HOP, "name_end": end * HOP}, None


def measure_p5(new, lm, P, b5, b7, script, models, path, remb, bemb, gate):
    """the ranking numbers for one candidate P5 (public) and the private detail"""
    sf.write(path, new, SR, subtype="FLOAT")
    pub, pv, segs = V.check("P5", path, script["P5"], models)
    name = new[lm["name_onset"]:lm["name_end"]]
    ref = P["P7"]["a"][b7["name_onset"]:b7["name_end"]]
    nmz = name_measures(name, ref)
    ctx = P["P5"]["a"][:b5["lead_onset"]]          # B's own first two sentences of P5
    part = new[lm["lead_onset"]:lm["name_end"]]
    lv = level_db(part); lv0 = level_db(ctx); f0p = f0_med(part); f00 = f0_med(ctx)
    try:
        e = S.embed(part, SR); sim = round(float(np.dot(e, remb)), 4); simb = round(float(np.dot(e, bemb)), 4)
    except Exception:
        sim = simb = None
    ws = pv["medium.en"]["words"]
    it = find(ws, is_lead)
    rend = {}
    for mn in models:
        tk_ = pv[mn]["text"].split(); j = max([i for i, x in enumerate(tk_) if V.norm(x)[:1] == [LEAD[0]]] or [max(0, len(tk_) - 3)])
        rend[mn] = " ".join(tk_[j:])
    art = {mn: rend[mn].split()[1:2] == ["a"] for mn in models}          # the first letter heard as the article "a"
    brand = {mn: "agmm" in V.norm(pv[mn]["text"]) for mn in models}
    r = {"word_errors": {mn: pub[mn]["word_errors"] for mn in models}, "whisper_pass": bool(pub["whisper_pass"]),
         "lead_heard": it is not None, "brand_both": all(brand.values()), "first_letter_as_article": art,
         "name": nmz, "level_db_vs_B": round(lv - lv0, 2) if lv is not None and lv0 is not None else None,
         "f0_st_vs_B": round(st(f0p, f00), 2) if f0p and f00 else None, "sim_sam": sim, "sim_B_P5": simb,
         "p5_dur_s": round(len(new) / SR, 3), "clip_n": int(np.sum(np.abs(new) >= 0.99))}
    g = {"whisper_both": r["whisper_pass"], "lead": r["lead_heard"], "brand": r["brand_both"],
         "letters_eq_p7": nmz["letters"]["n"] == gate["p7_letters"],
         "final_m_falls": nmz["final_fall_st"] is not None and nmz["final_fall_st"] <= -1.0,
         "beat_in_window": gate["beat"][0] <= gate["beat_s"] <= gate["beat"][1],
         "not_article": not any(art.values()),
         "sim": (sim or 0) >= gate["min_sim"],
         "level_2db": r["level_db_vs_B"] is not None and abs(r["level_db_vs_B"]) <= 2.0,
         "f0_2st": r["f0_st_vs_B"] is not None and abs(r["f0_st_vs_B"]) <= 2.0,
         "no_clip": r["clip_n"] == 0}
    r["gates"] = g; r["gates_passed"] = int(sum(g.values())); r["gates_total"] = len(g)
    return r, {"rendered": rend, "texts": {mn: pv[mn]["text"] for mn in models}, "diff": {mn: pv[mn]["diff"] for mn in models}}, segs


# ------------------------------------------------------------------ synth ------------------------------------------------------------------
def jobs(req):
    return [(v, s) for v in sorted(req["variants"]) for s in req["seeds"]]


def synth_mode(priv, folder, shard, nsh, packd, out):
    out.mkdir(parents=True, exist_ok=True)
    base, req, script = load_req(priv, folder)
    mine = jobs(req)[shard::nsh]
    print("shard %d/%d: %d of %d takes" % (shard, nsh, len(mine), len(jobs(req))), flush=True)
    if not mine: return
    res, tk, P = bpack(packd)
    gain = float(P["P5"]["receipt"]["gain"])
    b5, b7 = b_landmarks(P)
    models = V.load_whisper()
    src = priv / req["ref"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == req["ref_sha256"], "reference sha256 mismatch"
    ref = out / "ref-sam.wav"; S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    bemb = S.embed(P["P5"]["a"][b5["lead_onset"]:b5["name_end"]], SR)
    # the prompt: B's P4 and P5 up to 30 ms before LEAD, at the engine's own level (the pack applied one gain to the whole pass)
    pr = np.concatenate([P["P4"]["a"], P["P5"]["a"][:b5["lead_onset"] - int(0.03 * SR)]]) / gain
    prompt = out / "prompt.wav"; sf.write(prompt, pr.astype(np.float32), SR, subtype="FLOAT")
    print("B landmarks: P5 lead_onset %.3f name %.3f-%.3f beat %.3f s; P7 name %.3f-%.3f s; prompt %.2f s; gain %.3f" % (
        b5["lead_onset"] / SR, b5["name_onset"] / SR, b5["name_end"] / SR, b5["beat_s"], b7["name_onset"] / SR, b7["name_end"] / SR,
        len(pr) / SR, gain), flush=True)
    gate = {"p7_letters": letters(P["P7"]["a"][b7["name_onset"]:b7["name_end"]])["n"], "beat": req["beat_window_s"], "min_sim": req["min_sim"]}
    import engines as E
    t0 = time.perf_counter()
    with S.quiet():
        e = E.ENGINES["voxcpm2"]()
    print("engine loaded in %.0f s" % (time.perf_counter() - t0), flush=True)
    rows = []
    for var, seed in mine:
        t1 = time.perf_counter(); cid = "%s-s%d" % (var, seed)
        try:
            import torch
            torch.manual_seed(int(seed))
            with S.quiet():
                w = e.m.generate(text="(%s)%s" % (req["style"], req["variants"][var]), prompt_wav_path=str(prompt), prompt_text=req["prompt_text"],
                                 reference_wav_path=str(ref), cfg_value=float(req["cfg"]), inference_timesteps=int(req["steps"]), seed=int(seed))
            g = np.asarray(E.to24(w, e.sr), dtype=np.float32) * gain
        except Exception as ex:
            print("FAIL %s %s" % (cid, type(ex).__name__), flush=True); continue
        gp = out / ("g-%s.wav" % cid); sf.write(gp, g, SR, subtype="FLOAT")
        text, ws, _ = V.transcribe(models["medium.en"], str(gp))
        lm, why = piece_landmarks(g, ws, var)
        row = {"id": cid, "variant": var, "seed": seed, "gen_s": round(len(g) / SR, 3), "synth_s": round(time.perf_counter() - t1, 1)}
        if lm is None:
            row["skip"] = why; print(json.dumps(row), flush=True); rows.append(row); continue
        try:
            new, lm_new, info = build_p5(P, b5, g, lm, beat_to=req["beat_trim_to_s"], beat_win=req["beat_window_s"])
            row.update(info)
            gate["beat_s"] = info["beat_s"]
            r, priv_, segs = measure_p5(new, lm_new, P, b5, b7, script, models, str(out / ("c-%s.wav" % cid)), remb, bemb, gate)
        except Exception as ex:
            row["skip"] = "measure_" + type(ex).__name__; print(json.dumps(row), flush=True); rows.append(row); continue
        row.update(r); row["landmarks"] = {k: int(v) for k, v in lm_new.items()}
        print(json.dumps({k: row[k] for k in row if k not in ("name", "landmarks")} | {"letters": r["name"]["letters"]["n"], "fall": r["name"]["final_fall_st"],
                          "dtw": r["name"]["dtw_to_p7_name"]}), flush=True)
        rows.append(dict(row, private=priv_, segs=segs, gen_text_medium=text))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)
    json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ denoise (exactly round 6) ------------------------------------------------------------------
_DF = {}


def den(x, lim):
    import torch
    from df.enhance import enhance, init_df
    from scipy.signal import resample_poly, butter, sosfiltfilt
    import denoise6 as D6
    if not _DF:
        with S.quiet(): _DF["m"], _DF["st"], _ = init_df()
    dsr = _DF["st"].sr()
    y48 = resample_poly(x.astype(np.float64), dsr, SR).astype(np.float32)
    with torch.no_grad(), S.quiet():
        e48 = enhance(_DF["m"], _DF["st"], torch.from_numpy(y48).unsqueeze(0), atten_lim_db=lim).squeeze(0).numpy()
    y = resample_poly(e48.astype(np.float64), SR, dsr)
    y = (y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))).astype(np.float64)
    lg = D6.lag(x, y.astype(np.float32))
    if lg > 0: y = np.concatenate([np.zeros(lg), y[:-lg]])
    elif lg < 0: y = np.concatenate([y[-lg:], np.zeros(-lg)])
    return sosfiltfilt(butter(4, 72.0, btype="highpass", fs=SR, output="sos"), y), int(lg)


# ------------------------------------------------------------------ assemble ------------------------------------------------------------------
def splice_candidate(P, b5, b7):
    """fallback: P7's own name (onset to end) after B's LEAD with a 0.22 s pause, matched to the level of the name it replaces"""
    a5 = P["P5"]["a"]; a7 = P["P7"]["a"]
    nm = a7[max(0, b7["name_onset"] - int(0.03 * SR)):b7["name_end"]].copy()
    old = a5[b5["name_onset"]:b5["name_end"]]
    g = 10 ** ((level_db(old) - level_db(nm)) / 20.0); nm = nm * g
    beat = 0.22
    head = a5[b5["lead_onset"] - int(0.03 * SR):b5["lead_end"] + int((beat - 0.03) * SR)]
    j1 = zc(head, len(head) - 1); head = head[:j1]
    piece = join([head, nm, a5[b5["name_end"]:b5["name_end"] + int(0.2 * SR)]])
    lm = {"lead_onset": int(0.03 * SR), "lead_end": b5["lead_end"] - (b5["lead_onset"] - int(0.03 * SR)),
          "name_onset": len(head) - int(XF * SR) + int(0.03 * SR), "name_end": len(head) - int(XF * SR) + len(nm)}
    # join checks: click (largest sample step within 5 ms of the join over the median step around it), room tone either side,
    # the pitch step from the end of LEAD to the start of the name
    jn = lm["name_onset"] - int(0.03 * SR)
    d = np.abs(np.diff(piece)); w5 = int(0.005 * SR); w100 = int(0.1 * SR)
    click = float(d[jn - w5:jn + w5].max() / (np.median(d[max(0, jn - w100):jn + w100]) + 1e-9))
    pre = piece[max(0, jn - int(0.05 * SR)):jn]; post = piece[jn:jn + int(0.025 * SR)]
    tone = round(float(20 * np.log10((np.sqrt((post ** 2).mean()) + 1e-9) / (np.sqrt((pre ** 2).mean()) + 1e-9))), 2)
    f_th = pyin(a5[b5["lead_onset"]:b5["lead_end"]]); f_th = f_th[np.isfinite(f_th)]
    f_nm = pyin(nm[int(0.03 * SR):int(0.03 * SR) + int(0.12 * SR)]); f_nm = f_nm[np.isfinite(f_nm)]
    pstep = round(st(float(np.median(f_nm[:5])), float(np.median(f_th[-5:]))), 2) if len(f_th) >= 3 and len(f_nm) >= 3 else None
    lvl = round(level_db(nm[int(0.03 * SR):]) - level_db(old), 2)
    chk = {"click_ratio": round(click, 2), "room_tone_step_db": tone, "pitch_step_st": pstep, "name_level_step_db": lvl, "gain_db": round(20 * np.log10(g), 2),
           "time_stretch": "none (P5 may change length, so the name keeps P7's own timing)"}
    chk["clean"] = bool(click < 4.0 and abs(tone) < 1.0 and pstep is not None and abs(pstep) < 2.0 and abs(lvl) < 1.0)
    return piece, lm, chk


def write_pack(label, srcpack, tk_src, res_src, newp5, take, script, models, out, extra):
    pk = out / "packs" / label; pk.mkdir(parents=True, exist_ok=True); takes = []
    for k in KEYS:
        t = dict(tk_src[k]); stem = "%s.t%d" % (k, t["take"])
        if k != "P5":
            for ext in (".wav", ".words.json", ".receipt.json"): shutil.copy(os.path.join(srcpack, stem + ext), pk / (stem + ext))
            takes.append(t); continue
        rc = json.load(open(os.path.join(srcpack, stem + ".receipt.json")))
        t["take"] = take; stem = "P5.t%d" % take
        sf.write(pk / (stem + ".wav"), newp5, SR, subtype="PCM_16")
        pub, pv, segs = V.check("P5", str(pk / (stem + ".wav")), script["P5"], models)
        json.dump(segs["medium.en"], open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        rc.update({"asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]}, "asr_match": bool(pub["whisper_pass"]),
                   "asr_match_by": {mn: pub[mn]["word_errors"] == 0 for mn in models}, "name_fix": extra})
        for kk in ("asr_text_after_denoise", "asr_match_after_denoise", "asr_match_by_after_denoise", "words_json"): rc.pop(kk, None)
        json.dump(rc, open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        ws = pv["medium.en"]["words"]; n = len(V.norm(script["P5"]))
        t.update({"dur_s": round(len(newp5) / SR, 3), "asr_match": bool(pub["whisper_pass"]), "wpm_native": round(n / (len(newp5) / SR) * 60, 1),
                  "span_wpm": round(n / max(0.1, ws[-1]["e"] - ws[0]["s"]) * 60, 1) if ws else None, "name_fix": extra.get("candidate")})
        if extra.get("sim_sam") is not None: t["sim_ref"] = {"sam": extra["sim_sam"]}
        takes.append(t)
    if os.path.exists(os.path.join(srcpack, "hook_pace.json")): shutil.copy(os.path.join(srcpack, "hook_pace.json"), pk / "hook_pace.json")
    json.dump({"label": label, "takes": takes, "assembled_from": dict(res_src.get("assembled_from", {}), name_fix_from=res_src["label"], name_fix=extra.get("candidate"))},
              open(pk / "results.json", "w"), indent=1, ensure_ascii=False)
    return pk


def pack_concat(pk):
    res = json.load(open(pk / "results.json")); xs, edges = [], [0]
    for t in res["takes"]:
        a, _ = sf.read(pk / ("%s.t%d.wav" % (t["key"], t["take"])), dtype="float32"); xs.append(a); edges.append(edges[-1] + len(a))
    return np.concatenate(xs), edges, res


def assemble_mode(priv, folder, shards, packd, b1d, b2d, out, run):
    base, req, script = load_req(priv, folder)
    deliver = out / "deliver"; deliver.mkdir(parents=True, exist_ok=True); (out / "packs").mkdir(parents=True, exist_ok=True)
    res, tk, P = bpack(packd)
    b5, b7 = b_landmarks(P)
    models = V.load_whisper()
    src = priv / req["ref"]; ref = out / "ref-sam.wav"; S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    bemb = S.embed(P["P5"]["a"][b5["lead_onset"]:b5["name_end"]], SR)
    rep = {"run": run, "source_label": res["label"]}
    # ---- task 1: B's two names measured the same way ----
    n5 = P["P5"]["a"][b5["name_onset"]:b5["name_end"]]; n7 = P["P7"]["a"][b7["name_onset"]:b7["name_end"]]
    rep["B_P5_name"] = dict(name_measures(n5, n7), onset_s=round(b5["name_onset"] / SR, 3), end_s=round(b5["name_end"] / SR, 3),
                            beat_after_lead_s=b5["beat_s"], lead_s=[round(b5["lead_onset"] / SR, 3), round(b5["lead_end"] / SR, 3)])
    rep["B_P7_name"] = dict(name_measures(n7, None), onset_s=round(b7["name_onset"] / SR, 3), end_s=round(b7["name_end"] / SR, 3))
    rep["B_whisper_private"] = {k: {"medium.en": P[k]["receipt"]["asr_text"], "small.en": P[k]["receipt"]["asr_variants"]["small.en"]} for k in ("P5", "P7")}
    rep["engine_text_private"] = {"P5_round5": req["variants"]["T0"], "P7_round5": "see request-r5.json engine_text.P7"}
    print("B P5 name: %s" % json.dumps({k: rep["B_P5_name"][k] for k in ("dur_s", "final_fall_st", "f0_per_letter_hz", "dtw_to_p7_name", "beat_after_lead_s")} | {"letters": rep["B_P5_name"]["letters"]}), flush=True)
    print("B P7 name: %s" % json.dumps({k: rep["B_P7_name"][k] for k in ("dur_s", "final_fall_st", "f0_per_letter_hz")} | {"letters": rep["B_P7_name"]["letters"]}), flush=True)
    p7n = rep["B_P7_name"]["letters"]["n"]
    # ---- the generated candidates ----
    rows, wav = [], {}
    for f in sorted(glob.glob(str(shards / "*" / "rows.json"))):
        for r in json.load(open(f))["rows"]:
            if "gates" in r: rows.append(r); wav[r["id"]] = os.path.join(os.path.dirname(f), "c-%s.wav" % r["id"])
    rows.sort(key=lambda r: (-r["gates_passed"], r["name"]["dtw_to_p7_name"]))
    rep["candidates_n"] = len(rows)
    rep["by_variant"] = {v: {"n": sum(1 for r in rows if r["variant"] == v), "all_gates": sum(1 for r in rows if r["variant"] == v and r["gates_passed"] == r["gates_total"]),
                             "whisper_both": sum(1 for r in rows if r["variant"] == v and r["gates"]["whisper_both"]),
                             "letters_eq_p7": sum(1 for r in rows if r["variant"] == v and r["gates"]["letters_eq_p7"]),
                             "not_article": sum(1 for r in rows if r["variant"] == v and r["gates"]["not_article"])} for v in sorted(req["variants"])}
    rep["gate_fail_counts"] = {g: sum(1 for r in rows if not r["gates"][g]) for g in (rows[0]["gates"] if rows else {})}
    rep["top20"] = [{k: r[k] for k in r if k not in ("private", "segs", "gen_text_medium")} for r in rows[:20]]
    print("candidates %d; by variant %s" % (len(rows), json.dumps(rep["by_variant"])), flush=True)
    print("gate fails %s" % json.dumps(rep["gate_fail_counts"]), flush=True)
    for r in rows[:10]:
        print("TOP %s gates %d/%d dtw %.3f letters %d fall %s beat %.3f sim %s lvl %s f0 %s p5 %.3f" % (r["id"], r["gates_passed"], r["gates_total"],
              r["name"]["dtw_to_p7_name"], r["name"]["letters"]["n"], r["name"]["final_fall_st"], r["beat_s"], r["sim_sam"], r["level_db_vs_B"], r["f0_st_vs_B"], r["p5_dur_s"]), flush=True)
    # ---- the splice fallback ----
    piece, plm, chk = splice_candidate(P, b5, b7)
    snew, slm, sinfo = build_p5(P, b5, piece, plm)
    gate = {"p7_letters": p7n, "beat": req["beat_window_s"], "min_sim": req["min_sim"], "beat_s": sinfo["beat_s"]}
    sr_, spv, _ = measure_p5(snew, slm, P, b5, b7, script, models, str(out / "c-splice.wav"), remb, bemb, gate)
    srow = dict(sr_, id="splice-P7-name", variant="splice", seed=None, join=chk, **sinfo); srow["landmarks"] = {k: int(v) for k, v in slm.items()}
    rep["splice"] = {k: srow[k] for k in srow if k not in ("private",)}
    print("SPLICE join %s gates %d/%d" % (json.dumps(chk), srow["gates_passed"], srow["gates_total"]), flush=True)
    # ---- order: generated takes passing every gate (by distance to P7's name), the splice if its joins are clean, then the rest ----
    full = [r for r in rows if r["gates_passed"] == r["gates_total"]]
    order = full + ([srow] if chk["clean"] and srow["gates"]["whisper_both"] else []) + [r for r in rows if r not in full]
    chosen = order[:3]
    rep["chosen"] = [c["id"] for c in chosen]
    # ---- denoise: recover the round-6 gains so untouched paragraphs stay byte-identical ----
    x0 = np.concatenate([P[k]["a"] for k in KEYS]); e4 = sum(len(P[k]["a"]) for k in KEYS[:4])
    gains = {}
    for nm_, lim, d in (("B1", 12.0, b1d), ("B2", None, b2d)):
        y, lg = den(x0, lim); ref_, _, _ = pack_concat(pathlib.Path(d))
        g = float(np.dot(y, ref_) / np.dot(y, y)); gains[nm_] = g
        print("%s gain %.5f, lag %d, residual vs round-6 pack %.1f dB" % (nm_, g, lg, 20 * np.log10(np.sqrt(np.mean((g * y - ref_) ** 2)) / np.sqrt(np.mean(ref_ ** 2)) + 1e-12)), flush=True)
    rep["deliveries"] = []
    for i, c in enumerate(chosen, 1):
        newp5 = sf.read(wav[c["id"]] if c["id"] != "splice-P7-name" else str(out / "c-splice.wav"), dtype="float32")[0]
        strengths = [("B1", 12.0, b1d, "moderate")] + ([("B2", None, b2d, "strong")] if i == 1 else [])
        for nm_, lim, d, word in strengths:
            x = np.concatenate([P[k]["a"] for k in KEYS[:4]] + [newp5] + [P[k]["a"] for k in KEYS[5:]])
            y, lg = den(x, lim); y = (y * gains[nm_]).astype(np.float32)
            refp, redges, rres = pack_concat(pathlib.Path(d))
            p5d = y[e4:e4 + len(newp5)]
            pk_ = np.clip(np.abs(p5d).max(), 0, None)
            if pk_ > 0.95: p5d = p5d * (0.95 / pk_)
            same_pre = float(np.abs(y[:e4] - refp[:e4]).max())
            take = 70000000 + i * 1000 + (1 if lim else 2)
            label = "H30Br7n%d%s-%s" % (i, "m" if lim else "s", run)
            extra = {"candidate": c["id"], "variant": c["variant"], "seed": c["seed"], "sim_sam": c.get("sim_sam"), "denoise": word, "source_label": res["label"], "denoised_like": rres["label"],
                     "kind": "splice of P7's own name" if c["id"] == "splice-P7-name" else "VoxCPM2 continuation from read B (prompt: B's P4 + P5 up to the lead-in word)"}
            pk = write_pack(label, d, {t["key"]: t for t in rres["takes"]}, rres, p5d, take, script, models, out, extra)
            xs, edges, _ = pack_concat(pk)
            # joins into the untouched neighbours
            jn = {"p4_p5_step": round(float(abs(xs[edges[4]] - xs[edges[4] - 1])), 5), "p5_p6_step": round(float(abs(xs[edges[5]] - xs[edges[5] - 1])), 5),
                  "max_abs_diff_before_p5_vs_round6": round(same_pre, 6)}
            xl, L0, L1, pkdb = S.lufs_match(xs, -17.0, -1.5)
            fn = "B-name%d-voxcpm2-sam-energetic-read-denoise-%s%s" % (i, word, "-SPLICE" if c["id"] == "splice-P7-name" else "")
            sf.write(deliver / (fn + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (fn + ".mp3"))
            full_script = " ".join(script[k] for k in KEYS)
            fpub, fpv, _ = V.check("full", str(deliver / (fn + ".wav")), full_script, models)
            # 4 s clip: from just before the second sentence through the name, faded before P6 speaks
            w5 = wlist(json.load(open(pk / ("P5.t%d.words.json" % take))))
            iy = find(w5, lambda t: bool(t) and t[0] == SECOND[0])
            s0 = edges[4] + int(((w5[iy]["s"] if iy is not None else 1.3) - 0.25) * SR)
            w6 = wlist(P["P6"]["words"]); p6on = edges[5] + int(max(0.0, w6[0]["s"] - 0.06) * SR)
            s1 = s0 + 4 * SR; clip = xl[s0:min(s1, len(xl))].copy()
            stop = p6on - s0
            if stop < len(clip):
                fo = int(0.06 * SR); clip[max(0, stop - fo):stop] *= np.linspace(1, 0, min(fo, stop)); clip[stop:] = 0
            clip[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
            clip = np.pad(clip, (0, 4 * SR - len(clip)))
            cn = "B-name%d-clip-4s-%s" % (i, word)
            if i == 1 or lim:
                sf.write(deliver / (cn + ".wav"), clip, SR, subtype="PCM_16"); V.enc_mp3(clip, SR, deliver / (cn + ".mp3"))
            d_ = {"rank": i, "candidate": c["id"], "variant": c["variant"], "label": label, "voice_run_id": run, "voice_label": label, "file": fn + ".mp3",
                  "clip": cn + ".mp3", "strength": word, "new_p5_s": round(len(p5d) / SR, 3), "old_p5_s": round(len(P["P5"]["a"]) / SR, 3),
                  "full_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pkdb, "clip_n": int(np.sum(np.abs(xl) >= 0.99)), "lag": lg,
                  "full_word_errors": {mn: fpub[mn]["word_errors"] for mn in models}, "full_pass": bool(fpub["whisper_pass"]),
                  "full_whisper_private": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models}, "joins": jn,
                  "measures": {k: c[k] for k in c if k not in ("private", "segs", "gen_text_medium")}}
            rep["deliveries"].append(d_)
            print("DELIVER %s" % json.dumps({k: d_[k] for k in ("rank", "candidate", "label", "strength", "new_p5_s", "old_p5_s", "full_s", "lufs_out", "clip_n", "full_word_errors", "joins")}), flush=True)
    json.dump(rep, open(deliver / "report-r7.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    m = sys.argv[1]
    if m == "synth":
        synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], pathlib.Path(sys.argv[7]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], pathlib.Path(sys.argv[4]), sys.argv[5], sys.argv[6], sys.argv[7], pathlib.Path(sys.argv[8]), sys.argv[9])
