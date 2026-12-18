"""R01 line fixes: the H19B denoise (DeepFilterNet3 moderate, 12 dB attenuation limit, 72 Hz zero-phase high-pass, loudness kept) on every
candidate of the synth shards.   denoise_lines_r01.py SHARDS_DIR OUTDIR     (the log carries numbers only)"""
import sys, os, json, glob, shutil, pathlib
import numpy as np, soundfile as sf
import common_r01 as C
import denoise_h19 as D
SR = 24000; LIM = 12.0


def main(shards, out):
    out.mkdir(parents=True, exist_ok=True)
    import torch
    from df.enhance import enhance, init_df
    from scipy.signal import resample_poly, butter, sosfiltfilt
    import pyloudnorm as pyln
    with D.S.quiet():
        model, st, _ = init_df()
    dsr = st.sr(); sos = butter(4, 72.0, btype="highpass", fs=SR, output="sos"); meter = pyln.Meter(SR)
    rows = []
    for f in sorted(glob.glob(os.path.join(shards, "**", "rows.json"), recursive=True)):
        d = os.path.dirname(f)
        for r in json.load(open(f))["rows"]:
            x, _ = sf.read(os.path.join(d, r["id"] + ".wav"), dtype="float32")
            L0 = meter.integrated_loudness(x.astype(np.float64))
            y48 = resample_poly(x.astype(np.float64), dsr, SR).astype(np.float32)
            with torch.no_grad(), D.S.quiet():
                e48 = enhance(model, st, torch.from_numpy(y48).unsqueeze(0), atten_lim_db=LIM).squeeze(0).numpy()
            y = resample_poly(e48.astype(np.float64), SR, dsr)
            y = (y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))).astype(np.float64)
            lg = D.D6.lag(x, y.astype(np.float32))
            if lg > 0: y = np.concatenate([np.zeros(lg), y[:-lg]])
            elif lg < 0: y = np.concatenate([y[-lg:], np.zeros(-lg)])
            y = sosfiltfilt(sos, y)
            L = meter.integrated_loudness(y); y = y * 10 ** ((L0 - L) / 20.0)
            p_ = float(np.abs(y).max())
            if p_ > 0.95: y *= 0.95 / p_
            sf.write(out / (r["id"] + ".wav"), y.astype(np.float32), SR, subtype="FLOAT")
            shutil.copy(os.path.join(d, r["id"] + ".wav"), out / (r["id"] + ".raw.wav"))
            rows.append(r)
            print("DENOISED %s lag %d len %d" % (r["id"], lg, len(y)), flush=True)
    json.dump({"rows": rows}, open(out / "rows-all.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1], pathlib.Path(sys.argv[2]))
