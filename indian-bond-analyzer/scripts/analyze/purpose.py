"""The issue purpose check: what the offer document says the money is for (the Stated purpose),
compared with the Issuer's financials and its earlier issues.

The agent reads the offer document (prospectus, Key Information Document or placement
memorandum), the Issuer's earlier issues and the financial figures, and gives them in the facts
file under "issue_purpose" (offer documents are on BSE and NSE, which scripts do not fetch:
ADR 0001). This module checks what the agent gave, classifies each object of the issue by its
words, and runs five rule-based checks. A check states a match or a mismatch with the evidence,
or Cannot verify when the data is missing or too coarse. It never says anything about
truthfulness or intent (rules.md rule 2). The bundle's "issue_purpose" contract is here too
(validate).
"""

import collections
import datetime
import re

import bundle
import clock
from analyze import facts, figures, part, purpose_classes, resolve, screen

CLASSES = purpose_classes.CLASSES
classify = purpose_classes.classify
# The five checks, in the order they are listed in the bundle.
CHECK_IDS = ("purpose_missing", "growth_not_seen", "refinancing_pattern", "vague_purpose",
             "issues_with_negative_cash_flow")
LENDERS = ("NBFC", "HFC", "bank")  # Issuer types whose capex and cash flow differ

# First guesses, finalised after the first eval run. collect() takes an override.
THRESHOLDS = {
    "capex_rise": 0.10,             # capex must rise by at least this share to "match"
    "old_debt_repaid_share": 0.5,   # other debt fell by at least this share of the issue size
    "refinancing_share": 0.5,       # refinancing in more than this share of the issues
    "min_issues": 3,                # fewest issues that can show a pattern
    "pattern_years": 2,             # the issues must span at least this many years
    "vague_share": 0.25,            # general corporate purposes above this share of the issue
    "frequent_issues": 3,           # this many issues ...
    "frequent_window_months": 24,   # ... within this many months are "frequent"
    "coarse_gap_months": 24,        # figures further apart than this are too coarse
    "after_min_months": 6,          # a period counts as "after" an issue from this many months on
}

_ASK = (
    'The facts file has no "issue_purpose". Find the Bond\'s offer document (prospectus, Key '
    "Information Document or placement memorandum) on BSE or NSE (bseindia.com, nseindia.com; "
    "pages open to everyone only, never bypass a CAPTCHA, login or block) and read the objects "
    "of the issue. If you cannot read it, use the Object of the issue in the Instrument details "
    "of NSDL India Bond Info (search by ISIN). Pass under "
    '"issue_purpose": this_issue (status, source_url, fetched_at, issue_date YYYY-MM-DD, '
    "issue_size {value, quote}, objects: each object of the issue as an exact quote, with its "
    "share if the document states one), earlier_issues (the Issuer's earlier issues with their "
    "issue_date and objects, or not_found with the source_url you checked), and figures (capex, "
    "total debt and operating_cash_flow (cash flow from operations), each a list of agent_found figures with value, source_url, "
    "fetched_at, quote and period_end, for the periods before and after the issue), each as "
    "stated, never estimated; when only the heading of a figure's table states its unit, give "
    "the number as it stands there and the heading's exact words as that figure's unit_quote "
    "(for example \"INR in Lakhs\"). issue_size and share take no unit_quote. If you checked and a thing does not exist, give it as not_found "
    "with the source_url of the page you checked.")


def _section(applies, kind, stated, earlier, checks, old_data=False):
    return {"applies": applies, "issuer_type": kind, "stated": stated,
            "earlier_issues": earlier, "checks": checks, "old_data": old_data}


_STATE = {"agent_found": "found", "not_found": "not_found", "not_checked": "not_checked"}


def _union(objects):
    return [name for name in CLASSES if any(name in item["classes"] for item in objects)]


def _stated(issue):
    return {"state": _STATE[issue["state"]], "source_url": issue["source_url"],
            "fetched_at": issue["fetched_at"], "issue_date": issue["issue_date"],
            "issue_size": issue["issue_size"], "objects": issue["objects"],
            "classes": _union(issue["objects"])}


def size_fact(section):
    """The Bond fact issue_size the Stated purpose gives (ticket 22 Part C): its size with its
    own source, fetch date and quote, or None when the purpose does not apply, is not found, has
    no size or was read on a website Bond facts may not come from (resolve.BOND_FACT_HOSTS).
    sections.py uses it only for a Bond fact the agent did not give."""
    stated = section["stated"]
    size = stated["issue_size"]
    if not (section["applies"] and stated["state"] == "found" and size
            and facts.on_sites(stated["source_url"], resolve.BOND_FACT_HOSTS)):
        return None
    return {"value": size["value"], "source_url": stated["source_url"],
            "fetched_at": stated["fetched_at"], "status": "agent_found", "quote": size["quote"]}


def check_size_tie(fields, section):
    """The bundle contract of Part C: when the Stated purpose gives a usable size (size_fact), the
    Bond fact issue_size is not left unstated, and one that carries the purpose's source and quote
    carries its value. Raise bundle.ContractError."""
    size = size_fact(section)
    if size is None:
        return
    fact = fields.get("issue_size")
    if not isinstance(fact, dict):
        return
    if fact["status"] in ("not_checked", "not_found"):
        raise bundle.ContractError(
            "Bundle: fields.issue_size is {} while the Stated purpose states the size {} on {}: "
            "the Bond fact must take it (one issue size)".format(
                fact["status"], size["value"], size["source_url"]))
    if ((fact.get("source_url"), fact.get("quote")) == (size["source_url"], size["quote"])
            and fact["value"] != size["value"]):
        raise bundle.ContractError(
            "Bundle: fields.issue_size carries the Stated purpose's source and quote with the "
            "value {!r}, not the {!r} the purpose states (one issue size)".format(
                fact["value"], size["value"]))


