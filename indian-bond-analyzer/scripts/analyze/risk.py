"""Risk band and Risk score, and Data coverage: how many sections of the report have usable data.

The Risk score is concern points: the higher, the more concern, 0 to 100. The Issuer drives it
(the Rating, a negative outlook or watch, the warnings the agencies state in the current
rationales (analyze/stated_warnings.py), the default history, the Issuer's exchange and regulator
filings (analyze/issuer_filings.py; a category also stated by an agency counts once, under the
stated warnings), the group signals (analyze/group.py: other companies of the group with a
quoted relation; their Ratings never enter the Rating lines), the News signals
(analyze/news.py: words of a headline, never a judgement of the news; an event already counted
as a filing or in the default history counts once, there),
Trust signals, the issue-purpose checks); the Bond adjusts it (security, listing). Financials,
News items without a signal and payment status give no points: the report does not judge
financial levels, never judges news, and payment status is free text; they count only for Data
coverage. Every point is in the breakdown, which always adds up to
the score. The weights are the first guess in RUBRIC (finalised after the first eval run).

The Rating is read only through analyze/rating_reader.py; no scale position leaves this module.
No band or reason ever advises: they are fixed templates. Reasons are Reader sentences: a Trust
signal or Purpose check is named by the title its module gives it (signals.TITLES,
purpose.CHECK_TITLES) and a state by plain words, never by a raw id.
"""

import bundle
from analyze import (agencies, group, issuer_filings, news, outlook, part, purpose,
                     rating_reader, resolve, signals, stated_warnings)

RUBRIC = {
    # long-term Rating bands, best first: (lowest symbol still in the band, points)
    "rating_bands": (("AAA", 0), ("AA-", 5), ("A-", 12), ("BBB-", 22), ("BB-", 35),
                     ("B-", 45), ("C", 55)),
    "rating_d_points": 70,
    "negative_outlook_points": 8, "negative_outlook_max": 24,
    # change 2 (user approved 2026-12-19): per distinct category any agency states
    "stated_warning_points": 6, "stated_warning_max": 18,
    "default_history_points": 30,
    # change 3 (user approved 2026-12-19): per distinct category of filing
    "issuer_filing_points": 6, "issuer_filing_max": 18,
    # change 4 (user approved 2026-12-19): per distinct kind of group signal, a default or
    # payment delay in the group counting more
    "group_default_points": 12, "group_signal_points": 6, "group_max": 18,
    # change 5 (user approved 2026-12-19): per distinct news signal
    "news_signal_points": 4, "news_signal_max": 12,
    "trust_signal_points": 6, "trust_signal_max": 24,
    "purpose_flag_points": 4, "purpose_flag_max": 12,
    "unsecured_points": 5,
    "unlisted_points": 3,
    # (lowest score of the band, name), highest first
    "bands": ((60, "High"), (40, "Elevated"), (20, "Moderate"), (0, "Low")),
    "min_usable_sections": 3,
    "bond_facts_min_share": 0.5,
}
STATED = ("ok", "agent_found")
FACTORS = ("rating_level", "outlook_watch", "stated_warnings", "default_history", "issuer_filings",
           "group", "news_signals", "trust_signals", "issue_purpose", "security", "listing")
NEWS_SIGNALS_TITLE = "News signals"
# A news signal that names an event another factor already counts: (the categories of that
# factor that count it, the factor's label). It counts once, there (change 5).
_COUNTED_ELSEWHERE = {"regulatory_action": ("issuer_filings", ("regulatory_action",)),
                      "legal_or_lender_action": ("issuer_filings", ("insolvency",)),
                      "payment_trouble": ("default_history", ())}


def _stated(one, name):
    entry = one.get(name) if isinstance(one, dict) else None
    if isinstance(entry, dict) and entry.get("status") in STATED:
        return entry
    return None


