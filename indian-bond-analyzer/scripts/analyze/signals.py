"""Trust signals: eight rule-based observations about rating and issuer behaviour.

Each signal is {"id", "state", "fact", "why", "evidence", "reason"}. state is "fired" (the rule
matched), "not_fired" (the data was enough to judge and it did not match) or "not_checked" (the
data was not enough: reason says what is missing). A fired signal has a plain-text fact (what
happened, with date and agency), one fixed neutral line saying why it matters, and at least one
evidence link taken from a field stated as ok or agent_found; with no such link a signal cannot
fire. Fields that are not stated are never used. Scale positions stay inside this module: only
Ratings as published and notch counts are written out. A signal states facts and never accuses
anyone (rules.md rule 2).
"""

import datetime
import re
import urllib.parse

import bundle
import clock
from analyze import agencies, defaults, facts, part, rating_reader, screen
from analyze.ratings import STATED, one_action_word

# First guesses, finalised after the first eval run (PRD "Further Notes"). This is the only
# place the numbers live; collect() takes an override so evals can change them.
THRESHOLDS = {
    "GAP_NOTCHES": 2,       # rating_gap: current Ratings at least this many notches apart
    "SWITCH_DAYS": 90,      # agency_switch: new agency's first Rating this close to the end
    "SLOW_DAYS": 90,        # slow_mover: days the other agency left its higher Rating in place
    "DROP_NOTCHES": 3,      # sharp_drop: net notches fallen ...
    "DROP_MONTHS": 12,      # ... within this many months
    "DEFAULT_MONTHS": 6,    # high_rating_before_default: investment grade this close before
}

# The eight signals, in the order they are listed in the bundle.
IDS = ("rating_gap", "agency_switch", "unaccepted_rating", "withdrawn_rating", "slow_mover",
       "issuer_not_cooperating", "sharp_drop", "high_rating_before_default")

# The Reader name of each signal (the report and the Risk score breakdown show it).
TITLES = {
    "rating_gap": "Rating gap between agencies", "agency_switch": "Agency switch",
    "unaccepted_rating": "Rating the Issuer did not accept", "withdrawn_rating": "Withdrawn Rating",
    "slow_mover": "Slow mover", "issuer_not_cooperating": "Issuer Not Cooperating",
    "sharp_drop": "Sharp drop in a Rating",
    "high_rating_before_default": "High Rating before a default"}

# One fixed, neutral line for each signal: what it means, never why it happened.
WHY = {
    "rating_gap": "Agencies can see the same Issuer differently; a gap means their views of "
                  "the same instrument differ.",
    "agency_switch": "When one agency's Rating ends and another agency gives a higher one "
                     "within the stated period, the Rating now in force comes from a different "
                     "agency than before.",
    "unaccepted_rating": "A rating the Issuer did not accept is not among the Ratings the "
                         "Issuer uses, so it may not show with the current Ratings.",
    "withdrawn_rating": "A withdrawn Rating means the agency no longer rates the Bond while it "
                        "is still outstanding, so there is one view fewer on it.",
    "slow_mover": "When one agency lowers its Rating and another still shows a higher one "
                  "after the stated wait, the two views differed for that time.",
    "issuer_not_cooperating": "Issuer Not Cooperating is the agency's statement that the "
                              "Issuer did not give it the information it asked for, so the "
                              "Rating may rest on less information.",
    "sharp_drop": "A fall in a Rating within the stated period means the agency's view of the "
                  "Issuer worsened over that period.",
    "high_rating_before_default": "A Rating is a view at one point in time; this shows the "
                                  "Issuer held an investment grade Rating within the stated "
                                  "period before the event.",
}


def _signal(name, state, fact="", evidence=(), reason=None):
    return {"id": name, "state": state, "fact": fact, "why": WHY[name],
            "evidence": list(evidence), "reason": reason}


def _not_checked(name, reason):
    return _signal(name, "not_checked", reason=reason)


def _not_fired(name, reason=None):
    return _signal(name, "not_fired", reason=reason)


def _fired(name, fact, evidence):
    """A signal that fired, or not_checked when no evidence link exists: no link, no signal."""
    if not evidence or not fact.strip():
        return _not_checked(name, "the fields behind it have no source link")
    return _signal(name, "fired", fact=fact, evidence=evidence)


