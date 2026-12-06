"""Free voice listening test, round 2 (6 Dec 2026): cloning from real recorded reference voices plus more human-sounding engines.
Same neutral script as round 1. No names of ours, no business data, no secrets. Usage: synth_r2.py ENGINE OUTDIR
Reference voices (kyutai/tts-voices): voice-zero/* are CC0; vctk/* are CC BY 4.0 (CSTR VCTK Corpus, University of Edinburgh)."""
import sys, json, time, pathlib, traceback, urllib.request, subprocess
import numpy as np, soundfile as sf
engine, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
SCRIPT = ("What would you do with one million pounds, paid entirely in pennies? "
          "That is one hundred million coins, and somebody has to count every single one. "
          "Most small businesses lose hours every week to jobs just like that. "
          "A I can do them in seconds. Here is how it works.")
REFS = {"stuart": "voice-zero/stuart_bell.wav", "peter": "voice-zero/peter_yearsley.wav",
        "p254": "vctk/p254_023_enhanced.wav", "p227": "vctk/p227_023_enhanced.wav", "p226": "vctk/p226_023_enhanced.wav",
        "p232": "vctk/p232_023_enhanced.wav", "p243": "vctk/p243_023_enhanced.wav", "p270": "vctk/p270_023_enhanced.wav"}
rows = []
def ref(name):
    p = f"ref-{name}.wav"
    if not pathlib.Path(p).exists():
        for attempt in range(6):
            try:
                urllib.request.urlretrieve("https://huggingface.co/kyutai/tts-voices/resolve/main/" + REFS[name], "raw-" + p); break
            except Exception as e:
                print("ref download retry", name, attempt, repr(e)[:80], flush=True); time.sleep(20 * (attempt + 1))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "raw-" + p, "-ac", "1", "-ar", "24000", "-t", "15", p], check=True)
        a, sr = sf.read(p); print("ref", name, round(len(a) / sr, 1), "s", flush=True)
    return p
def take(name, fn):
    t0 = time.perf_counter()
    try:
        a, sr = fn()
        a = np.asarray(a)
        a = a.astype(np.float32) / 32768.0 if a.dtype.kind == "i" else a.astype(np.float32)
        a = a.reshape(-1)
        sf.write(out / f"{name}.wav", a, int(sr))
        rows.append({"take": name, "synth_s": round(time.perf_counter() - t0, 1), "dur_s": round(len(a) / sr, 2), "sr": int(sr), "peak": round(float(np.abs(a).max()), 3)})
    except Exception as e:
        traceback.print_exc()
        rows.append({"take": name, "error": f"{type(e).__name__}: {str(e)[:300]}"})
    print(rows[-1], flush=True)
    json.dump({"script": SCRIPT, "takes": rows}, open(out / f"report-{engine}.json", "w"), indent=1)

if engine == "cb-ref":
    import torch
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    for r in ("stuart", "peter", "p254", "p227"):
        def fn(r=r):
            torch.manual_seed(7)
            return m.generate(SCRIPT, audio_prompt_path=ref(r), exaggeration=0.5, cfg_weight=0.5).squeeze(0).numpy(), m.sr
        take("chatterbox-clone-" + r, fn)
elif engine == "cb-turbo":
    import torch
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    try:
        m = ChatterboxTurboTTS.from_pretrained(device="cpu")
    except Exception as e:
        print("from_pretrained failed, trying anonymous snapshot:", repr(e)[:200], flush=True)
        from huggingface_hub import snapshot_download
        m = ChatterboxTurboTTS.from_local(snapshot_download("ResembleAI/chatterbox-turbo", token=False), "cpu")
    def d():
        torch.manual_seed(7); return m.generate(SCRIPT).squeeze(0).numpy(), m.sr
    take("turbo-default", d)
    for r in ("stuart", "peter", "p254"):
        def fn(r=r):
            torch.manual_seed(7)
            return m.generate(SCRIPT, audio_prompt_path=ref(r)).squeeze(0).numpy(), m.sr
        take("turbo-clone-" + r, fn)
elif engine == "cb-v3":
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3")
    def d():
        torch.manual_seed(7); return m.generate(SCRIPT, language_id="en").squeeze(0).numpy(), m.sr
    take("v3-default", d)
    for r in ("stuart", "p254"):
        def fn(r=r):
            torch.manual_seed(7)
            return m.generate(SCRIPT, language_id="en", audio_prompt_path=ref(r)).squeeze(0).numpy(), m.sr
        take("v3-clone-" + r, fn)
elif engine == "cb-v3b":
    import torch, re
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    from faster_whisper import WhisperModel
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu", t3_model="v3")
    asr = WhisperModel("small.en", device="cpu", compute_type="int8")
    norm = lambda t: re.sub(r"[^a-z ]", "", t.lower().replace("a.i.", "a i").replace("ai ", "a i ")).split()
    want = norm(SCRIPT)
    for r in ("peter", "p254", "p227", "p226", "p232", "p243", "p270"):
        def fn(r=r):
            torch.manual_seed(7)
            return m.generate(SCRIPT, language_id="en", audio_prompt_path=ref(r)).squeeze(0).numpy(), m.sr
        take("v3-clone-" + r, fn)
        f = out / f"v3-clone-{r}.wav"
        if f.exists():
            segs, _ = asr.transcribe(str(f), beam_size=5)
            heard = " ".join(x.text for x in segs).strip(); got = norm(heard)
            import difflib
            ratio = difflib.SequenceMatcher(None, want, got).ratio()
            rows[-1].update({"heard": heard, "word_match": round(ratio, 3), "words": len(got), "wpm": round(len(want) / rows[-1]["dur_s"] * 60)})
            print(rows[-1], flush=True)
            json.dump({"script": SCRIPT, "takes": rows}, open(out / f"report-{engine}.json", "w"), indent=1)
        time.sleep(15)
elif engine == "orpheus":
    from orpheus_cpp import OrpheusCpp
    o = OrpheusCpp(verbose=False, lang="en")
    for v in ("leo", "dan", "zac", "tara"):
        def fn(v=v):
            sr, s = o.tts(SCRIPT, options={"voice_id": v, "max_tokens": 3000})
            return s, sr
        take("orpheus-" + v, fn)
ok = [r for r in rows if "dur_s" in r]
print(engine, len(ok), "of", len(rows), "takes ok", flush=True)
sys.exit(0 if ok else 1)
