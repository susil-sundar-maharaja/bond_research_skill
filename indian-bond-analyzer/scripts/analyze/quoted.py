"""How a quoted fact is read: the one place for the rules every quote of the skill shares (ADR
0003 Stated warnings, ADR 0004 Issuer filings, ADR 0006 News headlines and names, ADR 0007 Group
companies). The agent quotes the words (ADR 0001); the sections (stated_warnings, issuer_filings,
group, news) keep what is their own (categories, words, dates, sources) and read the text here.
- plain_words: the quote as News reads a headline. It must be plain text: one line, no control or
  format characters, and every letter and digit plain ASCII once accents are taken off (so
  look-alike letters cannot hide a word). It is then casefolded, with punctuation, symbols and
  spaces as one space. Not plain text gives None (PLAIN_TEXT_FAULT is the message).
- statement_fault: the quote states a present or past fact. A word of HYPOTHETICAL (a condition or
  a rating sensitivity, as a whole word; "may" too, except as the month before a year) or of
  NEGATIONS (as a whole word, failing closed) is refused.
- hypothetical_fault: only the hypothetical half of statement_fault, for a quote whose event is
  itself a non-payment ("not paid", which a negation check would refuse).
- groups_fault: the quote holds one word of every group of required words, each at the start of
  a word ("rbi" inside "turbine" does not count): a floor, never proof of meaning.
- event_fault: those three in that order, for a quote that states an event.
A text screen (analyze/screen.py) refuses advice separately, as for every quote.
"""

import functools
import re
import unicodedata

# A condition or a rating sensitivity, as whole words: such a quote is refused. "may" is one too
# (see _HYPOTHETICAL), except as the month.
HYPOTHETICAL = ("if", "could", "would", "might", "should", "unless", "sensitivity",
                "sensitivities", "downward factor", "downward factors", "upward factor",
                "upward factors", "any")
# "may" is the modal unless a year follows it (the month: "as of May 2025").
_HYPOTHETICAL = re.compile(r"\b(?:{})\b|\bmay\b(?!\s*\d{{4}}\b)".format("|".join(
    re.escape(words) for words in sorted(HYPOTHETICAL, key=len, reverse=True))))
# A negation turns a warning into its opposite ("no covenant breach was reported"): refused as
# whole words, failing closed.
# "t" is what a contraction leaves once the words are split ("didn't" -> "didn t"); a list can
# never be complete, so the agent's reading stays the real control (ADR 0003).
NEGATIONS = ("no", "not", "nil", "without", "never", "none", "absence", "free of", "t", "cannot",
             "neither", "nor", "zero", "nobody")
_NEGATION = re.compile(r"\b(?:{})\b".format("|".join(
    re.escape(words) for words in sorted(NEGATIONS, key=len, reverse=True))))

PLAIN_TEXT_FAULT = ("the quote must be plain text: one line, no control characters, and plain "
                    "letters (accents are fine, other scripts and look-alike letters are not)")


def _plain(text):
    """The quote with accents taken off (NFKD, combining marks dropped), or None when it is not
    plain text: a line break, a control or format character, or a letter or digit that is not
    ASCII (a look-alike letter, another script)."""
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in text):
        return None
    bare = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if unicodedata.category(c) != "Mn")
    if any(not c.isascii() and unicodedata.category(c)[0] in "LN" for c in bare):
        return None
    return bare


def _words(bare):
    """The quote as News reads a headline: casefolded, punctuation, symbols and spaces as one
    space."""
    bare = bare.casefold()
    bare = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in bare)
    return " ".join(bare.split())


def plain_words(quote):
    """The quote as News reads a headline (accents off, casefolded, punctuation as spaces), or
    None when it is not plain one-line text."""
    bare = _plain(quote) if isinstance(quote, str) else None
    return None if bare is None else _words(bare)


def hypothetical_fault(words):
    """Why the quote (read by plain_words) is not a present or past statement of fact because
    it holds a hypothetical or rating-sensitivity word, as a whole word; else None. A negation
    is not looked at: for a quote whose event is itself a non-payment ("not paid")."""
    found = _HYPOTHETICAL.search(words)
    if found:
        return ("the quote holds {!r}, a hypothetical or rating-sensitivity word: quote only a "
                "present or past statement of fact, never a rating sensitivity or a condition"
                .format(found.group()))
    return None


def statement_fault(words, what="the weakness"):
    """Why the quote (read by plain_words) is not a present or past statement of fact: a
    hypothetical or rating-sensitivity word, or a negation, as whole words; else None. what
    names the thing the quote must state."""
    hypothetical = hypothetical_fault(words)
    if hypothetical:
        return hypothetical
    negated = _NEGATION.search(words)
    if negated:
        return ("the quote holds {!r}, a negation (no, not, nil, without, never, none, absence, "
                "free of): quote only a sentence that states {} itself, never one that says it "
                "is absent".format(negated.group(), what))
    return None


@functools.lru_cache(maxsize=None)
def _starts(stems):
    """One pattern for any of the stems, each at the start of a word."""
    return re.compile("|".join(r"\b" + re.escape(stem) for stem in stems))


def need(groups):
    """The groups as a sentence part: "one of a/b/c" for a group of stems, the stem in quotes for
    a group of one, joined with " plus "."""
    return " plus ".join(repr(group[0]) if len(group) == 1 else "one of " + "/".join(group)
                         for group in groups)


def groups_fault(category, words, groups):
    """Why the quote (read by plain_words) lacks a word of every group of required stems (a
    sentence), or None. groups is a tuple of tuples of stems; each stem is matched at the start of
    a word. An empty group is never held."""
    if all(group and _starts(tuple(group)).search(words) for group in groups):
        return None
    return "a {} quote must hold {}".format(category, need(groups))


def event_fault(category, quote, groups, what="the event"):
    """Why the quote cannot state an event of this category (a sentence), or None: plain text,
    then a statement of fact (statement_fault), then a word of every group (groups_fault)."""
    words = plain_words(quote)
    if words is None:
        return PLAIN_TEXT_FAULT
    return statement_fault(words, what) or groups_fault(category, words, groups)
