"""  synth_r10hq.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_r10hq.py gather SHARDS_DIR OUTDIR
R10 round 6: the same voice, more diffusion steps, takes kept at the engine own sample rate as FLAC (earlier rounds kept 24 kHz mp3).
The log carries ids and numbers only."""
import sys, os, json, glob, pathlib, hashlib, shutil, time, contextlib
import numpy as np, soundfile as sf


@contextlib.contextmanager
def quiet():
    # the engine prints the text it is given: this log is public
    sys.stdout.flush(); sys.stderr.flush(); n = os.open(os.devnull, os.O_WRONLY); a, b = os.dup(1), os.dup(2); os.dup2(n, 1); os.dup2(n, 2)
    try: yield
    finally: sys.stdout.flush(); sys.stderr.flush(); os.dup2(a, 1); os.dup2(b, 2); os.close(n); os.close(a); os.close(b)


def checked(priv, d):
    f = priv / d["file"]; assert hashlib.sha256(f.read_bytes()).hexdigest() == d["sha256"], "sha256 mismatch"
    return str(f)


def synth(priv, folder, shard, n, out):
    out.mkdir(parents=True, exist_ok=True); req = json.load(open(priv / folder / "request.json"))
    jobs = [(u["block"], u["config"], s) for u in req["units"] for s in u["seeds"]]; jobs = jobs[shard::n]
    ref = checked(priv, req["ref"]); P = {k: (checked(priv, p), p["text"]) for k, p in req["prompts"].items()}
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "voice-r3")); import engines, torch
    with quiet(): e = engines.load("voxcpm2")
    print("engine rate %d" % e.sr, flush=True); done = []
    for b, c, s in jobs:
        k = req["configs"][c]; t0 = time.time(); name = "%s-%s-%d" % (b, c, s)
        try:
            with quiet():
                torch.manual_seed(s)
                w = e.m.generate(text=req["blocks"][b], reference_wav_path=ref, prompt_wav_path=P[k["prompt"]][0], prompt_text=P[k["prompt"]][1], cfg_value=float(k["cfg"]), inference_timesteps=int(k["steps"]), seed=s)
            w = np.asarray(w, dtype=np.float32).reshape(-1); sf.write(out / (name + ".flac"), w / max(1.0, np.abs(w).max() / .98), e.sr, subtype="PCM_24"); done.append(name)
            print("%s %.1f s of sound in %.0f s" % (name, len(w) / e.sr, time.time() - t0), flush=True)
        except Exception as x: print("%s failed: %s" % (name, type(x).__name__), flush=True)
    del e
    from faster_whisper import WhisperModel
    m = WhisperModel("medium.en", device="cpu", compute_type="int8")
    for name in done:
        import librosa
        a, sr = sf.read(out / (name + ".flac"), dtype="float32"); a = librosa.resample(a, orig_sr=sr, target_sr=16000)
        with quiet(): S = [x for x in m.transcribe(a, word_timestamps=True, language="en")[0]]
        json.dump({"words": [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for x in S for w in x.words]}, open(out / (name + ".words.json"), "w"))
    print("takes %d of %d" % (len(done), len(jobs)))


if sys.argv[1] == "synth": synth(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else:
    d = pathlib.Path(sys.argv[3]) / "deliver" / "all"; d.mkdir(parents=True, exist_ok=True); n = 0
    for f in glob.glob(os.path.join(sys.argv[2], "**", "*-*-*.*"), recursive=True):
        if f.endswith((".flac", ".words.json")): shutil.copy(f, d); n += f.endswith(".flac")
    print("gathered %d takes" % n); assert n
