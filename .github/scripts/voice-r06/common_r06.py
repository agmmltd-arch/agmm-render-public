"""R06 OpenAI agents wedding voice: the reel recipe as run for R05, unchanged. This module only widens the word checker."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"open[\s\-]*a\.?\s*i\.?(?:'?s)?(?![a-z])", " openai "),
    (r"(?<![a-z])a\.?\s*i\.?(?![a-z])", " ai "),
    (r"optimi[sz]e", " optimise "),
    (r"sand[\s\-]*box", " sandbox "),
    (r"did\s*n[o']?t|didnt", " didnt "),
    (r"set[\s\-]*s[\s\-]*it[\s\-]*up|sets?[\s\-]*up", " sets it up "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