# --- reading stated fields ------------------------------------------------------------------

def _value(field):
    """The value of a stated (ok or agent_found) field, else None."""
    if isinstance(field, dict) and field.get("status") in STATED:
        return field.get("value")
    return None


def _text(fields, name):
    value = _value((fields or {}).get(name))
    return value if isinstance(value, str) and value.strip() else None


def _date(fields, name):
    value = _text(fields, name)
    return datetime.date.fromisoformat(value) if value and clock.is_date(value) else None


def _evidence(fields, *names):
    """Evidence links from the named stated fields that have a source_url and fetched_at."""
    found = []
    for name in names:
        field = (fields or {}).get(name)
        if (_value(field) is None or not isinstance(field.get("source_url"), str)
                or not field["source_url"] or not field.get("fetched_at")):
            continue
        link = {"source_url": field["source_url"], "fetched_at": field["fetched_at"]}
        if isinstance(field.get("quote"), str) and field["quote"].strip():
            link["quote"] = field["quote"]
        found.append(link)
    return found


def _join(*groups, per_quote=False):
    """Evidence lists put together, in order: one link for each page (the first quote of it), or
    for each page and quote when per_quote is set."""
    out, seen = [], set()
    for group in groups:
        for link in group:
            key = (link["source_url"], link.get("quote") if per_quote else None)
            if key not in seen:
                seen.add(key)
                out.append(link)
    return out


def _name(agency):
    return agencies.display_name(agency)


def _days(n):
    return "{} day{}".format(n, "" if n == 1 else "s")


def _order_key(agency):
    known = agencies.all_keys()
    return (known.index(agency), "") if agency in known else (len(known), agency)


def _order(agency_keys):
    return sorted(agency_keys, key=_order_key)


# --- rule 1: rating_gap ---------------------------------------------------------------------

def _rating_gap(ratings, comparison, limit):
    name = "rating_gap"
    pairs = sorted((dict(pair, agencies=_order(pair["agencies"]))
                    for pair in comparison["pairs"] if pair["compared"]),
                   key=lambda pair: [_order_key(a) for a in pair["agencies"]])
    if not pairs:
        return _not_checked(name, "needs the Ratings of two agencies on the same recognised "
                                  "instrument; none could be compared")
    facts_, links, unsourced = [], [], False
    for pair in pairs:
        if pair["notch_gap"] < limit:
            continue
        a, b = pair["agencies"]
        parts, evidence = [], []
        for agency in (a, b):
            fields = ratings[agency]
            day = _text(fields, "rating_date")
            parts.append("{} rates it {}{}".format(
                _name(agency), _text(fields, "rating"), " (dated {})".format(day) if day else ""))
            evidence.append(_evidence(fields, "rating", "rating_date"))
        if not all(evidence):
            unsourced = True
            continue
        facts_.append("{} and {}, {} apart on the same instrument".format(
            parts[0], parts[1], "{} notches".format(pair["notch_gap"])))
        links += evidence[0] + evidence[1]
    if facts_:
        return _fired(name, "; ".join(facts_) + ".", _join(links))
    return _fired(name, "", []) if unsourced else _not_fired(name)


# --- the Rating actions of each agency ------------------------------------------------------

_NOT_COOPERATING = re.compile(r"\bissuer\s+not\s+cooperating\b", re.I)
_UNREADABLE = "a Rating symbol is not one this tool recognises"


class _Action:
    """One Rating action, read from the stated fields of a rating history entry."""

    def __init__(self, agency, fields):
        self.agency = agency
        self.fields = fields
        self.date = _date(fields, "rating_date")
        word = one_action_word(_text(fields, "action"))
        self.word = word.lower() if word else None
        self.rating = _text(fields, "rating")
        self.instrument = _text(fields, "instrument")
        self.key = rating_reader.instrument_key(self.instrument)
        self.parsed = None  # its rating_reader.Reading, set by _actions for the whole agency

    @property
    def unreadable(self):
        """A dated Rating the reader cannot read, so rules that need it cannot judge."""
        return (self.date is not None and self.rating is not None
                and self.word != "withdrawn" and self.parsed is None)

    def evidence(self, *names):
        return _evidence(self.fields, *names)


