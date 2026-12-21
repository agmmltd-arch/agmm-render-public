"""R05 Locally Uncensored voice: the reel recipe as run for R03 round 2, unchanged. This module only widens the word checker so the
spoken respellings in the engine text and the written forms Whisper prints compare equal (product and model names, numbers)."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"10[,.]?000|ten[\s\-]*thousand", " tenthousand "),
    (r"(?<![0-9])2\.1(?![0-9])|two[\s\-]*point[\s\-]*one", " twopointone "),
    (r"(?<![a-z0-9])3[\s\-]*d(?![a-z])|three[\s\-]*d(?![a-z])", " threed "),
    (r"open[\s\-]*a\.?\s*i\.?(?![a-z])", " openai "),
    (r"(?<![a-z])a\.?\s*i\.?(?![a-z])", " ai "),
    (r"(?<![a-z])p\.?\s*c\.?(?![a-z])", " pc "),
    (r"open[\s\-]*source", " opensource "),
    (r"git[\s\-]*hub", " github "),
    (r"(?<![a-z])(?:qwen|quen|kwen|kuen|gwen|quinn|kwan|quan|ken|chuen|chwen)(?=\s+and\s+(?:llama|lama))", " qwen "),
    (r"(?<![a-z])(?:llama|lama|llamma)(?![a-z])", " llama "),
    (r"(?<![a-z])(?:flux|flex|flucks)(?=[,\s]+jugg)", " flux "),
    (r"jugger[\s\-]*naut", " juggernaut "),
    (r"(?<![a-z])(?:z|zee|zed|ze|the)[\s\-]*image(?=\s+turbo)", " zimage "),
    (r"(?<![a-z])(?:wan|one|juan|wand|won)(?=\s+twopointone)", " wan "),
    (r"(?<![a-z])(?:hun[\s\-]*yuan|hunyan|hunyuen|hoon[\s\-]*yuan|hun[\s\-]*yan|hun[\s\-]*wan|hun[\s\-]*you[\s\-]*an)[\s\-]*video", " hunyuanvideo "),
    (r"(?<![a-z])l\.?\s*t\.?\s*x\.?(?![a-z])", " ltx "),
    (r"anthropics?(?![a-z])", " anthropic "),
    (r"locally[\s\-]*uncensored", " locally uncensored "),
    (r"set[\s\-]*up", " setup "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
