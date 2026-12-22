"""Rating history: every Rating action of each agency, oldest first, with the change.

Sources of one Rating action, in the order they win a duplicate: a press release page the script
read (Acuite, Infomerics), the current Rating of an agent-read agency, and an older action the
agent read on the agency's own pages (the facts file's "rating_history"). The change between
two actions is computed (up, down or same, in notches; the Ratings are read by
analyze/rating_reader.py) and kept apart from the published action word (assigned, reaffirmed,
upgraded, downgraded, withdrawn, Issuer Not Cooperating).
"""

import bundle
import clock
from analyze import agencies, facts, part, rating_reader, ratings
from analyze.rating_fields import HISTORY_FIELDS, RATING_FIELDS

STATED = ratings.STATED
HISTORY_FORMS = dict(
    ratings.VALUE_FORMS,
    action="the action as published: assigned, reaffirmed, upgraded, downgraded, withdrawn or "
    "Issuer Not Cooperating; left out when the source states none")


def _stated(field):
    """The value of a stated field, or None."""
    if isinstance(field, dict) and field.get("status") in STATED:
        return field.get("value")
    return None


def _text(field):
    """The value of a stated field when it is text, else None."""
    value = _stated(field)
    return value if isinstance(value, str) else None


def _action_field(as_published):
    """An action field from the published rating text, if exactly one known action word is in it."""
    word = ratings.one_action_word(_text(as_published))
    return dict(as_published, value=word) if word else None


def _from_rating(fields):
    """The history entry fields of a Rating (all the fields of one agency)."""
    entry = {name: fields[name] for name in HISTORY_FIELDS if name in fields}
    action = _action_field(fields.get("as_published"))
    if action:
        entry["action"] = action
    return {name: entry[name] for name in HISTORY_FIELDS if name in entry}


def _duplicate_key(entry):
    """Date, rating text, action word and instrument: the same action read from two sources."""
    rating, action = _text(entry.get("rating")), _text(entry.get("action"))
    return (_text(entry.get("rating_date")), rating.strip().lower() if rating else None,
            action.strip().lower() if action else None,
            rating_reader.instrument_key(_text(entry.get("instrument"))))


def _side(entry, reading):
    """(rating text, instrument text, Reading) of an entry, for rating_reader.compared."""
    fields = entry["fields"]
    return _text(fields.get("rating")), _text(fields.get("instrument")), reading


def _change(entry, earlier):
    """How the Rating moved since the closest earlier dated action on the same scale and
    instrument. entry and earlier are (entry, Reading) pairs."""
    (now, reading), dated = entry, _text(entry[0]["fields"].get("rating_date")) is not None
    for before, was in reversed(earlier):
        if not dated or _text(before["fields"].get("rating_date")) is None:
            continue
        found = rating_reader.compared(_side(before, was), _side(now, reading))
        if found.reason is not None:
            continue
        return {"from": _text(before["fields"]["rating"]),
                "to": _text(now["fields"]["rating"]),
                "direction": ("same" if found.notch_gap == 0
                              else ("up" if found.higher == 1 else "down")),
                "notches": found.notch_gap}
    return None


def _timeline(candidates):
    """Entries from candidate field dicts (best source first): deduplicated, oldest first."""
    seen, kept = set(), []
    for fields in candidates:
        key = _duplicate_key(fields)
        if key not in seen:
            seen.add(key)
            kept.append({"fields": fields, "change": None})
    kept.sort(key=lambda e: (_text(e["fields"].get("rating_date")) is None,
                             _text(e["fields"].get("rating_date")) or ""))
    readings = rating_reader.read_agency(
        [(_text(e["fields"].get("rating")), _text(e["fields"].get("instrument"))) for e in kept])
    read = list(zip(kept, readings))
    for at, entry in enumerate(kept):
        entry["change"] = _change(read[at], read[:at])
    return kept


def _history_note(agencies):
    forms = "; ".join("{}: {}".format(name, HISTORY_FORMS[name]) for name in HISTORY_FIELDS)
    return (
        "Rating history not given for: {}. For each, look at the agency's own rating history "
        "page or its older press releases for this Bond (read only pages open to everyone, found "
        "by normal web search; never bypass a CAPTCHA, login or block) and pass the older "
        "Rating actions, not the current one, in the facts file under "
        "\"rating_history\": {{agency: [{{field name: field}}, ...]}}, an empty list if there are "
        "none. Each action needs rating_date as an agent_found field (source_url on the agency's "
        "own website, fetched_at and a short quote (the exact words from the page, no "
        "paraphrase, at most 300 characters)); a row with no stated date is left out. Give "
        "action the same way when the source states an action word. A row of the agency's "
        "rating history table counts: give each dated row. Leave action out when the source "
        "states no action word; the row then needs rating as agent_found (the symbol only, the "
        "outlook or watch words stay in the quote). Add rating (an action such as withdrawn or "
        "Issuer Not Cooperating may have none), instrument and rationale_url if stated. Keep "
        "quotes short. Field names and values: {}."
        .format(", ".join(agencies), forms))


