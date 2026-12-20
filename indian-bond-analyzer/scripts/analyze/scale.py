"""The hidden notch scale: how many steps apart two rating symbols are.

Positions on the scale are private to this module. They are never written to the bundle or
shown to the Reader: only gaps and changes are (the Rating is always shown as published).
"""

import re

_LONG = ("AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-",
         "B+", "B", "B-", "CCC+", "CCC", "CCC-", "CC", "C", "D")
_SHORT = ("A1+", "A1", "A2+", "A2", "A3+", "A3", "A4+", "A4", "D")
_LONG_AT = {symbol: at for at, symbol in enumerate(_LONG, 1)}
_SHORT_AT = {symbol: at for at, symbol in enumerate(_SHORT, 1)}

_AGENCY = r"(?:\[\s*(?:ICRA)\s*\]\s*|(?:CRISIL|ICRA|CARE|IND|ACUITE|IVR)\s+)"
_SYMBOL = re.compile(
    r"(?:PROVISIONAL\s+)?" + _AGENCY + r"?([A-D0-9+-]+)\s*(?:\((?:CE|SO|IS)\))?", re.I)


def _symbol(text):
    """The upper-case symbol in text, or None when text is not exactly one."""
    if not isinstance(text, str):
        return None
    found = _SYMBOL.fullmatch(text.strip())
    return found.group(1).upper() if found else None


def is_bare_d(text):
    """True for a plain D (default): it exists on both scales, so it needs the term."""
    return _symbol(text) == "D"


def parse_symbol(text, term=None):
    """Return (scale, position) for a rating symbol, or None if text is not exactly one.

    scale is "long" or "short". Agency prefixes, brackets, case, a leading "Provisional" and a
    trailing qualifier such as (CE) are accepted; anything else is None. Never guesses: a plain
    D is on both scales, so it is None unless term ("long" or "short", from the instrument) says
    which.
    """
    symbol = _symbol(text)
    if symbol == "D":
        if term == "long":
            return ("long", _LONG_AT["D"])
        return ("short", _SHORT_AT["D"]) if term == "short" else None
    if symbol in _LONG_AT:
        return ("long", _LONG_AT[symbol])
    if symbol in _SHORT_AT:
        return ("short", _SHORT_AT[symbol])
    return None


def notch_gap(a, b):
    """Steps between two parse_symbol results on the same scale, else None."""
    if a is None or b is None or a[0] != b[0]:
        return None
    return abs(a[1] - b[1])