def _long_term(agencies, rubric):
    """[(points, agency, rating text, source_url)] of every readable stated long-term Rating."""
    found = []
    for name, one in agencies.items():
        entry = _stated(one, "rating")
        if entry is None:
            continue
        instrument = _stated(one, "instrument")
        text = entry["value"]
        reading = rating_reader.read_agency(
            [(text, instrument["value"] if instrument else None)])[0]
        if rating_reader.is_plain_d(text):
            points = rubric["rating_d_points"]
        elif reading is not None and reading.term == "long":
            points = next((p for symbol, p in rubric["rating_bands"]
                           if rating_reader.at_least(reading, symbol)), rubric["rating_d_points"])
        else:
            continue
        found.append((points, name, text, entry["source_url"]))
    return found


GRADE_INVESTMENT, GRADE_BELOW, GRADE_DEFAULT = "investment", "below", "default"


def lowest_long_term(agencies_, rubric=RUBRIC):
    """The lowest readable stated long-term Rating, the one the risk factor "Rating" scores: a
    dict (agency, text, source_url, fetched_at, grade), or None when none is readable. The grade
    is "investment" (BBB- or higher), "below" or "default" (a plain D), from the same bands."""
    readable = _long_term(agencies_, rubric)
    if not readable:
        return None
    points, name, text, url = max(readable, key=lambda one: one[0])
    bands = dict(rubric["rating_bands"])
    if points >= rubric["rating_d_points"]:
        grade = GRADE_DEFAULT
    elif points <= bands["BBB-"]:
        grade = GRADE_INVESTMENT
    else:
        grade = GRADE_BELOW
    return {"agency": name, "text": text, "source_url": url,
            "fetched_at": _stated(agencies_[name], "rating")["fetched_at"], "grade": grade}


def _name(key):
    try:
        return agencies.display_name(key)
    except KeyError:
        return str(key)


def _factor(name, label, points, reason, evidence=()):
    unique = list(dict.fromkeys(evidence))
    return {"factor": name, "label": label, "points": points, "reason": reason,
            "evidence": unique}


def _rating_level(agencies_, rubric):
    readable = _long_term(agencies_, rubric)
    if not readable:
        return _factor("rating_level", "Rating", 0,
                       "No readable long-term Rating is stated, so the Rating is not scored."), None
    points, name, text, url = max(readable, key=lambda one: one[0])
    return _factor("rating_level", "Rating", points,
                   "The lowest stated long-term Rating is {} by {}.".format(text, _name(name)),
                   [url]), name


def _outlook_watch(agencies_, rubric):
    found, links, counted = [], [], 0
    # Only an agency whose current long-term Rating is readable counts: a short-term-only,
    # withdrawn or unreadable Rating adds no outlook points (review of change 1, 2026-12-19).
    rated = {name for _, name, _, _ in _long_term(agencies_, rubric)}
    for name, one in agencies_.items():
        if name not in rated:
            continue
        before = len(found)
        for kind in ("outlook", "watch"):
            entry = _stated(one, kind)
            if entry is not None and outlook.is_negative(entry["value"]):
                found.append("{} {} {}".format(_name(name), kind, entry["value"]))
                links.append(entry["source_url"])
        counted += len(found) > before  # an agency counts once, however many of its two fields
    if not counted:
        return _factor("outlook_watch", "Outlook and watch", 0,
                       "No negative outlook or watch is stated.")
    points = min(counted * rubric["negative_outlook_points"], rubric["negative_outlook_max"])
    return _factor("outlook_watch", "Outlook and watch", points,
                   "A negative outlook or watch is stated by {} agenc{} ({} points each, at most "
                   "{}): {}.".format(counted, "y" if counted == 1 else "ies",
                                     rubric["negative_outlook_points"],
                                     rubric["negative_outlook_max"], "; ".join(found)), links)


