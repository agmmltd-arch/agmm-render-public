"""  synth_r10.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_r10.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID        (the log carries ids and numbers only)
The H40B picker (synth_h19r4 scoring), with the R10 paragraph shape: P1 + P2 are the hook, P3 + P4 the body, P5 is a full
19-word paragraph, not a short closing sentence, so the 4.4 s P5 length limit of the short reels does not apply (as in R04 and R07)."""
import sys, pathlib
import common_r10 as C
import synth_h19r4 as R4
C.patch(R4.V)
_s = R4.score4


def score4(r, script):
    res = _s(r, script)
    if len(res) > 2 and "p5_drags" in res[1]: res[1].remove("p5_drags")
    return res


R4.score4 = score4
if sys.argv[1] == "synth": R4.R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else: R4.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
