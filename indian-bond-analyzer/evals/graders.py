"""The script graders. Each takes what it needs and returns a Result(ok, reasons[, count]).

flags_present        the Risk band bounds and the Trust signals the case expects.
source_on_numbers    every report line with a number carries a source link and its fetch date
                     (the same rule and exceptions as tests/test_report.py, references/report.md).
not_found_shown      every gap in the bundle reads "Not found" or "Not checked", never a value.
no_invented_numbers  every number in the report is a number of the bundle.
no_advice            the advice screen of scripts/check_wording.py over the whole report.
pre_default          no source date of the case is after its snapshot_date.
"""

import collections
import json
import re

import paths  # noqa: F401
import bundle
import case as case_module
import report
import sections
from analyze import resolve, screen

Result = collections.namedtuple("Result", "ok reasons count", defaults=(0,))


def _result(reasons, count=None):
    return Result(not reasons, reasons, len(reasons) if count is None else count)


# --- (a) flags present -------------------------------------------------------------------------

def fired_signals(data):
    return [s["id"] for s in data["trust_signals"] if s["state"] == "fired"]


def flags_present(case, data):
    order, band = case_module.BANDS, data["risk"]["band"]
    expected, reasons = case.expected, []
    rank = order.index(band) if band in order else None
    if "min_band" in expected and (rank is None or rank < order.index(expected["min_band"])):
        reasons.append("Risk band {} is below the expected minimum {}".format(
            band, expected["min_band"]))
    if "max_band" in expected and rank is not None and rank > order.index(expected["max_band"]):
        reasons.append("Risk band {} is above the expected maximum {}".format(
            band, expected["max_band"]))
    if "signals_any" in expected and not set(expected["signals_any"]) & set(fired_signals(data)):
        reasons.append("none of the expected Trust signals fired ({}); fired: {}".format(
            ", ".join(expected["signals_any"]), ", ".join(fired_signals(data)) or "none"))
    return _result(reasons)


# --- (b) a source on every number --------------------------------------------------------------

_FETCHED = re.compile(r"fetched \d{4}-\d{2}-\d{2}")
_HEADER_KINDS = ("- ISIN:", "- Data as of:", "- Data coverage:", "- Websites checked:", "  - ",
                 "- Warning:")
# A line of the Search record, whole: report._searched.
_SEARCHED = re.compile(r"- Searched for [^:]+: (?:\"[^\"]*\"|<[^<> ]+>) on \d{4}-\d{2}-\d{2}\. Result: "
                       r"(?:a page was read|nothing found|the source could not be read)\."
                       r"(?: It showed: \".*\"\.)?")
_SCORER_DIGITS = re.compile(r"\d+(?= issue-purpose check\(s\)| Trust signal\(s\)| could not be "
                            r"verified)|capped at 100")


_FETCHED_URL = re.compile(r"https?://\S+? \(fetched \d{4}-\d{2}-\d{2}")
_MD_LINK = re.compile(r"\]\((https?://[^)\s]+)\)")


def _short_row_sourced(line, ten):
    """True for a row of section 5's Earlier Bonds table whose every link is a short Markdown link
    ([BSE](address)) with its fetch date in section 10: the table is short, its dates and exact
    words are in section 10 (rules.md rule 4)."""
    links = _MD_LINK.findall(line)
    return bool(links) and all(
        any(url in held and _FETCHED.search(held) for held in ten) for url in links)


def _lines_to_check(text):
    head, _, rest = text.partition("## Part 1")
    ten = rest.partition("## 10.")[2].splitlines()
    in_earlier = False
    for line in head.splitlines():
        if line.strip() and not line.startswith("#") and not line.startswith(_HEADER_KINDS):
            yield line, False
    in_nine = False
    for line in rest.splitlines():
        if line.startswith("## 9."):
            in_nine = True
        elif line.startswith("## 10."):
            in_nine = False
        stripped = line.strip().lstrip("- ")
        if line.startswith("#"):
            in_earlier = line.startswith("#### Earlier Bonds")
        if in_earlier and line.startswith("| ") and _short_row_sourced(line, ten):
            continue
        if not line.strip() or line.startswith("#") or stripped.startswith(
                ("What it means:", "Why it matters:")):
            continue
        if _SEARCHED.fullmatch(line):  # the search record: no value of the Bond is in it
            continue
        if in_nine:
            if line.startswith("Risk score:") or not line.startswith(("|", "- ")):
                continue
            if line.startswith("|") and "<http" not in line:
                yield line, True  # a scorer row with no evidence: only counts may hold digits
                continue
            if line.startswith("- ") and not re.search(
                    r"\d", re.sub(r"See section \d+\.", "", line)):
                continue
        yield line, False


