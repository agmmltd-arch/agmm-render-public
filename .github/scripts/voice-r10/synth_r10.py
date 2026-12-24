"""  synth_r10.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_r10.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID        (the log carries ids and numbers only)
The H40B picker (synth_h19r4 scoring), with the R10 paragraph shape: P1 + P2 are the hook, P3 + P4 the body, P5 is a full
19-word paragraph, not a short closing sentence, so the 4.4 s P5 length limit of the short reels does not apply (as in R04 and R07)."""
import sys, pathlib
import common_r10 as C
import synth_h19r4 as R4
import json, hashlib, glob, os, subprocess
import soundfile as sf
import hookscore
C.patch(R4.V)
_s = R4.score4


def score4(r, script):
    res = _s(r, script)
    if len(res) < 3: return res
    # round 3: judged by closeness to the owner-approved viral read, not by the old pitch and pace rules
    a, sr = sf.read(r["path"], dtype="float32"); ws = R4.R5.para_words(r["private"]["medium.en"]["words"], r["keys"], script)["P1"]
    m = hookscore.measure(a, sr, [(w["w"], w["s"], w["e"]) for w in ws]); res[2].update(m)
    keep = [f for f in res[1] if f in ("p6_rushed", "pace_lurch", "hook_quieter_than_story")]
    if m["hook_score"] < -1.0: keep.append("hook_unlike_viral")
    res[2]["fails"] = keep; sc = 2 * m["hook_score"] + 4 * float(r.get("sim_ref") or 0) - res[2]["flow_jump_wpm"] / 25.0
    res[2]["score"] = round(sc, 2); return sc, keep, res[2]


R4.score4 = score4


def use_prompts(priv, folder):
    """configs with "prompt" continue straight on from a stretch of the approved read (its audio and its words)"""
    import engines as E
    req = json.load(open(priv / folder / "request.json")); P = {}
    for k, p in req["prompts"].items():
        f = priv / p["file"]; assert hashlib.sha256(f.read_bytes()).hexdigest() == p["sha256"], "prompt sha256 mismatch"
        P[k] = (str(f), p["text"])

    def gen(self, text, seed, style=None, ref=None, cfg=2.0, steps=10, prompt=None, **_):
        import torch
        torch.manual_seed(int(seed)); kw = {"reference_wav_path": ref}
        if prompt: kw["prompt_wav_path"], kw["prompt_text"] = P[prompt]
        w = self.m.generate(text=("(%s)" % style if style else "") + text, cfg_value=float(cfg), inference_timesteps=int(steps), seed=int(seed), **kw)
        return E.to24(w, self.sr)
    E.ENGINES["voxcpm2"].gen = gen


def keep_all(shards, out):
    """every pass, as mp3, so another take can be used without a second run"""
    d = out / "deliver" / "all"; d.mkdir(parents=True, exist_ok=True)
    for f in glob.glob(os.path.join(shards, "**", "rows.json"), recursive=True):
        for r in json.load(open(f))["rows"]:
            n = "%s-%s" % (r["cfg"], r["seed"])
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", os.path.join(os.path.dirname(f), r["file"]), "-b:a", "160k", str(d / (n + ".mp3"))], check=True)
            json.dump(r["private"]["medium.en"], open(d / (n + ".words.json"), "w"))

if sys.argv[1] == "synth":
    use_prompts(pathlib.Path(sys.argv[2]), sys.argv[3])
    R4.R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
else:
    if "P1" in json.load(open(pathlib.Path(sys.argv[2]) / sys.argv[3] / "request.json"))["units"][0]["keys"]:   # a part-script run only hands over its takes
        R4.assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
    keep_all(sys.argv[4], pathlib.Path(sys.argv[5]))