def _earlier(old):
    return {"state": _STATE[old["state"]], "source_url": old["source_url"],
            "fetched_at": old["fetched_at"],
            "issues": [{"issue_date": one["issue_date"], "source_url": one["source_url"],
                        "fetched_at": one["fetched_at"], "objects": one["objects"],
                        "classes": _union(one["objects"])} for one in old["issues"]]}


def _empty_parsed():
    return {"this_issue": {"state": "not_checked", "source_url": None, "fetched_at": None,
                           "issue_date": None, "issue_size": None, "size_amount": None,
                           "objects": []},
            "earlier_issues": {"state": "not_checked", "source_url": None, "fetched_at": None,
                               "issues": []},
            "figures": {}}


def collect(given, fields, today, thresholds=None):
    """Return (section, notes, warnings).

    given is the whole facts file (or None); fields are the bundle's fields (for issuer_type);
    today is the run day; thresholds overrides entries of THRESHOLDS. Notes are for the agent
    (what to look for next), not for the report.
    """
    kind = (fields.get("issuer_type") or {}).get("value")
    if resolve.is_government(fields):
        return (_section(False, kind, _stated(_empty_parsed()["this_issue"]),
                         _earlier(_empty_parsed()["earlier_issues"]), []),
                ["Issue purpose: the Issuer is Government, so credit analysis does not apply; "
                 "any \"issue_purpose\" the facts file gives is not used."], [])
    parsed = check_issue_purpose(given, today)
    notes = [_ASK] if parsed is None else _notes(parsed, kind)
    parsed = parsed or _empty_parsed()
    rules = dict(THRESHOLDS, **(thresholds or {}))
    checks = [_purpose_missing(parsed["this_issue"], kind),
              _growth_not_seen(parsed, kind, rules),
              _refinancing_pattern(parsed, rules),
              _vague_purpose(parsed, rules),
              _negative_cash_flow(parsed, kind, rules)]
    old_data, warnings = _age(parsed, today)
    return (_section(True, kind, _stated(parsed["this_issue"]), _earlier(parsed["earlier_issues"]),
                     checks, old_data), notes, warnings)


def _age(parsed, today):
    """Return (old_data, warnings). rules.md rule 8: old_data is true, with a warning for the
    Reader, when the newest figure the checks use is older than 12 months (clock.is_old)."""
    days = [one["period_end"] for items in parsed["figures"].values() for one in items]
    if days and clock.is_old(max(days), today):
        return True, ["The newest capex, debt or cash flow figure used for the issue purpose "
                      "check is dated {}, which is older than 12 months. It may be out of date: "
                      "check the Issuer's latest filing.".format(max(days))]
    return False, []


def _notes(parsed, kind):
    notes = []
    if parsed["this_issue"]["state"] == "not_checked":
        notes.append("Issue purpose: the Bond's offer document was not read. Pass this_issue "
                     "(see the earlier ask) from BSE or NSE, public pages only.")
    if parsed["earlier_issues"]["state"] == "not_checked":
        notes.append("Issue purpose: the Issuer's earlier issues were not given. Pass "
                     "earlier_issues with their issue_date and objects, or not_found with the "
                     "page you checked.")
    # A lender's capex and cash flow checks do not apply, so no figures are asked for.
    needed = [] if kind in LENDERS else [name for name in _FIGURE_NAMES
                                         if not parsed["figures"].get(name)]
    if needed:
        notes.append("Issue purpose: no figures were given for {}. Pass each under "
                     "issue_purpose.figures for the periods before and after the issue, as "
                     "stated, never estimated.".format(", ".join(needed)))
    return notes


# The Reader name of each Purpose check and of each state a check can be in (the report and the
# Risk score breakdown show them).
CHECK_TITLES = {
    "purpose_missing": "Stated purpose present",
    "growth_not_seen": "Growth purpose against capex and debt",
    "refinancing_pattern": "Refinancing pattern",
    "vague_purpose": "Share with no specific use",
    "issues_with_negative_cash_flow": "Issues while operations use cash"}
CHECK_STATE_NAMES = {"flagged": "Flagged", "not_flagged": "Not flagged",
                     "cannot_verify": "Cannot verify", "not_applicable": "Not applicable"}

WHY = {
    "purpose_missing": "The objects of the issue say what the money raised is meant for; "
                       "without them the stated use of the money cannot be compared with "
                       "anything.",
    "growth_not_seen": "An issue whose stated purpose is growth or capital expenditure can be "
                       "compared with the Issuer's capital expenditure and debt before and "
                       "after the issue.",
    "refinancing_pattern": "Issues that mostly repay earlier borrowing show that new "
                           "borrowing is largely used to pay off old borrowing.",
    "vague_purpose": "General corporate purposes name no specific use of the money, so a "
                     "large share of the issue has no stated use to compare.",
    "issues_with_negative_cash_flow": "Frequent issues while the Issuer's operations bring in "
                                      "less cash than they use show how often it borrows "
                                      "while its operations do not fund themselves.",
}


def _check(name, state, fact, evidence=(), reason=None):
    return {"id": name, "state": state, "fact": fact, "why": WHY[name],
            "evidence": list(evidence), "reason": reason}


def _cannot_verify(name, reason):
    return _check(name, "cannot_verify", "There is not enough data to judge this check.",
                  reason=reason)


# --- checking what the agent gave -----------------------------------------------------------

_STATUSES = ("agent_found", "not_found", "not_checked")
_TOP_KEYS = ("this_issue", "earlier_issues", "figures")
_ISSUE_KEYS = ("status", "source_url", "fetched_at", "issue_date", "issue_size", "objects")
_SOURCE_KEYS = ("status", "source_url", "fetched_at")
_EARLIER_KEYS = _SOURCE_KEYS + ("issues",)
_FIGURE_NAMES = ("capex", "debt", "operating_cash_flow")
_FIGURE_FIELD_KEYS = ("status", "value", "source_url", "fetched_at", "quote", "period_end",
                      "unit_quote")
