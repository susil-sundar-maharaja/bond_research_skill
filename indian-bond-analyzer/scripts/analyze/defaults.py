"""Defaults and servicing history of the Issuer.

Two groups, each shown with dates and sources: the default history (recorded defaults and
payment delays) and the Payment-status disclosures (SEBI LODR Regulation 57 certificates filed
on BSE or NSE). The agent finds them (ADR 0001) and gives them in the facts file under
"defaults"; this module checks them and builds the bundle's "defaults" section.
"""

import re

import bundle
import clock
from analyze import agencies, facts, part, rating_reader, ratings as ratings_module

GROUPS = ("history", "payment_status")

# Where the agent may read a default or a payment delay (rules.md rule 9: exchange filings,
# agency press releases and credible named outlets, nothing else): the exchanges, the
# depositories' bond pages, SEBI and the agencies (any page of their hosts), and the news
# outlets of the one Credible outlet list, never a blog or forum page of one (facts.credible).
# A Payment-status disclosure is filed on an exchange, so only there.
_FILING_HOSTS = facts.EXCHANGES + facts.REGISTRIES + facts.SEBI
HISTORY_HOSTS = _FILING_HOSTS + facts.NEWS_OUTLETS + facts.AGENCIES  # as a refusal names them


def _history_site(url):
    return facts.on_sites(url, _FILING_HOSTS + facts.AGENCIES) or facts.on_news_outlet(url)


KINDS = ("default", "payment_delay")  # the agent's; "rating_default" is derived by the script
# The Reader name of every kind of Default history row, the derived one too: the one wording the
# report and the Trust signals use (GLOSSARY.md "Default history": a rating default is a Rating
# of D).
KIND_NAMES = {"default": "default", "payment_delay": "payment delay",
              "rating_default": "rating default (a Rating of D)"}
MAX_TEXT = 200
ROWS = {  # group -> its shape in the facts file (facts.Group)
    "history": facts.Group("events", "history_status", ("event_date", "kind", "description"),
                           HISTORY_HOSTS, accepts=_history_site),
    "payment_status": facts.Group("payment_status", "payment_status_status",
                                  ("due_date", "status"), facts.EXCHANGES),
}