def _counted_warnings(section, agencies_, rubric):
    """({category: [agency names]} of the stated warnings the factor counts, [names of the
    agencies whose warnings it does not count])."""
    # Like the outlook: only an agency whose current long-term Rating is readable adds points;
    # an item of another agency is shown in the report but not counted, and the reason says so.
    rated = {name for _, name, _, _ in _long_term(agencies_, rubric)}
    by_category, skipped = {}, []
    for one in section["items"]:
        if one["agency"] in rated:
            by_category.setdefault(one["category"], []).append(_name(one["agency"]))
        else:
            skipped.append(_name(one["agency"]))
    return by_category, skipped


def _stated_warnings(section, agencies_, rubric):
    label = stated_warnings.TITLE
    if section["state"] == "not_checked":
        return _factor("stated_warnings", label, 0, "Not checked.")
    if section["state"] == "not_found":
        return _factor("stated_warnings", label, 0,
                       "Checked the current rationales: none of these warnings is stated.",
                       [one["source_url"] for one in section["checked"]])
    by_category, skipped = _counted_warnings(section, agencies_, rubric)
    links = [one["source_url"] for one in section["items"]]
    note = ""
    if skipped:
        note = (" {} warning(s) of {} are not counted: no readable long-term Rating is stated "
                "for {}.").format(
            len(skipped), ", ".join(dict.fromkeys(skipped)),
            "it" if len(set(skipped)) == 1 else "them")
    if not by_category:
        return _factor("stated_warnings", label, 0,
                       "No warning is counted.{}".format(note), links)
    named = ["{} ({})".format(part.reader_name(stated_warnings.CATEGORY_NAMES, category),
                              ", ".join(dict.fromkeys(names)))
             for category, names in by_category.items()]
    points = min(len(by_category) * rubric["stated_warning_points"],
                 rubric["stated_warning_max"])
    return _factor("stated_warnings", label, points,
                   "{} kind(s) of warning stated in the current rationales ({} points each "
                   "kind, at most {}): {}.{}".format(len(by_category),
                                                     rubric["stated_warning_points"],
                                                     rubric["stated_warning_max"],
                                                     "; ".join(named), note), links)


def _default_history(defaults_, rubric):
    group = defaults_["history"]
    if group["state"] == "found" and group["rows"]:
        links = [field["source_url"] for row in group["rows"] for field in row.values()
                 if isinstance(field, dict) and isinstance(field.get("source_url"), str)]
        return _factor("default_history", "Default history", rubric["default_history_points"],
                       "{} default or payment-delay record(s) found.".format(len(group["rows"])),
                       links)
    if group["state"] == "not_found":
        return _factor("default_history", "Default history", 0,
                       "Checked: none found.", [group["check"]["source_url"]])
    return _factor("default_history", "Default history", 0, "Not checked.")


def _issuer_filings(section, warned, rubric):
    """The filings factor. warned: the categories the stated warnings factor counts; a filing of
    one of them is counted there, once, and the reason says so."""
    label = issuer_filings.TITLE
    if section["state"] == "not_checked":
        return _factor("issuer_filings", label, 0, "Not checked.")
    if section["state"] == "not_found":
        return _factor("issuer_filings", label, 0,
                       "Checked the exchange and regulator filings: none of these filings was "
                       "found.", [section["checked"]["source_url"]])
    dates = {}
    for one in section["items"]:  # newest first
        dates.setdefault(one["category"], []).append(one["date"])
    counted = [category for category in dates if category not in warned]
    once = [category for category in dates if category in warned]
    note = ""
    if once:
        note = (" {} also stated by an agency in its current rationale, so counted once, under "
                "{}.").format(_and_names(once) + (" is" if len(once) == 1 else " are"),
                              stated_warnings.TITLE)
    links = [one["source_url"] for one in section["items"]]
    if not counted:
        return _factor("issuer_filings", label, 0, "No filing is counted.{}".format(note), links)
    named = ["{} ({})".format(part.reader_name(issuer_filings.CATEGORY_NAMES, category),
                              ", ".join(dict.fromkeys(dates[category])))
             for category in counted]
    points = min(len(counted) * rubric["issuer_filing_points"], rubric["issuer_filing_max"])
    return _factor("issuer_filings", label, points,
                   "{} kind(s) of filing on an exchange or by a regulator in the last 12 months "
                   "({} points each kind, at most {}): {}.{}".format(
                       len(counted), rubric["issuer_filing_points"],
                       rubric["issuer_filing_max"], "; ".join(named), note), links)


