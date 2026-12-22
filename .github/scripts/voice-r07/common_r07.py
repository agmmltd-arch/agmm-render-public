"""R07 voice: the standing reel recipe, unchanged. This module only widens the word checker so that the written forms Whisper prints for
this script's names compare equal to the script. "open AI model" is three words here: nothing folds it into a company name, and a
transcript that prints the company spelling before "model" is read back as the same three words (the two cannot be told apart by ear)."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"(?<![a-z])open[\s\-]*a\.?\s?i\.?(?=,?\s+models?(?![a-z]))", " open ai "),
    (r"(?<![a-z])(?:ergo|argo|urgo|irgo|ergot|er[\s\-]go|ur[\s\-]go)(?![a-z])", " ergo "),
    (r"(?<![a-z])(?:bezos|besos|bayzos|bezoz|bazos|beezos|baizos|bezose|bayzose|bay[\s\-]zos)(?![a-z])", " bezos "),
    (r"(?<![a-z])geoff(?=\s+bezos)", " jeff"),
    (r"(?<![a-z])(?:f[\*\-_#]+(?:c?k)?ing|effing|fuckin'?|fucken)(?![a-z])", " fucking "),
    (r"(?<![a-z])in[\s\-]+box(?![a-z])", " inbox "),
    (r"(?<![a-z])set[\s\-]*up(?![a-z])", " set up "),
    (r"(?<![a-z])your[\s\-]+self(?![a-z])", " yourself "),
    (r"(?<![a-z])some[\s\-]+one(?![a-z])", " someone "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
