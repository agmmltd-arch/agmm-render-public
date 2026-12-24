"""R09 round 2, performed reads. Same engine and checks as round 1; only the pick differs. Earlier rounds marked a read down for changing
pace; here a read scores for pitch movement, a natural pace without long pauses, and stress on the request's own private key words.
  synth_r09.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_r09.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID     (the log carries ids and numbers only)"""
import sys, os, json, pathlib, subprocess
import numpy as np, soundfile as sf
import common_r09 as C
import synth_h19r4 as R4
C.patch(R4.V)
R5, V, S, SR = R4.R5, R4.V, R4.S, R4.SR
STRESS = json.load(open(pathlib.Path(sys.argv[2]) / sys.argv[3] / "request.json")).get("stress", {})
OUT = pathlib.Path(sys.argv[5]) if sys.argv[1] == "assemble" else None


def db(x): return 20.0 * float(np.log10(max(1e-6, float(np.sqrt(np.mean(np.square(x)))) if len(x) else 1e-6)))


def score(r, script):
    a, _ = sf.read(r["path"], dtype="float32")
    if a.ndim > 1: a = a.mean(axis=1)
    ws = r["private"]["medium.en"]["words"]; pw = R5.para_words(ws, r["keys"], script)
    if any(not pw.get(k) for k in r["keys"]):
        r["hook_wpm"] = None; return -99.0, ["unaligned"]
    seg = lambda w: a[int(max(0.0, w["s"]) * SR):int(w["e"] * SR)]
    wpm = {k: R5.wpm_of(pw[k], len(V.norm(script[k]))) or 0.0 for k in r["keys"]}
    lift, found, want = [], 0, 0
    for k, keys in STRESS.items():
        base = float(np.median([db(seg(w)) for w in pw[k]]))
        for t in keys:
            want += 1; hit = [w for w in pw[k] if t in V.norm(w["w"])]
            if hit: found += 1; lift.append(max(db(seg(w)) for w in hit) - base)
    gaps = [s1 - s0 for _, s0, s1 in R5.gaps_energy(a, ws)]
    sp, rg = float(r.get("f0_spread_st") or 0), float(r.get("f0_range_st") or 0)
    sim = float(r.get("sim_ref") or 0); al = R5.wpm_of(ws, sum(len(V.norm(script[k])) for k in r["keys"])) or 0.0
    m = {"spread_st": sp, "range_st": rg, "stress_db": round(float(np.mean(lift)) if lift else 0.0, 2), "stress_found": "%d/%d" % (found, want),
         "held_pauses": sum(1 for g in gaps if g >= 0.4), "longest_pause_s": round(max(gaps or [0.0]), 2), "wpm": al, "para_wpm": wpm, "sim_ref": sim}
    f = []
    if not 178.0 <= al <= 222.0: f.append("overall_pace")
    if max(wpm.values()) > 260.0: f.append("rushed_paragraph")
    if m["longest_pause_s"] > 0.7: f.append("dead_air")
    if sim < 0.76: f.append("too_far_from_reference")
    # the hook must lead: livelier than the rest of the read, never stalled mid-line
    part = lambda ks: a[int(max(0.0, pw[ks[0]][0]["s"] - 0.05) * SR):int((pw[ks[-1]][-1]["e"] + 0.05) * SR)]
    hr = R4.R3._range(part(["P1"])); rest = float(np.median([R4.R3._range(part([k])) for k in ("P3", "P4", "P5", "P6")]))
    hd = db(part(["P1"])) - db(part(["P3", "P4", "P5", "P6"])); hg = max([s1 - s0 for i, s0, s1 in R5.gaps_energy(a, ws) if i < len(pw["P1"]) - 1] or [0.0])
    m.update(hook_range_st=round(hr, 1), body_range_st=round(rest, 1), hook_minus_body_db=round(hd, 2), hook_pause_s=round(hg, 2))
    if hr < rest - 1.0: f.append("hook_flatter_than_body")
    if hd < -0.5: f.append("hook_quieter_than_body")
    if hg > 0.5: f.append("hook_stalls")
    m["fails"] = f; r["hook_wpm"] = wpm["P1"]
    sc = min(sp, 5.0) * 1.5 + min(m["stress_db"], 5.0) * 0.8 + m["held_pauses"] * 0.0 - max(0.0, m["longest_pause_s"] - 0.45) * 4.0 - abs(al - 198.0) / 20.0
    m["score"] = round(sc, 2)
    d = OUT / "deliver" / "all"; d.mkdir(parents=True, exist_ok=True); st = "%s-s%d" % (r["cfg"], r["seed"])
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", r["path"], "-c:a", "flac", "-sample_fmt", "s16", str(d / (st + ".flac"))], check=True)
    json.dump({"m": m, "words": ws}, open(d / (st + ".json"), "w"))
    return sc, f, m


R4.score4 = score
if sys.argv[1] == "synth": R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else: R4.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