def collect(isin, issuer_name_field, given, fetcher, run_day):
    """Return ({agency: {field name: field}}, {agency: [{"fields", "change"}]}, notes, warnings).

    The Ratings are as in ratings.collect_all. Raises facts.FactsError when the facts file's
    rating_pages, ratings or rating_history are not valid.
    """
    # Both are checked before any page is read, so their faults are told together.
    older, _ = facts.each((ratings.check_rating_history, ratings.check_ratings),
                          lambda check: check(given, run_day))
    current, pages, notes, warnings = ratings.collect_all(isin, issuer_name_field, given, fetcher,
                                                          run_day)
    timeline = {}
    for agency, fields in current.items():
        candidates = [_from_rating(page) for page in pages.get(agency, [])]
        if agency in agencies.agent_keys() and _text(fields["rating"]) is not None:
            candidates.append(_from_rating(fields))
        candidates += [dict(row) for row in older.get(agency, [])]
        if candidates:
            timeline[agency] = _timeline(candidates)
    without = [agency for agency in agencies.agent_keys()
               if agency not in older and current[agency]["rating"]["status"] != "not_found"]
    if without:
        notes.append(_history_note(without))
    return current, timeline, notes, warnings


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(found_ratings, rating_history, rating_ages):
    """One part for each agency in ratings: its Reader name, the state of its Rating, and as
    sources every stated or not-found field of its Rating and of its Rating actions (the Rating
    first). An agency with Rating actions but no entry in ratings has a backing part (its
    sources only). rating_ages is not read."""
    found = []
    for agency, fields in found_ratings.items():
        sources = part.field_sources(fields.get("rating"))
        for field in fields.values():
            sources += part.field_sources(field)
        for entry in rating_history.get(agency, []):
            for field in entry["fields"].values():
                sources += part.field_sources(field)
        status = (fields.get("rating") or {}).get("status")
        found.append(part.Part(agency, agencies.display_name(agency), part.of_status(status),
                               part.unique(sources)))
    for agency, entries in rating_history.items():
        if agency not in found_ratings and entries:
            sources = ()
            for entry in entries:
                for field in entry["fields"].values():
                    sources += part.field_sources(field)
            found.append(part.Part(agency, agencies.display_name(agency), "stated",
                                   part.unique(sources), "backing"))
    return found


# --- the bundle contract of this section: "ratings" and "rating_history" -----------------------

CHANGE_KEYS = {"from", "to", "direction", "notches"}


def validate(found_ratings, rating_history, rating_ages):
    """Check the bundle's "ratings" ({agency: {field name: field}}), "rating_history"
    ({agency: [{"fields", "change"}]}) and "rating_ages" ({agency: age}, see ratings.ages).
    Raise bundle.ContractError naming the fault."""
    _validate_ratings(found_ratings)
    _validate_history(rating_history)
    _validate_ages(found_ratings, rating_ages)


def _validate_ages(found_ratings, ages):
    """Every agency with a stated Rating has exactly one age, and no other agency has one; an
    age is undated exactly when the Rating has no stated rating_date. Whether a dated Rating is
    current, old or future depends on the run day, which this section does not hold."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: rating_ages{} {}".format(where, reason))

    if not (isinstance(ages, dict) and all(
            isinstance(agency, str) and age in clock.AGES for agency, age in ages.items())):
        fail("", "must be a dict of agency to an age: {}".format(", ".join(clock.AGES)))
    rated = [agency for agency, fields in found_ratings.items() if _stated(fields.get("rating"))]
    for agency in rated:
        if agency not in ages:
            fail("." + agency, "is missing: every stated Rating has an age")
        undated = _stated(found_ratings[agency].get("rating_date")) is None
        if (ages[agency] == "undated") != undated:
            fail("." + agency, "must be undated exactly when the Rating has no stated "
                 "rating_date")
    for agency in ages:
        if agency not in rated:
            fail("." + agency, "is not allowed: no Rating is stated for it")


def _validate_ratings(found_ratings):
    if not (isinstance(found_ratings, dict)
            and all(isinstance(agency, str) and isinstance(fields, dict)
                    and all(isinstance(name, str) for name in fields)
                    for agency, fields in found_ratings.items())):
        raise bundle.ContractError("Bundle: ratings must be a dict of agency to a dict of fields")
    for agency, fields in found_ratings.items():
        if agency not in agencies.all_keys():
            raise bundle.ContractError("Bundle: ratings.{} is not a known agency".format(agency))
        for name, field in fields.items():
            if name not in RATING_FIELDS:
                raise bundle.ContractError("Bundle: ratings.{}.{} is not a Rating field. "
                                           "Allowed: {}".format(agency, name,
                                                                ", ".join(RATING_FIELDS)))
            bundle.validate_field("{}.{}".format(agency, name), field)


def _validate_history(history):
    def fail(where, reason):
        raise bundle.ContractError("Bundle: rating_history{} {}".format(where, reason))

    if not (isinstance(history, dict) and all(isinstance(agency, str) for agency in history)):
        fail("", "must be a dict of agency to a list of Rating actions")
    for agency, entries in history.items():
        if agency not in agencies.all_keys():
            fail("." + agency, "is not a known agency")
        if not isinstance(entries, list):
            fail("." + agency, "must be a list of Rating actions")
        for at, entry in enumerate(entries):
            where = ".{}[{}]".format(agency, at)
            if not (isinstance(entry, dict) and set(entry) == {"fields", "change"}
                    and isinstance(entry["fields"], dict)):
                fail(where, 'must be {"fields": {...}, "change": {...} or null}')
            change = entry["change"]
            if change is not None and not (
                    isinstance(change, dict) and set(change) == CHANGE_KEYS
                    and isinstance(change["from"], str) and isinstance(change["to"], str)
                    and change["direction"] in ("up", "down", "same")
                    and isinstance(change["notches"], int) and not isinstance(
                        change["notches"], bool) and change["notches"] >= 0):
                fail(where + ".change", "must be null or have from, to, direction (up, down or "
                     "same) and notches (0 or more)")
            for name, field in entry["fields"].items():
                if name not in HISTORY_FIELDS:
                    fail("{}.fields.{}".format(where, name), "is not a Rating action field. "
                         "Allowed: {}".format(", ".join(HISTORY_FIELDS)))
                bundle.validate_field("{}[{}].{}".format(agency, at, name), field)
