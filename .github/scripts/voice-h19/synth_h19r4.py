"""H19B voice, round 4 (16 Dec 2026). Owner on round 3: hook fixed, "fix the flow, then make it sound slightly less like Sam and more like
a person happy reading the reel". Round 3 scored pace only through P1..P4, so the close still lurched (P4 250 wpm, P5 130, P6 257) and the
story ran at 220+ wpm. This round scores pace across the whole read (P5 judged by its length: it holds the spelled name and two beats),
caps the story pace, and prefers a pass a little further from the reference (similarity around 0.84) with a looser guidance value and
happy, smiling styles in the request. The pick is by brief failures first, then word errors, then score.

  synth_h19r4.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_h19r4.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID

PRIVACY as round 1: the log carries ids and numbers only.
"""
import sys, os, json, glob, pathlib
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import synth_h19r3 as R3          # applies the speaker-encoder load patch on import
H, R5, S, V, SR = R3.H, R3.R5, R3.S, R3.V, R3.SR
BRIEF = {}
FLOW = ("P1", "P2", "P3", "P4", "P6", "P7")


def score4(r, script):
    a, _ = sf.read(r["path"], dtype="float32")
    if a.ndim > 1: a = a.mean(axis=1)
    ws = r["private"]["medium.en"]["words"]; pw = R5.para_words(ws, r["keys"], script)
    if any(not pw.get(k) for k in r["keys"]):
        r["hook_wpm"] = None; return -99.0, ["unaligned"]

    def seg(ks):
        return a[int(max(0.0, pw[ks[0]][0]["s"] - 0.05) * SR):int((pw[ks[-1]][-1]["e"] + 0.05) * SR)]

    def wpm(ks):
        return R5.wpm_of([w for k in ks for w in pw[k]], sum(len(V.norm(script[k])) for k in ks)) or 0.0

    hook, story = seg(["P1", "P2"]), seg(["P3", "P4"])
    pv = {k: round(wpm([k]), 1) for k in r["keys"]}
    fl = [pv[k] for k in FLOW]
    sim = float(r.get("sim_ref") or 0.0)
    m = {"hook_range_st": round(R3._range(hook), 1), "story_range_st": round(R3._range(story), 1),
         "hook_minus_story_db": round(R3._db(hook) - R3._db(story), 2), "hook_wpm": round(wpm(["P1", "P2"]), 1), "story_wpm": round(wpm(["P3", "P4"]), 1),
         "p6_wpm": pv["P6"], "p7_wpm": pv["P7"], "para_wpm": pv, "p5_len_s": round(pw["P5"][-1]["e"] - pw["P5"][0]["s"], 2),
         "flow_jump_wpm": round(max(abs(x - y) for x, y in zip(fl[:-1], fl[1:])), 1), "flow_spread_wpm": round(float(np.std(fl)), 1), "sim_ref": sim}
    fails = []
    if m["hook_range_st"] < 15.0: fails.append("hook_range")
    if m["hook_range_st"] < m["story_range_st"] - 1.0: fails.append("hook_flatter_than_story")
    if m["hook_minus_story_db"] < -0.5: fails.append("hook_quieter_than_story")
    if not (178.0 <= m["hook_wpm"] <= 212.0): fails.append("hook_pace")
    if not (180.0 <= m["story_wpm"] <= 218.0): fails.append("story_pace")
    if m["p6_wpm"] > 235.0: fails.append("p6_rushed")
    if m["flow_jump_wpm"] > 32.0: fails.append("pace_lurch")
    if m["p5_len_s"] > 4.4: fails.append("p5_drags")
    if sim < 0.78: fails.append("too_far_from_reference")
    m["fails"] = fails
    sc = (min(m["hook_range_st"], 22.0) / 4.0 + min(2.0, max(-3.0, m["hook_minus_story_db"])) - abs(m["hook_wpm"] - 195.0) / 15.0
          - m["flow_jump_wpm"] / 20.0 - m["flow_spread_wpm"] / 10.0 - max(0.0, m["story_wpm"] - 205.0) / 10.0 - abs(sim - 0.84) * 15.0)
    m["score"] = round(sc, 2); r["hook_wpm"] = m["hook_wpm"]
    return sc, fails, m


def assemble_mode(priv, folder, shards_dir, out, run):
    base, req, script = H.load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    rows = []
    for f in sorted(glob.glob(os.path.join(shards_dir, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); rows.append(r)
    for r in rows:
        want = " ".join(script[k] for k in r["keys"])
        for mn in ("small.en", "medium.en"):
            n, ops = V.diff(V.norm(want), V.norm(r["private"][mn]["text"])); r[mn]["word_errors"] = n; r["private"][mn]["diff"] = ops
        r["whisper_pass"] = all(r[mn]["word_errors"] == 0 for mn in ("small.en", "medium.en"))
        nc = [x for mn in ("small.en", "medium.en") for x in H.name_check(r["private"][mn]["text"])]
        r["names_good"] = sum(1 for x in nc if x["good"]); r["names_bad"] = sum(1 for x in nc if not x["good"])
        r["_errs"] = sum(r[mn]["word_errors"] for mn in ("small.en", "medium.en"))
        res = score4(r, script); r["_score"], r["_fails"] = res[0], res[1]
        if len(res) > 2:
            BRIEF[str(r["pass"])] = dict(res[2], cfg=r["cfg"], seed=r["seed"], errs=r["_errs"], names_bad=r["names_bad"], clip_n=r.get("clip_n"))
            print("BRIEF " + json.dumps(BRIEF[str(r["pass"])]), flush=True)
    rep = {"run": run, "options": {}}
    for oid in ("A", "B", "C"):
        cand = [r for r in rows if r["cfg"] == oid and not r["clip_n"] and (r.get("sim_ref") or 0) >= req["min_sim"]]
        # at most one word error on each model, then fewest brief failures, then fewest word errors, then the score
        cand.sort(key=lambda r: (r["_errs"] > 2, len(r["_fails"]), r["_errs"], -r["_score"]))
        if not cand:
            print("OPTION %s: no usable pass" % oid, flush=True); rep["options"][oid] = {"error": "no usable pass"}; continue
        o = H.build(oid, cand[0], script, models, out, deliver, packs, run, req)
        o["brief_fails"] = cand[0]["_fails"]; o["candidates"] = [{"pass": r["pass"], "seed": r["seed"], "errs": r["_errs"], "fails": r["_fails"], "score": round(r["_score"], 2)} for r in cand]
        print("PICK %s %s" % (oid, json.dumps({"seed": cand[0]["seed"], "errs": cand[0]["_errs"], "fails": cand[0]["_fails"], "score": round(cand[0]["_score"], 2)})), flush=True)
        rep["options"][oid] = o
    json.dump(rep, open(deliver / "report-h19-r1.json", "w"), indent=1, ensure_ascii=False)
    json.dump(BRIEF, open(deliver / "brief-h19-r4.json", "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
