"""R09 Claude Opus 5.6 and Sonnet 5.6 voice: the reel recipe as run for R05, R06 and R08, unchanged. This module only widens the word checker."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"chat[\s\-]*g\.?\s*p\.?\s*t\.?(?![a-z])", " chatgpt "),
    (r"g\.?\s*p\.?\s*t\.?[\s\-]*(?:6\.3|six point three)", " gpt sixthree "),
    (r"(?:5\.6|five point six)", " fivesix "),
    (r"(?:6\.3|six point three)", " sixthree "),
    (r"(?<![a-z])x[\s\-\.]*q[\s\-\.]*c(?![a-z])|ex[\s\-]*q[\s\-]*c|xqc", " xqc "),
    (r"(?<![a-z])a\.?\s*i\.?(?![a-z])", " ai "),
    (r"(?<![\d.])47(?!\d|\.\d)|forty[\s\-]*seven", " fortyseven "),
    (r"(?<![\d.])57(?!\d|\.\d)|fifty[\s\-]*seven", " fiftyseven "),
    (r"(?<![\d.])10(?!\d|\.\d)|(?<![a-z])ten(?![a-z])", " ten "),
    (r"(?<![\d.])24(?!\d|\.\d)|twenty[\s\-]*four", " twentyfour "),
    (r"(?<![\d.])5(?!\d|\.\d)", " five "),
    (r"(?<![\d.])1(?!\d|\.\d)", " one "),
    (r"(?<![\d.])2(?!\d|\.\d)", " two "),
    (r"(?<![\d.])3(?!\d|\.\d)|(?<![a-z])3rd", " three "),
    (r"(?<![a-z])d\.?\s*n\.?\s*a\.?(?![a-z])", " dna "),
    (r"number[\s\-]*(?:one|1)|#\s*1", " number one "),
    (r"it\s*['’]\s*s(?![a-z])|it is", " its "),
    (r"was\s*n\s*['’]?\s*t|was not", " wasnt "),
    (r"they\s*['’]\s*re|they are", " theyre "),
    (r"claude\s*['’]\s*s", " claudes "),
    (r"cheese[\s\-]*wheel", " cheese wheel "),
    (r"(?<![a-z])h\.?\s*q\.?(?![a-z])", " hq "),
    (r"wait[\s\-]*list", " waitlist "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
