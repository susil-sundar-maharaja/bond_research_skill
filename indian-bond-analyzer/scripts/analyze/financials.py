"""Key financials of an Issuer, with the ratio set that fits its Issuer type: revenue, profit,
debt, gearing, debt to equity, interest cover and liquidity for a normal company or PSU; GNPA and
capital adequacy for an NBFC or HFC; GNPA, CRAR and NIM for a bank (METRIC_SETS).

The agent reads the figures from the Issuer's rating rationales or its BSE and NSE filings
(ADR 0001) and gives them in the facts file under "financials"; this module checks them (each
figure with the figure reader, analyze/figures.py), builds the bundle's "financials" section and
owns its contract (validate). A figure is shown as the source states it, with its source and date, and
with a one-line plain explanation. A figure the agent did not find is "Not found" (it checked,
nothing exists) or "Not checked"; it is never estimated. A Government Issuer has none.
"""

import re

import bundle
import clock
from analyze import facts, figures, part

# The Financials figures of a company, in the order they are listed.
METRIC_IDS = ("revenue", "profit", "debt", "gearing", "debt_to_equity", "interest_cover",
              "liquidity")
# The ratio set of each Issuer type that has one: lenders (NBFC, HFC, bank) have their own.
METRIC_SETS = {"normal company": METRIC_IDS, "PSU": METRIC_IDS,
               "NBFC": ("gnpa", "capital_adequacy"),
               "HFC": ("gnpa", "capital_adequacy"),
               "bank": ("gnpa", "crar", "nim")}


def metric_ids(kind):
    """The figures shown for an Issuer type, in order; None when it has no ratio set (Government
    or not known), so the section does not apply. The one rule collect and validate share."""
    return METRIC_SETS.get(kind)


LABELS = {"gnpa": "GNPA", "capital_adequacy": "Capital adequacy", "crar": "CRAR",
          "nim": "Net interest margin (NIM)", "revenue": "Revenue", "profit": "Profit", "debt": "Debt", "gearing": "Gearing",
          "debt_to_equity": "Debt to equity", "interest_cover": "Interest cover",
          "liquidity": "Liquidity"}
# One neutral line for the Reader on each figure: what it is, never whether it is good.
EXPLANATIONS = {
    "gnpa": "Gross non-performing assets: the share of the lender's loans on which borrowers "
            "have stopped paying for 90 days or more, before money is set aside for losses.",
    "capital_adequacy": "How much of the lender's own money (capital) it holds compared with "
                        "the loans and other assets it has, as a cushion against losses.",
    "crar": "Capital to risk-weighted assets ratio: the bank's own capital as a share of its "
            "loans and other assets, each counted by how risky it is.",
    "nim": "Net interest margin: the gap between the interest the bank earns on loans and what "
           "it pays on deposits, as a share of the assets it earns interest on.",
    "revenue": "The money the company earned from its business in the period.",
    "profit": "What is left of the company's earnings after its costs, interest and taxes.",
    "debt": "The total amount the company has borrowed and not yet repaid.",
    "gearing": "How much of the company's funding comes from borrowing rather than from "
               "its owners.",
    "debt_to_equity": "How many rupees the company has borrowed for each rupee of its "
                      "owners' money.",
    "interest_cover": "How many times the company's earnings cover the interest it owes.",
    "liquidity": "How much cash and easily sold assets the company has to meet payments "
                 "due soon.",
}

# A financial year as the report writes it: FY26, FY2026, FY25-26, FY2025-26, with the year from
# 2015 to 2040. Case counts in a period_label (FY, H1, Q3), not in a note.
_YEAR = r"(?:20(?:1[5-9]|[23][0-9]|40)|1[5-9]|[23][0-9]|40)"
_FY = r"FY{y}(?:-{y})?".format(y=_YEAR)
_PERIOD_LABEL = re.compile(r"(?:(?:H[12]|Q[1-4]) )?(" + _FY + ")", re.A)
_RANGE = re.compile(r"FY([0-9]+)-([0-9]+)", re.I | re.A)
MAX_PERIOD_LABEL = 20