def _news_signals(section, filings, history_points, rubric):
    """The news signals factor. filings is the filings section; history_points the default
    history factor's points. A signal whose event another factor already counts (a regulator
    action or an insolvency filing, a recorded default or delay) gives 0 here, and the reason
    says it is counted once, there."""
    label = NEWS_SIGNALS_TITLE
    if section["state"] == "not_checked":
        return _factor("news_signals", label, 0, "Not checked.")
    if section["state"] == "not_found":
        return _factor("news_signals", label, 0, "No news was found, so no news signal is "
                       "counted.")
    seen = {}
    for group in section["groups"]:
        for one in group["items"]:
            if "signal" in one:
                seen.setdefault(one["signal"], []).append(one)
    if not seen:
        return _factor("news_signals", label, 0, "No headline shown carries a news signal.")
    filed = ({one["category"] for one in filings["items"]} if filings["state"] == "found"
             else set())
    elsewhere = {}
    for signal in seen:
        factor, categories = _COUNTED_ELSEWHERE.get(signal, (None, ()))
        if factor == "issuer_filings" and filed & set(categories):
            elsewhere[signal] = issuer_filings.TITLE
        elif factor == "default_history" and history_points > 0:
            elsewhere[signal] = "Default history"
    counted = [signal for signal in news.SIGNALS if signal in seen and signal not in elsewhere]
    note = "".join(" {} is also counted under {}, so counted once, there.".format(
        part.reader_name(news.SIGNAL_NAMES, signal), where)
        for signal, where in sorted(elsewhere.items(), key=lambda pair: news.SIGNALS.index(
            pair[0])))
    links = [one["url"] for items in seen.values() for one in items]
    if not counted:
        return _factor("news_signals", label, 0, "No news signal is counted.{}".format(note),
                       links)
    named = ["{} ({})".format(part.reader_name(news.SIGNAL_NAMES, signal), "; ".join(
        "{}, {}".format(one["outlet"], one["date"]) for one in seen[signal]))
        for signal in counted]
    points = min(len(counted) * rubric["news_signal_points"], rubric["news_signal_max"])
    return _factor("news_signals", label, points,
                   "{} kind(s) of news signal in the News headlines ({} points each kind, at "
                   "most {}; counted from the words of each headline, not a judgement of the "
                   "news): {}.{}".format(
                       len(counted), rubric["news_signal_points"], rubric["news_signal_max"],
                       "; ".join(named), note), links)


