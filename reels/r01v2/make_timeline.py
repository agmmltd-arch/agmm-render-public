"""make_timeline.py: R01 Freefall v1 timeline, generated from a words JSON and the beat table (SCRIPT.md section 1, version A).

    python3 make_timeline.py --script <script file> [--words <words.json>] --out timeline.json

--script  the display script (SCRIPT.md, whose ```script-A block is used, or a plain text file). It is read at build time
          and never stored in this repo: on the runner it comes from the decrypted voice pack or the private repo.
--words   word timestamps from the voice read: a list (or {"words": [...]}) of {word|text, start|s, end|e}. The words may be
          the engine respellings ("Open A I's", "twenty-eight thousand"): display words are matched on their letters.
          Without --words, timings are estimated at 200 wpm (development only; the result says "estimated": true).

Everything below is keyed to (sentence, word index) of the display script, so this file holds no script text. Card text
lives in cards.js (it is the reel's own on-screen text). Deterministic: same inputs, same timeline.
"""
import argparse, difflib, json, re, sys

FPS = 30

# ---------------------------------------------------------------------------------------------------------------- words
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + "hundred" + ("" if n % 100 == 0 else num_words(n % 100))
    return num_words(n // 1000) + "thousand" + ("" if n % 1000 == 0 else num_words(n % 1000))


def norm(tok):
    t = tok.lower().replace("’", "'")
    t = re.sub(r"\d[\d,]*", lambda m: num_words(int(m.group(0).replace(",", ""))), t)
    return re.sub(r"[^a-z]", "", t)


def script_text(path):
    raw = open(path, encoding="utf-8").read()
    m = re.search(r"```script-A\n(.*?)```", raw, re.S)
    return (m.group(1) if m else raw).strip()


def split_sentences(text):
    out = []
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        if s:
            out.append(s.split())
    return out


def load_words(path):
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, dict):
        d = d.get("words") or d.get("segments") or []
    out = []
    for w in d:
        tok = w.get("word", w.get("text", ""))
        s = float(w.get("start", w.get("s")))
        e = float(w.get("end", w.get("e")))
        if norm(tok):
            out.append((tok, s, e))
    return out


def align(sents, words):
    """display words -> (start, end) from the engine word stream, matched on letters"""
    disp = [(si, wi, w) for si, s in enumerate(sents) for wi, w in enumerate(s)]
    dchars, downer = [], []
    for k, (_, _, w) in enumerate(disp):
        for c in norm(w):
            dchars.append(c); downer.append(k)
    echars, eowner = [], []
    for k, (tok, _, _) in enumerate(words):
        for c in norm(tok):
            echars.append(c); eowner.append(k)
    sm = difflib.SequenceMatcher(None, "".join(dchars), "".join(echars), autojunk=False)
    m = [None] * len(dchars)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("equal", "replace"):
            for i in range(i1, i2):
                j = j1 + (i - i1) * max(0, j2 - j1 - 1) // max(1, i2 - i1 - 1) if i2 - i1 > 1 else j1
                m[i] = min(j, len(echars) - 1)
    # fill gaps (deleted display chars) from neighbours
    last = 0
    for i in range(len(m)):
        if m[i] is None:
            m[i] = last
        last = m[i]
    res = []
    ratio = sm.ratio()
    for k in range(len(disp)):
        idx = [i for i, o in enumerate(downer) if o == k]
        a, b = eowner[m[idx[0]]], eowner[m[idx[-1]]]
        res.append((words[a][1], max(words[b][2], words[a][1] + 0.05)))
    # keep monotonic
    for k in range(1, len(res)):
        s, e = res[k]
        if s < res[k - 1][0]:
            s = res[k - 1][0]
        res[k] = (s, max(e, s + 0.04))
    return res, ratio


def estimate(sents):
    """200 wpm, word length by letters, sentence gaps 0.22 s (development only)"""
    t, res = 0.0, []
    for s in sents:
        lens = [max(2, len(norm(w))) + 3 for w in s]
        tot = 0.3 * len(s)
        for w, L in zip(s, lens):
            d = tot * L / sum(lens)
            res.append((round(t, 3), round(t + d * 0.92, 3)))
            t += d
            if w.endswith(","):
                t += 0.06
            elif w.endswith(":"):
                t += 0.12
        t += 0.22
    return res


