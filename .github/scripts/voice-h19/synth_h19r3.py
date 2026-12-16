"""H19B voice, round 3 (16 Dec 2026): the round-1 pipeline (synth_h19.py, unchanged) with the pick made against the owner's brief instead of
overall pitch spread. Round 1 picked reads whose hook was the flattest, quietest and slowest part; the owner heard exactly that ("no emphasis
on the hook", "the flow is off"). Here every pass is measured in three movements (hook P1+P2, story P3+P4, close P5..P7) and scored on:
hook pitch range (and not below the story's), hook level against the story, hook pace, and even pace across the story.

  synth_h19r3.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_h19r3.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID

PRIVACY as round 1: the log carries ids and numbers only.
"""
import sys, os, json, pathlib
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import synth_h19 as H
R5, S, V, SR = H.R5, H.S, H.V, H.SR


def _legacy_encoder_load():
    """resemblyzer 0.1.4 ships its speaker encoder as a pre-1.6 pickle; the runner's current torch refuses that under its weights_only
    default. The file comes from the pinned pip package, so load it the old way, for that module only."""
    try:
        import torch, resemblyzer.voice_encoder as RV

        class _T:
            def __getattr__(self, n): return getattr(torch, n)
            @staticmethod
            def load(*a, **k): k["weights_only"] = False; return torch.load(*a, **k)
        RV.torch = _T()
    except Exception as e:
        print("encoder patch skipped: %s" % type(e).__name__, flush=True)


_legacy_encoder_load()
BRIEF = {}


def _db(x):
    return 20.0 * float(np.log10(max(1e-6, float(np.sqrt(np.mean(np.square(x)))))))


def _range(x):
    try:
        st = S.f0_stats(x, SR)
        return float(st[2]) if st and st[2] is not None else 0.0
    except Exception:
        return 0.0


def brief_score(r, script, mode=None):
    a, _ = sf.read(r["path"], dtype="float32")
    if a.ndim > 1: a = a.mean(axis=1)
    ws = r["private"]["medium.en"]["words"]; pw = R5.para_words(ws, r["keys"], script)
    if any(not pw.get(k) for k in r["keys"]):
        r["hook_wpm"] = None; return -99.0

    def seg(ks):
        return a[int(max(0.0, pw[ks[0]][0]["s"] - 0.05) * SR):int((pw[ks[-1]][-1]["e"] + 0.05) * SR)]

    def wpm(ks):
        return R5.wpm_of([w for k in ks for w in pw[k]], sum(len(V.norm(script[k])) for k in ks)) or 0.0

    hook, story, close = seg(["P1", "P2"]), seg(["P3", "P4"]), seg(["P5", "P6", "P7"])
    hw = [w for k in ("P1", "P2") for w in pw[k]]
    m = {"hook_range_st": round(_range(hook), 1), "story_range_st": round(_range(story), 1), "close_range_st": round(_range(close), 1),
         "hook_minus_story_db": round(_db(hook) - _db(story), 2), "close_minus_story_db": round(_db(close) - _db(story), 2),
         "hook_wpm": round(wpm(["P1", "P2"]), 1), "story_wpm": round(wpm(["P3", "P4"]), 1), "close_wpm": round(wpm(["P5", "P6", "P7"]), 1),
         "para_wpm": {k: round(wpm([k]), 1) for k in r["keys"]},
         "hook_max_word_gap_s": round(max([b["s"] - x["e"] for x, b in zip(hw[:-1], hw[1:])] or [0.0]), 2)}
    pv = [m["para_wpm"][k] for k in ("P1", "P2", "P3", "P4")]
    m["story_pace_jump_wpm"] = round(max(abs(x - y) for x, y in zip(pv[:-1], pv[1:])), 1)
    fails = []
    if m["hook_range_st"] < 16.0: fails.append("hook_range")
    if m["hook_range_st"] < m["story_range_st"] - 1.0: fails.append("hook_flatter_than_story")
    if m["hook_minus_story_db"] < -0.5: fails.append("hook_quieter_than_story")
    if not (180.0 <= m["hook_wpm"] <= 212.0): fails.append("hook_pace")
    if m["story_pace_jump_wpm"] > 30.0: fails.append("pace_lurch")
    if not (150.0 <= m["close_wpm"] <= 200.0): fails.append("close_pace")
    m["fails"] = fails
    sc = (-3.0 * len(fails) + min(m["hook_range_st"], 22.0) / 4.0 + min(2.0, max(-3.0, m["hook_minus_story_db"]))
          - abs(m["hook_wpm"] - 195.0) / 15.0 - m["story_pace_jump_wpm"] / 40.0 + (r.get("sim_ref") or 0.0) * 2.0)
    m["score"] = round(sc, 2); r["hook_wpm"] = m["hook_wpm"]
    BRIEF[str(r["pass"])] = dict(m, cfg=r["cfg"], seed=r["seed"], sim_ref=r.get("sim_ref"), word_perfect=bool(r.get("whisper_pass")), names_bad=r.get("names_bad"))
    print("BRIEF " + json.dumps(BRIEF[str(r["pass"])]), flush=True)
    return sc


R5.score_pass = brief_score

if __name__ == "__main__":
    if sys.argv[1] == "synth":
        R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        out = pathlib.Path(sys.argv[5])
        H.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], out, sys.argv[6])
        json.dump(BRIEF, open(out / "deliver" / "brief-h19-r3.json", "w"), indent=1)