MAX_OBJECTS = 30
MAX_ISSUES = 30
MAX_FIGURES = 40


def _error(message):
    raise facts.FactsError(message)


def _keys(raw, allowed, where):
    if not isinstance(raw, dict):
        _error("{} must be an object.".format(where))
    for key in raw:
        if key not in allowed:
            _error("{} has {!r}. Allowed: {}.".format(where, key, ", ".join(allowed)))


def _date(raw, key, where, run_day):
    day = raw.get(key)
    if not clock.is_date(day):
        _error("{}.{} {!r} is not a date. Give YYYY-MM-DD.".format(where, key, day))
    if day > clock.last_day(run_day):
        _error("{}.{} {} is {}. Give the real date.".format(where, key, day,
                                                            clock.after_words(run_day)))
    return day


# Where the objects of an issue may be read. A depository's page only repeats them, so a blank
# there never shows that the offer document states none (not_found needs facts.DOCUMENTS).
ISSUE_HOSTS = facts.DOCUMENTS + facts.REGISTRIES


def _document(url):
    """How a sentence names what states the objects: the offer document or a depository's record."""
    name = facts.registry_name(url)
    return "The offer document" if name is None else "{}'s record of the Bond".format(name)


def _source(raw, where, status, run_day):
    """Check the page an offer document or a search was read on (it has no value or quote of
    its own): on the agencies, the exchanges, SEBI or, for what was found, a depository."""
    facts.check_source("source", where, status, raw.get("source_url"), raw.get("fetched_at"),
                       {"agent_found": facts.site(where, ISSUE_HOSTS),
                        "not_found": facts.site(where, facts.DOCUMENTS)}, run_day)
    return raw.get("source_url"), raw.get("fetched_at")


def _money(value, quote, source, where, percent_ok, run_day, full_rupees=False):
    """Check a money figure (or a percentage when percent_ok) stated in its quote: one plain
    figure with a unit, in the words of the source, or when full_rupees an amount stated in
    rupees (figures.rupees_in_crore). Return it in crore, or None for a percentage."""
    field = {"status": "agent_found", "value": value, "quote": quote,
             "source_url": source[0], "fetched_at": source[1]}
    figures.check_figure("money", field, where, run_day, needs_unit=True)
    amount = figures.amount_in_crore(value)
    if amount is None and full_rupees:
        amount = figures.rupees_in_crore(value, quote)
    if not ((percent_ok and figures.is_percentage(value)) or amount is not None):
        hint = (" An amount in full rupees (INR 65,00,00,000) is read only when it is one crore "
                "or more and the quote names no unit (lakh, crore, '000): quote just the words "
                "that state the amount.") if full_rupees else ""
        _error("{}: the value {!r} must be {}a money figure with a unit such as Cr, lakh, "
               "million or billion, as the source states it.{}".format(
                   where, value, "a percentage or " if percent_ok else "", hint))
    return amount


def _check_object(raw, where, source, run_day):
    _keys(raw, ("quote", "share"), where)
    quote = raw.get("quote")
    if not (isinstance(quote, str) and quote.strip()):
        _error("{}.quote must be the exact words of one object of the issue.".format(where))
    if len(quote) > bundle.MAX_QUOTE:
        _error("{}.quote is longer than {} characters: quote the one object item.".format(
            where, bundle.MAX_QUOTE))
    if bundle.is_shortened(quote):
        _error("{}.quote {}.".format(where, bundle.SHORTENED))
    message = screen.screen_message(where, "quote", quote)
    if message:
        _error(message)
    share = raw.get("share")
    if share is not None:
        _money(share, quote, source, where + ".share", percent_ok=True, run_day=run_day)
    return {"quote": quote, "share": share, "classes": classify(quote)}


def _check_issue(raw, where, run_day, earlier_issue=False):
    """One issue. Return {state, source_url, fetched_at, issue_date, issue_size, objects}."""
    _keys(raw, _ISSUE_KEYS, where)
    status = raw.get("status", "agent_found" if earlier_issue else None)
    if status not in (_STATUSES[:1] if earlier_issue else _STATUSES):
        _error("{}: status must be {}, got {!r}.".format(
            where, "agent_found" if earlier_issue else ", ".join(_STATUSES), status))
    result = {"state": status, "source_url": None, "fetched_at": None, "issue_date": None,
              "issue_size": None, "size_amount": None, "objects": []}
    if status == "not_checked":
        extra = [key for key in raw if key != "status"]
        if extra:
            _error("{}: a not_checked part has nothing but its status, got {}.".format(
                where, ", ".join(extra)))
        _source(raw, where, status, run_day)
        return result
    result["source_url"], result["fetched_at"] = source = _source(raw, where, status, run_day)
    if status == "not_found":
        extra = [key for key in raw if key not in _SOURCE_KEYS]
        if extra:
            _error("{}: a not_found part has only a status and the source you read, got "
                   "{}.".format(where, ", ".join(extra)))
        return result
    problems = facts.Problems()
    result["issue_date"] = problems.attempt(_date, raw, "issue_date", where, run_day)
    if raw.get("issue_size") is not None:
        problems.attempt(_check_size, raw["issue_size"], result, source, where + ".issue_size",
                         run_day)
    objects = raw.get("objects")
    if not (isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS):
        problems.found.append("{}.objects must be a list of 1 to {} objects of the issue, each "
                              "{{quote, share}}.".format(where, MAX_OBJECTS))
    else:
        result["objects"] = problems.attempt(
            facts.each, enumerate(objects), lambda item: _check_object(
                item[1], "{}.objects[{}]".format(where, item[0]), source, run_day))
    problems.finish()
    return result


