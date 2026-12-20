"""Reading an outlook or watch: the one place a stated wording is read as negative now.

The Issuer's outlook and watch (analyze/risk.py) and a group company's (analyze/group.py) are
read the same way. Only a wording that is negative now counts; when unsure it does not (never
guessed).
"""

import re

# A wording that says it is negative now: an outlook that opens with Negative or was moved to
# it ("revised to Negative"), or a negative watch (India Ratings' "RWN" is Rating Watch Negative).
_NEGATIVE_NOW = re.compile(r"^\s*negative\b|\bto\s+negative\b|\boutlook\W+(?:is\s+)?negative\b|"
                           r"\bnegative\s+implications?\b|\bwatch\s+(?:with\s+)?negative\b|"
                           r"\brwn\b", re.I)
# Words that make that negative past, denied or ended, when they stand just before it ("from
# Negative", "earlier Negative", "was on watch negative", "Removed from Watch Negative", "not
# negative") or just after it ("Watch negative removed"). A past word elsewhere is about another
# outlook ("Negative (from Stable)", "revised to Negative") and does not cancel it.
_BEFORE = re.compile(r"\b(?:from|removed|remove|earlier|withdrawn|previously|formerly|was|no|"
                     r"not)\b", re.I)
# A move "to Negative" names where the outlook went: "from" before it is the old outlook
# ("changed from Stable to Negative") and does not cancel it.
_BEFORE_A_MOVE = re.compile(r"\b(?:removed|remove|earlier|withdrawn|previously|formerly|was|no|"
                            r"not)\b", re.I)
_AFTER = re.compile(r"\b(?:removed|withdrawn)\b", re.I)
_NEAR = 3  # words on each side


def _words_before(text, at):
    return " ".join(text[:at].split()[-_NEAR:])


def _words_after(text, at):
    return " ".join(text[at:].split()[:_NEAR])


def is_negative(text):
    """True only when the stated wording is negative now; when unsure, False (never guessed)."""
    if not isinstance(text, str):
        return False
    return any((_BEFORE_A_MOVE if now.group().lower().startswith("to") else _BEFORE).search(
                   _words_before(text, now.start())) is None
               and _AFTER.search(_words_after(text, now.end())) is None
               for now in _NEGATIVE_NOW.finditer(text))
