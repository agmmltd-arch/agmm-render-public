"""R01 Freefall voice, line fixes: alternative takes of four single lines (the standing recipe: VoxCPM2 cloning the hash-locked Sam reference,
cfg 1.7, 10 steps, a happy style with a delivery note), each candidate checked by both Whisper models and by speaker similarity.
  lines_r01.py PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
Script text, transcripts and audio only go to OUTDIR (encrypted by the workflow); the log carries ids and numbers only."""
import sys, os, json, hashlib, time, pathlib
import numpy as np, soundfile as sf
import common_r01 as C
import synth_h19r3 as R3          # applies the speaker-encoder load patch on import
S, V, SR = R3.S, R3.V, R3.SR
C.patch(V)


def main(priv, folder, shard, nsh, out):
    out.mkdir(parents=True, exist_ok=True)
    req = json.load(open(priv / folder / "request.json"))
    allc = [dict(c, line=ln) for ln, d in sorted(req["lines"].items()) for c in d["cands"]]
    for c in allc: c["written"] = req["lines"][c["line"]]["written"]
    mine = allc[shard::nsh]
    print("shard %d/%d: %d of %d candidates" % (shard, nsh, len(mine), len(allc)), flush=True)
    if not mine: return
    models = V.load_whisper()
    src = priv / req["ref"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == req["ref_sha256"], "reference sha256 mismatch"
    refd = pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "refprep"; refd.mkdir(parents=True, exist_ok=True)
    ref = refd / "ref-sam.wav"; rt, rd = S.prep_ref(src, ref, models)
    ra, _ = sf.read(ref, dtype="float32"); remb = S.embed(ra, SR)
    import engines as E
    t0 = time.perf_counter()
    with S.quiet():
        e = E.ENGINES["voxcpm2"]()
    print("ref %.2f s, engine loaded in %.0f s" % (rd, time.perf_counter() - t0), flush=True)
    rows = []
    for c in mine:
        t1 = time.perf_counter()
        try:
            with S.quiet():
                raw = e.gen(c["engine_text"], c["seed"], ref=str(ref), style=req["styles"][c["style"]], cfg=req["cfg"], steps=req["steps"])
        except Exception as ex:
            print("FAIL %s %s" % (c["id"], type(ex).__name__), flush=True); continue
        a, _ = V.trim(np.asarray(raw, dtype=np.float32), SR)
        sf.write(out / (c["id"] + ".wav"), a, SR, subtype="FLOAT")
        pub, pv, _ = V.check(c["id"], str(out / (c["id"] + ".wav")), c["written"], models)
        try: sim = round(float(np.dot(S.embed(a, SR), remb)), 4)
        except Exception: sim = None
        row = {"id": c["id"], "line": c["line"], "variant": c["variant"], "seed": c["seed"], "dur_s": round(len(a) / SR, 3), "sim_ref": sim,
               "clip_n": int(np.sum(np.abs(a) >= 0.99)), "word_errors": {mn: pub[mn]["word_errors"] for mn in models}, "synth_s": round(time.perf_counter() - t1, 1)}
        print(json.dumps(row), flush=True)
        rows.append(dict(row, engine_text=c["engine_text"], style=req["styles"][c["style"]], heard={mn: pv[mn]["text"] for mn in models}))
        json.dump({"shard": shard, "rows": rows}, open(out / "rows.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), pathlib.Path(sys.argv[5]))
