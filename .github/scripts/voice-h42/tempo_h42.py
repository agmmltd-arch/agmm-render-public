"""H42 voice: the pace evening of the R03 presenter recipe (voice-h19/tempo_h19.py, factors from each read), as voice-h40/tempo_h40r2.py: a
paragraph is evened only when it is outside 172 to 212 words a minute, and never by more than 10 percent. The paragraphs that hold the
spelled brand letters (the request's tempo_exempt) are left as performed, as in H40B.
  tempo_h42.py PRIVATE_DIR FOLDER PACKS_DIR OUTDIR RUN_ID            PACKS_DIR holds the denoised packs"""
import sys, os, glob, json, pathlib, subprocess
import common_h42 as C
import tempo_h19 as T
priv, folder, packs, out, run = sys.argv[1], sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]), sys.argv[5]
rq = C.req(priv, folder); lo, hi = rq["tempo_band_wpm"]; mx = float(rq["tempo_max_change"]); ex = set(rq["tempo_exempt"]); reel = rq["id"]
for rj in sorted(glob.glob(os.path.join(packs, "*m-" + run, "results.json"))):
    res = json.load(open(rj)); o = res["label"].split("-")[0][-2]; f = {}
    for t in res["takes"]:
        w = t.get("span_wpm")
        f[t["key"]] = 1.0 if t["key"] in ex or not w else round(min(1.0 + mx, max(1.0 - mx, min(hi, max(lo, w)) / w)), 4)
    print("TEMPO %s %s" % (o, json.dumps(f)), flush=True)
    T.FACTORS = f; T.LABEL = "%sr1%st" % (reel, o); sub = out / ("t" + o)
    T.main(os.path.dirname(rj), sub, run)
    src = sub / "deliver" / "H19B-voice-final.wav"; dst = out / "deliver" / ("%s-read-%s.mp3" % (reel, o))
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", "loudnorm=I=-17:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", str(dst)], check=True)
    os.rename(sub / "packs" / (T.LABEL + "-" + run), out / "packs" / (T.LABEL + "-" + run))
