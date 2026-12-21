"""  synth_h43.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_h43.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID        (the log carries ids and numbers only)
H40B round 2's synth (voice-h40/synth_h40.py over voice-h19/synth_h19r4.py) for a nine-paragraph script: the pace-flow paragraphs and the
P5 length limit come from the request (this P5 is a story line, not the spelled name)."""
import sys, pathlib
import common_h43 as C
import synth_h19r4 as R4
C.patch(R4.V, sys.argv[2], sys.argv[3])
C.set_keys(R4.R5.KEYS, sys.argv[2], sys.argv[3])
_rq = C.req(sys.argv[2], sys.argv[3])
R4.FLOW = tuple(_rq["flow_keys"])
_s = R4.score4


def score4(r, script):
    res = _s(r, script)
    if len(res) > 2 and "p5_drags" in res[1] and res[2]["p5_len_s"] <= float(_rq["p5_max_s"]): res[1].remove("p5_drags")
    return res


R4.score4 = score4
_b = R4.H.build


def build(*a, **k):
    rep = _b(*a, **k)
    rep["pack_all_match"] = all(t["asr_match"] for t in rep.get("pack", [])) and len(rep.get("pack", [])) == len(R4.R5.KEYS)
    return rep


R4.H.build = build
if sys.argv[1] == "synth": R4.R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else: R4.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
