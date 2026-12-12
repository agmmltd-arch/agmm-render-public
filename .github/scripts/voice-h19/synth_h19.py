"""H19B voice, round 1 (12 Dec 2026): three whole-script reads with the H30B final recipe (VoxCPM2 cloning the company's hash-locked Sam
reference, the whole script in ONE pass per read, natural punctuation, the performance's own gaps capped at 0.45 s except the written "..."
beats). Reuses the proven round-5 code (voice-r4/synth5.py) unchanged; only the request location, the labels, the third config and the
ellipsis exemption differ. Denoise is a separate job (denoise_h19.py, DeepFilterNet3 moderate).

  synth_h19.py synth PRIVATE_DIR FOLDER SHARD NSHARDS OUTDIR
  synth_h19.py assemble PRIVATE_DIR FOLDER SHARDS_DIR OUTDIR RUN_ID

PRIVACY as rounds 3-5: script text, engine text, transcripts and audio only go to OUTDIR (encrypted by the workflow); the log carries ids
and numbers only.
"""
import sys, os, json, glob, pathlib, re, difflib
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4"))
import synth5 as R5
Q, S, V = R5.Q, R5.S, R5.V
SR = 24000
KEYS = R5.KEYS
R5.CFG_I.update({"A": 7, "B": 8, "C": 9})


def load_req(priv, folder):
    base = priv / folder
    return base, json.load(open(base / "request.json")), V.script_texts(base)


R5.load_req = load_req

_norm_prev = V.norm
def _norm_year(t):
    """a 20th-century year written as digits and the same year heard as words ("nineteen" + the tens) normalise alike"""
    return _norm_prev(re.sub(r"(?<![0-9])19([1-9][0-9])(?![0-9])", lambda m: " nineteen " + m.group(1) + " ", t))
V.norm = _norm_year

NAME_RE = re.compile(r"(?<![A-Za-z0-9])([Aa])([\s.\-]*)([Gg])[\s.\-]*([Mm])[\s.\-]*([Mm])(?![A-Za-z0-9])")


def name_check(text):
    """the brand name in a raw Whisper transcript: each instance is GOOD when it is written as one name or as capital letters ("AGMM",
    "A.G.M.M.", "agmm.co.uk", "A G M M") and BAD when a lower-case article "a" is followed by a space ("a GMM": the voice said the article)"""
    out = []
    for m in NAME_RE.finditer(text):
        a, gap = m.group(1), m.group(2)
        out.append({"heard": m.group(0), "good": not (a == "a" and " " in gap)})
    return out


def ell_word_idx(ws, keys, script):
    """indices of Whisper words aligned to a script word that ends in '...' (the written beats keep a longer gap after them)"""
    st = []
    for k in keys:
        for raw in script[k].split():
            toks = V.norm(raw)
            for j, t in enumerate(toks): st.append((t, raw.endswith("...") and j == len(toks) - 1))
    wt = []
    for i, w in enumerate(ws):
        for t in V.norm(w["w"]): wt.append((t, i))
    sm = difflib.SequenceMatcher(None, [t for t, _ in st], [t for t, _ in wt], autojunk=False)
    out = set()
    for blk in sm.get_matching_blocks():
        for j in range(blk.size):
            if st[blk.a + j][1]: out.add(wt[blk.b + j][1])
    return out


def cap_gaps(a, ws, cap, ell=None, ell_cap=0.7):
    ell = ell or set()
    cuts = []
    for i, s0, s1 in R5.gaps_energy(a, ws):
        c = ell_cap if i in ell else cap
        if s1 - s0 > c: cuts.append((s0, s1, c))
    if not cuts: return a, 0
    out, pos = [], 0
    for s0, s1, c in sorted(cuts):
        mid = (s0 + s1) / 2.0; rm = (s1 - s0) - c
        c0, c1 = int((mid - rm / 2) * SR), int((mid + rm / 2) * SR)
        out.append(a[pos:c0]); pos = c1
    out.append(a[pos:])
    return np.concatenate(out), len(cuts)


def gap_list(a, ws, ell):
    g = R5.gaps_energy(a, ws)
    return [round(s1 - s0, 3) for i, s0, s1 in g if i not in ell], [round(s1 - s0, 3) for i, s0, s1 in g if i in ell]


