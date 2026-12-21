"""The per-paragraph pace evening of voice-h19/tempo_h19.py with factors worked out from each read: every paragraph is brought into
172 to 212 words a minute (never by more than 10 percent), loosened for round 2 so natural pace variation survives.
  tempo_r03.py PACKS_DIR OUTDIR RUN_ID            PACKS_DIR holds the denoised packs"""
import sys, os, glob, json, pathlib, subprocess
import common_r03
import tempo_h19 as T
packs, out, run = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]
for rj in sorted(glob.glob(os.path.join(packs, "*m-" + run, "results.json"))):
    res = json.load(open(rj)); o = res["label"].split("-")[0][-2]; f = {}
    for t in res["takes"]:
        w = t.get("span_wpm")
        f[t["key"]] = 1.0 if not w else round(min(1.10, max(0.90, min(212.0, max(172.0, w)) / w)), 4)
    T.FACTORS = f; T.LABEL = "R03r2%st" % o; sub = out / ("t" + o)
    T.main(os.path.dirname(rj), sub, run)
    src = sub / "deliver" / "H19B-voice-final.wav"; dst = out / "deliver" / ("R03-read-%s.mp3" % o)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", "loudnorm=I=-17:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", str(dst)], check=True)
    os.rename(sub / "packs" / (T.LABEL + "-" + run), out / "packs" / (T.LABEL + "-" + run))