def _same_day_order(action):
    """Oldest first, undated last. Actions of one day: plain ones first (the lower Rating
    later), then Issuer Not Cooperating, then a withdrawal, so the answer never depends on the
    order the entries came in and the last of a day is the one that stands."""
    rank = 2 if action.word == "withdrawn" else (1 if action.word == "issuer not cooperating"
                                                 else 0)
    return (action.date is None, action.date or datetime.date.min, rank,
            action.parsed.position if action.parsed else 0, action.rating or "")


def _actions(rating_history):
    """{agency: [_Action, ...]}, oldest first (undated last), the same whatever order the entries
    came in (see _same_day_order)."""
    found = {}
    for agency in _order(list(rating_history)):
        actions = [_Action(agency, entry["fields"]) for entry in rating_history[agency]]
        readings = rating_reader.read_agency([(a.rating, a.instrument) for a in actions])
        for action, reading in zip(actions, readings):
            action.parsed = reading
        actions.sort(key=_same_day_order)
        if actions:
            found[agency] = actions
    return found


def _any_unreadable(timeline):
    return any(a.unreadable for actions in timeline.values() for a in actions)


def _latest(actions):
    """The newest dated action (a withdrawal when it ties with another), or None."""
    dated = [a for a in actions if a.date is not None]
    return dated[-1] if dated else None  # the list is sorted


def _last_rating_before(actions, day):
    """The newest dated action on or before day that states a Rating the scale reads."""
    best = None
    for action in actions:
        if (action.date is not None and action.date <= day and action.parsed
                and action.word != "withdrawn"):
            best = action
    return best


_NO_HISTORY = "no Rating history was given for any agency"


# --- rule 2: agency_switch ------------------------------------------------------------------

def _agency_switch(timeline, limit):
    name = "agency_switch"
    if not timeline:
        return _not_checked(name, _NO_HISTORY)
    found, links, unsourced, undated = [], [], False, False
    withdrawals, no_instrument = False, False
    for agency, actions in timeline.items():
        for ended in (a for a in actions if a.word == "withdrawn"):
            withdrawals = True
            if ended.date is None:
                undated = True
                continue
            last = _last_rating_before(actions, ended.date)
            if last is None:
                continue
            if last.key is None:
                no_instrument = True
                continue
            for other, others in timeline.items():
                first = next((a for a in others if a.date is not None), None)
                # Only a published "assigned" says a Rating is the agency's first: a rating
                # history table may list only recent years, so its earliest row may not be.
                if (other == agency or first is None or first.word != "assigned"
                        or first.parsed is None or first.key != last.key
                        or first.parsed.term != last.parsed.term
                        or not 0 <= (first.date - ended.date).days <= limit
                        or not first.parsed.position < last.parsed.position):
                    continue
                if not (ended.evidence("action", "rating_date") and last.evidence("rating")
                        and first.evidence("rating", "rating_date")):
                    unsourced = True
                    continue
                found.append("{} withdrew its Rating on {} (its last Rating was {}); {} first "
                             "gave a Rating of {} on {}, {} after the withdrawal, and that "
                             "Rating is higher".format(
                                 _name(agency), ended.date, last.rating, _name(other),
                                 first.rating, first.date, _days((first.date - ended.date).days)))
                links += _join(ended.evidence("action", "rating_date"),
                               last.evidence("rating"),
                               first.evidence("rating", "action", "rating_date"))
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    if unsourced:
        return _fired(name, "", [])
    if no_instrument:
        return _not_checked(name, "the instrument of the Rating before a withdrawal is not "
                                  "stated or not recognised, so it cannot be told whether "
                                  "another agency took over")
    if withdrawals and _any_unreadable(timeline):
        return _not_checked(name, _UNREADABLE)
    if len(timeline) < 2 and withdrawals:
        return _not_checked(name, "needs the Rating history of a second agency to see whether "
                                  "another agency took over")
    if undated:
        return _not_checked(name, "a withdrawal has no stated date")
    return _not_fired(name)


