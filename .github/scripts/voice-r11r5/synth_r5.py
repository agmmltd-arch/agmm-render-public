"""synth_r8.py PRIVATE_DIR FOLDER SHARD OUTDIR   native 48 kHz takes, no downsampling: several short openers, then one whole read (the log carries ids and numbers only)"""
import sys, os, json, pathlib, time, contextlib, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "voice-r3"))
import numpy as np, soundfile as sf, torch
import engines as E
priv, folder, k, out = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), pathlib.Path(sys.argv[4]); out.mkdir(parents=True, exist_ok=True)
R = json.load(open(priv / folder / "request.json"))
def f(p, h):
    p = priv / p; assert hashlib.sha256(p.read_bytes()).hexdigest() == h, "reference sha256 mismatch"; return str(p)
ref = f(R["ref"], R["ref_sha256"]); C = R["arms"][k % len(R["arms"])]; torch.set_num_threads(os.cpu_count())
@contextlib.contextmanager
def quiet():
    a, b, n = os.dup(1), os.dup(2), os.open(os.devnull, os.O_WRONLY); os.dup2(n, 1); os.dup2(n, 2)
    try: yield
    finally: os.dup2(a, 1); os.dup2(b, 2)
with quiet():
    e = E.load("voxcpm2"); from faster_whisper import WhisperModel; W = WhisperModel("medium.en", device="cpu", compute_type="int8")
rows = []
PK = {}
if C.get("prompt"): h = R["prompts"][C["prompt"]]; PK = {"prompt_wav_path": f(h["file"], h["sha256"]), "prompt_text": h["text"]}
def take(name, bid, text, style, seed):
    t0 = time.time(); torch.manual_seed(seed)
    with quiet():
        a = np.asarray(e.m.generate(text=("(%s)" % C["style"] if C.get("style") else "") + text, cfg_value=C["cfg"], inference_timesteps=C["steps"], seed=seed, reference_wav_path=ref, **PK), dtype=np.float32).reshape(-1)
        p = out / (name + ".flac"); sf.write(str(p), a, e.sr, subtype="PCM_24"); s, _ = W.transcribe(str(p), word_timestamps=True, beam_size=5)
        w = [{"w": x.word.strip(), "s": round(x.start, 3), "e": round(x.end, 3)} for g in s for x in g.words]
    rows.append({"name": name, "beat": bid, "voice": C["id"], "seed": seed, "sr": e.sr, "dur": round(len(a) / e.sr, 2), "words": w}); json.dump(rows, open(out / "rows.json", "w")); print(name, C["id"], seed, round(len(a) / e.sr, 1), "s audio in", round(time.time() - t0), "s", flush=True)
for r in range(5):
    for bid, text, style in R["beats"]:
        sd = R["seed"] + k * 10 + r; take("%s-%02d%s" % (bid, k, "abcde"[r]), bid, text, C.get("style") or style, sd)
