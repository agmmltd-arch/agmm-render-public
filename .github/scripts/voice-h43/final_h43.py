"""H43 voice: the last check, on each FINAL read (denoised and pace-evened, the audio in the mp3): both Whisper models against the script,
the word-for-word differences, how the checker wrote each proper name, words a minute per paragraph, and the per-word timing of the whole
read for the film builders. Script text, transcripts and timings only go to OUTDIR/deliver (encrypted by the workflow); the log carries
numbers only.
  final_h43.py PRIVATE_DIR FOLDER OUTDIR RUN_ID           OUTDIR is the tempo step's OUTDIR"""
import sys, os, json, pathlib, re
import common_h43 as C
import synth_h19 as H
import soundfile as sf
priv, folder, out, run = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4]
V, R5 = H.V, H.R5
C.patch(V, priv, folder); C.set_keys(H.KEYS, priv, folder)
rq = C.req(priv, folder); reel = rq["id"]; keys = rq["keys"]; script = V.script_texts(priv / folder)
full = " ".join(script[k] for k in keys); models = V.load_whisper(); deliver = out / "deliver"; rep = {"run": run, "reads": {}}
NAMES = re.compile(r"(?i)\b(baz\w*|bas\w*|agmm\w*|a\.?\s?g\.?\s?m\.?\s?m\.?|\w*gette|\w*jet)\b")
for o in "ABC":
    wav = out / ("t" + o) / "deliver" / "H19B-voice-final.wav"
    if not wav.exists(): print("FINAL %s missing" % o, flush=True); continue
    a, sr = sf.read(str(wav), dtype="float32"); dur = len(a) / sr
    pub, pv, segs = V.check("final", str(wav), full, models)
    ws = pv["medium.en"]["words"]; pw = R5.para_words(ws, keys, script)
    para = {}
    for k in keys:
        w = pw.get(k) or []
        para[k] = {"start_s": w[0]["s"] if w else None, "end_s": w[-1]["e"] if w else None, "wpm": R5.wpm_of(w, len(V.norm(script[k]))),
                   "words": len(V.norm(script[k])), "plan_s": rq["plan_para_s"].get(k)}
    tres = json.load(open(out / "packs" / ("%sr1%st-%s" % (reel, o, run)) / "results.json"))
    takes = {t["key"]: {"dur_s": t["dur_s"], "tempo": t.get("tempo_applied"), "span_wpm": t.get("span_wpm"), "seed": t["source"]["seed"]} for t in tres["takes"]}
    r = {"file": "%s-read-%s.mp3" % (reel, o), "dur_s": round(dur, 3), "seed": tres["takes"][0]["source"]["seed"],
         "word_errors": {mn: pub[mn]["word_errors"] for mn in models}, "transcript": {mn: pv[mn]["text"] for mn in models},
         "diff": {mn: pv[mn]["diff"] for mn in models}, "names_heard": {mn: NAMES.findall(pv[mn]["text"]) for mn in models},
         "brand_check": {mn: H.name_check(pv[mn]["text"]) for mn in models}, "para": para, "pack_takes": takes}
    json.dump({"read": o, "file": r["file"], "dur_s": r["dur_s"], "asr": "faster-whisper medium.en, word timestamps, on the final audio",
               "paragraphs": {k: {"start_s": para[k]["start_s"], "end_s": para[k]["end_s"]} for k in keys},
               "pack_paragraph_files_s": {k: takes[k]["dur_s"] for k in keys}, "words": ws},
              open(deliver / ("%s-read-%s.words.json" % (reel, o)), "w"), indent=1, ensure_ascii=False)
    rep["reads"][o] = r
    print("FINAL %s %s" % (o, json.dumps({"seed": r["seed"], "dur_s": r["dur_s"], "word_errors": r["word_errors"],
                                         "wpm": {k: para[k]["wpm"] for k in keys}, "tempo": {k: takes[k]["tempo"] for k in keys}})), flush=True)
json.dump(rep, open(deliver / ("final-check-%s.json" % reel), "w"), indent=1, ensure_ascii=False)
