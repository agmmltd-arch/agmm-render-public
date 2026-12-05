#!/usr/bin/env python3
"""h03bf2_assemble.py (bf-2, 5 Dec 2026): score the new P1 / P6 takes against the approved pack and build drop-in candidate packs.

  h03bf2_assemble.py --old OLD_PACK_DIR --picks P1=2,P2=8,... --new p1a=DIR p1b=DIR ... --hook HOOK_JSON --out OUT_DIR

The approved pack's picked takes keep P2-P5 and P7. One candidate pack per P1 variant that produced a usable take; every candidate carries the
single best P6 take (new spellings vs the approved take) and hook_pace.json (read by film-real-final/voiceprotect.load_hook).
This file and the public log carry NO script text: paragraph text and transcripts go only to OUT/private/ (encrypted by the workflow).
Public output: OUT/table.json and the printed table (numbers, booleans, take ids).
"""
import argparse, difflib, json, os, re, shutil, subprocess
import numpy as np
import soundfile as sf

ALN = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())


def words_norm(text):
    """alnum words, with spelled letters folded: 'A. I.', 'A I', 'A-I', 'ay-eye' -> 'ai'"""
    t = re.sub(r"\bay[\s\-]*eye\b", " ai ", text.lower())
    t = re.sub(r"\ba[\s.\-,]*i\b\.?", " ai ", t)
    return [w for w in (ALN(x) for x in t.split()) if w]


def asr(model, path):
    segs, _ = model.transcribe(path, language="en", beam_size=5, word_timestamps=True, condition_on_previous_text=False)
    ws = []
    for s in segs:
        for w in s.words or []:
            ws.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
    return ws


def ai_mentions(ws):
    """[(prob, end_time, next_word_start)] for every 'AI' the transcriber heard (one token 'AI'/'A.I.' or two tokens 'A' 'I')"""
    out, i = [], 0
    n = [ALN(w["w"]) for w in ws]
    while i < len(ws):
        if n[i] == "ai":
            out.append((ws[i]["p"], ws[i]["e"], ws[i + 1]["s"] if i + 1 < len(ws) else None)); i += 1
        elif n[i] == "a" and i + 1 < len(ws) and n[i + 1] == "i":
            out.append((min(ws[i]["p"], ws[i + 1]["p"]), ws[i + 1]["e"], ws[i + 2]["s"] if i + 2 < len(ws) else None)); i += 2
        else:
            i += 1
    return out


def pitch_stats(path):
    import parselmouth
    snd = parselmouth.Sound(path)
    f0 = snd.to_pitch(time_step=0.01, pitch_floor=70, pitch_ceiling=450).selected_array["frequency"]
    f0 = f0[f0 > 0]
    if len(f0) < 10:
        return None, None
    st = 12 * np.log2(f0 / np.median(f0))
    return round(float(np.std(st)), 2), round(float(np.percentile(st, 90) - np.percentile(st, 10)), 2)


def level_stats(path):
    x, sr = sf.read(path, dtype="float32")
    if x.ndim > 1: x = x.mean(axis=1)
    hop = int(sr * 0.05)
    fr = np.array([20 * np.log10(np.sqrt(np.mean(x[i:i + hop] ** 2)) + 1e-9) for i in range(0, len(x) - hop, hop)])
    sp = fr[fr > -45]
    d = np.abs(np.diff(x))
    return {"loud_std_db": round(float(np.std(sp)), 2) if len(sp) else None, "peak_dbfs": round(float(20 * np.log10(np.max(np.abs(x)) + 1e-9)), 2),
            "clicks": int(np.sum(d > 0.35)), "dur_s": round(len(x) / sr, 3)}


def lufs(path):
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    return float(m[-1]) if m else None