# --- rule 4: withdrawn_rating ---------------------------------------------------------------

def _outstanding(bond_fields, run_day):
    """(True or False, text for the fact, evidence), or None when maturity is not stated."""
    field = (bond_fields or {}).get("maturity")
    value = _value(field)
    if value == "perpetual":
        return True, "the Bond is perpetual and has no maturity date", _evidence(
            bond_fields, "maturity")
    if isinstance(value, str) and clock.is_date(value):
        day = datetime.date.fromisoformat(value)
        return (day > run_day,
                "the Bond matures on {}, after the date of this run ({})".format(day, run_day),
                _evidence(bond_fields, "maturity"))
    return None


def _bond_instrument(action):
    """True when the action's instrument is the kind a Bond is (a debenture), None when its
    instrument is not stated or not recognised, else False."""
    if action.instrument is None or action.key is None:
        return None
    return action.key[0] == "debenture"


def _withdrawn_rating(timeline, bond_fields, run_day):
    name = "withdrawn_rating"
    if not timeline:
        return _not_checked(name, _NO_HISTORY)
    outstanding = _outstanding(bond_fields, run_day)
    if outstanding is None:
        return _not_checked(name, "the maturity date of the Bond is not stated, so it cannot "
                                  "be told whether the Bond is still outstanding")
    is_out, text, maturity_links = outstanding
    found, links, unsourced = [], [], False
    for agency, actions in timeline.items():
        by_instrument = {}
        for action in actions:  # the latest action of each instrument (actions are sorted)
            if action.date is not None:
                by_instrument[action.key] = action
        for latest in by_instrument.values():
            same = _bond_instrument(latest)
            if latest.word != "withdrawn" or not is_out or same is False:
                continue
            if not (latest.evidence("action", "rating_date") and maturity_links):
                unsourced = True
                continue
            before = _last_rating_before(
                [a for a in actions if a.key == latest.key], latest.date)
            found.append("{} withdrew its Rating on {}{}{}; {}".format(
                _name(agency), latest.date,
                " (its last Rating was {})".format(before.rating) if before else "",
                " (the instrument is not stated, so it may not be this Bond's)"
                if same is None else " on its {}".format(latest.instrument),
                text))
            links += _join(latest.evidence("action", "rating_date"), maturity_links)
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    return _fired(name, "", []) if unsourced else _not_fired(name)


# --- rule 6: issuer_not_cooperating ---------------------------------------------------------

def _issuer_not_cooperating(timeline, ratings):
    name = "issuer_not_cooperating"
    if not timeline and not any(_text(fields, "rating") for fields in ratings.values()):
        return _not_checked(name, "no Rating or Rating history was given for any agency")
    found, links, unsourced = [], [], False
    for agency in _order(set(timeline) | set(ratings)):
        latest = _latest(timeline.get(agency, []))
        fields = ratings.get(agency) or {}
        evidence = None
        if latest is not None and latest.word == "issuer not cooperating":
            evidence = latest.evidence("action", "rating_date")
            text = "{}'s latest action, on {}, is Issuer Not Cooperating".format(
                _name(agency), latest.date)
        else:
            carrying = [n for n in ("as_published", "rating")
                        if _NOT_COOPERATING.search(_text(fields, n) or "")]
            if not carrying:
                continue
            day = _text(fields, "rating_date")
            evidence = _evidence(fields, carrying[0], "rating_date")
            text = "{}'s current Rating{} carries Issuer Not Cooperating".format(
                _name(agency), " (dated {})".format(day) if day else "")
        if not evidence:
            unsourced = True
            continue
        found.append(text)
        links += evidence
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    return _fired(name, "", []) if unsourced else _not_fired(name)


# --- rule 5: slow_mover ---------------------------------------------------------------------

def _earlier_same_instrument(action, actions):
    """The closest earlier dated action (a strictly earlier date) on the same instrument and
    scale that states a Rating."""
    before = [a for a in actions if a.date is not None and action.date is not None
              and a.date < action.date and a.parsed and a.word != "withdrawn"
              and a.key == action.key and a.parsed.term == action.parsed.term]
    return before[-1] if before else None


