"""How well a read performs its hook, measured against the owner-approved viral read (R07 read A). Pure numpy so it can be tested anywhere.
measure(audio float mono, sr, words of the hook [(text, start, end)], land = number of closing words that must land)"""
import numpy as np


def f0_track(a, sr):
    k = max(1, int(round(sr / 16000.0))); x = np.asarray(a, dtype=np.float64); n = len(x) // k
    x = x[:n * k].reshape(n, k).mean(axis=1); sr2 = sr / float(k); W = int(.064 * sr2); H = int(.01 * sr2); lo, hi = int(sr2 / 340), int(sr2 / 70); out = []
    win = np.hanning(W)
    for s in range(0, len(x) - W, H):
        w = x[s:s + W]; w = w - w.mean(); e = float(np.sqrt((w ** 2).mean())); f = 0.0
        if e > .008:
            ac = np.fft.irfft(np.abs(np.fft.rfft(w * win, 4 * W)) ** 2)[:hi + 1]; ac = ac / max(ac[0], 1e-12); l = lo + int(np.argmax(ac[lo:hi]))
            if ac[l] > .4: f = sr2 / l
        out.append((s / sr2, f, e))
    return np.array(out)


def measure(a, sr, words, land=3):
    T = f0_track(a, sr); v = T[T[:, 1] > 0]; med = float(np.median(v[:, 1])); act = T[T[:, 2] > .008]; lvl = float(np.sqrt((act[:, 2] ** 2).mean()))
    st = lambda f: 12 * np.log2(f / med)

    def seg(ws):
        q = T[(T[:, 0] >= ws[0][1] - .03) & (T[:, 0] < ws[-1][2] + .06)]; u = q[q[:, 1] > 0]; e = q[q[:, 2] > .008]
        return (float(np.percentile(st(u[:, 1]), 90)) if len(u) > 3 else -9.0, float(20 * np.log10(np.sqrt((e[:, 2] ** 2).mean()) / lvl)) if len(e) else -20.0)
    op, end = seg(words[:4]), seg(words[-land:]); whole = seg(words); dur = lambda ws: ws[-1][2] - ws[0][1]
    h = T[(T[:, 0] >= words[0][1]) & (T[:, 0] < words[-1][2])]; u = st(h[h[:, 1] > 0][:, 1])
    m = {"open_pitch_st": op[0], "open_level_db": op[1], "land_pitch_st": end[0], "land_level_db": end[1], "hook_level_db": whole[1],
         "open4_s": dur(words[:4]), "land_s_per_word": dur(words[-land:]) / land, "move_st": float(np.percentile(u, 90) - np.percentile(u, 10))}
    m = {k: round(float(x), 2) for k, x in m.items()}
    # distance from the approved read, not "more is better": rewarding big pitch ranked the rejected reads first (tools/test_hookscore.py)
    s = -8 * max(0.0, 1.25 - m["open4_s"]) - 14 * max(0.0, .25 - m["land_s_per_word"]) - .3 * max(0.0, abs(m["open_pitch_st"] - 10.2) - 1.2)
    s -= .3 * max(0.0, -4.0 - m["land_level_db"]) + .15 * max(0.0, abs(m["move_st"] - 11.0) - 2.0) + .5 * max(0.0, -1.0 - m["hook_level_db"])
    s -= 3 * max(0.0, m["open4_s"] - 1.65) + 6 * max(0.0, m["land_s_per_word"] - .42)
    m["hook_score"] = round(s, 2); return m
