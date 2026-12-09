"""H30B voice options round 3 (9 Dec 2026): engine adapters. Three engines never used before for AGMM reels, all Apache-2.0 code and weights:
  VoxCPM2 (OpenBMB, 2B, voice design from a description, controllable cloning), Zonos v0.1 transformer (Zyphra, emotion / pitch / rate
  conditioning), Fun-CosyVoice3 0.5B (FunAudioLLM, zero-shot cloning and instruct). CPU only. Every adapter returns float32 mono at 24 kHz.
Nothing here prints text: callers log ids and numbers only.
"""
import os, sys, time, json
import numpy as np

SR = 24000
VOX_REV = "7936080b4116"          # openbmb/VoxCPM2 snapshot (HF sha prefix resolved at download)
ZONOS_REV = None                  # Zyphra/Zonos-v0.1-transformer pinned by full sha in the workflow env (ZONOS_REV)
COSY_REPO = "FunAudioLLM/Fun-CosyVoice3-0.5B-2512"


def to24(a, sr):
    a = np.asarray(a, dtype=np.float32).reshape(-1)
    if int(sr) == SR: return a
    import librosa
    return librosa.resample(a, orig_sr=int(sr), target_sr=SR, res_type="soxr_hq").astype(np.float32)


class Vox:
    name = "voxcpm2"

    def __init__(self):
        from huggingface_hub import snapshot_download
        rev = os.environ.get("VOX_REV_FULL") or None
        p = snapshot_download("openbmb/VoxCPM2", revision=rev)
        dt = os.environ.get("VOX_DTYPE", "float32")      # bf16 on CPUs without native bf16 ran 8x slower in the probe (RTF 33 vs 4)
        if dt:
            q = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "voxcpm2-local"); os.makedirs(q, exist_ok=True)
            for f in os.listdir(p):
                if f != "config.json" and not os.path.exists(os.path.join(q, f)): os.symlink(os.path.realpath(os.path.join(p, f)), os.path.join(q, f))
            c = json.load(open(os.path.join(p, "config.json"))); c["dtype"] = dt; json.dump(c, open(os.path.join(q, "config.json"), "w"))
            p = q
        from voxcpm import VoxCPM
        self.m = VoxCPM.from_pretrained(p, load_denoiser=False, optimize=False, device="cpu")
        self.sr = int(self.m.tts_model.sample_rate)

    def gen(self, text, seed, style=None, ref=None, ref_text=None, cfg=2.0, steps=10, **_):
        t = ("(%s)" % style if style else "") + text
        kw = {}
        if ref: kw["reference_wav_path"] = ref
        if ref and ref_text: kw["prompt_wav_path"] = ref; kw["prompt_text"] = ref_text
        import torch
        torch.manual_seed(int(seed))
        w = self.m.generate(text=t, cfg_value=float(cfg), inference_timesteps=int(steps), seed=int(seed), **kw)
        return to24(w, self.sr)


class Zon:
    name = "zonos"

    def __init__(self):
        import torch
        from zonos.model import Zonos
        self.torch = torch
        self.m = Zonos.from_pretrained("Zyphra/Zonos-v0.1-transformer", revision=os.environ.get("ZONOS_REV") or None, device="cpu")
        self.m.requires_grad_(False).eval()
        self._spk = {}

    def spk(self, ref):
        if ref not in self._spk:
            import soundfile as sf      # torchaudio.load needs torchcodec in recent torchaudio (ImportError in run 48395970543)
            a, s = sf.read(ref, dtype="float32", always_2d=True)
            w = self.torch.from_numpy(a.mean(1)).unsqueeze(0)
            self._spk[ref] = self.m.make_speaker_embedding(w, s)
        return self._spk[ref]

    def gen(self, text, seed, ref=None, emotion=None, pitch_std=45.0, rate=15.0, lang="en-gb", cfg=2.0, min_p=0.1, **_):
        from zonos.conditioning import make_cond_dict
        torch = self.torch
        torch.manual_seed(int(seed))
        kw = dict(text=text, speaker=self.spk(ref) if ref else None, language=lang, pitch_std=float(pitch_std), speaking_rate=float(rate),
                  fmax=22050.0, device="cpu")
        if emotion: kw["emotion"] = [float(x) for x in emotion]
        cond = make_cond_dict(**kw)
        c = self.m.prepare_conditioning(cond)
        n = int(86 * max(6.0, min(30.0, len(text.split()) * 0.55 + 4)))
        with torch.inference_mode():
            codes = self.m.generate(c, max_new_tokens=n, cfg_scale=float(cfg), batch_size=1, sampling_params=dict(min_p=float(min_p)),
                                    progress_bar=False, disable_torch_compile=True)
            w = self.m.autoencoder.decode(codes).cpu().float().numpy()[0]
        return to24(w[0] if w.ndim > 1 else w, self.m.autoencoder.sampling_rate)


class Cosy:
    name = "cosyvoice3"

    def __init__(self):
        cv = os.environ.get("COSY_SRC", "cv")
        sys.path[:0] = [cv, os.path.join(cv, "third_party", "Matcha-TTS")]
        from huggingface_hub import snapshot_download
        p = snapshot_download(COSY_REPO, revision=os.environ.get("COSY_REV") or None)
        from cosyvoice.cli.cosyvoice import AutoModel
        self.m = AutoModel(model_dir=p)
        self.sr = int(self.m.sample_rate)

    def gen(self, text, seed, ref=None, ref_text=None, instruct=None, speed=1.0, **_):
        from cosyvoice.utils.common import set_all_random_seed
        set_all_random_seed(int(seed))
        if instruct:
            it = self.m.inference_instruct2(text, "You are a helpful assistant. %s<|endofprompt|>" % instruct, ref, stream=False, speed=float(speed))
        elif ref_text:
            it = self.m.inference_zero_shot(text, "You are a helpful assistant.<|endofprompt|>" + ref_text, ref, stream=False, speed=float(speed))
        else:
            it = self.m.inference_cross_lingual("You are a helpful assistant.<|endofprompt|>" + text, ref, stream=False, speed=float(speed))
        parts = [j["tts_speech"].squeeze(0).cpu().numpy() for j in it]
        return to24(np.concatenate(parts), self.sr)


ENGINES = {"voxcpm2": Vox, "zonos": Zon, "cosyvoice3": Cosy}


def load(name):
    t0 = time.perf_counter()
    e = ENGINES[name]()
    print("engine %s loaded in %.0f s" % (name, time.perf_counter() - t0), flush=True)
    return e