def _drop(action, actions):
    """Notches this action fell from the earlier one on the same instrument (0 if none)."""
    if action.parsed is None or action.key is None or action.word == "withdrawn" \
            or action.date is None:
        return 0
    earlier = _earlier_same_instrument(action, actions)
    return max(0, action.parsed.position - earlier.parsed.position) if earlier else 0


def _rating_as_of(actions, key, day):
    """The newest dated action on or before day on the instrument key."""
    same = [a for a in actions if a.date is not None and a.date <= day and a.key == key]
    return same[-1] if same else None


def _slow_mover(timeline, limit, run_day):
    """Judged once the wait is over: the day the first agency lowered its Rating plus SLOW_DAYS
    has come (a Rating still in place that many days after counts)."""
    name = "slow_mover"
    if len(timeline) < 2:
        return _not_checked(name, "needs the Rating history of two agencies to compare how "
                                  "fast each moved")
    found, links, unsourced, waiting = [], [], False, False
    for agency, actions in timeline.items():
        for lowered in actions:
            if _drop(lowered, actions) < 1:
                continue
            cutoff = lowered.date + datetime.timedelta(days=limit)
            old = _earlier_same_instrument(lowered, actions)
            for other, others in timeline.items():
                if other == agency:
                    continue
                was = _rating_as_of(others, lowered.key, lowered.date)
                if (was is None or was.parsed is None or was.word == "withdrawn"
                        or was.parsed.term != lowered.parsed.term
                        or was.parsed.position > old.parsed.position):
                    continue  # the other agency was not at the old level, so it was not slow
                still = _rating_as_of(others, lowered.key, min(cutoff, run_day))
                if (still is None or still.parsed is None or still.word == "withdrawn"
                        or still.parsed.term != lowered.parsed.term
                        or not still.parsed.position < lowered.parsed.position):
                    continue
                if run_day < cutoff:
                    waiting = True  # the other agency is still higher, but the wait is on
                    continue
                if not (lowered.evidence("rating", "rating_date")
                        and still.evidence("rating", "rating_date")):
                    unsourced = True
                    continue
                found.append(
                    "{} lowered its Rating to {} on {}; on {}, {} days later, the {} Rating of "
                    "{} (dated {}) on the same instrument was still higher".format(
                        _name(agency), lowered.rating, lowered.date, cutoff, limit,
                        _name(other), still.rating, still.date))
                links += (lowered.evidence("rating", "rating_date")
                          + still.evidence("rating", "rating_date"))
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    if unsourced:
        return _fired(name, "", [])
    if waiting:
        return _not_checked(name, "the {}-day wait is not over yet".format(limit))
    return _not_checked(name, _UNREADABLE) if _any_unreadable(timeline) else _not_fired(name)


# --- rule 7: sharp_drop ---------------------------------------------------------------------

def _sharp_drop(timeline, notches, months):
    name = "sharp_drop"
    if not timeline:
        return _not_checked(name, _NO_HISTORY)
    found, links, unsourced = [], [], False
    for agency, actions in timeline.items():
        rated = [a for a in actions if a.date is not None and a.parsed and a.key is not None
                 and a.word != "withdrawn"]
        best = None  # (notches fallen, earlier, later): the biggest fall, the earliest on a tie
        for i, earlier in enumerate(rated):
            for later in rated[i + 1:]:
                fall = later.parsed.position - earlier.parsed.position
                if (later.key == earlier.key and later.parsed.term == earlier.parsed.term
                        and later.date > earlier.date and fall >= notches and later.date <= clock.add_months(earlier.date, months)
                        and (best is None or fall > best[0])):
                    best = (fall, earlier, later)
        if best is None:
            continue
        fall, earlier, later = best
        evidence = earlier.evidence("rating", "rating_date") + later.evidence(
            "rating", "rating_date")
        if not (earlier.evidence("rating", "rating_date")
                and later.evidence("rating", "rating_date")):
            unsourced = True
            continue
        found.append("{}'s Rating fell {} notches within {} months, from {} on {} to {} on {}"
                     .format(_name(agency), fall, months, earlier.rating, earlier.date,
                             later.rating, later.date))
        links += evidence
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    if unsourced:
        return _fired(name, "", [])
    return _not_checked(name, _UNREADABLE) if _any_unreadable(timeline) else _not_fired(name)


