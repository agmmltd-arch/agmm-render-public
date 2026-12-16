"""H19B voice, final (16 Dec 2026): the owner's pick, round-4 read A (H19Br4Am-49895130241), with the per-paragraph pace evening he heard and
chose ("this is the one ... the new voice of the reels"). No synthesis: each paragraph of the denoised pack is time-stretched with ffmpeg
atempo (pitch kept) and its word timings scaled by the same factor. Factors are those of the local file he picked
(voice-tests/h19b-voice/round4/H19B-r4-read-A.mp3): the engine runs P4 and P6 at 230+ wpm and the hook a little slow.

  tempo_h19.py PACK_IN OUTDIR RUN_ID

The log carries ids and numbers only.
"""
import sys, os, json, glob, pathlib, subprocess, shutil
FACTORS = {"P1": 1.08, "P2": 1.0, "P3": 1.0, "P4": 0.906, "P5": 1.0, "P6": 0.871, "P7": 1.049}
LABEL = "H19Br5At"


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True).stdout)


def scale(o, t):
    if isinstance(o, dict):
        return {k: (round(v / t, 3) if k in ("start", "end") and isinstance(v, (int, float)) else scale(v, t)) for k, v in o.items()}
    if isinstance(o, list): return [scale(x, t) for x in o]
    return o


def main(pack_in, out, run):
    pack_in, out = pathlib.Path(pack_in), pathlib.Path(out)
    res = json.load(open(pack_in / "results.json"))
    label = "%s-%s" % (LABEL, run); pk = out / "packs" / label; pk.mkdir(parents=True, exist_ok=True)
    deliver = out / "deliver"; deliver.mkdir(parents=True, exist_ok=True)
    takes, parts = [], []
    for t in res["takes"]:
        k = t["key"]; f = FACTORS[k]; stem = "%s.t%d" % (k, t["take"]); src = pack_in / (stem + ".wav"); dst = pk / (stem + ".wav")
        if abs(f - 1.0) < 1e-6: shutil.copy(src, dst)
        else: subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", "atempo=%.4f" % f, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], check=True)
        d0, d1 = dur(src), dur(dst)
        json.dump(scale(json.load(open(pack_in / (stem + ".words.json"))), f), open(pk / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        rc = json.load(open(pack_in / (stem + ".receipt.json")))
        rc["tempo_applied"] = f; rc["tempo"] = {"tool": "ffmpeg atempo (pitch kept)", "factor": f, "source_label": res["label"], "dur_before_s": round(d0, 3), "dur_after_s": round(d1, 3)}
        rc["words_json"] = "timings of %s divided by the tempo factor" % res["label"]
        json.dump(rc, open(pk / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        t = dict(t); t["dur_s"] = round(d1, 3); t["tempo_applied"] = f
        for w in ("wpm_native", "span_wpm"):
            if isinstance(t.get(w), (int, float)): t[w] = round(t[w] * f, 1)
        takes.append(t); parts.append(dst)
        print("PARA %s factor %.3f dur %.3f -> %.3f s, span %s wpm" % (k, f, d0, d1, t.get("span_wpm")), flush=True)
    json.dump({"label": label, "takes": takes, "assembled_from": dict(res.get("assembled_from", {}), tempo_from=res["label"], tempo=FACTORS, owner_pick="16 Dec 2026, round-4 read A")},
              open(pk / "results.json", "w"), indent=1, ensure_ascii=False)
    lst = out / "parts.txt"; open(lst, "w").write("".join("file '%s'\n" % p for p in parts))
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(deliver / "H19B-voice-final.wav")], check=True)
    print("PACK %s paragraphs %d total %.2f s" % (label, len(takes), dur(deliver / "H19B-voice-final.wav")), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
