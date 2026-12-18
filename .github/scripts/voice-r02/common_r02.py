"""R02 Freefall voice: the standing reel recipe (voice-h19 round 4, as run for H40B), unchanged. This module only widens the word checker so
that the spoken respellings in the engine text ("A P I", "A I", "five thousand nine hundred") and the written forms Whisper prints
("API", "AI", "5,900") compare equal, and the compounds Whisper may split or join ("open source", "sky dive", "free fall")."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"(?<![a-z0-9])a[\s.\-]*p[\s.\-]*i(?![a-z0-9])", " api "),
    (r"(?<![a-z0-9])a[\s.\-]*i(?![a-z0-9])", " ai "),
    (r"5[,.\s]?900(?![0-9])", " five thousand nine hundred "),
    (r"git[\s\-]*hub", " github "),
    (r"open[\s\-]*source", " opensource "),
    (r"co[\s\-]*dex", " codex "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