def _check_size(size, result, source, where, run_day):
    """Check an issue's issue_size and put it, and its amount in crore, into result."""
    _keys(size, ("value", "quote"), where)
    amount = _money(size.get("value"), size.get("quote"), source, where, percent_ok=False,
                    run_day=run_day, full_rupees=True)
    if amount <= 0:
        _error("{}: the value {!r} must be above zero.".format(where, size["value"]))
    result["issue_size"] = {"value": size["value"], "quote": size["quote"]}
    result["size_amount"] = amount


def _check_earlier(raw, where, run_day):
    _keys(raw, _EARLIER_KEYS, where)
    status = raw.get("status")
    if status not in _STATUSES:
        _error("{}: status must be one of {}, got {!r}.".format(where, ", ".join(_STATUSES),
                                                               status))
    result = {"state": status, "source_url": None, "fetched_at": None, "issues": []}
    if status == "not_checked":
        extra = [key for key in raw if key != "status"]
        if extra:
            _error("{}: a not_checked part has nothing but its status, got {}.".format(
                where, ", ".join(extra)))
        _source(raw, where, status, run_day)
        return result
    result["source_url"], result["fetched_at"] = _source(raw, where, status, run_day)
    issues = raw.get("issues", [])
    if status == "not_found":
        if issues:
            _error("{}: not_found means there are no earlier issues, so it has no "
                   "issues.".format(where))
        return result
    if not (isinstance(issues, list) and 1 <= len(issues) <= MAX_ISSUES):
        _error("{}.issues must be a list of 1 to {} earlier issues (give not_found with the "
               "page you checked if there are none).".format(where, MAX_ISSUES))
    result["issues"] = facts.each(enumerate(issues), lambda item: _check_issue(
        item[1], "{}.issues[{}]".format(where, item[0]), run_day, True))
    return result


def _check_figures(raw, where, run_day):
    _keys(raw, _FIGURE_NAMES, where)
    result = {}

    def check_name(one):
        name, items = one
        here = "{}.{}".format(where, name)
        if not (isinstance(items, list) and len(items) <= MAX_FIGURES):
            _error("{} must be a list of at most {} figures.".format(here, MAX_FIGURES))
        found = []

        def check_item(at_item):
            at, item = at_item
            spot = "{}[{}]".format(here, at)
            _keys(item, _FIGURE_FIELD_KEYS, spot)
            if item.get("status") != "agent_found":
                _error("{}: status must be agent_found (leave a figure out if you did not find "
                       "it), got {!r}.".format(spot, item.get("status")))
            day = _date(item, "period_end", spot, run_day)
            if any(old["period_end"] == day for old in found):
                _error("{}: there is already a figure for period_end {}. Give one figure for "
                       "each period_end.".format(spot, day))
            field = {key: value for key, value in item.items()
                     if key not in ("period_end", "unit_quote")}
            figures.check_figure(name, field, spot, run_day, needs_unit=True,
                                 heading=item.get("unit_quote", figures.NO_HEADING))
            amount = figures.amount_in_crore(item["value"], item.get("unit_quote"))
            if amount is None:
                _error("{}: the value {!r} must be a money figure with a unit such as Cr, lakh, "
                       "million or billion, as the source states it.".format(spot, item["value"]))
            found.append({"value": item["value"], "amount": amount, "period_end": day,
                          "unit_quote": item.get("unit_quote"),
                          "source_url": item["source_url"], "fetched_at": item["fetched_at"],
                          "quote": item["quote"]})

        facts.each(enumerate(items), check_item)
        result[name] = sorted(found, key=lambda one: one["period_end"])

    facts.each(raw.items(), check_name)
    return result


def check_issue_purpose(given, today):
    """Check the facts file's "issue_purpose". Return {this_issue, earlier_issues, figures} (a
    part the agent left out is a not_checked one), or None when the key is missing."""
    if "issue_purpose" not in (given or {}):
        return None
    raw = given["issue_purpose"]
    where = "The facts file issue_purpose"
    _keys(raw, _TOP_KEYS, where)
    this = raw.get("this_issue")
    earlier = raw.get("earlier_issues")
    unread = {"status": "not_checked"}
    problems = facts.Problems()
    parsed = {
        "this_issue": problems.attempt(_check_issue, unread if this is None else this,
                                       where + ".this_issue", today),
        "earlier_issues": problems.attempt(_check_earlier, unread if earlier is None else earlier,
                                           where + ".earlier_issues", today),
        "figures": problems.attempt(_check_figures, raw.get("figures", {}), where + ".figures",
                                    today),
    }
    problems.finish()
    return parsed


def _evidence(source_url, fetched_at, quote=None, **more):
    item = {"source_url": source_url, "fetched_at": fetched_at}
    if quote is not None:
        item["quote"] = quote
    item.update({key: value for key, value in more.items() if value is not None})
    return item


def _purpose_missing(this, kind):
    name = "purpose_missing"
    rule = decided(name, _STATE[this["state"]], kind, _union(this["objects"]))
    if rule.state == "cannot_verify":
        return _cannot_verify(name, rule.reason)
    if rule.state == "flagged":
        return _check(name, rule.state,
                      "The offer document does not state the purpose of the issue.",
                      [_evidence(this["source_url"], this["fetched_at"])])
    return _check(name, rule.state,
                  "{} states the purpose of the issue: {} object(s) listed."
                  .format(_document(this["source_url"]), len(this["objects"])),
                  [_evidence(this["source_url"], this["fetched_at"], item["quote"])
                   for item in this["objects"]])


def _not_applicable(name, reason):
    return _check(name, "not_applicable", "This check does not apply to this Issuer.",
                  reason=reason)


_LENDER_REASON = ("For a lender, lending is its business, so capex and cash flow from "
                  "operations are read differently.")
Decided = collections.namedtuple("Decided", "state reason because")