def _fy_ok(text):
    """A range of years is two years running (FY25-26, FY2025-26, FY2025-2026): the second is
    the year after the first."""
    found = _RANGE.fullmatch(text)
    if not found:
        return True
    first, second = (int(year) + (2000 if len(year) == 2 else 0) for year in found.groups())
    return second == first + 1


def period_label_ok(text):
    """True when text is a financial year label such as FY26, FY2025-26 or H1 FY26."""
    found = _PERIOD_LABEL.fullmatch(text) if isinstance(text, str) else None
    return found is not None and len(text) <= MAX_PERIOD_LABEL and _fy_ok(found.group(1))


# A figure's note is made only of these tags (and a financial year such as FY25 or FY2025-26),
# separated by commas or semicolons: never free text, which would put unchecked words next to a
# figure. The raw text must match: only plain spaces around a tag (no tab, newline or no-break
# space). It is stored as note_normal makes it; the facts file and the bundle are checked with
# the same rule.
NOTE_TAGS = ("consolidated", "standalone", "audited", "unaudited", "restated", "group")
MAX_NOTE = 100
_NOTE_TAG = "(?:{}|{})".format("|".join(NOTE_TAGS), _FY)
_NOTE = re.compile(r" *({t})(?: *[,;] *{t})* *".format(t=_NOTE_TAG), re.I | re.A)
_NOTE_PART = re.compile(_NOTE_TAG, re.I | re.A)


def note_normal(text):
    """The note as it is stored (tags lower case, FY upper case, joined by ", "), or None when
    text is not a note of known tags of at most 100 characters."""
    if not (isinstance(text, str) and 0 < len(text) <= MAX_NOTE and _NOTE.fullmatch(text)):
        return None
    tags = [part.group(0).upper() if part.group(0)[:2].upper() == "FY"
            else part.group(0).lower() for part in _NOTE_PART.finditer(text)]
    return ", ".join(tags) if all(_fy_ok(tag) for tag in tags) else None


def note_ok(text):
    """True when text is a note exactly as it is stored."""
    return isinstance(text, str) and note_normal(text) == text


_FIGURE_KEYS = ("period_end", "note", "unit_quote")  # given beside a figure, not part of its field
_KEYS = {"period_end", "period_label", "metrics"}


def _not_checked_metric(name):
    return {"id": name, "label": LABELS[name], "state": "not_checked", "value": None,
            "source_url": None, "fetched_at": None, "quote": None, "unit_quote": None,
            "period_end": None, "age": None, "note": None,
            "explanation": EXPLANATIONS[name]}


def _section(applies, kind, metrics=(), period_end=None, period_label=None):
    return {"applies": applies, "issuer_type": kind, "period_end": period_end,
            "period_label": period_label, "as_of": period_end, "metrics": list(metrics)}


# Money figures must say what they are counted in; ratios may be bare.
NEEDS_UNIT = ("revenue", "profit", "debt", "liquidity")
# A lender's ratios are percentages: a bare number or another unit could mean anything.
NEEDS_PERCENT = ("gnpa", "capital_adequacy", "crar", "nim")


def _check_metric(name, given, run_day):
    """Check one figure. Return (field, its own period_end or None, its note or None,
    the words of its table's heading that state its unit or None)."""
    where = "The facts file financials.metrics.{}".format(name)
    if not isinstance(given, dict):
        raise facts.FactsError("{} must be an object: a field.".format(where))
    field = {key: value for key, value in given.items() if key not in _FIGURE_KEYS}
    day, note = given.get("period_end"), given.get("note")
    if day is not None and not clock.is_date(day):
        raise facts.FactsError("{}.period_end {!r} is not a date. Give the date this figure is "
                               "for, YYYY-MM-DD.".format(where, day))
    if "note" in given:
        if note_normal(note) is None:
            raise facts.FactsError(
                "{}.note must be tags separated by commas, from: {}, or a financial year such as "
                "FY26 or FY2025-26 (at most {} characters). Put anything else in the "
                "quote.".format(where, ", ".join(NOTE_TAGS), MAX_NOTE))
    figures.check_figure(name, field, where, run_day, name in NEEDS_UNIT,
                         name in NEEDS_PERCENT,
                         given.get("unit_quote", figures.NO_HEADING))
    return field, day, note_normal(note) if "note" in given else None, given.get(
        "unit_quote")