def build(oid, r, script, models, out, deliver, packs, run, req):
    """one whole-script pass -> narration (wav + mp3, -17 LUFS) and a film pack cut at the natural silences (build_film.py layout)"""
    a, _ = sf.read(r["path"], dtype="float32"); ws = r["private"]["medium.en"]["words"]
    ell = ell_word_idx(ws, KEYS, script)
    a2, nc = cap_gaps(a, ws, req["gap_cap_s"], ell, req.get("ellipsis_cap_s", 0.7)); notes = []
    if nc:
        p = os.path.join(str(out), "cap_%s.wav" % oid); sf.write(p, a2, SR, subtype="FLOAT")
        pub, pv, _ = V.check("piece", p, " ".join(script[k] for k in KEYS), models)
        errs = sum(pub[mn]["word_errors"] for mn in models); before = sum(r[mn]["word_errors"] for mn in models)
        if errs <= before: a, ws = a2, pv["medium.en"]["words"]; notes.append("%d pause(s) shortened (word errors %d, before %d)" % (nc, errs, before))
        else: notes.append("shortening %d pause(s) cost a word, kept as performed" % nc)
    xl, L0, L1, pk = S.lufs_match(a, -17.0, -1.5)
    g = min(10 ** ((-20.0 - L0) / 20.0), 0.89 / max(1e-6, float(np.abs(a).max())))
    nm = "H19B-read-%s" % oid
    sf.write(deliver / (nm + ".wav"), xl, SR, subtype="PCM_16"); V.enc_mp3(xl, SR, deliver / (nm + ".mp3"))
    fpub, fpv, _ = V.check("full", str(deliver / (nm + ".wav")), " ".join(script[k] for k in KEYS), models)
    fws = fpv["medium.en"]["words"]; fell = ell_word_idx(fws, KEYS, script)
    gl, el = gap_list(xl, fws, fell)
    pw = R5.para_words(fws, KEYS, script)
    nwords = sum(len(V.norm(script[k])) for k in KEYS)
    rep = {"file": nm + ".mp3", "dur_s": round(len(xl) / SR, 3), "lufs_out": L1, "peak_dbfs": pk, "clip_n": int(np.sum(np.abs(xl) >= 0.99)),
           "pass": fpub["whisper_pass"], "word_errors": {mn: fpub[mn]["word_errors"] for mn in models},
           "whisper": {mn: {"text": fpv[mn]["text"], "diff": fpv[mn]["diff"]} for mn in models},
           "name_check": {mn: name_check(fpv[mn]["text"]) for mn in models},
           "longest_gap_s": max(gl or [0.0]), "ellipsis_gaps_s": el, "gaps_over_0_45": sum(1 for x in gl if x > 0.451),
           "script_words": nwords, "words_per_s": round(nwords / (len(xl) / SR), 2),
           "hook_wpm": R5.wpm_of(pw.get("P1"), len(V.norm(script["P1"]))), "overall_wpm": R5.wpm_of(fws, nwords),
           "para_wpm": {k: R5.wpm_of(pw.get(k), len(V.norm(script[k]))) for k in KEYS}, "notes": notes,
           "source": {k: r.get(k) for k in ("pass", "cfg", "seed", "sim_ref", "f0_spread_st", "span_wpm", "hook_wpm", "_score")}}
    f0, sp, rg = S.f0_stats(xl, SR); rep.update(f0_hz=f0, f0_spread_st=sp, f0_range_st=rg)
    label = "%s%s-%s" % (req["labels"]["pre"], oid, run); pkd = packs / label; pkd.mkdir(parents=True, exist_ok=True); res = []
    a = a * g
    pw2 = R5.para_words(ws, KEYS, script); edges = [0]
    for k0, k1 in zip(KEYS[:-1], KEYS[1:]):
        e0, s1 = pw2[k0][-1]["e"], pw2[k1][0]["s"]
        sil = S._silences(a, e0 - 0.05, s1 + 0.05)
        edges.append(int(((sum(max(sil, key=lambda x: x[1] - x[0])) / 2.0) if sil else (e0 + s1) / 2.0) * SR))
    edges.append(len(a))
    src = {"run": run, "pass": r["pass"], "cfg": r["cfg"], "seed": r["seed"], "sim_ref": r.get("sim_ref")}
    for i, k in enumerate(KEYS):
        part = a[edges[i]:edges[i + 1]].astype(np.float32)
        take = int(r["pass"]) * 10 + i; stem = "%s.t%d" % (k, take)
        sf.write(pkd / (stem + ".wav"), part, SR, subtype="PCM_16")
        pub, pv, sg = V.check(k, str(pkd / (stem + ".wav")), script[k], models)
        json.dump(sg["medium.en"], open(pkd / (stem + ".words.json"), "w"), indent=1, ensure_ascii=False)
        json.dump({"paragraph": k, "text": script[k], "asr_engine": "medium.en", "asr_text": pv["medium.en"]["text"], "asr_variants": {"small.en": pv["small.en"]["text"]},
                   "asr_match": bool(pub["whisper_pass"]), "asr_match_by": {mn: pub[mn]["word_errors"] == 0 for mn in models}, "spot_fail": False, "tempo_applied": 1.0,
                   "gain": round(g, 4), "engine": req["engine_desc"], "source": src}, open(pkd / (stem + ".receipt.json"), "w"), indent=1, ensure_ascii=False)
        res.append({"key": k, "take": take, "dur_s": round(len(part) / SR, 3), "wpm_native": round(len(V.norm(script[k])) * 60.0 / (len(part) / SR), 1),
                    "span_wpm": R5.wpm_of(pv["medium.en"]["words"], len(V.norm(script[k]))), "asr_match": bool(pub["whisper_pass"]),
                    "sim_ref": {"sam": r.get("sim_ref")}, "source": src})
    json.dump({"label": label, "takes": res, "assembled_from": {"run": run, "option": oid, "engine": req["engine_desc"], "reference": req["ref"], "whole_pass": True}},
              open(pkd / "results.json", "w"), indent=1, ensure_ascii=False)
    rep["label"] = label; rep["pack"] = [{k: t[k] for k in ("key", "take", "dur_s", "asr_match", "span_wpm")} for t in res]
    rep["pack_all_match"] = all(t["asr_match"] for t in res) and len(res) == 7
    names = {mn: [x["good"] for x in rep["name_check"][mn]] for mn in models}
    print("OPTION %s %s" % (oid, json.dumps(dict({k: rep[k] for k in ("label", "dur_s", "pass", "word_errors", "longest_gap_s", "ellipsis_gaps_s", "gaps_over_0_45", "words_per_s", "hook_wpm", "overall_wpm", "pack_all_match", "f0_spread_st")}, names_good=names, src_pass=r["pass"]))), flush=True)
    return rep


