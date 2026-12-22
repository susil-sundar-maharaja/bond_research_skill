"""The figure reader: one figure the agent found, checked as the source states it, and money
figures read in crore for comparing them (never shown).

check_figure(name, field, where, run_day, needs_unit, needs_percent, heading) checks one
agent_found or not_found figure: on an accepted site (facts.DOCUMENTS), one plain value with no
estimate word, with a unit or a percentage when asked, and stated in its quote with the same sign
and unit. A results table often states the unit only in its heading ("INR in Lakhs"): the heading's
words are then given apart (heading_ok), and the number is never converted; as_shown writes the
number with those words beside it. heading is left out where a section takes no unit_quote, so
no message offers it there.
amount_in_crore(value, heading) reads a money figure as a number of crore, rupees_in_crore(value,
quote) one stated in full rupees; is_percentage(value) says
whether a value is one figure in per cent. Financials (analyze/financials.py) and the issue
purpose check (analyze/purpose.py) both use it; a figure is never estimated (rules.md rule 3).
"""

import re

import bundle
from analyze import facts

MAX_VALUE = 60  # the longest value, in characters
# Words and marks that make a figure an estimate, a forecast, a derived, provisional, bounded or
# annualised number. Only the value is screened: the quote is the source's own words. A word
# counts when no letter touches it on either side, so "(estimated)", "[est]" and "100 Cr/est"
# are caught and "provisions" is not. A bare E, P or PE is refused too. A true figure that
# trips this is restated by the agent without the word; the source still carries it in the quote.
_WORDS = (r"approx\w*|appx|about|around|roughly|nearly|estimat\w*|circa|guess\w*|forecast\w*"
          r"|fcst|proj|projected|expected|or\s+so|over|above|less\s+than|more\s+than|at\s+least"
          r"|up\s*to|upwards\s+of|plus|or\s+more|derived|calculated|computed|likely|anticipated"
          r"|budget\w*|prov|provisional|prelim\w*|pro[\s-]?forma|unaudited|guidance|annuali[sz]ed"
          r"|run[\s-]?rate|target\w*|restated|trailing|ttm|ca|est|c|e|p|pe|re|be")
_ESTIMATE = re.compile(
    r"[~\u2248+<>\u2264\u2265]"
    r"|(?<![^\W\d_])(?:" + _WORDS + r")(?![^\W\d_])"
    r"|\(\s*[a-z]{1,2}\s*\)"                      # (E) (P) (RE) (A) (BE) (PE)
    r"|\bfy\s*'?\d{2,4}\s*(?:e|p|re|be|pe)\b"       # FY26E
    r"|\d(?:e|p)\b", re.I)
# A figure's own numbers, not those inside a word (FY26, Q3): a value holds only one.
_ONE = re.compile(r"(?<![A-Za-z0-9])[0-9]+(?:\.[0-9]+)?")


# The only shape a value may have (the allowlist): one number, an optional sign or brackets, an
# optional currency and an optional unit, in plain ASCII (the rupee sign and the minus sign
# apart). The period belongs in period_end and period_label, never in the value. The estimate
# words above are a second layer that gives a clearer message.
_NUM = r"(?:[0-9]{1,3}(?:,[0-9]{2,3})+|[0-9]+)(?:\.[0-9]+)?"
_CUR = r"(?:rs\.?|inr|\u20b9)"
# A money unit, in any of its spellings: in a value, in a quote and in a table's heading.
_MONEY_UNITS = {"crore": r"crs?|crores?", "lakh": r"lakhs?|lacs?", "million": r"mn|millions?",
                "billion": r"bn|billions?", "thousand": r"thousands?"}
_UNIT = r"(?:{}|months?|days?|%|per\s?cent|times|x)".format("|".join(_MONEY_UNITS.values()))
_MINUS = r"[-\u2212]"
_CORE = r"(?:{m})?(?:{c}\s?)?(?:{m})?{n}(?:\s?{u})?".format(m=_MINUS, c=_CUR, n=_NUM, u=_UNIT)
_ALLOWED = re.compile(r"{core}|\(\s?(?:{c}\s?)?{n}(?:\s?{u})?\s?\)".format(
    core=_CORE, c=_CUR, n=_NUM, u=_UNIT), re.I | re.A)
