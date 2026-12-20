"""Classifying one object of the issue by its words: growth or capex, refinancing, working
capital, onward lending, general corporate purposes. Keyword based; no keyword found means
unclassified ([]). analyze/purpose.py uses it both to build the "issue_purpose" section and to
check it (purpose.validate).

Choices: bare "growth" is growth_capex unless it is the growth of a lender's loans (loan book,
AUM, disbursements), which is onward_lending. "financing activities" alone is too vague to
classify; it counts only beside "lending" ("lending and financing activities").
"""

import re

CLASSES = ("growth_capex", "refinancing", "working_capital", "onward_lending",
           "general_corporate")
# The Reader name of each class (the report shows it beside each object of the issue).
CLASS_NAMES = {"growth_capex": "growth or capex", "refinancing": "refinancing",
               "working_capital": "working capital", "onward_lending": "onward lending",
               "general_corporate": "general corporate purposes"}

_LENDING_GROWTH = (
    r"growth\s+(?:of|in)\s+(?:the\s+|our\s+|its\s+)?(?:company['\u2019]?s\s+)?"
    r"(?:loan\s+(?:book|portfolio|assets)|aum|assets\s+under\s+management|disbursements?"
    r"|lending)"
    r"|(?:loan\s+(?:book|portfolio)|aum|assets\s+under\s+management|disbursements?|lending)"
    r"\s+growth")
_KEYWORDS = {
    "growth_capex": (r"capital\s+expenditure|capex|expansion|new\s+projects?|setting\s+up"
                     r"|construction|purchase\s+of\s+(?:plant|machinery|equipment)"
                     r"|acquisition\s+of\s+assets?"),
    "refinancing": (r"refinanc\w*|repayment|prepayment|repay|prepay|redemption\s+of\s+existing"
                    r"|existing\s+(?:borrowings?|debts?|loans?)"),
    "working_capital": r"working\s+capital",
    "onward_lending": (r"onward[\s-]+lending|on[\s-]+lending|lending\s+(?:activities|operations"
                       r"|business)|disbursement\s+of\s+loans"
                       r"|lending\s+and\s+financing\s+activities"
                       r"|financing\s+and\s+lending\s+activities|" + _LENDING_GROWTH),
    "general_corporate": (r"general\s+(?:corporate|business)\s+purposes?"
                          r"|general\s+purposes?\s+of\s+the\s+company"),
}


def _compile(words):
    return re.compile(r"(?<![A-Za-z0-9])(?:{})(?![A-Za-z0-9])".format(words), re.I)


_PATTERNS = {name: _compile(words) for name, words in _KEYWORDS.items()}
_GROWTH = _compile("growth")
_LENDING_GROWTH_AT = _compile(_LENDING_GROWTH)

# A negation is one that comes before a use of the money. A quantity ("not exceeding 25%",
# "not more than", "up to") and a number ("Plant No 3") are not negations.
_VERB = (r"(?:use|used|utili[sz]e|utili[sz]ed|apply|applied|deploy|deployed|spend|spent"
         r"|for|towards|to\s+fund)")
_NEGATION = re.compile(
    r"(?<![A-Za-z])(?:(?:not|cannot|never|none|nothing)"
    r"(?!\s+(?:exceed\w*|to\s+exceed|in\s+excess\s+of|at\s+least|being|later\s+than"
    r"|more\s+than|less\s+than|be\s+(?:more|less)\s+than))"
    r"(?![A-Za-z])[^,;.:]{0,40}?(?<![A-Za-z])" + _VERB + r"(?![A-Za-z])"
    r"|no\s+(?:part|portion|proceeds|amount|funds?)|other\s+than|except|neither|nor)"
    r"(?![A-Za-z])", re.I)
_NEGATION_REACH = 120


_VERB_NEGATION = re.compile(r"(?:not|cannot|never|none|nothing)(?![A-Za-z])", re.I)
# A use the money is put to, said without a negation: it ends the reach of a "not ..." before it.
_POSITIVE_USE = re.compile(
    r"(?<![A-Za-z])(?:will|shall|would|may|can|to)\s+be\s+"
    r"(?:used|utili[sz]ed|applied|deployed|spent)\s+(?:for|towards|to)(?![A-Za-z])", re.I)


def _negations(text, start):
    """The negations before text[start:] in the same clause (no comma, semicolon, colon or full
    stop between), within a short reach, as (end, reach_stops_at_a_positive_use)."""
    low = max(0, start - _NEGATION_REACH)
    window = text[low:start]
    cut = max(window.rfind(mark) for mark in ",;.:") + 1
    return [(low + cut + found.end(), bool(_VERB_NEGATION.match(found.group())))
            for found in _NEGATION.finditer(window[cut:])]


def _inside(span, spans):
    return any(start <= span[0] and span[1] <= end for start, end in spans)


def classify(text):
    """The classes of one object of the issue, in the fixed order of CLASSES; [] when none of
    the known words is found (unclassified). A negation covers every keyword after it in its
    clause, as KID restrictions are written as lists ("shall not be used for capex or working
    capital"). A "not ..." ends where a new positive use begins in the same clause ("funds not
    required for capex will be used for working capital" is working capital)."""
    lending_growth = [match.span() for match in _LENDING_GROWTH_AT.finditer(text)]
    found = []
    for name in CLASSES:
        found += [(match.start(), name) for match in _PATTERNS[name].finditer(text)]
    for match in _GROWTH.finditer(text):  # growth of a lender's loans is not business growth
        if not _inside(match.span(), lending_growth):
            found.append((match.start(), "growth_capex"))

    def negated(start):
        for end, stops in _negations(text, start):
            positive = _POSITIVE_USE.search(text, end) if stops else None
            if not (positive and positive.start() < start):
                return True
        return False

    return [name for name in CLASSES
            if any(kind == name and not negated(start) for start, kind in found)]