def check_any_type(given, run_day):
    """Check the figures when the Issuer type cannot be worked out, each against its own rules,
    so their faults are told now too. Raise facts.FactsError."""
    check_financials(given, tuple(LABELS), run_day)


def check_financials(given, ids, run_day):
    """Check the facts file's "financials" for the figures ids, on the run day. Return (metrics, period_end, period_label) with
    metrics as {name: (field, own period_end, note, unit_quote)} (a figure the agent left out is
    absent), or
    None when the key is missing."""
    if "financials" not in (given or {}):
        return None
    raw = given["financials"]
    if not isinstance(raw, dict):
        raise facts.FactsError('The facts file "financials" must be an object.')
    problems = facts.Problems()
    for name in raw:
        if name not in _KEYS:
            problems.found.append("The facts file financials has {!r}. Allowed: {}.".format(
                name, ", ".join(sorted(_KEYS))))
    given_metrics = raw.get("metrics", {})
    if not isinstance(given_metrics, dict):
        raise facts.FactsError("The facts file financials.metrics must be an object: figure "
                               "name to field.")
    metrics = {}

    def check_one(one):
        name, field = one
        if name not in ids:
            raise facts.FactsError("The facts file financials.metrics has {!r}, which is not a "
                                   "figure for this Issuer type. Allowed: {}.".format(
                                       name, ", ".join(ids)))
        metrics[name] = _check_metric(name, field, run_day)

    problems.attempt(facts.each, given_metrics.items(), check_one)
    period_end = raw.get("period_end")
    if period_end is not None and not clock.is_date(period_end):
        problems.found.append("The facts file financials.period_end {!r} is not a date. Give "
                              "the date the figures are for, YYYY-MM-DD (a figure for another "
                              "date has its own period_end).".format(period_end))
    label = raw.get("period_label")
    if label is not None and not period_label_ok(label):
        problems.found.append("The facts file financials.period_label must be a financial year "
                              "such as FY26, FY2025-26 or H1 FY26 (years 2015 to 2040).")
    problems.finish()
    return metrics, period_end, label


_ASK = (
    'The facts file has no "financials". Look for the Issuer\'s key financials: the rating '
    "rationale of each of the Issuer's rating agencies, or its results filed on BSE or NSE "
    "(bseindia.com, nseindia.com; pages open to everyone only, never bypass a CAPTCHA, login or "
    'block). Pass them under "financials": {{period_end (YYYY-MM-DD, the date the figures are '
    "for, used for every figure that has no period_end of its own), period_label (for example "
    "FY26), metrics: {{{names}}}}}, each figure agent_found with "
    "source_url, fetched_at, a short quote (the exact words from the page) and a value as "
    "the source states it, with its unit; when only the heading of a results table states the "
    "unit, give the number as it stands in the table and the heading's exact words as unit_quote "
    '(for example "INR in Lakhs"), never a converted figure. A figure for another date has its '
    "own period_end "
    "(YYYY-MM-DD), and an optional note made only of the tags consolidated, standalone, "
    "audited, unaudited, restated, group and financial years such as FY26, separated by commas "
    "(anything else goes in the quote). If you checked and a figure does not exist, give it "
    "as not_found with the source_url of the page you checked; never estimate.")
_ASK_MORE = (
    "Financials not given for: {}. Pass each under \"financials.metrics\" as agent_found (value "
    "as the source states it, source_url, fetched_at, quote), or as not_found with the "
    "source_url of the page you checked, or as not_checked with no source if you could not read "
    "the source. Never estimate.")


def _names(found):
    return ", ".join(LABELS[name] for name, _ in found)


def _by_date(found):
    """[(date, [(figure id, date), ...])] oldest first, for the figures that have a date."""
    days = {}
    for name, day in found:
        if day is not None:
            days.setdefault(day, []).append((name, day))
    return sorted(days.items())