def assemble_mode(priv, folder, shards_dir, out, run):
    base, req, script = load_req(priv, folder)
    deliver, packs = out / "deliver", out / "packs"
    deliver.mkdir(parents=True, exist_ok=True); packs.mkdir(parents=True, exist_ok=True)
    models = V.load_whisper()
    rows = []
    for f in sorted(glob.glob(os.path.join(shards_dir, "**", "rows.json"), recursive=True)):
        for r in json.load(open(f))["rows"]:
            r["path"] = os.path.join(os.path.dirname(f), r["file"]); rows.append(r)
    for r in rows:
        want = " ".join(script[k] for k in r["keys"])
        for mn in ("small.en", "medium.en"):
            n, ops = V.diff(V.norm(want), V.norm(r["private"][mn]["text"])); r[mn]["word_errors"] = n; r["private"][mn]["diff"] = ops
        r["whisper_pass"] = all(r[mn]["word_errors"] == 0 for mn in ("small.en", "medium.en"))
        r["names_good"] = sum(1 for mn in ("small.en", "medium.en") for x in name_check(r["private"][mn]["text"]) if x["good"])
        r["names_bad"] = sum(1 for mn in ("small.en", "medium.en") for x in name_check(r["private"][mn]["text"]) if not x["good"])
    tally = {}
    for r in rows:
        t = tally.setdefault(r["cfg"], [0, 0, 0]); t[0] += 1; t[1] += int(r["whisper_pass"]); t[2] += int(r["whisper_pass"] and r["names_bad"] == 0)
    print("passes per config (total, word-perfect on both models, and with no bad name): " + json.dumps(tally), flush=True)
    print("ROWS " + json.dumps([{k: r.get(k) for k in ("pass", "cfg", "seed", "dur_s", "sim_ref", "span_wpm", "f0_spread_st", "whisper_pass", "names_good", "names_bad", "clip_n")} for r in rows]), flush=True)
    rep = {"run": run, "tally": tally, "options": {}, "passes": [dict({k: r.get(k) for k in ("pass", "cfg", "seed", "dur_s", "sim_ref", "f0_spread_st", "f0_range_st", "span_wpm", "clip_n", "whisper_pass", "names_good", "names_bad")},
                                                                 text={mn: r["private"][mn]["text"] for mn in ("small.en", "medium.en")},
                                                                 diff={mn: r["private"][mn]["diff"] for mn in ("small.en", "medium.en")}) for r in rows]}
    for oid, mode in (("A", "A"), ("B", "B"), ("C", "B")):
        cand = [r for r in rows if r["cfg"] == oid and not r["clip_n"] and (r.get("sim_ref") or 0) >= req["min_sim"]]
        for r in cand:
            r["_score"] = R5.score_pass(r, script, mode)
            r["_errs"] = sum(r[mn]["word_errors"] for mn in ("small.en", "medium.en"))
        # word-perfect first, then no badly said name, then the style score
        cand.sort(key=lambda r: (r["_errs"], r["names_bad"], -r["_score"]))
        if not cand:
            print("OPTION %s: no usable pass" % oid, flush=True); rep["options"][oid] = {"error": "no usable pass"}; continue
        o = build(oid, cand[0], script, models, out, deliver, packs, run, req)
        o["flag"] = None if cand[0]["whisper_pass"] else "no word-perfect pass in this config: picked the one with fewest word errors"
        o["candidates"] = [{k: r.get(k) for k in ("pass", "seed", "_errs", "names_bad", "_score", "sim_ref", "span_wpm", "hook_wpm")} for r in cand]
        rep["options"][oid] = o
    json.dump(rep, open(deliver / "report-h19-r1.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        R5.synth_mode(pathlib.Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), pathlib.Path(sys.argv[6]))
    else:
        assemble_mode(pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5]), sys.argv[6])