MAX_NUMBER = 1e15
MAX_NUMBER_TEXT = 40


def _figure(where):
    """What a figure's value must be, as a callback for facts.check_field: one plain figure, as
    the source states it. An estimate, a range, a period or any other wording is refused."""
    def refuse(value):
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            return "{}: value must be the figure as the source states it (text or a number).".format(
                where)
        if not isinstance(value, str):
            if value != value or abs(value) > MAX_NUMBER:  # NaN, infinity or too large
                return ("{}: value must be a figure of at most 15 digits; restate it as text "
                        "as the source states it.".format(where))
            value = repr(value)
            if "e" in value or len(value) > MAX_NUMBER_TEXT:
                return ("{}: value {} is written in a form the report cannot show; restate it "
                        "as text as the source states it, without an exponent.".format(where, value))
        if len(value) > MAX_VALUE or not re.search(r"[0-9]", value):
            return ("{}: value must be a short figure with its unit (at most {} characters) "
                    "as the source states it, for example 'Rs. 1,234 Cr' or "
                    "'0.85 times'. Please restate it in digits.".format(where, MAX_VALUE))
        if len(_ONE.findall(value.replace(",", ""))) > 1:
            return ("{}: value {!r} holds more than one number (a range, or two figures). Give "
                    "one figure as the source states it: restate it as one figure with its "
                    "unit.".format(where, value))
        if _ESTIMATE.search(value):
            return ("{}: value {!r} reads as an estimate. Give only the figure as the source "
                    "states it, or not_found; restate it without the word.".format(where, value))
        if not _ALLOWED.fullmatch(value):
            return ("{}: value {!r} must be one figure: an optional minus or brackets, an "
                    "optional Rs, INR or rupee sign, one number, and an optional unit (Cr, "
                    "crore, lakh, million, billion, thousand, %, per cent, times, x), in plain "
                    "characters. Please restate it so, and put the period in period_end and "
                    "period_label.".format(where, value))
    return refuse


_CURRENCY = r"(?:rs\.?|\u20b9|inr)"
_FAMILIES = dict(_MONEY_UNITS, **{"per cent": r"per\s?cent", "times": r"times|x",
                                  "month": r"months?", "day": r"days?"})
_UNIT_AFTER = re.compile(r"\s?(?:(%)|(?:({}))(?![a-z]))".format(
    "|".join("(?P<{}>{})".format(name.replace(" ", "_"), words)
             for name, words in _FAMILIES.items())), re.I | re.A)
# A whole number: no letter or digit before it (Rs or INR may touch it), not part of a date or a
# year range (31-03-2026, 2025-26, 31/03), not followed by a month name.
_FIGURE = re.compile(r"(?<![0-9])(?<![0-9]\.)(?<![0-9][-/])(?:(?<![a-z])|(?<=rs)|(?<=inr))"
                     r"([0-9]+(?:\.[0-9]+)?)(?![0-9]|\.[0-9]|[-/][0-9])", re.I | re.A)


def _negative(text, start, end):
    """True when the number at text[start:end] is marked negative: a minus sign touching it (or
    its currency sign; a hyphen with a space after it is a dash) or brackets right around it."""
    before, after = text[:start], text[end:]
    if re.search(r"(?:^|[\s(:=])[-\u2212](?:{}\s?)?$".format(_CURRENCY), before, re.I):
        return True
    if not re.search(r"\(\s?(?:{})?\s?$".format(_CURRENCY), before, re.I):
        return False
    unit = _UNIT_AFTER.match(after)
    return bool(re.match(r"\s?\)", after) or (unit and re.match(r"\s?\)", after[unit.end():])))