# -------------------------------------------------------------------------------------------------------- the beat table
# caption chunks: (sentence, first word, last word, highlighted word or None, display override or None). 1 to 3 words,
# names and numbers never split; at most one highlight per chunk, never two highlighted chunks in a row.
CHUNKS = [
    (0, 0, 1, 1, None), (0, 2, 3, None, None), (0, 4, 6, None, None), (0, 7, 7, None, None), (0, 8, 10, None, None), (0, 11, 11, None, None),
    (1, 0, 1, None, None), (1, 2, 3, None, None),
    (2, 0, 1, None, None), (2, 2, 2, 2, None), (2, 3, 4, None, None), (2, 5, 6, None, None), (2, 7, 8, None, None),
    (3, 0, 1, None, None), (3, 2, 4, 3, None), (3, 5, 7, None, None), (3, 8, 12, None, "3½ days"),
    (4, 0, 1, None, None), (4, 2, 4, None, None), (4, 5, 7, None, None), (4, 8, 10, None, None), (4, 11, 13, None, None),
    (5, 0, 1, None, None), (5, 2, 4, None, None), (5, 5, 5, None, None), (5, 6, 7, None, None), (5, 8, 9, None, None),
    (6, 0, 2, None, None), (6, 3, 5, None, None), (6, 6, 7, None, None), (6, 8, 9, None, None), (6, 10, 12, None, None),
    (7, 0, 2, None, None), (7, 3, 4, 4, None), (7, 5, 7, None, None), (7, 8, 10, None, None), (7, 11, 12, None, None),
    (8, 0, 1, None, None), (8, 2, 4, None, None), (8, 5, 7, None, None), (8, 8, 10, 10, None), (8, 11, 12, None, None),
    (9, 0, 1, None, None), (9, 2, 3, None, None), (9, 4, 5, None, None), (9, 6, 8, None, None),
    (10, 0, 2, None, None), (10, 3, 5, None, None), (10, 6, 8, None, None),
    (11, 0, 1, None, None), (11, 2, 3, None, None), (11, 4, 4, None, None),
]
KEY_WORDS = [(0, 1), (2, 2), (3, 3), (8, 0), (8, 1), (11, 5)]   # Skydive, Freefall, 28,000, The catch, FREEFALL: no noise over these
CAPTION_LEAD = 3 / FPS        # chunks pop 3 frames before the word (style guide 3.3: 0 to 6 frames, target 3)


