"""R01 Freefall voice: the standing reel recipe (voice-h19 round 4, as run for H40B), unchanged. This module only widens the word checker so
that the spoken respellings in the engine text ("Open A I", "Chat G P T", "M I T", "mac O S") and the written forms Whisper prints
("OpenAI", "ChatGPT", "MIT", "macOS") compare equal, and the compounds Whisper may split or join ("open source", "sky dive", "free fall")."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"open[\s\-]*a[\s.\-]*i(?:['’]?s)?(?![a-z0-9])", " openai "),
    (r"chat[\s\-]*g[\s.\-]*p[\s.\-]*t(?![a-z0-9])", " chatgpt "),
    (r"(?<![a-z0-9])m[\s.\-]*i[\s.\-]*t(?![a-z0-9])", " mit "),
    (r"mac[\s\-]*o[\s.\-]*s(?![a-z0-9])", " macos "),
    (r"git[\s\-]*hub", " github "),
    (r"sky[\s\-]*dive", " skydive "),
    (r"free[\s\-]*fall", " freefall "),
    (r"open[\s\-]*source", " opensource "),
    (r"(?<![a-z0-9])3\.5(?![0-9])", " three and a half "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
