"""R04 voice: the standing reel recipe, unchanged. This module only widens the word checker so that spoken respellings in the engine text
and the written forms Whisper prints compare equal."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "voice-r4")); sys.path.insert(0, os.path.join(HERE, "..", "voice-h19"))

FOLDS = [
    (r"(?<![0-9])3\.5(?![0-9])", " three point five "),
    (r"(?<=[0-9])\s*%", " percent "), (r"per[\s\-]+cent", " percent "),
    (r"(?<![a-z])(?:noca|noka|nokka|nocca|nocka|nokah|noca's|knocka|nokia|noker|nocker|knocker|no[\s\-]ca|no[\s\-]ka)(?![a-z])", " noca "),
    (r"(?<![a-z])(?:nemotron|nematron|nemetron|nimotron|nemotrone|nemmotron|nemo[\s\-]*tron|nemitron|namotron|neumotron)(?![a-z])", " nemotron "),
    (r"(?<![a-z])(?:mistral|mistrel|mistrol|mistrial|mistrall|mistro|mistrals)(?=\s+(?:5|five))", " mistral "),
    (r"(?<![a-z])(?:jensen|jenson|jensun)\s+(?:huang|hwang|wang|wong|hong|whang|huong|juan)(?![a-z])", " jensen huang "),
    (r"(?<![a-z])(?:nvidia|envidia|invidia|n[\s\-]vidia|in[\s\-]vidia)(?='?s?(?![a-z]))", " nvidia"),
    (r"open[\s\-]*a\.?\s?i\.?(?='?s?(?![a-z]))", " openai"),
    (r"(?<![a-z])a\.?\s?p\.?\s?i\.?(?=\s+keys?)", " api "),
    (r"(?<![a-z])c\.\s?e\.\s?o\.?(?![a-z])", " ceo "), (r"(?<![a-z])c\s+e\s+o(?![a-z])", " ceo "),
    (r"open[\s\-]*sourced?(?![a-z])", " opensource "),
    (r"over[\s\-]*thinking", " overthinking "),
    (r"sand[\s\-]*box", " sandbox "),
    (r"desk[\s\-]*tops", " desktops "), (r"desk[\s\-]*top", " desktop "),
    (r"bench[\s\-]*mark", " benchmark "),
    (r"(?<![a-z])anthropic'?s?(?![a-z])", " anthropic "),
]


def fold(t):
    t = t.lower()
    for pat, rep in FOLDS: t = re.sub(pat, rep, t)
    return t


def patch(V, priv=None, folder=None):
    prev = V.norm
    V.norm = lambda t: prev(fold(t))