def _group(section, warned, filed, rubric):
    """The group factor (change 4, ADR 0007): each distinct kind of group signal the script
    computes (group.signals), 12 points for a default or payment delay in the group and 6 for
    each other kind, at most 18. The evidence is about other companies; group Ratings never
    enter the Rating or outlook lines, and the Issuer is never listed as its own group
    company. A stress warning about the Issuer itself whose category the stated warnings or the
    Issuer filings already count is counted once, there (review of change 4), and the reason
    says so."""
    label = group.TITLE
    if section["state"] == "not_checked":
        return _factor("group", label, 0, "Not checked.")
    if section["state"] == "not_found":
        return _factor("group", label, 0, "Checked: none was found with a quoted relation to "
                       "the Issuer.", [section["checked"]["source_url"]])
    found, once = [], {}
    for one in group.signals(section):
        where = (stated_warnings.TITLE if one["category"] in warned else issuer_filings.TITLE
                 if one["category"] in filed else None)
        if one["about_issuer"] and one["signal"] == "group_stated_stress" and where:
            once.setdefault(part.reader_name(group.CATEGORY_NAMES, one["category"]), where)
        else:
            found.append(one)
    note = "".join(" {} about the Issuer is also counted under {}, so counted once, there."
                   .format(name, where) for name, where in once.items())
    pages = [one["relation_source_url"] for one in section["entities"]]
    if once and not found:
        return _factor("group", label, 0, "No group signal is counted.{}".format(note), pages)
    if not found:
        return _factor("group", label, 0, "{} group compan{} listed; none carries a group "
                       "signal.".format(len(section["entities"]),
                                        "y" if len(section["entities"]) == 1 else "ies"), pages)
    kinds = [kind for kind in group.SIGNALS if any(one["signal"] == kind for one in found)]
    points = min(sum(rubric["group_default_points"] if kind == "group_default_or_delay"
                     else rubric["group_signal_points"] for kind in kinds), rubric["group_max"])
    named = []
    for kind in kinds:
        entries = []
        for one in found:
            if one["signal"] != kind:
                continue
            how = part.reader_name(group.RELATION_NAMES, one["relation"]).lower()
            if one["via"]:
                how += " through " + one["via"]
            entry = "{}, {}: {} ({}, {})".format(one["entity"], how, one["what"], one["date"],
                                                group.host(one["source_url"]))
            if one["about_issuer"]:
                entry += ", " + group.ABOUT_ISSUER[0].lower() + group.ABOUT_ISSUER[1:]
            entries.append(entry)
        named.append("{} ({})".format(part.reader_name(group.SIGNAL_NAMES, kind),
                                      "; ".join(entries)))
    by_entity = {one["entity"] for one in found}
    links = [one["source_url"] for one in found] + [
        one["relation_source_url"] for one in section["entities"] if one["name"] in by_entity]
    return _factor("group", label, points,
                   "{} kind(s) of group signal ({} points for a default or payment delay in the "
                   "group, {} for each other kind, at most {}; the evidence is about other "
                   "companies of the group, quoted from their own sources): {}.".format(
                       len(kinds), rubric["group_default_points"],
                       rubric["group_signal_points"], rubric["group_max"], "; ".join(named))
                   + note, links)


def _and_names(categories):
    names = [part.reader_name(issuer_filings.CATEGORY_NAMES, one) for one in categories]
    return names[0] if len(names) == 1 else "{} and {}".format(", ".join(names[:-1]), names[-1])


def _trust_signals(signals_, rubric):
    fired = [s for s in signals_ if s["state"] == "fired"]
    points = min(len(fired) * rubric["trust_signal_points"], rubric["trust_signal_max"])
    if not fired:
        return _factor("trust_signals", "Trust signals", 0, "No Trust signal fired.")
    return _factor("trust_signals", "Trust signals", points,
                   "{} Trust signal(s) fired: {}.".format(
                       len(fired), ", ".join(part.reader_name(signals.TITLES, s["id"])
                                             for s in fired)),
                   [link["source_url"] for s in fired for link in s["evidence"]])


def _issue_purpose(purpose_, rubric):
    checks = purpose_["checks"] if purpose_["applies"] else []
    flagged = [c for c in checks if c["state"] == "flagged"]
    unverified = sum(1 for c in checks if c["state"] == "cannot_verify")
    points = min(len(flagged) * rubric["purpose_flag_points"], rubric["purpose_flag_max"])
    reason = "{} issue-purpose check(s) flagged".format(len(flagged))
    if flagged:
        reason += ": " + ", ".join(part.reader_name(purpose.CHECK_TITLES, c["id"])
                                   for c in flagged)
    reason += "; {} could not be verified.".format(unverified)
    return _factor("issue_purpose", "Issue purpose", points, reason,
                   [link["source_url"] for c in flagged for link in c["evidence"]])


def _bond_fact(fields, name, label, bad, points):
    entry = _stated(fields, name)
    if entry is None:
        return _factor(name, label, 0, "The {} is not stated.".format(name))
    if entry["value"] == bad:
        return _factor(name, label, points, "The Bond is stated as {}.".format(bad),
                       [entry["source_url"]])
    return _factor(name, label, 0, "The Bond is stated as {}.".format(entry["value"]),
                   [entry["source_url"]])