def _unit_after(text):
    """The unit family written right after a number, or None."""
    found = _UNIT_AFTER.match(text)
    if not found:
        return None
    if found.group(1):
        return "per cent"
    return next(name.replace("_", " ") for name in _FAMILIES
                if found.group(name.replace(" ", "_")))


_MONTHS = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
           r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])")
_AFTER_MONTH = re.compile(r"(?:{m}\.?\s?|{m}-|\bfy\s)$".format(m=_MONTHS), re.I | re.A)
_ORDINAL = re.compile(r"(?:st|nd|rd|th)(?![a-z])", re.I | re.A)
_BEFORE_MONTH = re.compile(r"(?:\s?{m}|-{m})".format(m=_MONTHS), re.I | re.A)


def _is_date_part(before, after):
    """True for a number that is part of a date or a financial year: March 31, 31 March,
    31st, 31-Mar-2026, Mar 2026, FY 26."""
    return bool(_AFTER_MONTH.search(before) or _BEFORE_MONTH.match(after)
                or _ORDINAL.match(after))


def _unit_of(after):
    """The unit family written right after a number (or after its closing bracket), or None. A
    second unit word after it (500 lakh crore) makes the figure something else: the family is
    then marked with a plus and matches nothing."""
    bracket = re.match(r"\s?\)", after)
    rest = after[bracket.end():] if bracket else after
    unit = _unit_after(rest)
    if unit is None:
        return None
    return unit + ("+" if _unit_after(rest[_UNIT_AFTER.match(rest).end():]) else "")


def _figures(text):
    """[(number, negative, unit family or None)] for the whole numbers of text, commas ignored
    and unicode spaces read as plain spaces. A number that is part of a date is not a figure."""
    plain = "".join(" " if c.isspace() else c for c in text).replace(",", "")
    return [(m.group(1), _negative(plain, m.start(1), m.end(1)), _unit_of(plain[m.end(1):]))
            for m in _FIGURE.finditer(plain)
            if not _is_date_part(plain[:m.start(1)], plain[m.end(1):])]


def _stated_in(quote, value):
    """True when the quote states the value: the same whole number with the same sign and, if the
    value has a unit, the same unit family directly after that number (Cr is crore, % is per
    cent, x is times)."""
    stated, wanted = _figures(quote), _figures(str(value))
    return len(wanted) == 1 and all(any(item[:2] == want[:2] and (want[2] is None or item[2] == want[2])
                   for item in stated) for want in _figures(str(value)))


def _has_unit(value):
    """True when the value has a unit or a currency."""
    return (any(item[2] for item in _figures(str(value)))
            or re.search(r"(?<![a-z]){}".format(_CURRENCY), str(value), re.I) is not None)


MAX_HEADING = 100
# The heading of a table that states its money unit: only these words, so no free text and no
# other currency can stand next to a figure, and exactly one unit.
_HEADING_WORDS = frozenset(
    "all amount amounts amt are as basis consolidated data earnings eps except figure figures for "
    "in inr indian is of otherwise per ratios rs rupee rupees share standalone stated the unless value values".split())
_HEADING_SHAPE = re.compile(r"[A-Za-z\u20b9 .,:()/-]+")


def heading_ok(text):
    """True when text is a table heading's own words for its money unit, such as "INR in Lakhs" or
    "(\u20b9 in crores, except per share data)": known words only, with exactly one unit."""
    if not (isinstance(text, str) and len(text) <= MAX_HEADING and _HEADING_SHAPE.fullmatch(text)):
        return False
    units = 0
    for word in re.findall(r"[a-z]+", text.lower()):
        if any(re.fullmatch(unit, word) for unit in _MONEY_UNITS.values()):
            units += 1
        elif word not in _HEADING_WORDS:
            return False
    return units == 1


def heading_fits(value, quote):
    """True when a heading may give the unit of this value: the value has none of its own, and
    the quote states the number with no unit after it."""
    wanted = _figures(str(value))
    return (len(wanted) == 1 and wanted[0][2] is None
            and any(item == wanted[0] for item in _figures(quote))
            and not any(item[:2] == wanted[0][:2] and item[2] for item in _figures(quote)))


