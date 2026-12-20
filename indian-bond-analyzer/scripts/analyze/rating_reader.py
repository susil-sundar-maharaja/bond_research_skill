"""Reading a Rating: the one place a Rating text and its instrument are read for the analysis.

A Rating is read the same way everywhere (the rating history's change, the comparison of two
agencies, the Trust signals, the default history):
- a text over 200 characters is not a Rating symbol and is never read;
- a trailing Issuer Not Cooperating note and a trailing * are taken off the symbol first (the
  Rating is still shown as published, and the issuer_not_cooperating signal reads the note);
- the term (long or short) comes from the symbol, or from the instrument for a plain D, which is
  on both scales;
- a plain D the instrument does not settle is read on the one scale of the agency's other
  Ratings of the same instrument (read_agency); otherwise it is not read, never guessed;
- two Ratings are compared only on the same scale and the same recognised instrument, and then
  have a Notch gap.

A Reading holds the scale position (analyze/scale.py). Positions stay inside the analysis: they
are never written to the bundle or shown; only Ratings as published and Notch gaps are.
"""

import collections
import re

from analyze import scale

MAX_RATING_TEXT = 200  # a longer text is not a Rating symbol

_INC_SUFFIX = re.compile(
    r"(?:[;/,*\s(\[]|\s-\s|(?<=\bD)-)*issuer\s+not\s+cooperating[)\]*\s]*$", re.I)


def strip_issuer_not_cooperating(text):
    """A Rating text without a trailing Issuer Not Cooperating note and its separators. A hyphen
    is cut only when it stands alone or follows a plain D: in "BBB-" it is part of the symbol.
    A text over 200 characters is not a Rating symbol and is returned as it is."""
    if len(text) > MAX_RATING_TEXT:
        return text
    return _INC_SUFFIX.sub("", text.strip()).rstrip("*").strip()


# --- the instrument --------------------------------------------------------------------------

_CLASSES = (
    ("commercial paper", re.compile(r"\bcommercial\s+papers?\b")),
    ("bank facilities", re.compile(r"\bbank\s+(?:facilit|loan)|\bloans?\b")),
    ("fixed deposit", re.compile(r"\bfixed\s+deposits?\b")),
    ("debenture", re.compile(r"\bdebentures?\b|\bncds?\b|\bbonds?\b")),
)
_QUALIFIERS = (
    ("secured", re.compile(r"\bsecured\b")),  # \b keeps "unsecured" out
    ("unsecured", re.compile(r"\bunsecured\b")),
    ("subordinated", re.compile(r"\bsubordinated\b|\btier[\s-]*(?:ii|2)\b")),
    ("perpetual", re.compile(r"\bperpetual\b|\bat[\s-]?1\b|\badditional\s+tier\b")),
    ("market linked", re.compile(r"\bmarket[\s-]+linked\b")),
    ("senior", re.compile(r"\bsenior\b")),
    ("zero coupon", re.compile(r"\bzero[\s-]+coupon\b")),
    ("short term", re.compile(r"\bshort[\s-]*term\b")),
    ("long term", re.compile(r"\blong[\s-]*term\b")),
)


def instrument_key(text):
    """(class, qualifiers) of an instrument text, or None when its class is not recognised."""
    if not isinstance(text, str):
        return None
    lowered = text.lower()
    for name, pattern in _CLASSES:
        if pattern.search(lowered):
            return name, frozenset(q for q, p in _QUALIFIERS if p.search(lowered))
    return None


def instrument_term(text):
    """"short" or "long" when the instrument text says which term it is, else None."""
    if not isinstance(text, str):
        return None
    lowered = text.lower()
    short = bool(_QUALIFIERS[-2][1].search(lowered))
    long_ = bool(_QUALIFIERS[-1][1].search(lowered))
    return "short" if short and not long_ else ("long" if long_ and not short else None)


# --- one Rating ------------------------------------------------------------------------------

# term is "long" or "short"; position is the hidden place on that scale (1 is the highest).
Reading = collections.namedtuple("Reading", "term position")


def _symbol_text(rating):
    """The symbol part of a Rating text, or None when it is not text or too long to be one."""
    if not isinstance(rating, str) or len(rating) > MAX_RATING_TEXT:
        return None
    return strip_issuer_not_cooperating(rating)


def is_plain_d(rating):
    """True for a plain D (a default grade on both scales), with or without the Issuer Not
    Cooperating note."""
    return scale.is_bare_d(_symbol_text(rating))


def read(rating, instrument=None):
    """The Reading of one Rating text, or None when it is not one known symbol. A plain D is
    read only when its instrument states the term; read_agency can settle it from context."""
    found = scale.parse_symbol(_symbol_text(rating), instrument_term(instrument))
    return Reading(*found) if found else None


def read_agency(ratings):
    """The Readings of one agency's Ratings, [(rating text, instrument text)] in, one Reading or
    None out for each, in order. A plain D its instrument does not settle is read on the one
    scale of the agency's other read Ratings of the same recognised instrument; with none, or
    with both scales there, it is not read (never guessed)."""
    readings = [read(rating, instrument) for rating, instrument in ratings]
    keys = [instrument_key(instrument) for _, instrument in ratings]
    for at, (rating, _) in enumerate(ratings):
        if readings[at] is None and keys[at] is not None and is_plain_d(rating):
            terms = {reading.term for reading, key in zip(readings, keys)
                     if reading is not None and key == keys[at]}
            if len(terms) == 1:
                readings[at] = Reading(*scale.parse_symbol("D", next(iter(terms))))
    return readings


def notch_gap(a, b):
    """Steps between two Readings on the same scale, else None."""
    if a is None or b is None or a.term != b.term:
        return None
    return abs(a.position - b.position)


def at_least(reading, symbol):
    """True when the Reading is on the long scale at symbol (for example BBB-) or higher."""
    floor = scale.parse_symbol(symbol)
    return reading is not None and reading.term == floor[0] and reading.position <= floor[1]


# --- two Ratings -----------------------------------------------------------------------------

# Why two Ratings are not compared (compare.py words them for the Reader).
UNREAD_PLAIN_D = "unread_plain_d"
UNREAD = "unread"
TERMS_DIFFER = "terms_differ"
INSTRUMENT_UNKNOWN = "instrument_unknown"
INSTRUMENTS_DIFFER = "instruments_differ"

# reason is None when compared; higher is 0 (the first), 1 (the second) or None (equal, or not
# compared).
Comparison = collections.namedtuple("Comparison", "reason notch_gap higher")


def compared(first, second):
    """Whether two Ratings can be compared, and their Notch gap. Each is (rating text,
    instrument text, Reading or None): the Reading as read (read, or read_agency)."""
    (a_text, a_instrument, a), (b_text, b_instrument, b) = first, second
    keys = [instrument_key(a_instrument), instrument_key(b_instrument)]
    if a is None or b is None:
        plain = any(is_plain_d(text) and reading is None
                    for text, reading in ((a_text, a), (b_text, b)))
        return Comparison(UNREAD_PLAIN_D if plain else UNREAD, None, None)
    if a.term != b.term:
        return Comparison(TERMS_DIFFER, None, None)
    if None in keys:
        return Comparison(INSTRUMENT_UNKNOWN, None, None)
    if keys[0] != keys[1]:
        return Comparison(INSTRUMENTS_DIFFER, None, None)
    gap = notch_gap(a, b)
    return Comparison(None, gap, None if gap == 0 else (0 if a.position < b.position else 1))
