"""The run clock: the one place a run judges dates. Every date check of a run counts to the run
day (a UTC date, like created_at; run.py picks it once, tests pin it), never to the wall clock.

- is_date: a real date written YYYY-MM-DD.
- last_day: the latest date a source may state, the day after the run day (India is up to a day
  ahead of UTC). A later date is "after today".
- a_year_before, add_months: calendar arithmetic (29 February a year back is 28 February; a day
  past a shorter month's end is cut to that end).
- age / is_old: rules.md rule 8. A date more than 12 calendar months before the run day is old;
  exactly 12 months is not.

The eval harness may judge a run as of an earlier evidence day (evidence_day; run.main as_of):
the day passed around is then an EvidenceDay, a date that also carries checked_on, the real run
day. Every age and window counts to the evidence day, which is a calendar day given exactly (no
day of slack: last_day is the day itself); every fetch date counts to the day the pages were
read (last_fetch_day). after_words names a date after last_day in a message.

Two other clocks are not this one: fetch/ keeps its own cache clock, and bundle.py checks that a
fetch date or created_at is not in the future by the wall clock (a saved bundle may be checked
again on a later day). This module imports nothing of the skill, so any module may use it.
"""

import calendar
import datetime
import re

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# How old a dated thing is on the run day: within 12 months, older, no date, or after last_day.
AGES = ("current", "old", "undated", "future")


def is_date(text):
    """True when text is a real date written YYYY-MM-DD."""
    if not (isinstance(text, str) and _DATE.fullmatch(text)):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


class EvidenceDay(datetime.date):
    """The evidence day of a run checked on a later day (evidence_day): a date, so every age and
    window counts to it, that also carries checked_on, the run day the pages were read."""

    def __new__(cls, *args, checked_on=None):
        day = super().__new__(cls, *args)
        day.checked_on = checked_on
        return day

    def __reduce__(self):  # a copy keeps checked_on
        return _evidence_day, (self.isoformat(), self.checked_on)

    # A day worked out from an evidence day is a plain date: it never passes for a plain run day
    # with checked_on silently lost (review of ADR 0005).
    def _plain(self):
        return datetime.date(self.year, self.month, self.day)

    def __add__(self, other):
        return self._plain() + other

    __radd__ = __add__

    def __sub__(self, other):
        return self._plain() - other

    def replace(self, *args, **kwargs):
        return self._plain().replace(*args, **kwargs)


def _evidence_day(as_of, checked_on):
    return EvidenceDay(*datetime.date.fromisoformat(as_of).timetuple()[:3], checked_on=checked_on)


def evidence_day(as_of, run_day):
    """The day a run judges its evidence by: run_day itself (a plain date) when as_of is None or
    not before it, else as_of as an EvidenceDay that remembers run_day."""
    if as_of is None or as_of >= run_day:
        return run_day
    return EvidenceDay(as_of.year, as_of.month, as_of.day, checked_on=run_day)


def checked_on(day):
    """The run day an evidence day was checked on (EvidenceDay), else None."""
    return getattr(day, "checked_on", None)


def from_bundle(as_of, checked=None):
    """The day a bundle section was judged by, from its as_of and optional checked_on
    (YYYY-MM-DD): an EvidenceDay when checked_on is given. Raise ValueError when either is not a
    date or checked_on is not after as_of."""
    if not is_date(as_of) or (checked is not None and not is_date(checked)):
        raise ValueError("not a date")
    day = datetime.date.fromisoformat(as_of)
    if checked is None:
        return day
    if checked <= as_of:
        raise ValueError("checked_on is not after as_of")
    return evidence_day(day, datetime.date.fromisoformat(checked))


def last_day(run_day):
    """The latest date a source may state, as YYYY-MM-DD: the day after the run day (an evidence
    day is a calendar day given exactly, so for it the day itself)."""
    if checked_on(run_day) is not None:
        return run_day.isoformat()
    return (run_day + datetime.timedelta(days=1)).isoformat()


def after_words(run_day):
    """How a date after last_day is named in a message: "after today", or for an evidence day
    "after Data as of (YYYY-MM-DD)"."""
    if checked_on(run_day) is not None:
        return "after Data as of ({})".format(run_day.isoformat())
    return "after today"


def last_fetch_day(run_day):
    """The latest date a page may say it was fetched, as YYYY-MM-DD: the day after the day the
    pages were read (the run day; for an evidence day, the day it was checked on)."""
    return last_day(checked_on(run_day) or run_day)


def a_year_before(day):
    """The same day a year earlier; a year before 29 February is 28 February."""
    try:
        return day.replace(year=day.year - 1)
    except ValueError:
        return day.replace(year=day.year - 1, day=28)


def add_months(day, months):
    """day (a date, or YYYY-MM-DD) moved by months (may be negative), the day kept or cut to the
    end of a shorter month."""
    if isinstance(day, str):
        day = datetime.date.fromisoformat(day)
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return datetime.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def is_old(day, run_day):
    """True when day (YYYY-MM-DD) is more than 12 calendar months before the run day."""
    return datetime.date.fromisoformat(day) < a_year_before(run_day)


def age(day, run_day):
    """One of AGES for day (YYYY-MM-DD, or None for no date) on the run day."""
    if day is None:
        return "undated"
    if day > last_day(run_day):
        return "future"
    return "old" if is_old(day, run_day) else "current"
