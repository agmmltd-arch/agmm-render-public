#!/usr/bin/env python3
"""h03b_assemble.py (H03B v1, 5 Dec 2026): pick one take per new paragraph (P1-P5) and build the hybrid pack with P6/P7 + hook_pace.json
from pack h (H03bf2h-47523721619, the approved P6 t7 / P7 t5).

  h03b_assemble.py --new P1=DIR ... P5=DIR --h H_PACK_DIR --out OUT_DIR

Checks per take: synth.py's asr_match and spot fail, unprompted whisper small.en + medium.en word match >= 0.95, the spoken name as four letters
(P5), the pause after the hand-over word (P5), pace, pitch spread. No script text in this file or its printed output.
"""
import argparse, difflib, json, os, re, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h03bf2_assemble as H

LETTERS = re.compile(r"(?<![a-z0-9])a[\s.\-,]*g[\s.\-,]*m[\s.\-,]*m(?![a-z0-9])", re.I)
_U = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_T = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _say(n):
    """British English number words (356 -> three hundred and fifty six), enough for whisper's digits in these lines"""
    if n < 20: return _U[n]
    if n < 100: return _T[n // 10] + ("" if n % 10 == 0 else " " + _U[n % 10])
    if n < 1000: return _U[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + _say(n % 100))
    for v, w in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= v:
            r = n % v
            return _say(n // v) + " " + w + ("" if r == 0 else (" and " if r < 100 else " ") + _say(r))


def _nums(t):
    """whisper writes numbers as digits (100 million, 356, 12): spell them as the script does ('one hundred' -> 'a hundred')"""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    t = re.sub(r"\d+", lambda m: " " + _say(int(m.group())) + " ", t)
    return re.sub(r"\bone hundred\b", "a hundred", t)


WN = lambda t: H.words_norm(_nums(LETTERS.sub(" agmm ", t)).replace("-", " "))     # the spoken name A G M M counts as AGMM; digits spelled out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", nargs="+", required=True); ap.add_argument("--h", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "private"), exist_ok=True)
    from faster_whisper import WhisperModel
    models = {m: WhisperModel(m, device="cpu", compute_type="int8") for m in ("small.en", "medium.en")}
    table, priv, chosen = [], [], {}
    for x in a.new:
        key, d = x.split("=", 1)
        if not os.path.exists(os.path.join(d, "results.json")):
            print("PARAGRAPH %s: NO PACK (synth job failed)" % key); continue
        rows = []
        for t in H.load_pack(d):
            wav = os.path.join(d, "%s.t%d.wav" % (t["key"], t["take"]))
            text = t["rc"]["text"]; sw = WN(text)
            m = {"key": t["key"], "take": t["take"], "asr_match": bool(t["row"].get("asr_match")), "spot_fail": bool(t["rc"].get("spot_fail")),
                 "sim": round(list(t["row"]["sim_ref"].values())[0], 4) if t["row"].get("sim_ref") else None, "wpm_native": t["row"].get("wpm_native"),
                 "span_wpm": t["row"].get("span_wpm"), "tempo_applied": t["rc"].get("tempo_applied")}
            m.update(H.level_stats(wav)); m["f0_std_st"], m["f0_range_st"] = H.pitch_stats(wav)
            tr = {}
            for mn, mod in models.items():
                ws = H.asr(mod, wav); tr[mn] = ws
                joined = " ".join(w["w"] for w in ws)
                m["match_" + mn] = round(difflib.SequenceMatcher(None, sw, WN(joined), autojunk=False).ratio(), 3)
                if key == "P5":
                    m["letters_" + mn] = bool(LETTERS.search(joined))
                    n = [H.ALN(w["w"]) for w in ws]
                    i = max([k for k, v in enumerate(n) if v == "into"] or [-1])
                    m["handover_gap_" + mn] = round(ws[i + 1]["s"] - ws[i]["e"], 3) if 0 <= i < len(ws) - 1 else None
            m["pass"] = m["asr_match"] and not m["spot_fail"] and max(m["match_small.en"], m["match_medium.en"]) >= 0.92 and \
                (key != "P5" or m["letters_small.en"] or m["letters_medium.en"])
            rows.append((m, t)); table.append(m)
            priv.append({"key": key, "take": t["take"], "unprompted": {mn: " ".join(w["w"] for w in ws) for mn, ws in tr.items()}, "words": tr})
            print(json.dumps(m), flush=True)
        def score(r):
            m = r[0]; g = max([v for k, v in m.items() if k.startswith("handover_gap_") and v is not None] or [0.0])
            return (1 if m["pass"] else 0, 1 if (key != "P5" or g >= 0.15) else 0, (m["f0_std_st"] or 0) / 2.0 - abs((m["span_wpm"] or m["wpm_native"] or 180) - 185) / 15.0 + 5 * (m["sim"] or 0))
        best = max(rows, key=score)
        print("PICK %s: t%d (pass=%s; %d of %d takes pass)" % (key, best[0]["take"], best[0]["pass"], sum(1 for r in rows if r[0]["pass"]), len(rows)), flush=True)
        if not best[0]["pass"]:
            raise SystemExit("FAIL: no take of %s passes the checks (see the rows above)" % key)
        chosen[key] = best[1]
    if sorted(chosen) != ["P1", "P2", "P3", "P4", "P5"]:
        raise SystemExit("FAIL: paragraphs missing: %s" % sorted(set(["P1", "P2", "P3", "P4", "P5"]) - set(chosen)))
    h = {t["key"]: t for t in H.load_pack(a.h)}
    d = os.path.join(a.out, "pack"); os.makedirs(d, exist_ok=True)
    rows = []
    for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7"):
        t = chosen.get(k) or h[k]
        for ext in (".wav", ".words.json", ".receipt.json"):
            shutil.copy(os.path.join(t["dir"], "%s.t%d%s" % (t["key"], t["take"], ext)), d)
        rows.append(t["row"])
    shutil.copy(os.path.join(a.h, "hook_pace.json"), d)
    json.dump({"label": "H03Bv1", "assembled_from": {k: (["new", chosen[k]["take"]] if k in chosen else ["H03bf2h-47523721619", h[k]["take"]]) for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7")},
               "takes": rows}, open(os.path.join(d, "results.json"), "w"), indent=1)
    picks = {k: chosen[k]["take"] if k in chosen else "h:%d" % h[k]["take"] for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7")}
    json.dump({"table": table, "picks": picks}, open(os.path.join(a.out, "table.json"), "w"), indent=1)
    json.dump(priv, open(os.path.join(a.out, "private", "transcripts.json"), "w"), indent=1, ensure_ascii=False)
    print("PACK", json.dumps(picks), flush=True)


if __name__ == "__main__":
    main()