_CRORE_PER = {"crore": 1, "lakh": 0.01, "million": 0.1, "billion": 100, "thousand": 0.0001}
# The smallest number read as full rupees, one crore: a smaller one next to Rs may be a table's
# figure, counted in the unit of its heading (and a Bond's issue is not below one crore rupees).
MIN_FULL_RUPEES = 10000000
# An amount spelled out after the number ("(Rupees Sixty Five Crore only)") names no unit for it.
# Words before the number are not read so: "(Figures in Rs one lakh)" states the unit.
_NUMBER_WORD = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen"
                r"|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty"
                r"|fifty|sixty|seventy|eighty|ninety)")
_IN_WORDS = re.compile(
    r"([0-9](?:\s*/-)?\s*\(?\s*)(?:indian\s+)?(?:{c}|rupees?)\s*{n}(?:(?:\s*[,-]\s*|\s+)(?:{n}|hundred|thousand|lakhs?|lacs?"
    r"|crores?|and))*(?![a-z])".format(c=_CURRENCY, n=_NUMBER_WORD), re.I)
# Any other word that counts in a unit, wherever it stands: "(Rs in lakhs)", "Rs '000".
_ANY_UNIT = re.compile(
    r"(?<![a-z])(?:{}|hundreds)(?![a-z])|['\u2019]0{{2,}}|(?<![0-9,.])000s?(?![0-9,.])".format(
        "|".join(_MONEY_UNITS.values())), re.I)
_RUPEE_BEFORE = re.compile(r"(?<![a-z]){}\s?$".format(_CURRENCY), re.I)


def _heading_unit(heading):
    """The unit family a table's heading names (heading_ok has checked there is exactly one)."""
    return next(name for word in re.findall(r"[a-z]+", heading.lower())
                for name, words in _MONEY_UNITS.items() if re.fullmatch(words, word))


def as_shown(value, heading):
    """A figure as its source states it, with its table's heading when only that states the
    unit."""
    if heading is None:
        return str(value)
    return '{} (unit, from the heading of its table: "{}")'.format(value, heading)


def rupees_in_crore(value, quote):
    """A money figure stated in full rupees ("INR 65,00,00,000") as a number of crore, else None.
    The value has Rs, INR or the rupee sign and no unit; the quote puts one of them right before
    the same number and names no unit anywhere (the amount spelled out in words apart); the
    number is at least MIN_FULL_RUPEES."""
    found = _figures(str(value))
    if len(found) != 1 or found[0][1] or found[0][2] is not None:
        return None
    number = found[0][0]
    if float(number) < MIN_FULL_RUPEES or not re.search(
            r"(?<![a-z]){}".format(_CURRENCY), str(value), re.I):
        return None
    plain = "".join(" " if c.isspace() else c for c in quote)
    if _ANY_UNIT.search(_IN_WORDS.sub(r"\1 ", plain)):
        return None
    plain = plain.replace(",", "")
    stated = [(bool(_RUPEE_BEFORE.search(plain[:m.start(1)])), _unit_of(plain[m.end(1):]))
              for m in _FIGURE.finditer(plain) if m.group(1) == number]
    if any(unit for _, unit in stated) or not any(rupees for rupees, _ in stated):
        return None
    return float(number) / 1e7


def amount_in_crore(value, heading=None):
    """A money figure as a number of crore, for comparing figures only (never shown): lakh, million,
    billion and thousand are converted, a minus sign or brackets make it negative. None when the
    value is not one figure with a scale unit (a bare number, a percentage, a ratio). heading is
    the words of its table's heading, which give the unit of a value that has none."""
    found = _figures(str(value))
    if len(found) != 1:
        return None
    number, negative, unit = found[0]
    if unit is None and heading is not None:
        unit = _heading_unit(heading)
    if unit not in _CRORE_PER:
        return None
    crore = float(number) * _CRORE_PER[unit]
    return -crore if negative else crore