def decided(name, stated_state, kind, classes):
    """The state a check must have when the Stated purpose alone (its state, found, not_found or
    not_checked, and the classes of its objects) and the Issuer type decide it, or None when the
    figures and the earlier issues decide. A Decided(state, reason, because): reason is the
    Reader's line for cannot_verify or not_applicable, because ends a contract message. The one
    rule collect follows and validate checks."""
    if name == "purpose_missing":
        state = {"found": "not_flagged", "not_found": "flagged",
                 "not_checked": "cannot_verify"}[stated_state]
        reason = ("The offer document of the Bond was not read."
                  if stated_state == "not_checked" else None)
        return Decided(state, reason, "when the Stated purpose is " + stated_state)
    if name in ("growth_not_seen", "issues_with_negative_cash_flow"):
        if kind in LENDERS:
            return Decided("not_applicable", _LENDER_REASON, "for a lender")
        if kind is None:
            return Decided("cannot_verify", "Issuer type not known.",
                           "when the Issuer type is not known")
    if name == "growth_not_seen":
        if stated_state != "found":
            return Decided("cannot_verify",
                           "The offer document of the Bond was not read, so its objects are "
                           "not known." if stated_state == "not_checked"
                           else "The offer document states no objects of the issue.",
                           "when the objects are not known")
        if "growth_capex" not in classes:
            return Decided("not_applicable", "No object of the issue is growth or capex.",
                           "when no object is growth or capex")
    return None


def _gate(name, this, kind):
    """The check when the Stated purpose and the Issuer type decide it (decided), else None."""
    rule = decided(name, _STATE[this["state"]], kind, _union(this["objects"]))
    if rule is None:
        return None
    if rule.state == "not_applicable":
        return _not_applicable(name, rule.reason)
    return _cannot_verify(name, rule.reason)


def _at(items, period_end):
    return next((one for one in items if one["period_end"] == period_end), None)


def _figure_evidence(figure):
    return _evidence(figure["source_url"], figure["fetched_at"], figure["quote"],
                     value=figure["value"], unit_quote=figure["unit_quote"],
                     period_end=figure["period_end"])


def _shown(figure):
    """A figure as a sentence names it (figures.as_shown)."""
    return figures.as_shown(figure["value"], figure["unit_quote"])


def _growth_not_seen(parsed, kind, rules):
    name = "growth_not_seen"
    this = parsed["this_issue"]
    gated = _gate(name, this, kind)
    if gated:
        return gated
    items = [item for item in this["objects"] if "growth_capex" in item["classes"]]
    capex, debt = parsed["figures"].get("capex", []), parsed["figures"].get("debt", [])
    size = this["issue_size"]
    both = sorted(one["period_end"] for one in capex if _at(debt, one["period_end"]))
    day = this["issue_date"]
    before = [period for period in both if period < day]
    after_from = clock.add_months(day, rules["after_min_months"]).isoformat()
    after = [period for period in both if period >= after_from]
    lacking = []
    if size is None:
        lacking.append("the issue size")
    if not before:
        lacking.append("a capex and debt figure for a period before the issue")
    if not after:
        lacking.append("a capex and debt figure for a period ending at least {} months after "
                       "the issue".format(rules["after_min_months"]))
    if not lacking and datetime.date.fromisoformat(after[0]) > clock.add_months(
            before[-1], rules["coarse_gap_months"]):
        lacking.append("figures for periods less than {} months apart".format(
            rules["coarse_gap_months"]))
    if lacking:
        return _cannot_verify(name, "The financials are too coarse to judge: missing {}."
                              .format("; ".join(lacking)))
    first, last = before[-1], after[0]
    capex_before, capex_after = _at(capex, first), _at(capex, last)
    if capex_before["amount"] <= 0:
        return _cannot_verify(name, "The financials are too coarse to judge: capex for the "
                                    "period before the issue is zero or negative, so a rise "
                                    "cannot be judged.")
    debt_before, debt_after = _at(debt, first), _at(debt, last)
    quote = items[0]["quote"]
    evidence = [_figure_evidence(one) for one in (capex_before, capex_after, debt_before,
                                                  debt_after)]
    evidence.append(_evidence(this["source_url"], this["fetched_at"], quote, issue_date=day))
    stated = ("Capex was {} for the period ending {} and {} for the period ending {}; debt "
              "was {} and {}.".format(_shown(capex_before), first, _shown(capex_after), last,
                                      _shown(debt_before), _shown(debt_after)))
    head = ("{} dated {} states growth or capital expenditure as an object of "
            "an issue of {}. ".format(_document(this["source_url"]), day, size["value"]))
    rose = capex_after["amount"] > capex_before["amount"] * (1 + rules["capex_rise"])
    other_debt_fell = (debt_after["amount"] - debt_before["amount"]
                       <= this["size_amount"] * (1 - rules["old_debt_repaid_share"]))
    if rose:
        return _check(name, "not_flagged", head + stated + " Capex rose from {} to {} after "
                      "the issue, as a growth or capex purpose would show; this check does not "
                      "trace where the money went.".format(_shown(capex_before),
                                                           _shown(capex_after)), evidence)
    if other_debt_fell:
        return _check(name, "flagged", head + stated + " The stated purpose and the capex and "
                      "debt figures do not match: capex did not rise while other debt fell.",
                      evidence)
    return _check(name, "not_flagged", head + stated + " Capex did not rise, but other debt "
                  "did not fall by much either, so the pattern of flat capex with falling other "
                  "debt is not seen; this check does not trace where the money went.", evidence)


def _known_issues(parsed):
    """This issue (when its objects were found) and the earlier issues, oldest first."""
    this = parsed["this_issue"]
    found = [this] if this["state"] == "agent_found" else []
    # An earlier issue with the date and document of this issue is this issue listed again.
    found += [one for one in parsed["earlier_issues"]["issues"]
              if not (found and (one["issue_date"], one["source_url"])
                      == (this["issue_date"], this["source_url"]))]
    return sorted(found, key=lambda one: one["issue_date"])