# --- rule 8: high_rating_before_default -----------------------------------------------------

def _agency_of(url):
    """The rating agency whose own site the url is on, or None."""
    return next((key for key in agencies.all_keys()
                 if agencies.on_domains(url, agencies.domains(key))), None)


def _investment_grade(action):
    return rating_reader.at_least(action.parsed, "BBB-")  # BBB- or better, long term


def _high_rating_before_default(timeline, defaults_section, months):
    name = "high_rating_before_default"
    group = (defaults_section or {}).get("history") or {}
    if group.get("state") == "not_found":
        return _not_fired(name)
    if group.get("state") != "found":
        return _not_checked(name, "the default history was not checked, so it is not known "
                                  "whether a default or payment delay happened")
    if not timeline:
        return _not_checked(name, "there is a default or payment delay but no Rating history "
                                  "was given for any agency")
    events = []
    for row in group["rows"]:
        day, kind = _date(row, "event_date"), _text(row, "kind")
        if day is not None and kind in defaults.KIND_NAMES:
            events.append((day, kind, row))
    events.sort(key=lambda event: (event[0], event[1]))
    found, links, unsourced = [], [], False
    for day, kind, row in events:
        own = _agency_of(row["kind"].get("source_url") or "") if kind == "rating_default" else None
        for agency, actions in timeline.items():
            if agency == own:
                continue
            before = [a for a in actions if a.date is not None and a.date < day
                      and a.word != "withdrawn" and _investment_grade(a)
                      and day <= clock.add_months(a.date, months)]
            if not before:
                continue
            action = max(before, key=lambda a: a.date)
            evidence = action.evidence("rating", "rating_date")
            event_link = _evidence(row, "kind", "event_date")
            if not (evidence and event_link):
                unsourced = True
                continue
            label = defaults.KIND_NAMES[kind] + (" published by {}".format(_name(own))
                                                 if own else "")
            found.append("{} rated {} on {}, {} before the {} on {}".format(
                _name(agency), action.rating, action.date,
                _days((day - action.date).days), label, day))
            links += evidence + event_link[:1]
    if found:
        return _fired(name, "; ".join(found) + ".", _join(links))
    if unsourced:
        return _fired(name, "", [])
    return _not_checked(name, _UNREADABLE) if _any_unreadable(timeline) else _not_fired(name)


# --- rule 3: unaccepted_rating --------------------------------------------------------------

# Only these four agencies publish a public list of unaccepted ratings (ticket 01, source.md
# "Unaccepted ratings"); the others cannot be checked, so Not found is never said for them.
UNACCEPTED_AGENCIES = ("crisil", "icra", "care", "acuite")
UNACCEPTED_NAMES = ("rating_date", "agency", "description")
MAX_TEXT = 200
_ASK_UNACCEPTED = (
    "Unaccepted ratings not given. A rating an Issuer did not accept may be on the agency's "
    "own public page: CRISIL (Regulatory disclosures on crisilratings.com), ICRA "
    "(icra.in /RegulatoryDisclosure/NonAcceptedRating), CARE (careratings.com "
    "/unaccepted-ratings) and Acuite (acuite.in /Page/RegulatoryDisclosures/"
    "unaccepted_ratings.html). India Ratings and Infomerics have no such page found, so they "
    "cannot be checked. Read only pages open to everyone; never bypass a CAPTCHA, login or "
    'block. Pass each row in the facts file under "trust_signals.unaccepted": {rating_date '
    "(YYYY-MM-DD), agency (crisil, icra, care or acuite), description (short, as published)}, "
    "every field agent_found with source_url on that agency's own site, fetched_at and "
    'a short quote (the exact words from the page, no paraphrase, at most 300 characters). If you checked and found none for the Issuer, give "trust_signals.unaccepted_status" '
    "as not_found with a source_url of the page you checked; if you could not read the "
    "source, as not_checked with no source."
)