def load_pack(d):
    res = json.load(open(os.path.join(d, "results.json")))
    out = []
    for r in res.get("takes") or []:
        rc = json.load(open(os.path.join(d, "%s.t%d.receipt.json" % (r["key"], r["take"]))))
        out.append({"dir": d, "row": r, "rc": rc, "key": r["key"], "take": r["take"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True); ap.add_argument("--picks", required=True); ap.add_argument("--new", nargs="+", required=True)
    ap.add_argument("--hook", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "private"), exist_ok=True)
    picks = {k: int(v) for k, v in (x.split("=") for x in a.picks.split(","))}
    old = {(t["key"], t["take"]): t for t in load_pack(a.old)}
    for k, v in picks.items():
        assert (k, v) in old, ("approved pick missing from the old pack", k, v)
    cand = []                                   # (variant, take dict)
    for x in a.new:
        name, d = x.split("=", 1)
        if not os.path.exists(os.path.join(d, "results.json")):
            print("VARIANT %s: no pack (synth job failed?)" % name); continue
        for t in load_pack(d):
            t["variant"] = name; cand.append(t)
    for k in ("P1", "P6"):
        t = dict(old[(k, picks[k])]); t["variant"] = "approved"; cand.append(t)

    from faster_whisper import WhisperModel
    models = {m: WhisperModel(m, device="cpu", compute_type="int8") for m in ("small.en", "medium.en")}
    table, priv = [], []
    for t in cand:
        wav = os.path.join(t["dir"], "%s.t%d.wav" % (t["key"], t["take"]))
        text = t["rc"]["text"]; sw = words_norm(text)
        m = {"variant": t["variant"], "key": t["key"], "take": t["take"], "asr_match": bool(t["row"].get("asr_match")), "spot_fail": bool(t["rc"].get("spot_fail")),
             "sim": round(list(t["row"]["sim_ref"].values())[0], 4) if t["row"].get("sim_ref") else None, "wpm_native": t["row"].get("wpm_native"),
             "span_wpm": t["row"].get("span_wpm"), "tempo_applied": t["rc"].get("tempo_applied")}
        m.update(level_stats(wav)); m["lufs"] = lufs(wav)
        m["f0_std_st"], m["f0_range_st"] = pitch_stats(wav)
        tr = {}
        for mn, mod in models.items():
            ws = asr(mod, wav); tr[mn] = ws
            hw = words_norm(" ".join(w["w"] for w in ws))
            m["match_" + mn] = round(difflib.SequenceMatcher(None, sw, hw, autojunk=False).ratio(), 3)
            m["exact_" + mn] = hw == sw
            if t["key"] == "P6":
                ai = ai_mentions(ws)
                m["ai_n_" + mn] = len(ai); m["ai_pmin_" + mn] = round(min([p for p, e, n in ai]), 3) if ai else 0.0
                m["ai_gap1_" + mn] = round(ai[0][2] - ai[0][1], 3) if ai and ai[0][2] is not None else None
            if t["key"] == "P1" and len(ws) >= 3:
                gaps = [ws[i + 1]["s"] - ws[i]["e"] for i in range(len(ws) - 1)]
                g = max(gaps); span = ws[-1]["e"] - ws[0]["s"]
                m["p1_pause_" + mn] = round(g, 3); m["p1_speech_s_" + mn] = round(span - g, 3)
                m["p1_speech_wpm_" + mn] = round(len(sw) * 60.0 / max(0.3, span - g), 1); m["p1_span_wpm_" + mn] = round(len(sw) * 60.0 / span, 1)
        table.append(m)
        priv.append({"variant": t["variant"], "key": t["key"], "take": t["take"], "script": text, "tts_input_differs": t["rc"].get("tts_input_differs"),
                     "pack_asr_medium_prompted": t["rc"].get("asr_text"), "pack_asr_small": (t["rc"].get("asr_variants") or {}).get("small.en"),
                     "unprompted": {mn: " ".join(w["w"] for w in ws) for mn, ws in tr.items()},
                     "words": {mn: ws for mn, ws in tr.items()}})
        print(json.dumps(m), flush=True)

    ok = lambda m: m["asr_match"] and not m["spot_fail"] and max(m["match_small.en"], m["match_medium.en"]) >= 0.95
    base1 = next(m for m in table if m["key"] == "P1" and m["variant"] == "approved")
    base6 = next(m for m in table if m["key"] == "P6" and m["variant"] == "approved")
    sim_floor = (base1["sim"] or 0) - 0.06
    sel = {"sim_floor_P1": round(sim_floor, 4), "P1": {}, "P6": None, "why": {}}
    # P1: per variant, among word-accurate takes that sound like Sam (sim >= approved - 0.06), the liveliest pitch (f0 spread) with speech at 190+ wpm wins
    for v in sorted({m["variant"] for m in table if m["key"] == "P1" and m["variant"] != "approved"}):
        c = [m for m in table if m["variant"] == v and ok(m) and (m["sim"] or 0) >= sim_floor]
        if not c:
            sel["why"][v] = "no take passed (asr_match, no spot fail, >= 0.95 unprompted match, sim floor)"; continue
        fast = [m for m in c if (m.get("p1_speech_wpm_medium.en") or 0) >= 190]
        pool = fast or c
        b = max(pool, key=lambda m: ((m["f0_std_st"] or 0), m.get("p1_speech_wpm_medium.en") or 0))
        sel["P1"][v] = b["take"]; sel["why"][v] = "%d passing, %d at 190+ wpm; picked t%d" % (len(c), len(fast), b["take"])
    # P6: both AI mentions heard by both unprompted models first, then the lowest AI word confidence, then pace closest to the approved take
    def s6(m):
        both = sum(1 for mn in ("small.en", "medium.en") if m["ai_n_" + mn] >= 2)
        return (1 if ok(m) else 0, both, min(m["ai_pmin_small.en"], m["ai_pmin_medium.en"]), -abs((m["wpm_native"] or 0) - (base6["wpm_native"] or 0)))
    p6 = max([m for m in table if m["key"] == "P6"], key=s6)
    sel["P6"] = [p6["variant"], p6["take"]]
    print("SELECTION", json.dumps(sel), flush=True)

    hook = json.load(open(a.hook))
    packs = {}
    for v, tk in sorted(sel["P1"].items()):
        lab = v[-1]                              # p1a -> pack a, p1b -> b, p1c -> c (a variant with no passing take leaves its letter out)
        d = os.path.join(a.out, "packs", lab); os.makedirs(d, exist_ok=True)
        chosen = [old[(k, picks[k])] for k in ("P2", "P3", "P4", "P5", "P7")]
        chosen.append(next(t for t in cand if t["variant"] == v and t["key"] == "P1" and t["take"] == tk))
        chosen.append(next(t for t in cand if t["variant"] == p6["variant"] and t["key"] == "P6" and t["take"] == p6["take"]))
        rows = []
        for t in chosen:
            for ext in (".wav", ".words.json", ".receipt.json"):
                shutil.copy(os.path.join(t["dir"], "%s.t%d%s" % (t["key"], t["take"], ext)), d)
            rows.append(t["row"])
        rows.sort(key=lambda r: int(r["key"][1:]))
        json.dump({"label": "H03bf2" + lab, "assembled_from": {"P1": [v, tk], "P6": sel["P6"], "approved": {k: picks[k] for k in ("P2", "P3", "P4", "P5", "P7")}},
                   "takes": rows}, open(os.path.join(d, "results.json"), "w"), indent=1)
        json.dump(hook, open(os.path.join(d, "hook_pace.json"), "w"), indent=1)
        packs[lab] = {"P1": [v, tk], "P6": sel["P6"]}
    json.dump({"table": table, "selection": sel, "packs": packs, "hook_pace": hook}, open(os.path.join(a.out, "table.json"), "w"), indent=1)
    json.dump(priv, open(os.path.join(a.out, "private", "transcripts.json"), "w"), indent=1, ensure_ascii=False)
    print("PACKS", json.dumps(packs), flush=True)
    if not packs:
        raise SystemExit("no candidate pack: no P1 variant produced a passing take")


if __name__ == "__main__":
    main()
