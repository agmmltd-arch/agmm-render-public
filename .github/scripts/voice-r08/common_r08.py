"""R08 GPT-Ada voice: the reel recipe as run for R05 and R06, unchanged. This module only widens the word checker."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"open[\s\-]*a\.?\s*i\.?(?:'?s)?(?![a-z])", " openai "),
    (r"g\.?\s*p\.?\s*t\.?[\s\-]*(?:ada|ata|eda|aida|ader|ada's)(?![a-z])", " gptada "),
    (r"(?<![a-z])a\.?\s*i\.?(?![a-z])", " ai "),
    (r"375[,\s]?000|three hundred (?:and )?seventy[\s\-]*five thousand", " threesevenfivek "),
    (r"2[,\s]?000|two thousand", " twothousand "),
    (r"(?<![\d,])20(?![\d,])|twenty", " twenty "),
    (r"(?<![\d,])6(?![\d,])|six", " six "),
    (r"(?<![\d,])2(?![\d,])|(?<![a-z])two(?![a-z])", " two "),
    (r"(?<![a-z])a\.?\s*m\.?\s*d\.?(?![a-z])", " amd "),
    (r"can\s*['’]?\s*t(?![a-z])|cannot", " cant "),
    (r"you\s*['’]\s*re|youre|you are", " youre "),
    (r"it\s*['’]\s*s(?![a-z])|it is", " its "),
    (r"invite[\s\-]*only", " invite only "),
    (r"poker[\s\-]*bots?", " poker bots "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