def _row_value(name, where, last_day, after):
    def refuse(value):
        if name == "rating_date":
            if not clock.is_date(value):
                return "{}: value {!r} is not a date. Give YYYY-MM-DD.".format(where, value)
            if value > last_day:
                return "{}: {} is {}. Give the date of the rating.".format(where, value, after)
        elif name == "agency":
            if value not in UNACCEPTED_AGENCIES:
                return "{}: value {!r} must be exactly one of: {}. No other agency publishes a " \
                       "public list.".format(where, value, ", ".join(UNACCEPTED_AGENCIES))
        elif not (isinstance(value, str) and value.strip() and len(value) <= MAX_TEXT):
            return "{}: value must be short text of at most {} characters.".format(
                where, MAX_TEXT)
    return refuse


def check_trust_signals(given, run_day):
    """Check the facts file's "trust_signals". Return (rows, marker or None); a row is
    {field name: field}, oldest first."""
    raw = (given or {}).get("trust_signals", {})
    if not isinstance(raw, dict):
        raise facts.FactsError('The facts file "trust_signals" must be an object.')
    problems = facts.Problems()
    for key in raw:
        if key not in ("unaccepted", "unaccepted_status"):
            problems.found.append("The facts file trust_signals has {!r}. Allowed: unaccepted, "
                                  "unaccepted_status.".format(key))
    last_day = clock.last_day(run_day)
    all_hosts = tuple(host for key in UNACCEPTED_AGENCIES for host in agencies.domains(key))

    def row_hosts(row, name):  # the agency is checked first: it sets the site of the others
        return all_hosts if name == "agency" else agencies.domains(row["agency"]["value"])

    def value(name, where):
        return _row_value(name, where, last_day, clock.after_words(run_day))

    group = facts.Group("unaccepted", "unaccepted_status", UNACCEPTED_NAMES, all_hosts,
                        says="{where}: source_url must be a page of {hosts}, got {url!r}.",
                        order=("agency", "rating_date", "description"), row_hosts=row_hosts)
    checked = problems.attempt(facts.check_rows, "The facts file trust_signals", raw, group,
                               run_day, value)
    problems.finish()
    rows, marker = checked
    return sorted(rows, key=lambda r: (r["rating_date"]["value"], r["agency"]["value"],
                                       r["description"]["value"])), marker


def _unaccepted_rating(rows, marker):
    name = "unaccepted_rating"
    if rows:
        found, links, unsourced = [], [], False
        for row in rows:
            evidence = _evidence(row, "description")
            if not evidence:
                unsourced = True
                continue
            found.append("{} lists a rating dated {} that the Issuer did not accept: {}".format(
                _name(row["agency"]["value"]), row["rating_date"]["value"],
                row["description"]["value"]))
            links += evidence
        if found:
            return _fired(name, "; ".join(found) + ".", _join(links, per_quote=True))
        return _fired(name, "", []) if unsourced else _not_fired(name)
    if marker is not None and marker["status"] == "not_found":
        return _signal(
            name, "not_fired",
            evidence=[{"source_url": marker["source_url"], "fetched_at": marker["fetched_at"]}],
            reason="The agent reports checking {}; the lists of other agencies are not covered, "
                   "and India Ratings and Infomerics publish none that was found.".format(
                       urllib.parse.urlsplit(marker["source_url"]).hostname))
    if marker is not None:
        return _not_checked(name, "the public unaccepted-ratings pages could not be read")
    return _not_checked(name, "the agent has not given the unaccepted-ratings pages it read")


# --- collect --------------------------------------------------------------------------------