def _age_warnings(found, today):
    """Warnings for the Reader on the figures found, each judged by its own date (rules.md rule
    8; the same rule as each figure's age, clock.age). found is [(figure id, period_end or
    None)]."""
    warnings = []
    undated = [item for item in found if item[1] is None]
    if undated:
        warnings.append("The {} financials have no period date, so their age is not known. "
                        "Check the source for the period the figures are for.".format(
                            _names(undated)))
    for day, same in _by_date(found):
        age = clock.age(day, today)
        if age == "future":
            warnings.append("The {} financials are dated {}, which is {}. The date "
                            "may be wrong: check it at the source.".format(
                                _names(same), day, clock.after_words(today)))
        elif age == "old":
            warnings.append("Financials as of {} ({}) are older than 12 months. They may be out "
                            "of date: check the Issuer's latest filing or rating "
                            "rationale.".format(day, _names(same)))
    return warnings


def collect(given, fields, today):
    """Return (section, notes, warnings).

    given is the whole facts file (or None); fields are the bundle's fields (for issuer_type);
    today is the run day. A figure the agent did not speak about is not_checked with a note;
    it is never not_found, which only the agent can say.
    """
    kind = (fields.get("issuer_type") or {}).get("value")
    ids = metric_ids(kind)
    if ids is None:
        if kind is None:
            note = ("Financials: the Issuer type is not known, so the ratio set to show cannot "
                    "be chosen.")
        else:
            note = ("Financials: the Issuer is Government, so credit analysis does not apply; "
                    "any \"financials\" the facts file gives is not used.")
        return _section(False, kind), [note], []
    checked = check_financials(given, ids, today)
    if checked is None:
        names = ", ".join(ids)
        return (_section(True, kind, [_not_checked_metric(n) for n in ids]),
                [_ASK.format(names=names)], [])
    given_metrics, period_end, label = checked
    metrics = []
    for name in ids:
        entry = _not_checked_metric(name)
        if name in given_metrics and given_metrics[name][0]["status"] != "not_checked":
            field, own_day, note, heading = given_metrics[name]
            entry.update(state="found" if field["status"] == "agent_found" else "not_found",
                         value=field["value"], source_url=field["source_url"],
                         fetched_at=field["fetched_at"], quote=field.get("quote"), note=note,
                         unit_quote=heading)
            if field["status"] == "agent_found":
                entry["period_end"] = own_day or period_end
                entry["age"] = clock.age(entry["period_end"], today)
        metrics.append(entry)
    missing = [m["id"] for m in metrics if m["state"] == "not_checked"]
    notes = [_ASK_MORE.format(", ".join(missing))] if missing else []
    found = [(m["id"], m["period_end"]) for m in metrics if m["state"] == "found"]
    warnings = _age_warnings(found, today)
    soon = clock.last_day(today)  # later ones are warned already
    for day, same in _by_date([(m["id"], m["period_end"]) for m in metrics
                               if m["state"] == "found" and m["fetched_at"]
                               and m["fetched_at"][:10] < (m["period_end"] or "")
                               and m["period_end"] <= soon]):
        warnings.append("The {} financials are dated {} but were fetched earlier, so the period "
                        "date may be wrong. Check it at the source.".format(_names(same), day))
    dates = [day for _, day in found if day is not None]
    oldest = min(dates) if dates else None
    return _section(True, kind, metrics, oldest, label), notes, warnings


# --- the bundle contract of this section: "financials" -----------------------------------------

SECTION_KEYS = {"applies", "issuer_type", "period_end", "period_label", "as_of", "metrics"}
METRIC_KEYS = {"id", "label", "state", "value", "source_url", "fetched_at", "quote",
               "unit_quote", "period_end", "age", "note", "explanation"}
_METRIC_STATUS = {"found": "agent_found", "not_found": "not_found", "not_checked": "not_checked"}


def parts(section):
    """The figures as parts (analyze/part.py), in order: found is stated, not_found has the page
    checked, not_checked could not be read. When no ratio set applies, one Financials part that
    does not apply."""
    if not section["applies"]:
        return [part.Part("financials", "Financials", "not_applicable", ())]
    return [part.Part(metric["id"], metric["label"], part.of_state(metric["state"]),
                      part.page_sources(metric) if metric["state"] != "not_checked" else ())
            for metric in section["metrics"]]