def _issues(count):
    return "{} issue{}".format(count, "" if count == 1 else "s")


def _refinancing_pattern(parsed, rules):
    name = "refinancing_pattern"
    if parsed["earlier_issues"]["state"] == "not_checked":
        return _cannot_verify(name, "The Issuer's earlier issues were not checked.")
    known = _known_issues(parsed)
    unclassified = [one["issue_date"] for one in known
                    if not any(item["classes"] for item in one["objects"])]
    if unclassified:
        return _cannot_verify(name, "No known class could be read from the objects of the "
                                    "issue dated {}.".format(", ".join(unclassified)))
    span_ok = bool(known) and datetime.date.fromisoformat(
        known[-1]["issue_date"]) >= clock.add_months(known[0]["issue_date"],
                                                     12 * rules["pattern_years"])
    if len(known) < rules["min_issues"] or not span_ok:
        return _check(name, "not_flagged", "Only {} found over this period, too few to show a "
                      "pattern.".format(_issues(len(known))))
    repaying = []
    for one in known:
        item = next((item for item in one["objects"] if "refinancing" in item["classes"]), None)
        if item:
            repaying.append(_evidence(one["source_url"], one["fetched_at"], item["quote"],
                                      issue_date=one["issue_date"]))
    fact = ("Refinancing (repaying existing borrowings) is among the stated objects of {} of {} "
            "issues between {} and {}.".format(
                len(repaying), len(known), known[0]["issue_date"], known[-1]["issue_date"]))
    if len(repaying) / len(known) > rules["refinancing_share"]:
        return _check(name, "flagged", fact, repaying)
    return _check(name, "not_flagged", fact + " The pattern of refinancing in most issues is "
                  "not seen.", repaying)