def _not_checked():
    return {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


def _value(row, name):
    return row[name]["value"]


def _row_value(name, where, last, after):
    """What a row field's value must be, as a callback for facts.check_field. last is the
    latest date a row may state (clock.last_day); after names a later date
    (clock.after_words)."""
    def refuse(value):
        if name in ("event_date", "due_date"):
            if not clock.is_date(value):
                return "{}: value {!r} is not a date. Give YYYY-MM-DD.".format(where, value)
            if value > last:
                return "{}: {} is {}. Give the date of the event.".format(where, value, after)
        elif name == "kind":
            if value not in KINDS:
                return "{}: value {!r} must be exactly one of: {}.".format(
                    where, value, ", ".join(KINDS))
        elif not (isinstance(value, str) and value.strip() and len(value) <= MAX_TEXT):
            return "{}: value must be short text of at most {} characters.".format(
                where, MAX_TEXT)
    return refuse


def check_defaults(given, run_day):
    """Check the facts file's "defaults". Return {group: (rows, marker or None)}. A row date
    or a fetched_at after the run day (clock.last_day) is refused."""
    raw = (given or {}).get("defaults", {})
    if not isinstance(raw, dict):
        raise facts.FactsError('The facts file "defaults" must be an object.')
    allowed = [name for group in ROWS.values() for name in (group.rows_key, group.marker_key)]
    problems = facts.Problems()
    for name in raw:
        if name not in allowed:
            problems.found.append("The facts file defaults has {!r}. Allowed: {}.".format(
                name, ", ".join(allowed)))
    last = clock.last_day(run_day)

    def value(name, where):
        return _row_value(name, where, last, clock.after_words(run_day))

    checked = {name: problems.attempt(facts.check_rows, "The facts file defaults", raw, group,
                                      run_day, value)
               for name, group in ROWS.items()}
    problems.finish()
    return checked


# group -> (what makes two rows the same event, the field whose source and quote tell them apart)
_KEYS = {"history": (lambda row: (_value(row, "event_date"), _value(row, "kind")), "kind"),
         "payment_status": (lambda row: (_value(row, "due_date"),), "status")}


def _tidy(rows, group):
    """Oldest first. A row is dropped only when an earlier one is the same event from the same
    source and quote; the same date from another source, or with another text, is kept."""
    key, field = _KEYS[group]
    seen, kept = set(), []
    for row in rows:
        same = (key(row), row[field]["source_url"], row[field].get("quote"))
        if same not in seen:
            seen.add(same)
            kept.append(row)
    return sorted(kept, key=lambda row: key(row) + (row[field]["source_url"] or "",
                                                   row[field].get("quote") or ""))


def _contradictions(rows):
    """One warning for each due date whose Payment-status disclosures say different things."""
    by_date = {}
    for row in rows:
        by_date.setdefault(_value(row, "due_date"), set()).add(_value(row, "status"))
    return ["Payment-status disclosures for the payment due {} differ: {}.".format(
        day, "; ".join(sorted(statuses))) for day, statuses in sorted(by_date.items())
        if len(statuses) > 1]


_ASK = {
    "history": (
        "Default history not given. Look for recorded defaults and payment delays of the Issuer "
        "(BSE or NSE announcements, rating agency Default actions, credible named outlets; "
        "pages open to everyone only, never bypass a CAPTCHA, login or block). Pass each in the facts file "
        'under "defaults.events": {event_date (YYYY-MM-DD), kind (default or payment_delay), '
        "description (short, as published)}, every field agent_found with source_url, fetched_at "
        'and a short quote (the exact words from the page, no paraphrase, at most 300 characters). If you checked and found none, give "defaults.history_status" as '
        "not_found with a source_url of the page you checked; if you could not read the source, "
        "as not_checked with no source."),
    "payment_status": (
        "Payment-status disclosures not given. Look for the Issuer's SEBI LODR Regulation 57 "
        "certificates on BSE or NSE (bseindia.com, nseindia.com). Pass each under "
        '"defaults.payment_status": {due_date (YYYY-MM-DD), status (short text as filed, for '
        "example paid on time, delayed, not paid)}, every field agent_found with source_url, "
        'fetched_at and a short quote (the exact words from the page, no paraphrase, at most 300 characters). If you checked and found none, give '
        '"defaults.payment_status_status" as not_found with a source_url of the page you '
        "checked; if you could not read the source, as not_checked with no source."),
}


_LONE_D = re.compile(r"(?<![A-Za-z0-9+-])D(?![A-Za-z0-9+-])", re.I)


def _stated(fields, name):
    """The value of a stated (ok or agent_found) field, or None."""
    field = fields.get(name)
    if isinstance(field, dict) and field.get("status") in ratings_module.STATED:
        return field.get("value")
    return None


def _default_grade(fields):
    """True when the stated Rating is a D (rating_reader.is_plain_d). A plain D is a default on
    both scales (long and short term), so the instrument is not needed."""
    return rating_reader.is_plain_d(_stated(fields, "rating"))


def derive(ratings, rating_history):
    """Return ([row, ...], [warning, ...]): one rating_default row for each stated default-grade
    Rating (current or older), carrying the Rating's own source, dates and quote. Never invents:
    a default grade with no stated date is left out with a warning."""
    rows, warnings = [], []
    for agency in agencies.all_keys():
        found = [ratings.get(agency) or {}]
        found += [entry["fields"] for entry in rating_history.get(agency, [])]
        for fields in found:
            if not _default_grade(fields):
                text = _stated(fields, "rating")
                if (isinstance(text, str) and len(text) <= rating_reader.MAX_RATING_TEXT
                        and _LONE_D.search(text)):
                    warnings.append(
                        "{} published the Rating {!r}, which has a D that was not read as a "
                        "default grade. Check it against the agency's page.".format(
                            agencies.display_name(agency), text))
                continue
            day = _stated(fields, "rating_date")
            if day is None:
                warnings.append(
                    "{} published the Rating {} with no date, so it is not in the default "
                    "history.".format(agencies.display_name(agency), _stated(fields, "rating")))
                continue
            text = _stated(fields, "rating")
            rating = fields["rating"]
            instrument = _stated(fields, "instrument")
            instrument = instrument.strip() if isinstance(instrument, str) else None
            row = {"event_date": dict(fields["rating_date"]),
                   "kind": dict(rating, value="rating_default"),
                   "description": dict(rating, value="Rating published as {}{} by {}".format(
                       text.strip()[:80], " for " + instrument[:60] if instrument else "",
                       agencies.display_name(agency)))}
            rows.append(row)
    return rows, warnings


def collect(given, ratings, rating_history, run_day):
    """Return (section, notes, warnings).

    given is the whole facts file (or None); run_day is the run day. A group the agent did not speak about is
    not_checked, with a note; it is never not_found, which only the agent can say.
    """
    section = {group: {"state": "not_checked", "check": _not_checked(), "rows": []}
               for group in GROUPS}
    checked = check_defaults(given, run_day)
    from_ratings, warnings = derive(ratings, rating_history)
    notes = []
    warnings = list(warnings)
    if "defaults" not in (given or {}):
        notes.append('The facts file has no "defaults".')
    for group, (given_rows, marker) in checked.items():
        if not given_rows and marker is None:
            notes.append(_ASK[group])  # the agent did not say it looked
        rows = given_rows + (from_ratings if group == "history" else [])
        if group == "payment_status":
            warnings += _contradictions(_tidy(rows, group))
        if (group == "history" and from_ratings and marker is not None
                and marker["status"] == "not_found"):
            warnings.append("The agent reported no defaults or payment delays, but a Rating "
                            "of D is shown in the default history.")
        if rows:
            section[group] = {"state": "found", "check": None, "rows": _tidy(rows, group)}
        elif marker is not None:
            section[group] = {"state": marker["status"], "check": marker, "rows": []}
    return section, notes, warnings


LABELS = {"history": "Default history", "payment_status": "Payment-status disclosures"}


def parts(section):
    """One part for each group (analyze/part.py): found is stated, with every row field as a
    source; not_found has the page checked; not_checked could not be read."""
    found = []
    for group in GROUPS:
        one = section[group]
        sources = part.field_sources(one["check"])
        for row in one["rows"]:
            for field in row.values():
                sources += part.field_sources(field)
        found.append(part.Part(group, LABELS[group], part.of_state(one["state"]),
                               part.unique(sources)))
    return found


def validate(section):
    """Check the bundle's "defaults": {"history": group, "payment_status": group}. A group is
    {"state", "check", "rows"}: found has rows (each exactly the group's fields, stated as ok or
    agent_found, on the group's sites as the facts check accepts them; a history kind is one of
    KINDS or rating_default) and no check; not_found and not_checked have no rows and a check
    field of that status (a not_found one on the group's sites). Raise bundle.ContractError
    naming the fault."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: defaults{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) == set(GROUPS)):
        fail("", "must be a dict with history and payment_status")
    for name, group in section.items():
        where = "." + name
        if not (isinstance(group, dict) and set(group) == {"state", "check", "rows"}
                and isinstance(group["rows"], list)):
            fail(where, 'must be {"state", "check", "rows": [...]}')
        state, check, rows = group["state"], group["check"], group["rows"]
        names, hosts = ROWS[name].names, ROWS[name].hosts
        if state not in ("found", "not_found", "not_checked"):
            fail(where + ".state", "must be found, not_found or not_checked")
        if state == "found":
            if check is not None or not rows:
                fail(where, "found needs rows and no check")
        else:
            if rows or not isinstance(check, dict) or check.get("status") != state:
                fail(where, "{} needs no rows and a check field with that status".format(state))
            bundle.validate_field("defaults.{}.check".format(name), check)
            if state == "not_found" and not facts.on_group_sites(check["source_url"], ROWS[name]):
                fail(where + ".check.source_url", "must be a page of one of {}".format(
                    ", ".join(hosts)))
        for at, row in enumerate(rows):
            here = "{}.rows[{}]".format(where, at)
            if not (isinstance(row, dict) and set(row) == set(names)):
                fail(here, "must be a dict of the fields {}".format(", ".join(names)))
            for key, field in row.items():
                bundle.validate_field("defaults.{}[{}].{}".format(name, at, key), field)
                if field["status"] not in bundle.HAS_VALUE:
                    fail("{}.{}".format(here, key),
                         "must be ok or agent_found, got {}".format(field["status"]))
                if not facts.on_group_sites(field["source_url"], ROWS[name]):
                    fail("{}.{}.source_url".format(here, key), "must be a page of one of {}"
                         .format(", ".join(hosts)))
            if name == "history" and row["kind"]["value"] not in KINDS + ("rating_default",):
                fail(here + ".kind", "must be one of {}".format(
                    ", ".join(KINDS + ("rating_default",))))