def collect(ratings, rating_history, comparison, defaults_section, bond_fields, given, run_day,
            thresholds=None):
    """Return ([the eight signals, in IDS order], notes).

    ratings, rating_history, comparison, defaults_section and bond_fields are the bundle's
    ratings, rating_history, rating_comparison, defaults and fields; given is the facts file (or
    None); run_day is the date of this run. thresholds may override any of THRESHOLDS. Raises
    facts.FactsError when the facts file's trust_signals are not valid.
    """
    limits = dict(THRESHOLDS)
    for key, value in (thresholds or {}).items():
        if key not in THRESHOLDS or not isinstance(value, int) or isinstance(value, bool) \
                or value < 1:
            raise ValueError("Unknown or invalid threshold {!r}: {!r}".format(key, value))
        limits[key] = value
    rows, marker = check_trust_signals(given, run_day)
    timeline = _actions(rating_history)
    found = {
        "rating_gap": _rating_gap(ratings, comparison, limits["GAP_NOTCHES"]),
        "agency_switch": _agency_switch(timeline, limits["SWITCH_DAYS"]),
        "unaccepted_rating": _unaccepted_rating(rows, marker),
        "withdrawn_rating": _withdrawn_rating(timeline, bond_fields, run_day),
        "slow_mover": _slow_mover(timeline, limits["SLOW_DAYS"], run_day),
        "issuer_not_cooperating": _issuer_not_cooperating(timeline, ratings),
        "sharp_drop": _sharp_drop(timeline, limits["DROP_NOTCHES"], limits["DROP_MONTHS"]),
        "high_rating_before_default": _high_rating_before_default(
            timeline, defaults_section, limits["DEFAULT_MONTHS"]),
    }
    notes = [_ASK_UNACCEPTED] if not rows and marker is None else []
    return [found[name] for name in IDS], notes


# --- the bundle contract of this section: "trust_signals" -------------------------------------

def parts(found):
    """One check part for each signal (analyze/part.py), labelled with its title: fired or not
    fired is judged (stated), not checked could not be judged (unread); the sources are its
    evidence."""
    return [part.Part(signal["id"], part.reader_name(TITLES, signal["id"]),
                      "unread" if signal["state"] == "not_checked" else "stated",
                      part.unique(part.link_sources(signal["evidence"])), "check")
            for signal in found]


SIGNAL_KEYS = {"id", "state", "fact", "why", "evidence", "reason"}


def validate(found):
    """Check the bundle's "trust_signals": eight signals, one for each id, in order. A fired
    one has a fact, why and evidence links; a not_checked one says why in reason. Raise
    bundle.ContractError naming the fault."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: trust_signals{} {}".format(where, reason))

    if not (isinstance(found, list) and len(found) == len(IDS)):
        fail("", "must be a list of {} signals".format(len(IDS)))
    for at, (name, signal) in enumerate(zip(IDS, found)):
        where = "[{}]".format(at)
        if not (isinstance(signal, dict) and set(signal) == SIGNAL_KEYS and signal["id"] == name):
            fail(where, "must have exactly {} and be {}".format(
                ", ".join(sorted(SIGNAL_KEYS)), name))
        if signal["state"] not in ("fired", "not_fired", "not_checked"):
            fail(where + ".state", "must be fired, not_fired or not_checked")
        for key in ("fact", "why"):
            if not isinstance(signal[key], str):
                fail("{}.{}".format(where, key), "must be text")
        if not (isinstance(signal["evidence"], list)
                and all(isinstance(link, dict) for link in signal["evidence"])):
            fail(where + ".evidence", "must be a list of links")
        for link in signal["evidence"]:
            quote = link.get("quote")
            if not (set(link) <= {"source_url", "fetched_at", "quote"}
                    and bundle.valid_url(link.get("source_url"))
                    and bundle.parse_date(link.get("fetched_at")) is not None
                    and (quote is None or (isinstance(quote, str) and quote.strip()))):
                fail(where + ".evidence", "links need a valid source_url and fetched_at, and "
                     "a quote that is not empty if given")
            if quote is not None and screen.screen_message(where, "quote", quote):
                fail(where + ".evidence", "a quote must not read as advice")
        if signal["state"] == "fired" and not (
                signal["fact"].strip() and signal["why"].strip() and signal["evidence"]):
            fail(where, "fired needs a fact, why and at least one evidence link")
        if signal["state"] != "fired" and signal["fact"].strip():
            fail(where, "only a fired signal states a fact")
        if signal["state"] == "not_checked" and signal["evidence"]:
            fail(where, "not_checked has no evidence")
        if signal["state"] == "not_checked" and not (
                isinstance(signal["reason"], str) and signal["reason"].strip()):
            fail(where, "not_checked needs a reason")
        if signal["reason"] is not None and not isinstance(signal["reason"], str):
            fail(where + ".reason", "must be text or null")