def is_percentage(value):
    """True when the value is one figure in per cent, with no currency word or sign."""
    figures = _figures(str(value))
    return (len(figures) == 1 and figures[0][2] == "per cent"
            and not re.search(r"(?<![a-z])(?:{}|rupees?)".format(_CURRENCY), str(value), re.I))


def _check_heading(field, where, needs_unit, heading):
    if field["status"] != "agent_found" or not needs_unit:
        raise facts.FactsError("{}: unit_quote is only for a money figure that was found. Leave "
                               "it out.".format(where))
    if not heading_ok(heading):
        raise facts.FactsError(
            "{}.unit_quote must be the exact words of the table's heading that state its unit in "
            "rupees, with one unit and nothing else (for example \"INR in Lakhs\" or \"Rs. in "
            "Crores\", at most {} characters).".format(where, MAX_HEADING))
    if _stated_in(field["quote"], field["value"]) and not heading_fits(field["value"],
                                                                      field["quote"]):
        raise facts.FactsError(
            "{}: the value {!r} or its number in the quote has a unit of its own, so unit_quote "
            "does not apply. Give the value with that unit and leave unit_quote out.".format(
                where, field["value"]))


NO_HEADING = object()  # check_figure: the section takes unit_quote, and none was given
NOT_TAKEN = object()   # check_figure: the section takes no unit_quote, so none is offered


def check_figure(name, field, where, run_day, needs_unit=False, needs_percent=False,
                 heading=NOT_TAKEN):
    """Check one agent_found or not_found figure the agent gave (a field: value, source_url,
    fetched_at, status, quote). Raise FactsError naming where the fault is. The figure must be on
    an accepted site (facts.DOCUMENTS), fetched no later than the run day, one plain value as the source states it, with a unit when
    needs_unit, a percentage when needs_percent, and stated in its quote. heading is the words of the
    table's heading that state the unit, for a money figure (needs_unit) whose number has none;
    NO_HEADING when the section takes such words and none were given, NOT_TAKEN when it does
    not."""
    rule = facts.site(where, facts.DOCUMENTS)
    facts.check_field(name, field, where, {"agent_found": rule, "not_found": rule}, run_day,
                      value=_figure(where))
    if field["status"] == "agent_found" and len(field["quote"]) > bundle.MAX_QUOTE:
        raise facts.FactsError("{}: the quote is longer than {} characters.".format(
            where, bundle.MAX_QUOTE))
    if field["status"] == "agent_found" and re.fullmatch(r"(?:19|20)[0-9]{2}",
                                                          str(field["value"]).strip()):
        raise facts.FactsError("{}: the value {!r} is a year, not a figure. Give the figure with "
                               "its unit, or leave it out.".format(where, field["value"]))
    if heading is not NO_HEADING and heading is not NOT_TAKEN:
        _check_heading(field, where, needs_unit, heading)
    elif field["status"] == "agent_found" and needs_unit and not _has_unit(field["value"]):
        offer = ("" if heading is NOT_TAKEN else
                 " When only the heading of its table states the unit, give the heading's exact "
                 "words as unit_quote (for example \"INR in Lakhs\").")
        raise facts.FactsError(
            "{}: a unit or Rs is needed with the value {!r} (for example Rs. 1,234 Cr). Give the "
            "figure with the unit the source states.{}".format(where, field["value"], offer))
    if field["status"] == "agent_found" and needs_percent and not is_percentage(
            field["value"]):
        raise facts.FactsError(
            "{}: the value {!r} must be a percentage (for example 2.5%), as the source states "
            "it.".format(where, field["value"]))
    if field["status"] == "agent_found" and not _stated_in(field["quote"], field["value"]):
        raise facts.FactsError(
            "{}: the number of the value {!r}, with its sign (minus or brackets) and its unit "
            "(Cr, lakh, %, times and so on) right after it, must be stated in the quote. Give the figure the source states, never one you computed or "
            "converted.".format(where, field["value"]))
