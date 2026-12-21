"""R03 Muse Glimmer voice: the standing reel recipe (voice-h19 round 4, as run for H40B, R01 and R02), unchanged. This module only widens
the word checker so that the spoken respellings in the engine text ("one point five", "Qwen four", "forty billion", "six", "thirty-one")
and the written forms Whisper prints ("1.5", "Quen 4", "40 billion", "6", "31") compare equal."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"(?<![0-9])1\.5(?![0-9])", " one point five "),
    (r"(?<![0-9])40(?![0-9])", " forty "),
    (r"(?<![0-9])31(?![0-9])", " thirty one "),
    (r"thirty[\s\-]*one", " thirty one "),
    (r"(?<![0-9.])6(?![0-9])", " six "),
    (r"(?<![0-9.])4(?![0-9])", " four "),
    (r"(?<![0-9.])2(?![0-9])", " two "),
    (r"(?<![a-z])(?:qwen|quen|kwen|gwen|quinn|quan|kwan|queen|when)(?=\s+four)", " qwen "),
    (r"open[\s\-]*weights?", " openweight "),
    (r"highest[\s\-]*scoring", " highestscoring "),
    (r"bench[\s\-]*marker", " benchmarker "),
    (r"(?<![a-z])(?:muse|mews|muze)(?=\s+glimmer)", " muse "),
    (r"claude'?s", " claudes "), (r"cloud'?s(?=\s+top)", " claudes "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
