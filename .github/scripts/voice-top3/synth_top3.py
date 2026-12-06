"""Top-3 free voice listening test (6 Dec 2026): Qwen3-TTS, Chatterbox, Kokoro read one neutral short script on a CPU runner.
No names, no business data, no secrets. Usage: synth_top3.py ENGINE OUTDIR"""
import sys, json, time, pathlib, gc, traceback, urllib.request
import numpy as np, soundfile as sf
engine, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
SCRIPT = ("What would you do with one million pounds, paid entirely in pennies? "
          "That is one hundred million coins, and somebody has to count every single one. "
          "Most small businesses lose hours every week to jobs just like that. "
          "A I can do them in seconds. Here is how it works.")
rows = []
def take(name, fn):
    t0 = time.perf_counter()
    try:
        a, sr = fn()
        a = np.asarray(a, dtype=np.float32).reshape(-1)
        sf.write(out / f"{name}.wav", a, sr)
        rows.append({"take": name, "synth_s": round(time.perf_counter() - t0, 1), "dur_s": round(len(a) / sr, 2), "sr": sr, "peak": round(float(np.abs(a).max()), 3)})
    except Exception as e:
        traceback.print_exc()
        rows.append({"take": name, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    print(rows[-1], flush=True)
    json.dump({"script": SCRIPT, "takes": rows}, open(out / f"report-{engine}.json", "w"), indent=1)

if engine == "kokoro":
    from kokoro_onnx import Kokoro
    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"): urllib.request.urlretrieve(base + f, f)
    k = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
    for v in ("bm_george", "bm_fable", "bm_lewis"):
        take("kokoro-" + v.replace("_", "-"), lambda v=v: k.create(SCRIPT, voice=v, speed=1.0, lang="en-gb"))
elif engine == "chatterbox":
    import torch
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    for nm, ex, cfg in (("chatterbox-default", 0.5, 0.5), ("chatterbox-lively", 0.75, 0.35)):
        def fn(ex=ex, cfg=cfg):
            torch.manual_seed(7)
            w = m.generate(SCRIPT, exaggeration=ex, cfg_weight=cfg)
            return w.squeeze(0).numpy(), m.sr
        take(nm, fn)
elif engine == "qwen":
    import torch
    from qwen_tts import Qwen3TTSModel
    STYLE = "Confident, upbeat British male narrator. Enthusiastic opening line, then clear and warm."
    m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", device_map="cpu", dtype=torch.float32)
    print("speakers", m.get_supported_speakers(), flush=True)
    for sp in ("Ryan", "Aiden"):
        def fn(sp=sp):
            wavs, sr = m.generate_custom_voice(text=SCRIPT, language="English", speaker=sp, instruct="Enthusiastic at the start, then clear and confident.")
            return wavs[0], sr
        take("qwen-" + sp.lower(), fn)
    del m; gc.collect()
    d = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map="cpu", dtype=torch.float32)
    def fn():
        wavs, sr = d.generate_voice_design(text=SCRIPT, language="English", instruct=STYLE)
        return wavs[0], sr
    take("qwen-designed-british", fn)
ok = [r for r in rows if "dur_s" in r]
print(engine, len(ok), "of", len(rows), "takes ok", flush=True)
sys.exit(0 if ok else 1)
