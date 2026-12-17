"""H40B voice: the standing reel recipe (voice-h19, round 4), unchanged. This module only widens the word checker: a year said as two
numbers, and the request's own private list of spellings the checker may hear for a proper name."""
import sys, os, re, json, pathlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))


def patch(V, priv, folder):
    alias = json.load(open(pathlib.Path(priv) / folder / "request.json")).get("asr_alias", {})
    prev = V.norm; tens = {10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen"}

    def norm(t):
        t = re.sub(r"(?<![0-9])(1[0-8])([1-9][0-9])(?![0-9,])", lambda m: " %s %s " % (tens[int(m.group(1))], m.group(2)), t)
        return [alias.get(w, w) for w in prev(t)]
    V.norm = norm
