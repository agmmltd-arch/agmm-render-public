"""H42 voice: the R03 "presenter" recipe as run for H40B round 2 (voice-h40), unchanged in synthesis. This module only adapts the shared
code to this script: nine paragraphs (the shared KEYS list is P1..P7), a year said as two numbers (now also 19xx and 20xx), the request's
own private list of spellings the checker may hear for a word, and the request's own pace and length limits. Numbers only reach the log."""
import sys, os, re, json, pathlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))
TENS = {10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen",
        19: "nineteen", 20: "twenty"}


def req(priv, folder):
    return json.load(open(pathlib.Path(priv) / folder / "request.json"))


def patch(V, priv, folder):
    alias = req(priv, folder).get("asr_alias", {})
    prev = V.norm

    def norm(t):
        t = re.sub(r"\s*°\s*[CcFf]?(?![A-Za-z])", " degrees ", t)
        t = re.sub(r"(?<![0-9])(1[0-9]|20)([1-9][0-9])(?![0-9]|,[0-9])", lambda m: " %s %s " % (TENS[int(m.group(1))], m.group(2)), t)
        return [alias.get(w, w) for w in prev(t)]
    V.norm = norm


def set_keys(keys_list, priv, folder):
    """the shared KEYS list object (voice-r4/synth4.KEYS, bound by every module that imports it) set in place to this script's keys"""
    keys_list[:] = req(priv, folder)["keys"]