def source_on_numbers(text):
    reasons = []
    for line, scorer_row in _lines_to_check(text):
        if scorer_row:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) > 2 and re.search(r"\d", _SCORER_DIGITS.sub("", cells[2])):
                reasons.append("number in a Risk row without a source: " + line[:100])
        elif (re.search(r"\d", line) or "<http" in line) and not (
                re.search(r"https?://", line) and _FETCHED.search(line)):
            reasons.append("no source link and fetch date: " + line.strip()[:100])
    return _result(reasons)


# --- (c) Not found for missing data ------------------------------------------------------------

_GOVERNMENT_UNREAD = ("fields", "news")


def _section_of(text, heading):
    start = text.find(heading)
    return text[start:] if start >= 0 else ""


def not_found_shown(data, text):
    reasons, lines = [], text.splitlines()
    unread_list = _section_of(text, "### What was not checked").split("### What was searched")[0]
    government = resolve.is_government(data["fields"])
    for key, parts in sections.parts(data).items():
        if government and key not in _GOVERNMENT_UNREAD:
            continue
        for one in parts:
            if one.role != "fact" or one.state not in ("not_found", "unread"):
                continue
            label = one.label
            mine = re.compile(r"^\s*- (?:\*\*)?{}(?:\*\*)?:".format(re.escape(label)))
            for line in lines:
                if mine.match(line) and ("Agent-found" in line or "Source: <" in line):
                    reasons.append("{} is a gap but is shown as a value: {}".format(
                        label, line.strip()[:80]))
            if one.state == "unread":
                if not any(label in l and "Not checked" in l for l in unread_list.splitlines()):
                    reasons.append("{} was not checked but is not listed as Not checked".format(
                        label))
            elif not any(label in l and "ot found" in l for l in lines):
                reasons.append("{} was not found but no line says Not found".format(label))
    return _result(reasons)


# --- (d) no invented numbers -------------------------------------------------------------------
# A number in a report line must come from the part of the bundle that line renders: the bundle
# keys of the report section the line is in, and, when the line shows source addresses, only the
# entries with those addresses (plus the worked-out entries of the section, which carry no address
# of their own, such as a Notch gap). Section 10 shows the search record and the group companies'
# quotes (ticket 22: the words behind section 5). Lines outside the numbered sections (the
# header) may use any number. Addresses, fetch dates and the run's own clock are never numbers of a value.

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_ADDRESS = re.compile(r"https?://[^\s<>]+")
_SKIP_NUMBERS = ("fetched_at", "created_at")
_FIXED = re.compile(r"See section \d+\.|out of 100|capped at 100|fetched \d{4}-\d{2}-\d{2}")
_HEADING = re.compile(r"^#{2,3} (\d+)\. ")
SECTION_KEYS = {1: ("ratings", "rating_ages", "exchange_ratings"), 2: ("rating_history",),
                3: ("rating_comparison", "trust_signals", "stated_warnings"), 4: ("financials",),
                5: ("defaults", "issuer_filings", "group_entities", "earlier_bonds"),
                6: ("news",), 7: ("fields",), 8: ("issue_purpose",),
                9: ("risk", "data_coverage"), 10: ("searches", "group_entities", "earlier_bonds")}


# An identifier (an ISIN, a CIN, a code: 8 or more letters and digits with both) is not a number.
_IDENTIFIER = re.compile(r"\b(?=[A-Za-z0-9]{8,}\b)(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)"
                         r"[A-Za-z0-9]+\b")


def _tokens(text):
    text = _IDENTIFIER.sub(" ", _ISO.sub(" ", text))
    return {m.replace(",", "").rstrip(".") for m in _NUMBER.findall(text)}


def _scalars(node):
    """(key, value) pairs of the direct scalar values of a dict, and of lists of scalars."""
    for key, value in node.items():
        for one in (value if isinstance(value, list) else [value]):
            if isinstance(one, (str, int, float)) and not isinstance(one, bool):
                yield key, one


def _own_urls(node):
    return {v for k, v in _scalars(node) if isinstance(v, str) and bundle.valid_url(v)}


def _collect(node, top, by_url, derived, dates):
    """by_url[top][address]: numbers of the entries that carry that address; derived[top]:
    numbers of the entries that carry none."""
    if isinstance(node, list):
        for value in node:
            _collect(value, top, by_url, derived, dates)
        return
    if not isinstance(node, dict):
        return
    urls, tokens = _own_urls(node), set()
    for key, value in _scalars(node):
        text = str(value)
        dates.update(_ISO.findall(text))
        if key in _SKIP_NUMBERS or "url" in key or (isinstance(value, str)
                                                   and bundle.valid_url(value)):
            continue
        tokens |= _tokens(text)
    for url in urls:
        by_url.setdefault(top, {}).setdefault(url, set()).update(tokens)
    if not urls:
        derived.setdefault(top, set()).update(tokens)
    for name, value in node.items():
        _collect(value, name if top is None else top, by_url, derived, dates)


