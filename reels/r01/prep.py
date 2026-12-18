"""prep.py (runner): voice + word times + script -> voice.wav (first word at ~0.02 s) and timeline.json. Logs numbers only.

    python3 prep.py --pack DIR --out OUT          a decrypted voice pack (results.json, P*.tN.wav, .words.json, .receipt.json):
                                                  the paragraphs are joined in order, their word times offset, and the script
                                                  is the receipts' engine text turned back into the display spelling
    python3 prep.py --words W.json --voice V.wav --script S --out OUT   (S = SCRIPT.md or the engine text)
    python3 prep.py --placeholder --out OUT       smoke test: placeholder words with the script's word counts, no voice
"""
import argparse, hashlib, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_timeline as M

APPROVED_SHA256 = "efd7f541912bbdef74ed42b963bfd9b284b25ca0d8e400ead7a52c82c6e6e8b0"   # sha256 of SCRIPT.md version A (display text); the text itself never enters this repo
COUNTS = [12, 4, 9, 13, 14, 10, 13, 13, 13, 9, 9, 13]
# engine respellings (SCRIPT.md section 4) back to the on-screen spelling; these fragments are all on the reel's cards
DISPLAY = [(r"Open A I's", "OpenAI's"), (r"Chat G P T", "ChatGPT"), (r"\bU K\b", "UK"), (r"\bM I T\b", "MIT"),
           (r"twenty-eight thousand", "28,000"), (r"mac O S", "macOS"), (r"\bfourteen\b", "14"), (r"comment Freefall", "comment FREEFALL"),
           (r"\bread me\b", "README")]


def to_display(t):
    for a, b in DISPLAY:
        t = re.sub(a, b, t)
    return re.sub(r"\s+", " ", t).strip()


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True, check=True).stdout)


def snap_sentence_starts(sents, wt, wav):
    """Whisper's sentence-start times disagree by up to 0.56 s between the per-paragraph pass and the whole-file pass, each
    wrong in different places (checked against the waveform, 18 Dec). Snap each word that follows a sentence end, comma or colon to the speech onset
    after the longest pause near it: 10 ms frames, pause = more than 30 dB under the read's 90th-percentile level."""
    import array, math
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", wav, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = array.array("h"); x.frombytes(raw)
    db = []
    for i in range(0, len(x) - 160, 160):
        seg = x[i:i + 320]
        db.append(10 * math.log10(sum(v * v for v in seg) / len(seg) / 32768.0 ** 2 + 1e-12))
    ref = sorted(db)[int(len(db) * 0.9)]
    quiet = [v < ref - 30 for v in db]
    flat = [w for sent in sents for w in sent]
    out, moves = list(wt), []
    for k in range(1, len(flat)):
        if not flat[k - 1].endswith((".", ",", ":", "?", "!")):
            continue                       # only words after a sentence end, comma or colon, where the read pauses
        c = wt[k][0]
        lo, hi = max(0, int((c - 0.6) * 100)), min(len(quiet), int((c + 0.6) * 100))
        best, run0, bl = None, None, 0
        for i in range(lo, hi + 1):
            q = i < hi and quiet[i]
            if q and run0 is None:
                run0 = i
            if not q and run0 is not None:
                if i - run0 > bl:
                    bl, best = i - run0, i
                run0 = None
        if best is not None and bl >= 12:
            t = best / 100.0
            if k + 1 < len(out) and t >= out[k + 1][0]:
                continue
            moves.append(round(t - c, 3))
            out[k] = (t, max(out[k][1], t + 0.05))
            if out[k - 1][1] > t:
                out[k - 1] = (out[k - 1][0], max(out[k - 1][0] + 0.04, t - 0.01))
    print("words after a pause snapped to speech onsets:", len(moves), "moves (s):", moves)
    return out


def words_of(path):
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, dict):
        d = d.get("words") or d.get("segments") or d.get("chunks") or []
    out = []
    for w in d:
        if isinstance(w, dict) and "words" in w and isinstance(w["words"], list):
            out += [x for x in w["words"]]
        else:
            out.append(w)
    return out


ap = argparse.ArgumentParser()
ap.add_argument("--pack"); ap.add_argument("--words"); ap.add_argument("--voice"); ap.add_argument("--script")
ap.add_argument("--placeholder", action="store_true"); ap.add_argument("--out", required=True)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)

if a.placeholder:
    sents = [["Word"] * (n - 1) + ["word."] for n in COUNTS]
    wt, ratio, est = M.estimate(sents), 1.0, True
else:
    if a.pack:
        res = json.load(open(os.path.join(a.pack, "results.json")))
        takes = sorted(res["takes"], key=lambda t: int(re.sub(r"\D", "", t["key"]) or 0))
        parts, words, texts, off = [], [], [], 0.0
        for t in takes:
            stem = "%s.t%d" % (t["key"], t["take"])
            wav = os.path.join(a.pack, stem + ".wav")
            for w in words_of(os.path.join(a.pack, stem + ".words.json")):
                tok = w.get("word", w.get("text", ""))
                words.append({"word": tok, "start": float(w.get("start", w.get("s"))) + off, "end": float(w.get("end", w.get("e"))) + off})
            texts.append(json.load(open(os.path.join(a.pack, stem + ".receipt.json")))["text"])
            parts.append(wav); off += dur(wav)
        lst = os.path.join(a.out, "parts.txt")
        open(lst, "w").write("".join("file '%s'\n" % os.path.abspath(p) for p in parts))
        joined = os.path.join(a.out, "voice_joined.wav")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:a", "pcm_s16le", joined], check=True)
        os.remove(lst)
        json.dump(words, open(os.path.join(a.out, "words.json"), "w"))
        script = to_display(" ".join(texts))
        voice_in, words_path = joined, os.path.join(a.out, "words.json")
        print(f"pack: {len(takes)} paragraphs, {len(words)} words, joined {off:.2f} s")
    else:
        script = to_display(M.script_text(a.script))
        voice_in, words_path = a.voice, a.words
    sha = hashlib.sha256(script.encode()).hexdigest()
    print("display script sha256 matches the approved script-A:", sha == APPROVED_SHA256)
    assert sha == APPROVED_SHA256, "the display text rebuilt from the voice pack differs from the approved script"
    sents = M.split_sentences(script)
    assert [len(s) for s in sents] == COUNTS, ("sentence word counts differ from the approved script", [len(s) for s in sents])
    words = M.load_words(words_path)
    s0 = words[0][1]
    cut = max(0.0, s0 - 0.02) if s0 > 0.03 else 0.0
    words = [(w, s - cut, e - cut) for (w, s, e) in words]
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{cut:.3f}", "-i", voice_in, "-ac", "1", "-ar", "48000",
                    "-c:a", "pcm_s16le", os.path.join(a.out, "voice.wav")], check=True)
    if a.pack:
        os.remove(voice_in)
    print(f"voice: first word at {s0:.3f} s, trimmed {cut:.3f} s")
    wt, ratio = M.align(sents, words)
    wt = snap_sentence_starts(sents, wt, os.path.join(a.out, "voice.wav"))
    est = False
tl = M.build(sents, wt, est, ratio)
json.dump(tl, open(os.path.join(a.out, "timeline.json"), "w"), indent=1)
print(f"timeline: total {tl['total']:.3f} s, {tl['frames']} frames, {len(tl['shots'])} shots, align ratio {tl['align_ratio']}, "
      f"first word {tl['words'][0]['s']:.3f} s, last word end {tl['words'][-1]['e']:.3f} s, estimated={est}")
