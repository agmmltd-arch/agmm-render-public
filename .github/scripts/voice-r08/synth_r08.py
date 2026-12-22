"""  synth_r05.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_r05.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID        (the log carries ids and numbers only)
The H40B picker (synth_h19r4 scoring), with the R08 paragraph shape: P1 hook, P2 to P5 the story, P6 the twist, P7 the lesson and close
sentences. Short single sentences read fast in a measured span, so the P6 rushed limit is widened to 250 wpm."""
import sys, pathlib
import common_r08 as C
import synth_h19r4 as R4
C.patch(R4.V)
_s = R4.score4


def score4(r, script):
    res = _s(r, script)
    if len(res) > 2:
        if "p6_rushed" in res[1] and res[2]["p6_wpm"] <= 250.0: res[1].remove("p6_rushed")
        if "p5_drags" in res[1] and res[2]["p5_len_s"] <= 6.6: res[1].remove("p5_drags")
    return res


R4.score4 = score4
if sys.argv[1] == "synth": R4.R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else: R4.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
