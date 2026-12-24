"""The per-paragraph pace evening of voice-h19/tempo_h19.py run on rushed paragraphs only: a performed read keeps its own pace.
  tempo_r09.py PACKS_DIR OUTDIR RUN_ID            PACKS_DIR holds the denoised packs"""
import sys, os, glob, json, pathlib, subprocess
import common_r09
import tempo_h19 as T
packs, out, run = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]
for rj in sorted(glob.glob(os.path.join(packs, "*m-" + run, "results.json"))):
    res = json.load(open(rj)); o = res["label"].split("-")[0][-2]; f = {}
    for t in res["takes"]:
        w = t.get("span_wpm")
        f[t["key"]] = round(max(0.9, 222.0 / w), 4) if w and w > 222.0 else 1.0      # only a rushed paragraph is eased, never by more than 10 percent
    T.FACTORS = f; T.LABEL = "R09r2%st" % o; sub = out / ("t" + o)
    T.main(os.path.dirname(rj), sub, run)
    src = sub / "deliver" / "H19B-voice-final.wav"; dst = out / "deliver" / ("R09-read-%s.mp3" % o)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", "loudnorm=I=-17:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", str(dst)], check=True)
    os.rename(sub / "packs" / (T.LABEL + "-" + run), out / "packs" / (T.LABEL + "-" + run))