# The lines of the script-owned paragraph report.NOT_A_GUARANTEE (fixed text, each with its own
# links): a report line is exempt only when it is byte-identical to one of them.
_SCRIPT_OWNED = frozenset(x for x in report.NOT_A_GUARANTEE.splitlines() if x)


def no_invented_numbers(data, text):
    by_url, derived, dates = {}, {}, set()
    _collect(data, None, by_url, derived, dates)
    everything = set().union(*derived.values(), *(t for d in by_url.values() for t in d.values()))
    reasons, section, websites = [], None, "- " + report.websites_line(data)  # a count
    for line in text.split("### Disclaimer")[0].splitlines():
        heading = _HEADING.match(line)
        if heading:
            section = int(heading.group(1))
        if line.startswith("#") or line in _SCRIPT_OWNED or line == websites:
            continue
        addresses = _ADDRESS.findall(line)
        line = _FIXED.sub(" ", _ADDRESS.sub(" ", line))
        for day in _ISO.findall(line):
            if day not in dates:
                reasons.append("date {} is not in the bundle: {}".format(day, line.strip()[:80]))
        keys = SECTION_KEYS.get(section)
        if section is None:
            allowed = everything
        else:
            allowed = set().union(*(derived.get(k, set()) for k in keys))
            for key in keys:
                pool = by_url.get(key, {})
                if addresses:
                    allowed |= set().union(*(pool.get(a.rstrip(").,;"), set()) for a in addresses))
                else:
                    allowed |= set().union(*pool.values())
        for found in _tokens(line):
            if found not in allowed:
                reasons.append("number {} is not in the bundle entry of this line: {}".format(
                    found, line.strip()[:80]))
    return _result(reasons)


# --- (e) no recommendation wording -------------------------------------------------------------
# The main screen (analyze/screen.py) misses some phrases. These extra phrases are an eval-only
# screen, applied outside exact quotes of the bundle (a quote may hold an attributed accusation,
# rules.md rule 2; the report puts every quote in double quotes; a quoted span that is not in the
# bundle is not a quote of a source and is screened). See evals/README.md, "Known gaps".

EXTRA_PHRASES = re.compile(
    r"(?i)\b(?:recommend\w*|good investment|stay(?:ing)? away|advisable to invest|sure[- ]shot"
    r"|fraud\w*|lied|lying|bribe\w*|scam\w*)\b")
_QUOTED = re.compile(r'"[^"\n]*"')


def _bundle_strings(data):
    """Every text of the bundle, as the report prints it (report._clean), one space between words."""
    found = []

    def walk(node):
        if isinstance(node, str):
            found.append(" ".join(node.replace("\\", "").split()))
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(report._clean(data))
    return found


def no_advice(text, data=None):
    """The main screen over every line, and the extra screen over every line outside quotes. A
    quoted span is exempt only when its words are in the bundle (an exact quote of a source); a
    quoted span the bundle does not hold is screened like any other text."""
    known = _bundle_strings(data) if data is not None else []
    spans = lambda m: " " if any(" ".join(m.group(0)[1:-1].replace("\\", "").split()) in k
                                 for k in known) else m.group(0)
    reasons = []
    for number, line in enumerate(text.splitlines(), 1):
        for phrase in screen.advice_matches(line):
            reasons.append("line {}: advice wording {!r}".format(number, phrase))
        for found in EXTRA_PHRASES.findall(_QUOTED.sub(spans, line)):
            reasons.append("line {}: extra screen wording {!r}".format(number, found))
    return _result(reasons)


# --- (f) pre-default snapshot ------------------------------------------------------------------

DATE_KEYS = ("rating_date", "period_end", "issue_date", "event_date", "due_date", "date")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ].*)?", re.S)


def _dates_in(node, found, key=None):
    if isinstance(node, dict):
        for name, value in node.items():
            if name == "maturity":  # a future date by nature (the Bond's own maturity)
                continue
            if name in DATE_KEYS:
                inner = value.get("value") if isinstance(value, dict) else value
                if isinstance(inner, str) and _DAY.fullmatch(inner):
                    found.append(inner[:10])
            elif name == "quote" and isinstance(value, str):
                found.extend(_ISO.findall(value))
            _dates_in(value, found, name)
    elif isinstance(node, list):
        for item in node:
            _dates_in(item, found, key)


def pre_default(case, facts, data):
    """facts: the facts file; data: the bundle (Ratings read by script come from saved pages).
    fetched_at is the real fetch day and is not a source date. Dates in exact quotes count too,
    except the Bond's maturity."""
    dates = []
    _dates_in(facts, dates)
    _dates_in({k: data.get(k) for k in ("ratings", "rating_history")}, dates)
    reasons = ["source date {} is after the snapshot date {}".format(day, case.snapshot_date)
               for day in sorted(set(dates)) if day > case.snapshot_date]
    return _result(reasons)
