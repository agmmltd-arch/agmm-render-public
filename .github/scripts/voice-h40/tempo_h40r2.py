"""H40B voice round 2: the pace evening of the R03 presenter recipe (voice-h19/tempo_h19.py, factors from each read): a paragraph is
evened only when it is outside 172 to 212 words a minute, and never by more than 10 percent. P5 and P7 (letters spelled out) are left
as performed, as in round 1.
  tempo_h40r2.py PACKS_DIR OUTDIR RUN_ID            PACKS_DIR holds the denoised packs"""
import sys, os, glob, json, pathlib, subprocess
import common_h40
import tempo_h19 as T
packs, out, run = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]
for rj in sorted(glob.glob(os.path.join(packs, "*m-" + run, "results.json"))):
    res = json.load(open(rj)); o = res["label"].split("-")[0][-2]; f = {}
    for t in res["takes"]:
        w = t.get("span_wpm")
        f[t["key"]] = 1.0 if t["key"] in ("P5", "P7") or not w else round(min(1.10, max(0.90, min(212.0, max(172.0, w)) / w)), 4)
    print("TEMPO %s %s" % (o, json.dumps(f)), flush=True)
    T.FACTORS = f; T.LABEL = "H40Br2%st" % o; sub = out / ("t" + o)
    T.main(os.path.dirname(rj), sub, run)
    src = sub / "deliver" / "H19B-voice-final.wav"; dst = out / "deliver" / ("H40B-r2-read-%s.mp3" % o)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", "loudnorm=I=-17:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", str(dst)], check=True)
    os.rename(sub / "packs" / (T.LABEL + "-" + run), out / "packs" / (T.LABEL + "-" + run))