def build(sents, wt, estimated, ratio):
    flat = [(si, wi) for si, s in enumerate(sents) for wi in range(len(s))]
    T = {k: v for k, v in zip(flat, wt)}

    def S(si, wi):
        return T[(si, wi)][0]

    def E(si, wi):
        return T[(si, wi)][1]

    def sent_start(si):
        return S(si, 0)

    def sent_end(si):
        return E(si, len(sents[si]) - 1)

    def q(t):            # snap to the frame grid (a cut or event lands on the frame that contains the word start)
        return round(max(0.0, t) * FPS) / FPS

    last_word = sent_end(len(sents) - 1)
    total = q(last_word + 0.27)

    # ---------------------------------------------------------------- shots (v2): (start, layout, scene kind, card, variant, title, events, transition in)
    # v2: footage opens the reel (Skydive working, then the UK lock, then Freefall working), A5/A5b become one Freefall
    # footage shot, A6/A6b one ticks shot with a camera push. Every shot names the transition INTO it (MOTION-SPEC.md 2).
    shots = []

    def shot(t0, sid, layout, card=None, variant=None, title=None, ev=None, tin=("cut", 0), clips=None, credit=None):
        shots.append({"id": sid, "t0": q(t0), "layout": layout, "card": card, "variant": variant, "title": title,
                      "ev": {k: round(v, 3) for k, v in (ev or {}).items()}, "tin": tin[0], "tdur": tin[1],
                      "clips": clips or [], "credit": credit})

    sw = q(S(0, 7) - 0.3)                                    # in-window cut, typing -> listening, just before "users"
    shot(0, "A1", "home", "skydive", None, None,
         {"sub": S(0, 3), "chat": S(0, 5), "pro": S(0, 6), "stamp": S(0, 10), "quote": S(0, 11), "sw": sw},
         clips=[{"clip": "sky_type", "t0": 0.0, "t1": sw, "src0": 0.0, "rate": 1.0},
                {"clip": "sky_listen", "t0": sw, "t1": 99, "src0": 0.0, "rate": 1.0}], credit="Footage: OpenAI")
    a2 = sent_start(1)
    shot(a2, "A2", "home", "freefall", "found", "An alternative", {"chip": S(1, 1), "tick": S(1, 2)}, ("iris", 12),
         clips=[{"clip": "ff_found", "t0": q(a2) - 0.2, "t1": 99, "src0": 0.0, "rate": 1.0}], credit="Footage: Freefall README")
    shot(sent_start(2), "A3", "home", "repo", "head", "Freefall, on GitHub", {"in": sent_start(2), "sweep": S(2, 2)}, ("whip", 8))
    shot(S(2, 5), "A3b", "home", "repo", "licence", "Freefall, on GitHub", {"badge": S(2, 5), "src": S(2, 8)}, ("morph", 6))
    shot(sent_start(3), "A4", "home", "repo", "count", "Freefall, on GitHub",
         {"count0": sent_start(3), "count1": S(3, 3) - 0.1, "label": S(3, 5)}, ("morph", 6))
    shot(S(3, 8), "A4b", "home", "days", None, "Freefall, on GitHub", {"fill0": S(3, 8), "fill1": E(3, 12) - 0.05, "stars": S(3, 8) + 0.15}, ("zoom", 9))
    a5 = sent_start(4)
    shot(a5, "A5", "home", "freefall", "drive", "How it works",
         {"talk": S(4, 1), "click": S(4, 5), "type": S(4, 7), "mac": S(4, 13)}, ("flip", 10),
         clips=[{"clip": "ff_drive", "t0": q(a5) - 0.2, "t1": 99, "src0": 0.0, "rate": 0.93}], credit="Footage: Freefall README")
    shot(sent_start(5), "A6", "home", "ticks", None, "It asks first",
         {"head": S(5, 1), "t1": S(5, 4), "t2": S(5, 5), "t3": S(5, 7), "push": S(5, 5)}, ("whip", 8))
    shot(sent_start(6), "A7", "home", "works", None, "The maker says",
         {"c1": S(6, 7), "c2": S(6, 8), "c3": S(6, 9), "c4": S(6, 9) + 0.22}, ("flip", 10))
    shot(S(6, 10), "A7b", "home", "works", "local", "The maker says", {"l1": S(6, 11), "l2": S(6, 11) + 0.22}, ("morph", 6))
    shot(sent_start(7), "A8", "home", "quote", None, "The price", {"free": S(7, 4)}, ("whip", 8))
    shot(S(7, 5), "A8b", "closeup", None, None, None, {"line": S(7, 5)}, ("punch", 0))
    shot(S(7, 10), "A8c", "home", "quote", "pay", "The price", {"pay": S(7, 10)}, ("punch", 0))
    shot(sent_start(8), "A9", "closeup", None, "catch", None, {"line": sent_start(8)}, ("dark", 0))
    shot(S(8, 5), "A9b", "home", "catch", "1", "The catch", {"r1": S(8, 5), "u1": S(8, 9)}, ("zoom", 10))
    shot(sent_start(9), "A10", "home", "catch", "2", "The catch", {"r2": S(9, 1), "u2": S(9, 6)}, ("morph", 6))
    shot(sent_start(10), "A11", "home", "catch", "3", "The catch", {"r3": S(10, 2), "u3": S(10, 5)}, ("morph", 6))
    kw = S(11, 5)
    type_end = kw + len("FREEFALL") / 12.0
    shot(sent_start(11), "A12", "close", "close", None, None, {"kw": kw, "type1": type_end, "want": S(11, 3)}, ("recede", 12))
    for i, s in enumerate(shots):
        s["t1"] = shots[i + 1]["t0"] if i + 1 < len(shots) else total

    # ---------------------------------------------------------------- headline, bubble, close-up lines
    headline = {"t_in": -0.10,   # first word already landing on frame 0 (guide 3.1: "the headline is already building")
                 "t_out": shots[1]["t0"], "l1": "UK Pro: no Skydive yet", "l2": "Open-source alternative"}
    bubble = {"t0": q(sent_end(6) - 0.4), "t1": shots[[s["id"] for s in shots].index("A8b")]["t0"], "text": "Is it actually free?"}
    lines = {"A8b": "You pay for the model", "A9": "The catch"}

    # ---------------------------------------------------------------- captions (stop when the keyword lands)
    caps = []
    for si, a, b, hl, disp in CHUNKS:
        t0 = q(S(si, a) - CAPTION_LEAD)
        words = []
        if disp:
            words = [{"w": disp, "hl": False}]
        else:
            for wi in range(a, b + 1):
                w = re.sub(r"[.,:;!?]+$", "", sents[si][wi])
                words.append({"w": w, "hl": wi == hl})
        caps.append({"t0": t0, "w0": round(S(si, a), 3), "words": words, "sent": si, "first": a})
    for i, c in enumerate(caps):
        c["t1"] = caps[i + 1]["t0"] if i + 1 < len(caps) else q(kw)
    caps[-1]["t1"] = q(kw)

    # ---------------------------------------------------------------- Alfred cues (key pose on the trigger word's first frame)
    cues = []

    def cue(act, key, **kw_):
        c = {"act": act, "key": round(key, 3)}
        c.update(kw_)
        cues.append(c)
        return c

    snap = S(0, 2)                                   # double-take snap on "isn't": already glancing up at frame 0
    c_dt1 = cue("doubletake", snap, glance=0.95)
    c_ch1 = cue("cheer", S(1, 1))
    c_pt = cue("point", S(2, 2), tx=0.25, ty=0.95)
    cue("emphasis", S(2, 5))
    c_ch2 = cue("cheer", S(3, 3))
    cue("look", S(3, 8), tx=0.0, ty=0.8, hold=1.2)
    cue("leanin", S(4, 0), hold=1.1)
    cue("emphasis", S(4, 5))
    cue("countoff", S(4, 7))
    cue("countoff", S(5, 4)); cue("countoff", S(5, 5)); cue("countoff", S(5, 7))
    cue("countoff", S(6, 7)); cue("countoff", S(6, 8)); cue("countoff", S(6, 9))
    c_em1 = cue("emphasis", S(6, 11))
    cue("ask", bubble["t0"] + 0.1, until=S(7, 4))
    c_dt2 = cue("doubletake", S(7, 5), glance=0.5)
    cue("look", S(7, 10), tx=0.0, ty=0.85, hold=0.9)
    c_sh = cue("shrug", S(8, 1))
    cue("look", S(8, 5), tx=-0.1, ty=0.85, hold=1.4)
    cue("look", S(9, 1), tx=0.0, ty=0.85, hold=1.6)
    c_em2 = cue("emphasis", S(10, 2))
    cue("lookdown", kw)
    c_nod = cue("nod", type_end + 0.05)

    # ---------------------------------------------------------------- Alfred's noises: cued from his own contact frames
    # Each noise sits on a named contact of its act (alfred.js reads the same field), so sound and picture move together.
    # If that contact would fall on a key word, the contact itself is moved later (frame by frame, up to 0.8 s) and the
    # act is told where it now is ("sfx" = seconds after the act's key pose).
    key_iv = [(S(si, wi) - 0.03, E(si, wi) + 0.03) for si, wi in KEY_WORDS]

    def clear(t):
        for a, b in key_iv:
            if a <= t <= b + 0.12:
                return False
        return True

    noise_plan = [
        (c_dt1, 0.0, "alf_eep", "double-take snap at the open"),
        (c_ch1, 0.0, "alf_squeak_hi", "cheer on open-source: arms-up key pose"),
        (c_pt, 0.75, "alf_squeak", "point at Freefall: crest flick on release"),
        (c_ch2, 0.45, "alf_squeak_hi", "cheer on 28,000: hop landing"),
        (c_em1, 0.2, "alf_squeak", "emphasis on local: crest flick"),
        (c_dt2, 0.0, "alf_eep", "double-take on but (close-up): snap"),
        (c_sh, 0.3, "alf_squeak", "shrug on The catch: arms-out settle"),
        (c_em2, 0.2, "alf_squeak", "emphasis on unsigned: crest flick"),
        (c_nod, 0.0, "alf_squeak_hi", "nod at FREEFALL: nod contact"),
    ]
    noises = []
    for c, off, name, why in noise_plan:
        t = c["key"] + off
        moved = 0.0
        while not clear(t) and moved < 0.8:
            t += 1 / FPS; moved += 1 / FPS
        if off == 0.0 and moved:
            c["key"] = round(t, 3)          # the contact is the key pose itself: move the pose with it
        else:
            c["sfx"] = round(t - c["key"], 3)
        noises.append({"t": round(t, 3), "name": name, "act": c["act"], "why": why, "moved_s": round(moved, 3)})
    cues.sort(key=lambda c: c["key"])

    # ---------------------------------------------------------------- v2 sound design cue sheet (transitions and hits)
    # Every transition and hit with its frame, so whooshes and pops can be cued (mix_audio.py reads "sfx").
    # Sounds are the CC0/MIT transition set (sfx/SOURCES.md); Alfred's own noises are NOT mixed in v2 (pack pending).
    SND = {"iris": "deep_whoosh", "whip": "little_whoosh", "zoom": "air_whoosh", "flip": "toss_swish", "morph": "card_tick",
           "recede": "air_whoosh", "punch": "card_tick", "dark": "deep_whoosh"}
    sfx = []
    for s_ in shots[1:]:            # "t" is the cut frame: mix_audio.py lands each sound's loudest point on it
        sfx.append({"t": round(s_["t0"], 3), "f": int(round(s_["t0"] * FPS)), "kind": "transition", "type": s_["tin"],
                    "into": s_["id"], "frames": s_["tdur"], "snd": SND[s_["tin"]]})
    ev0 = {x["id"]: x["ev"] for x in shots}
    hits = [(ev0["A1"]["stamp"], "lock lands on Skydive", "lock_hit"), (ev0["A2"]["tick"], "open-source tick", "point_ding"),
            (ev0["A3b"]["badge"], "MIT badge", "card_tick"), (ev0["A4"]["count1"], "28,000 lands", "sparkle"),
            (ev0["A6"]["t1"], "tick 1", "card_tick"), (ev0["A6"]["t2"], "tick 2", "card_tick"), (ev0["A6"]["t3"], "tick 3", "card_tick"),
            (ev0["A7b"]["l1"], "local chips", "bubble_pop"), (bubble["t0"], "question bubble", "bubble_pop"),
            (kw, "FREEFALL lands", "shimmer"), (type_end, "send lights", "point_ding")]
    for t_, why, snd in hits:
        sfx.append({"t": round(t_, 3), "f": int(round(t_ * FPS)), "kind": "hit", "type": why, "snd": snd})
    sfx.sort(key=lambda x: x["t"])

    # ---------------------------------------------------------------- counts for the checks
    struct = [s["t0"] for s in shots[1:]] + [q(kw)]       # the keyword landing is the close's structural change
    events = list(struct)
    events += [max(0.0, headline["t_in"] + k * 0.08) for k in range(4)] + [0.42]
    for s in shots:
        for k, v in s["ev"].items():
            if k in ("in",):
                continue
            if s["t0"] <= v < s["t1"] or (s["id"] == "A12" and v <= total):
                events.append(v)
    events = sorted(set(round(e, 3) for e in events if 0 <= e <= total))

    return {
        "fps": FPS, "width": 1080, "height": 1920, "total": total, "frames": int(round(total * FPS)),
        "estimated": estimated, "align_ratio": round(ratio, 4),
        "sentences": [{"s": round(sent_start(i), 3), "e": round(sent_end(i), 3), "n": len(s)} for i, s in enumerate(sents)],
        "words": [{"si": si, "wi": wi, "s": round(T[(si, wi)][0], 3), "e": round(T[(si, wi)][1], 3)} for si, wi in flat],
        "shots": shots, "headline": headline, "bubble": bubble, "lines": lines, "captions": caps,
        "close": {"kw": round(kw, 3), "type1": round(type_end, 3), "word": "FREEFALL"},
        "alfred": {"cues": cues}, "noises": noises, "noises_mixed": False, "sfx": sfx,
        "structural": struct, "events": events,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--words")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sents = split_sentences(script_text(a.script))
    assert len(sents) == 12, f"expected 12 sentences, got {len(sents)}"
    assert [len(s) for s in sents] == [12, 4, 9, 13, 14, 10, 13, 13, 13, 9, 9, 13], [len(s) for s in sents]
    if a.words:
        wt, ratio = align(sents, load_words(a.words))
        est = False
    else:
        wt, ratio, est = estimate(sents), 1.0, True
    tl = build(sents, wt, est, ratio)
    json.dump(tl, open(a.out, "w"), indent=1)
    print(f"timeline: {tl['total']:.2f} s, {tl['frames']} frames, {len(tl['shots'])} shots, {len(tl['captions'])} caption chunks, "
          f"{len(tl['alfred']['cues'])} Alfred cues, {len(tl['noises'])} noises, estimated={est}, align_ratio={tl['align_ratio']}")


if __name__ == "__main__":
    main()
