"""synth_r8.py PRIVATE_DIR FOLDER SHARD OUTDIR   native 48 kHz takes, no downsampling: several short openers, then one whole read (the log carries ids and numbers only)"""
import sys, os, json, pathlib, time, contextlib, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "voice-r3"))
import numpy as np, soundfile as sf, torch
import engines as E
priv, folder, k, out = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), pathlib.Path(sys.argv[4]); out.mkdir(parents=True, exist_ok=True)
R = json.load(open(priv / folder / "request.json")); T = [R["engine_text"]["P%d" % i] for i in range(1, 8)]
def f(p, h):
    p = priv / p; assert hashlib.sha256(p.read_bytes()).hexdigest() == h, "reference sha256 mismatch"; return str(p)
ref = f(R["ref"], R["ref_sha256"]); hk = R["prompts"]["hook"]; pw = f(hk["file"], hk["sha256"])
C = R["voices"][k % len(R["voices"])]; torch.set_num_threads(os.cpu_count())
@contextlib.contextmanager
def quiet():
    a, b, n = os.dup(1), os.dup(2), os.open(os.devnull, os.O_WRONLY); os.dup2(n, 1); os.dup2(n, 2)
    try: yield
    finally: os.dup2(a, 1); os.dup2(b, 2)
with quiet():
    e = E.load("voxcpm2"); from faster_whisper import WhisperModel; W = WhisperModel("medium.en", device="cpu", compute_type="int8")
rows = []
def take(name, text, seed):
    t0 = time.time(); kw = {"reference_wav_path": ref}
    if C.get("prompt"): kw["prompt_wav_path"], kw["prompt_text"] = pw, hk["text"]
    torch.manual_seed(seed)
    with quiet():
        a = np.asarray(e.m.generate(text=("(%s)" % C["style"] if C.get("style") else "") + text, cfg_value=C["cfg"], inference_timesteps=C["steps"], seed=seed, **kw), dtype=np.float32).reshape(-1)
        p = out / (name + ".flac"); sf.write(str(p), a, e.sr, subtype="PCM_24"); s, _ = W.transcribe(str(p), word_timestamps=True, beam_size=5)
        w = [{"w": x.word.strip(), "s": round(x.start, 3), "e": round(x.end, 3)} for g in s for x in g.words]
    rows.append({"name": name, "voice": C["id"], "seed": seed, "sr": e.sr, "dur": round(len(a) / e.sr, 2), "words": w}); json.dump(rows, open(out / "rows.json", "w")); print(name, C["id"], seed, e.sr, round(len(a) / e.sr, 1), "s audio in", round(time.time() - t0), "s", flush=True)
for j in range(5): take("hook-%02d-%d" % (k, j), T[0] + " " + T[1].split(". ")[0] + ".", 12000 + 10 * k + j)
take("full-%02d" % k, " ".join(T), 13000 + k)