def _percent_of_issue(item, size_amount):
    """The share an object states as per cent of the issue: a number, or None when it states no
    share, or a reason text when a money share cannot be compared (no issue size)."""
    share = item["share"]
    if share is None:
        return None
    if figures.is_percentage(share):
        return float(re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", share).group().replace(",", ""))
    if not size_amount:
        return "issue size"
    return figures.amount_in_crore(share) / size_amount * 100


def _vague_purpose(parsed, rules):
    name = "vague_purpose"
    this = parsed["this_issue"]
    if this["state"] != "agent_found":
        return _cannot_verify(name, "The objects of the issue are not known ({}).".format(
            "the offer document was not read" if this["state"] == "not_checked"
            else "the offer document states none"))
    items = [item for item in this["objects"] if "general_corporate" in item["classes"]]
    if not items:
        return _check(name, "not_flagged", "The objects of the issue do not include general "
                      "corporate purposes.")
    evidence = [_evidence(this["source_url"], this["fetched_at"], item["quote"],
                          issue_date=this["issue_date"]) for item in items]
    limit = rules["vague_share"] * 100
    lone = (len(this["objects"]) == 1 and items[0]["classes"] == ["general_corporate"]
            and items[0]["share"] is None)
    if lone:
        return _check(name, "flagged", "General corporate purposes are the only object of the "
                      "issue. {} states no specific use of the money.".format(
                          _document(this["source_url"])), evidence)
    shares = [_percent_of_issue(item, this["size_amount"]) for item in items]
    if any(share is None for share in shares):
        return _cannot_verify(name, "{} states no share of the issue for general corporate "
                                    "purposes.".format(_document(this["source_url"])))
    if "issue size" in shares:
        return _cannot_verify(name, "The share is stated as an amount and the issue size is "
                                    "not known.")
    pure = sum(share for item, share in zip(items, shares)
               if item["classes"] == ["general_corporate"])
    upper = sum(shares)
    stated = ", ".join(item["share"] for item in items)
    fact = ("{} states general corporate purposes as an object, with the "
            "share of the issue stated as {}.".format(_document(this["source_url"]), stated))
    if pure > limit:
        return _check(name, "flagged", fact + " This is a large share of the issue.", evidence)
    if upper <= limit:
        return _check(name, "not_flagged", fact + " A large share of the issue for general "
                      "corporate purposes is not seen.", evidence)
    return _cannot_verify(name, "A stated share covers general corporate purposes together "
                                "with other uses, so the share for general corporate purposes "
                                "alone is not known.")


def _distinct_periods(items):
    """Figures less than 9 months apart are one period (a year-to-date figure and the full year);
    the latest of each group is kept."""
    kept, anchor = [], None
    for one in sorted(items, key=lambda one: one["period_end"]):
        if anchor and one["period_end"] < clock.add_months(anchor, 9).isoformat():
            kept[-1] = one
        else:
            kept.append(one)
            anchor = one["period_end"]
    return kept


def _negative_cash_flow(parsed, kind, rules):
    name = "issues_with_negative_cash_flow"
    gated = _gate(name, parsed["this_issue"], kind)
    if gated:
        return gated
    if parsed["earlier_issues"]["state"] == "not_checked":
        return _cannot_verify(name, "The Issuer's earlier issues were not checked.")
    recent = _known_issues(parsed)[-rules["frequent_issues"]:]
    if len(recent) < rules["frequent_issues"]:
        return _check(name, "not_flagged", "Only {} found, fewer than {}, so frequent issues "
                      "are not seen.".format(_issues(len(recent)), rules["frequent_issues"]))
    first, last = recent[0]["issue_date"], recent[-1]["issue_date"]
    if datetime.date.fromisoformat(last) > clock.add_months(first, rules["frequent_window_months"]):
        return _check(name, "not_flagged", "The {} most recent issues, made between {} and {}, "
                      "are not frequent: they are more than {} months apart.".format(
                          len(recent), first, last, rules["frequent_window_months"]))
    start = clock.add_months(first, rules["after_min_months"]).isoformat()
    end = clock.add_months(last, 12).isoformat()
    flows = [one for one in parsed["figures"].get("operating_cash_flow", [])
             if start <= one["period_end"] <= end]
    flows = _distinct_periods(flows)
    if len(flows) < 2:
        return _cannot_verify(name, "Fewer than two figures for cash flow from operations were "
                                    "given for periods ending from {} to {}.".format(start, end))
    fact = ("{} issues were made between {} and {}. Cash flow from operations for the periods "
            "ending {} was {}".format(
                len(recent), first, last, ", ".join(one["period_end"] for one in flows),
                ", ".join(_shown(one) for one in flows)))
    evidence = [_figure_evidence(one) for one in flows]
    if all(one["amount"] < 0 for one in flows):
        return _check(name, "flagged", fact + ", negative in each.", evidence)
    return _check(name, "not_flagged", fact + ", not negative in each, so this pattern is not "
                  "seen.", evidence)


# --- the bundle contract of this section: "issue_purpose" --------------------------------------

SECTION_KEYS = {"applies", "issuer_type", "stated", "earlier_issues", "checks", "old_data"}
CHECK_KEYS = {"id", "state", "fact", "why", "evidence", "reason"}
CHECK_STATES = ("flagged", "not_flagged", "cannot_verify", "not_applicable")
STATED_KEYS = {"state", "source_url", "fetched_at", "issue_date", "issue_size", "objects",
               "classes"}
EARLIER_SECTION_KEYS = {"state", "source_url", "fetched_at", "issues"}
ISSUE_SECTION_KEYS = {"issue_date", "source_url", "fetched_at", "objects", "classes"}
EVIDENCE_KEYS = {"source_url", "fetched_at", "quote", "value", "unit_quote", "period_end",
                 "issue_date"}
PART_STATES = ("found", "not_found", "not_checked")


def _states_agree(section, fail):
    """The check states must follow from the section they sit in (decided, as collect does)."""
    stated, kind = section["stated"], section["issuer_type"]
    states = {one["id"]: one["state"] for one in section["checks"]}
    for name in ("purpose_missing", "growth_not_seen", "issues_with_negative_cash_flow"):
        rule = decided(name, stated["state"], kind, stated["classes"])
        if rule is not None and states[name] != rule.state:
            fail(".checks", "{} must be {} {}".format(name, rule.state, rule.because))
        if rule is None and states[name] == "not_applicable":
            if name == "growth_not_seen":
                fail(".checks", "growth_not_seen cannot be not_applicable with a growth or "
                     "capex object")
            if name == "issues_with_negative_cash_flow":
                fail(".checks", "{} does not apply only to a lender".format(name))
    if "general_corporate" not in stated["classes"] and states["vague_purpose"] == "flagged":
        fail(".checks", "vague_purpose cannot be flagged with no general corporate purposes "
             "object")


# How a Purpose check stands as a part: judged, or not.
_CHECK_PARTS = {"flagged": "stated", "not_flagged": "stated", "cannot_verify": "unread",
                "not_applicable": "not_applicable"}


def parts(section):
    """The issue-purpose parts (analyze/part.py): the Stated purpose (a fact), the earlier
    issues (backing: read for the checks; the source of each earlier issue too) and one check
    part for each Purpose check (its evidence as sources). When the checks do not apply to the
    Issuer, the Stated purpose and the earlier issues do not apply either."""
    applies = section["applies"]
    stated, old = section["stated"], section["earlier_issues"]

    def state(one):
        return part.of_state(one["state"]) if applies else "not_applicable"

    sources = part.page_sources(old)
    for one in old["issues"]:
        sources += part.page_sources(one)
    found = [part.Part("stated", "Stated purpose", state(stated), part.page_sources(stated)),
             part.Part("earlier_issues", "Earlier issues", state(old), part.unique(sources),
                       "backing")]
    return found + [part.Part(check["id"], part.reader_name(CHECK_TITLES, check["id"]),
                              _CHECK_PARTS[check["state"]],
                              part.unique(part.link_sources(check["evidence"])), "check")
                    for check in section["checks"]]


def validate(section):
    """Check the bundle's "issue_purpose": the Stated purpose (its objects and classes), the
    earlier issues and five checks in order. A flagged check has a fact, why and evidence with a
    source link; a cannot_verify or not_applicable one says why in reason. A Government section
    has no checks. Raise bundle.ContractError naming the fault."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: issue_purpose{} {}".format(where, reason))

    def is_text(value):
        return isinstance(value, str) and bool(value.strip())

    def objects_ok(objects, where):
        if not (isinstance(objects, list) and all(isinstance(item, dict) for item in objects)):
            fail(where, "must be a list of objects of the issue")
        for item in objects:
            if not (set(item) == {"quote", "share", "classes"} and is_text(item["quote"])
                    and (item["share"] is None or is_text(item["share"]))
                    and isinstance(item["classes"], list)
                    and all(name in CLASSES for name in item["classes"])):
                fail(where, "need a quote, a share (text or null) and classes from {}".format(
                    ", ".join(CLASSES)))
            if item["classes"] != classify(item["quote"]):
                fail(where, "classes must be those of the words of the quote, in order")
        return _union(objects)

    def source_ok(item, where):
        if not (bundle.valid_url(item["source_url"])
                and bundle.parse_date(item["fetched_at"]) is not None):
            fail(where, "needs a valid source_url and fetched_at")
        found = item.get("state", "found") == "found"  # an earlier issue is always found
        if not facts.on_sites(item["source_url"], ISSUE_HOSTS if found else facts.DOCUMENTS):
            fail(where, "source_url must be a page of BSE, NSE, SEBI or a rating agency, or for "
                 "what was found, of NSDL")
        if facts.registry_name(item["source_url"]) and (item.get("issue_size") or any(
                one["share"] for one in item.get("objects", ()))):
            fail(where, "has no issue_size or share when read on NSDL")

    if not (isinstance(section, dict) and set(section) == SECTION_KEYS):
        fail("", "must have exactly {}".format(", ".join(sorted(SECTION_KEYS))))
    if not isinstance(section["applies"], bool):
        fail(".applies", "must be true or false")
    if not isinstance(section["old_data"], bool):
        fail(".old_data", "must be true or false")
    if section["old_data"] and not section["applies"]:
        fail(".old_data", "must be false when the section does not apply")
    if section["issuer_type"] is not None and not isinstance(section["issuer_type"], str):
        fail(".issuer_type", "must be text or null")
    stated, old = section["stated"], section["earlier_issues"]
    if not (isinstance(stated, dict) and set(stated) == STATED_KEYS):
        fail(".stated", "must have exactly {}".format(", ".join(sorted(STATED_KEYS))))
    if stated["state"] not in PART_STATES:
        fail(".stated.state", "must be found, not_found or not_checked")
    union = objects_ok(stated["objects"], ".stated.objects")
    if stated["state"] == "not_checked":
        if (stated["source_url"] is not None or stated["fetched_at"] is not None
                or stated["issue_date"] is not None or stated["issue_size"] is not None
                or stated["objects"]):
            fail(".stated", "has nothing in it when not checked")
    else:
        source_ok(stated, ".stated")
    if stated["state"] == "found":
        if not clock.is_date(stated["issue_date"]):
            fail(".stated.issue_date", "must be a date YYYY-MM-DD")
        if not stated["objects"]:
            fail(".stated.objects", "must not be empty for a found Stated purpose")
        size = stated["issue_size"]
        if size is not None and not (isinstance(size, dict) and set(size) == {"value", "quote"}
                                     and is_text(size["value"]) and is_text(size["quote"])):
            fail(".stated.issue_size", "must be {value, quote} or null")
    elif stated["objects"] or stated["issue_date"] is not None or stated["issue_size"] is not None:
        fail(".stated", "has objects, a date or a size only when found")
    if stated["classes"] != union:
        fail(".stated.classes", "must be the classes of the objects, in order")
    if not (isinstance(old, dict) and set(old) == EARLIER_SECTION_KEYS):
        fail(".earlier_issues", "must have exactly {}".format(", ".join(sorted(
            EARLIER_SECTION_KEYS))))
    if old["state"] not in PART_STATES:
        fail(".earlier_issues.state", "must be found, not_found or not_checked")
    if old["state"] == "not_checked":
        if old["source_url"] is not None or old["fetched_at"] is not None or old["issues"]:
            fail(".earlier_issues", "has nothing in it when not checked")
    else:
        source_ok(old, ".earlier_issues")
    if not isinstance(old["issues"], list) or bool(old["issues"]) != (old["state"] == "found"):
        fail(".earlier_issues.issues", "must be a list, not empty exactly when found")
    for at, one in enumerate(old["issues"]):
        where = ".earlier_issues.issues[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == ISSUE_SECTION_KEYS):
            fail(where, "must have exactly {}".format(", ".join(sorted(ISSUE_SECTION_KEYS))))
        source_ok(one, where)
        if not clock.is_date(one["issue_date"]):
            fail(where + ".issue_date", "must be a date YYYY-MM-DD")
        if not one["objects"] or one["classes"] != objects_ok(one["objects"], where + ".objects"):
            fail(where, "needs objects and the classes of those objects, in order")
    checks = section["checks"]
    if not section["applies"]:
        if checks != []:
            fail(".checks", "is empty when the section does not apply")
        return
    if not (isinstance(checks, list) and len(checks) == len(CHECK_IDS)):
        fail(".checks", "must be a list of {} checks".format(len(CHECK_IDS)))
    for at, (name, one) in enumerate(zip(CHECK_IDS, checks)):
        where = ".checks[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == CHECK_KEYS and one["id"] == name):
            fail(where, "must have exactly {} and be {}".format(
                ", ".join(sorted(CHECK_KEYS)), name))
        if one["state"] not in CHECK_STATES:
            fail(where + ".state", "must be one of {}".format(", ".join(CHECK_STATES)))
        for key in ("fact", "why"):
            if not is_text(one[key]):
                fail("{}.{}".format(where, key), "must be text that is not empty")
        if not (isinstance(one["evidence"], list)
                and all(isinstance(link, dict) for link in one["evidence"])):
            fail(where + ".evidence", "must be a list of links")
        for link in one["evidence"]:
            if not (set(link) <= EVIDENCE_KEYS and bundle.valid_url(link.get("source_url"))
                    and facts.on_sites(link["source_url"], ISSUE_HOSTS)
                    and bundle.parse_date(link.get("fetched_at")) is not None
                    and all(is_text(link[key]) for key in link
                            if key not in ("source_url", "fetched_at"))):
                fail(where + ".evidence", "links need a valid source_url and fetched_at, and "
                     "text that is not empty for any other part")
            if "unit_quote" in link and not (
                    figures.heading_ok(link["unit_quote"]) and "value" in link and "quote" in link
                    and figures.heading_fits(link["value"], link["quote"])):
                fail(where + ".evidence", "unit_quote must be the words of a table's heading "
                     "that state the unit of a figure that has none of its own")
        if one["state"] == "flagged" and not one["evidence"]:
            fail(where, "flagged needs at least one evidence link")
        if one["state"] in ("cannot_verify", "not_applicable") and not is_text(one["reason"]):
            fail(where + ".reason", "must say why for {}".format(one["state"]))
        if one["reason"] is not None and not isinstance(one["reason"], str):
            fail(where + ".reason", "must be text or null")
    _states_agree(section, fail)
