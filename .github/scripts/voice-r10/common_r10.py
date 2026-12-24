"""R10 voice: the standing reel recipe, unchanged. This module only widens the word checker so that the written forms Whisper prints for
this script's names and figures compare equal to the script. Figures written as digits ("41 billion", "12 hours", "6 months") and "A.I."
are already read back as words by the pipeline's own normaliser; the folds below cover what it does not: a dollar sign in front of the
figure (the word "dollar" is then not printed, and singular and plural cannot be told apart), letter-by-letter "C.E.O.", and split or
respelt names. Round 2 (script v2) adds the swear word and Hercules. R07's folds for that script's words (Ergo, "open AI model", inbox, set up) are removed."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"(?<![a-z])(?:f[\*\-_#]+(?:c?k)?ing|effing|fuckin'?|fucken)(?![a-z])", " fucking "),
    (r"(?<![a-z])(?:hercules|herculese|herculies)(?![a-z])", " hercules "),
    (r"(?<![a-z])some[\s\-]+one(?![a-z])", " someone "),
    (r"(?<=[0-9])\s?bn(?![a-z0-9])", " billion "),
    (r"\$\s*([0-9]+)[\s\-]*billion(?:[\s\-]+dollars?(?![a-z]))?", r" \1 billion dollar "),
    (r"(?<![a-z])dollars(?![a-z])", " dollar "),
    (r"(?<![a-z])c\.\s?e\.\s?o\.?(?![a-z])", " ceo "), (r"(?<![a-z])c[\s\-]+e[\s\-]+o(?![a-z])", " ceo "),
    (r"(?<![a-z])(?:bezos|besos|bayzos|bezoz|bazos|beezos|baizos|bezose|bayzose|bay[\s\-]zos)(?![a-z])", " bezos "),
    (r"(?<![a-z])geoff(?![a-z])", " jeff "),
    (r"(?<![a-z])(?:prometheus|promethius|prometheous)(?![a-z])", " prometheus "),
    (r"(?<![a-z])(?:blue|blu)[\s\-]*origin(?![a-z])", " blue origin "),
    (r"(?<![a-z])chat[\s\-]+bot(?![a-z])", " chatbot "),
    (r"(?<![a-z])web[\s\-]+site(?![a-z])", " website "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