def _breakdown(sections, fields, rubric):
    rating, _ = _rating_level(sections["ratings"], rubric)
    warnings = sections["stated_warnings"]
    warned = (set(_counted_warnings(warnings, sections["ratings"], rubric)[0])
              if warnings["state"] == "found" else set())
    history = _default_history(sections["defaults"], rubric)
    lines = [rating,
             _outlook_watch(sections["ratings"], rubric),
             _stated_warnings(warnings, sections["ratings"], rubric),
             history,
             _issuer_filings(sections["issuer_filings"], warned, rubric),
             _group(sections["group_entities"], warned,
                    {one["category"] for one in sections["issuer_filings"]["items"]}, rubric),
             _news_signals(sections["news"], sections["issuer_filings"], history["points"],
                           rubric),
             _trust_signals(sections["trust_signals"], rubric),
             _issue_purpose(sections["issue_purpose"], rubric),
             _bond_fact(fields, "security", "Security", "unsecured", rubric["unsecured_points"]),
             _bond_fact(fields, "listing", "Listing", "unlisted", rubric["unlisted_points"])]
    total = sum(line["points"] for line in lines)
    if total > 100:
        lines.append(_factor("cap", "Cap", 100 - total,
                             "The score is capped at 100."))
    return lines


def _band(score, rubric):
    return next(name for floor, name in rubric["bands"] if score >= floor)


# --- Data coverage -------------------------------------------------------------------------

COVERAGE = (("bond_facts", "Bond facts"), ("ratings", "Ratings"),
            ("defaults", "Defaults and servicing"), ("financials", "Financials"),
            ("issue_purpose", "Issue purpose"), ("news", "News"))
# The parts (sections.parts) each coverage line reads, and the parts it never counts: the Trust
# signals are checks on the other sections' data, not data of their own, and the warnings the
# agencies state are read from the Ratings' own rationales (change 2: coverage unchanged), and
# the Issuer's exchange and regulator filings do not change it either (change 3), nor do the
# group companies (change 4: they are other companies), nor the Issuer's earlier Bonds (ticket
# 22: other Bonds; a late or missed payment counts in the Default history), nor a Rating an exchange shows (it is not
# read from the agency's own page).
COVERAGE_PARTS = {"bond_facts": "fields", "ratings": "ratings", "defaults": "defaults",
                  "financials": "financials", "issue_purpose": "issue_purpose", "news": "news"}
NOT_COUNTED = ("trust_signals", "stated_warnings", "issuer_filings", "group_entities",
               "earlier_bonds", "exchange_ratings")
NO_RATING_REASON = "No readable long-term Rating is stated, so no score is given."
_BAD_BANDS = ("Insufficient data", "Not applicable")
BANDS = ("Low", "Moderate", "Elevated", "High") + _BAD_BANDS


# The plain words the coverage reasons use for a part's state.
_REASON_WORDS = {"stated": "found", "not_found": "not found", "unread": "not checked"}


def _facts(found):
    return [one for one in found if one.role == "fact"]


def _bond_facts(found, sections, rubric):
    facts = [one for one in _facts(found) if one.state != "not_applicable"]
    stated = sum(1 for one in facts if one.state == "stated")
    return (bool(facts) and stated >= rubric["bond_facts_min_share"] * len(facts),
            "{} of {} Bond facts are stated.".format(stated, len(facts)))


def _ratings_coverage(found, sections, rubric):
    count = sum(1 for one in _facts(found) if one.state == "stated")
    reason = "{} agency(ies) state a Rating.".format(count)
    if count and not _long_term(sections["ratings"], rubric):
        reason += " No long-term Rating could be read."
    return count > 0, reason


def _defaults_coverage(found, sections, rubric):
    history, payment = _facts(found)
    return (part.usable(history) or part.usable(payment),
            "Default history: {}; payment status: {}.".format(
                _REASON_WORDS[history.state], _REASON_WORDS[payment.state]))