def validate(section):
    """Check the bundle's "financials": applies says whether the Issuer type has a ratio set;
    when it does, the figures of that Issuer type in order, each found (value, source, quote,
    and its age on the run day: clock.AGES, undated exactly when it has no period_end),
    not_found (a source, no value) or not_checked (nothing; neither has an age), each with a
    one-line explanation. Whether a dated figure is current, old or future depends on the run
    day, which the section does not hold. Raise bundle.ContractError naming the fault."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: financials{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) == SECTION_KEYS):
        fail("", "must have exactly {}".format(", ".join(sorted(SECTION_KEYS))))
    if not isinstance(section["applies"], bool):
        fail(".applies", "must be true or false")
    if section["issuer_type"] is not None and not isinstance(section["issuer_type"], str):
        fail(".issuer_type", "must be text or null")
    day = section["period_end"]
    if day is not None and not clock.is_date(day):
        fail(".period_end", "must be a date YYYY-MM-DD or null")
    if section["as_of"] != day:
        fail(".as_of", "must be the same as period_end")
    label = section["period_label"]
    if label is not None and not period_label_ok(label):
        fail(".period_label", "must be a financial year such as FY26 or H1 FY26, or null")
    metrics = section["metrics"]
    if not section["applies"]:
        if (metrics != [] or section["period_end"] is not None
                or section["period_label"] is not None):
            fail("", "has no figures or period when it does not apply")
        return
    ids = metric_ids(section["issuer_type"])
    if ids is None:
        fail(".issuer_type", "has no ratio set, so it cannot apply")
    if not (isinstance(metrics, list) and len(metrics) == len(ids)):
        fail(".metrics", "must be a list of {} figures".format(len(ids)))
    for at, (name, metric) in enumerate(zip(ids, metrics)):
        where = ".metrics[{}]".format(at)
        if not (isinstance(metric, dict) and set(metric) == METRIC_KEYS and metric["id"] == name):
            fail(where, "must have exactly {} and be {}".format(
                ", ".join(sorted(METRIC_KEYS)), name))
        for key in ("label", "explanation"):
            if not (isinstance(metric[key], str) and metric[key].strip()):
                fail("{}.{}".format(where, key), "must be text that is not empty")
        if not (isinstance(metric["state"], str) and metric["state"] in _METRIC_STATUS):
            fail(where + ".state", "must be found, not_found or not_checked")
        field = {"value": metric["value"], "source_url": metric["source_url"],
                 "fetched_at": metric["fetched_at"], "status": _METRIC_STATUS[metric["state"]]}
        if metric["state"] == "found":
            field["quote"] = metric["quote"]
        elif metric["quote"] is not None:
            fail(where + ".quote", "is only for a found figure")
        bundle.validate_field("financials.{}".format(name), field)
        heading = metric["unit_quote"]
        money = metric["state"] == "found" and name in NEEDS_UNIT
        if heading is not None and not (money and figures.heading_ok(heading)
                                        and figures.heading_fits(metric["value"],
                                                                 metric["quote"])):
            fail(where + ".unit_quote", "must be the words of a table's heading that state the "
                 "unit of a found money figure that has none of its own, or null")
        day = metric["period_end"]
        if day is not None and not clock.is_date(day):
            fail(where + ".period_end", "must be a date YYYY-MM-DD or null")
        if metric["state"] != "found" and day is not None:
            fail(where + ".period_end", "is only for a found figure")
        age = metric["age"]
        if metric["state"] != "found":
            if age is not None:
                fail(where + ".age", "is only for a found figure")
        elif age not in clock.AGES or (age == "undated") != (day is None):
            fail(where + ".age", "must be one of {}, undated exactly when there is no "
                 "period_end".format(", ".join(clock.AGES)))
        if metric["note"] is not None and not note_ok(metric["note"]):
            fail(where + ".note", "must be known tags such as consolidated, audited or FY26, "
                 "separated by commas, or null")
    dates = [metric["period_end"] for metric in metrics
             if metric["state"] == "found" and metric["period_end"] is not None]
    if section["period_end"] != (min(dates) if dates else None):
        fail(".period_end", "must be the date of the oldest found figure, or null if none")