def _financials_coverage(found, sections, rubric):
    figures = _facts(found)
    if all(one.state == "not_applicable" for one in figures):
        return False, "Financials do not apply to this Issuer."
    checked = sum(1 for one in figures if part.usable(one))
    return checked > 0, "{} of {} figures checked.".format(checked, len(figures))


def _issue_purpose_coverage(found, sections, rubric):
    (stated,) = _facts(found)
    if stated.state == "not_applicable":
        return False, "The issue-purpose checks do not apply to this Issuer."
    judged = sum(1 for one in found if one.role == "check" and one.state == "stated")
    return (part.usable(stated) or judged > 0,
            "Stated purpose: {}; {} check(s) judged.".format(_REASON_WORDS[stated.state],
                                                             judged))


def _news_coverage(found, sections, rubric):
    (one,) = _facts(found)
    return part.usable(one), "News: {}.".format(_REASON_WORDS[one.state])


def _coverage(found, sections, rubric):
    """Data coverage, from the parts of every section (sections.parts, analyze/part.py). A
    section with parts that no coverage line reads and that is not in NOT_COUNTED is refused,
    so a new section cannot be left out without a decision."""
    unknown = sorted(set(found) - set(COVERAGE_PARTS.values()) - set(NOT_COUNTED))
    if unknown:
        raise ValueError("Data coverage does not count the parts of {}: add them to "
                         "COVERAGE_PARTS or NOT_COUNTED".format(", ".join(unknown)))
    rules = {"bond_facts": _bond_facts, "ratings": _ratings_coverage,
             "defaults": _defaults_coverage, "financials": _financials_coverage,
             "issue_purpose": _issue_purpose_coverage, "news": _news_coverage}
    made = []
    for name, label in COVERAGE:
        usable, reason = rules[name](found[COVERAGE_PARTS[name]], sections, rubric)
        made.append({"id": name, "label": label, "usable": bool(usable), "reason": reason})
    return {"sections": made, "usable": sum(1 for one in made if one["usable"]),
            "total": len(made)}


def _result(band, score=None, breakdown=(), reason=None, applies=True):
    return {"applies": applies, "band": band, "score": score, "breakdown": list(breakdown),
            "reason": reason}


def collect(sections, fields, parts, rubric=None):
    """(data_coverage, risk) from the sections made so far (not changed), the Bond fields and
    the parts of both (sections.parts: the step gives them)."""
    rubric = rubric or RUBRIC
    coverage = _coverage(parts, sections, rubric)
    if resolve.is_government(fields):
        return coverage, _result("Not applicable", applies=False,
                                 reason="Credit analysis does not apply to a Government bond.")
    breakdown = _breakdown(sections, fields, rubric)
    if not _long_term(sections["ratings"], rubric):
        return coverage, _result("Insufficient data", reason=NO_RATING_REASON)
    if coverage["usable"] < rubric["min_usable_sections"]:
        return coverage, _result("Insufficient data", reason=(
            "Only {} of {} sections have usable data (at least {} are needed), so no score "
            "is given.".format(coverage["usable"], coverage["total"],
                               rubric["min_usable_sections"])))
    score = sum(line["points"] for line in breakdown)
    return coverage, _result(_band(score, rubric), score, breakdown)


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    coverage, result = collect(context.sections, context.fields, context.parts())
    return {"data_coverage": coverage, "risk": result}, [], []


# --- the bundle contract of this section: "data_coverage" and "risk" ------------------------

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def validate(data_coverage, risk, rubric=None):
    """Check the bundle's "data_coverage" and "risk". Raise bundle.ContractError naming the
    fault. rubric is the one the result was made with (default RUBRIC)."""
    rubric = rubric or RUBRIC

    def fail(where, reason):
        raise bundle.ContractError("Bundle: {} {}".format(where, reason))

    names = [name for name, _ in COVERAGE]
    if not (isinstance(data_coverage, dict)
            and set(data_coverage) == {"sections", "usable", "total"}):
        fail("data_coverage", "must have exactly sections, usable and total")
    one_list = data_coverage["sections"]
    if not (isinstance(one_list, list) and all(
            isinstance(one, dict) and set(one) == {"id", "label", "usable", "reason"}
            for one in one_list)):
        fail("data_coverage.sections", "must be a list of {id, label, usable, reason}")
    if [one["id"] for one in one_list] != names:
        fail("data_coverage.sections", "must be {} in this order".format(", ".join(names)))
    for one in one_list:
        if not isinstance(one["usable"], bool):
            fail("data_coverage.sections.{}.usable".format(one["id"]), "must be true or false")
        if not (_is_text(one["label"]) and _is_text(one["reason"])):
            fail("data_coverage.sections.{}".format(one["id"]), "needs a label and a reason")
    if data_coverage["total"] != len(names):
        fail("data_coverage.total", "must be {}".format(len(names)))
    if data_coverage["usable"] != sum(1 for one in one_list if one["usable"]):
        fail("data_coverage.usable", "must be the number of usable sections")

    if not (isinstance(risk, dict)
            and set(risk) == {"applies", "band", "score", "breakdown", "reason"}):
        fail("risk", "must have exactly applies, band, score, breakdown and reason")
    if not isinstance(risk["applies"], bool):
        fail("risk.applies", "must be true or false")
    band, score, breakdown = risk["band"], risk["score"], risk["breakdown"]
    if band not in BANDS:
        fail("risk.band", "must be one of {}".format(", ".join(BANDS)))
    if not isinstance(breakdown, list):
        fail("risk.breakdown", "must be a list")
    if band in _BAD_BANDS:
        if score is not None or breakdown:
            fail("risk", "{} has no score and no breakdown".format(band))
        if not _is_text(risk["reason"]):
            fail("risk.reason", "must say why there is no score")
        if risk["applies"] != (band == "Insufficient data"):
            fail("risk.applies", "does not match the band {}".format(band))
        return
    if not risk["applies"] or risk["reason"] is not None:
        fail("risk", "a scored result applies and has no reason")
    if not _is_int(score) or not 0 <= score <= 100:
        fail("risk.score", "must be a whole number from 0 to 100")
    if band != _band(score, rubric):
        fail("risk.band", "{} does not match the score {}".format(band, score))
    for line in breakdown:
        if not (isinstance(line, dict)
                and set(line) == {"factor", "label", "points", "reason", "evidence"}):
            fail("risk.breakdown", "each line must be {factor, label, points, reason, evidence}")
    ids = [line["factor"] for line in breakdown]
    if ids not in (list(FACTORS), list(FACTORS) + ["cap"]):
        fail("risk.breakdown", "must list {} in this order, then cap when the total is over "
             "100".format(", ".join(FACTORS)))
    for line in breakdown:
        where = "risk.breakdown.{}".format(line["factor"])
        if not _is_int(line["points"]):
            fail(where + ".points", "must be a whole number")
        if not (_is_text(line["label"]) and _is_text(line["reason"])):
            fail(where, "needs a label and a reason")
        if not (isinstance(line["evidence"], list)
                and all(bundle.valid_url(url) for url in line["evidence"])):
            fail(where + ".evidence", "must be a list of source addresses")
        if line["points"] > 0 and line["factor"] != "cap" and not line["evidence"]:
            fail(where + ".evidence", "is needed for a line with points")
    if sum(line["points"] for line in breakdown) != score:
        fail("risk.breakdown", "does not add up to the score {}".format(score))
    if ("cap" in ids) != (sum(l["points"] for l in breakdown if l["factor"] != "cap") > 100):
        fail("risk.breakdown", "has a cap line exactly when the total is over 100")
    if "cap" in ids and (breakdown[-1]["points"] >= 0 or score != 100):
        fail("risk.breakdown.cap", "must lower the total to exactly 100")
