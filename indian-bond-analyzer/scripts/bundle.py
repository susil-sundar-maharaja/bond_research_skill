"""The data contract: every field has value, source_url, fetched_at, status; and the bundle's
envelope (isin, created_at, fields, name_mismatch, warnings, notes). Warnings are sentences for
the Reader only: anything a script acts on is data (name_mismatch here, the ages in the sections).

Each bundle section (ratings, Trust signals, Financials, ...) owns its own contract in its
analyze/ module; scripts/sections.py lists them and checks a whole bundle. This module imports
nothing from analyze/, so every section can use the field contract and the helpers below."""

import datetime
import math
import re
from urllib.parse import urlparse

STATUSES = ("ok", "not_found", "error", "agent_found", "not_checked")
KEYS = {"value", "source_url", "fetched_at", "status"}
# Statuses where value must be present, and where source_url / fetched_at are required.
HAS_VALUE = ("ok", "agent_found")
NEEDS_SOURCE = ("ok", "agent_found", "not_found")


MAX_QUOTE = 300


class ContractError(Exception):
    pass


def new_bundle(isin):
    """A new envelope: isin, created_at (now, UTC), empty fields, no name_mismatch, and empty
    warnings and notes. The sections add their own keys (scripts/sections.py)."""
    created = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return {"isin": isin, "created_at": created, "fields": {}, "name_mismatch": None,
            "warnings": [], "notes": []}


def valid_url(text):
    """True when text is an http(s) URL with a host and no whitespace."""
    if not isinstance(text, str) or re.search(r"\s", text):
        return False
    try:
        parts = urlparse(text)
    except ValueError:  # for example an unclosed [ in the host
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
DATETIME = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T")


def _parse_datetime(text):
    """Return a timezone-aware datetime, or None if text is not one."""
    if not isinstance(text, str) or not DATETIME.match(text):
        return None
    if text.endswith(("Z", "z")):  # 3.10 could not parse a trailing Z; kept so lowercase "z" also works
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.utcoffset() is not None else None


def parse_date(text):
    """Return a date or a timezone-aware datetime, or None if text is neither."""
    if isinstance(text, str) and DATE.match(text):
        try:
            return datetime.date.fromisoformat(text)
        except ValueError:
            return None
    return _parse_datetime(text)


# Small slack for clock drift; a bare date may be one day ahead of UTC (India is UTC+5:30).
CLOCK_SLACK = datetime.timedelta(minutes=5)


def _in_future(moment):
    # The WALL clock on purpose, not the run clock (scripts/clock.py): a bundle is checked again
    # whenever report.py renders a saved one, maybe days after its run, and the bundle does not
    # carry its run day. A fetch date or created_at after the real now is wrong on any day.
    now = datetime.datetime.now(datetime.timezone.utc)
    if isinstance(moment, datetime.datetime):
        return moment > now + CLOCK_SLACK
    return moment > now.date() + datetime.timedelta(days=1)


def _empty_value(value):
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict)):
        return not value
    if isinstance(value, float):
        return math.isnan(value) or math.isinf(value)
    return False


def _fail(name, key, reason):
    raise ContractError("Field '{}': {} {}".format(name, key, reason))


def validate_field(name, field):
    if not isinstance(field, dict):
        _fail(name, "field", "must be a dict")
    status = field.get("status")
    allowed = KEYS | ({"quote"} if status == "agent_found" else set())
    for key in sorted(allowed - field.keys()):
        _fail(name, key, "is missing")
    for key in sorted(field.keys() - allowed):
        _fail(name, key, "is not allowed")
    if status not in STATUSES:
        _fail(name, "status", "must be one of {}, got {!r}".format(", ".join(STATUSES), status))

    if status in HAS_VALUE:
        if field["value"] is None or _empty_value(field["value"]):
            _fail(name, "value", "must not be empty, NaN or infinite for status {}".format(status))
    elif field["value"] is not None:
        _fail(name, "value", "must be None for status {}".format(status))
    validate_source(name, status, field["source_url"], field["fetched_at"],
                    field["quote"] if status == "agent_found" else NO_QUOTE)


NO_QUOTE = object()  # validate_source: the item has no quote of its own


def validate_source(name, status, source_url, fetched_at, quote=NO_QUOTE):
    """The field contract for the page a fact or an item was read on, without a value: the
    source_url and fetched_at a status needs, and the quote when one is given (an agent_found
    field always has one). status must be one of STATUSES. Raise ContractError, worded as for
    a field named name."""
    needed = status in NEEDS_SOURCE
    if (needed or source_url is not None) and not valid_url(source_url):
        _fail(name, "source_url", "must be a valid http/https URL for status {}".format(status))
    if needed or fetched_at is not None:
        fetched = parse_date(fetched_at)
        if fetched is None:
            _fail(name, "fetched_at", "must be a valid ISO 8601 date for status {}".format(status))
        if _in_future(fetched):
            _fail(name, "fetched_at", "is in the future: {}. Use the date the page was fetched, "
                  "not a review, maturity or other date from the document".format(fetched_at))
    if quote is not NO_QUOTE:
        if not isinstance(quote, str) or not quote.strip():
            _fail(name, "quote", "must be a non-empty string for status agent_found")
        if len(quote) > MAX_QUOTE:
            _fail(name, "quote", "must be at most {} characters: quote the exact words that "
                  "matter, not a whole paragraph".format(MAX_QUOTE))
        if is_shortened(quote):
            _fail(name, "quote", SHORTENED)


SHORTENED = ('must be the exact words of the page, never shortened with "...": quote one '
             "unbroken piece of the text")


def is_shortened(quote):
    """True when the quote leaves words out."""
    return "..." in quote or "\u2026" in quote


def validate_bundle(bundle):
    """Check the envelope only: isin, created_at, fields (each with the field contract),
    name_mismatch, warnings and notes. It does not look at any section; the whole-bundle check
    is sections.validate, which calls this first."""
    if not isinstance(bundle, dict):
        raise ContractError("Bundle: must be a dict")
    for key in ("isin", "created_at", "fields", "name_mismatch"):
        if key not in bundle:
            raise ContractError("Bundle: {} is missing".format(key))
    if not isinstance(bundle["isin"], str) or not bundle["isin"].strip():
        raise ContractError("Bundle: isin must be a non-empty string")
    created = _parse_datetime(bundle["created_at"])
    if created is None:
        raise ContractError("Bundle: created_at must be a timezone-aware ISO 8601 datetime")
    if _in_future(created):
        raise ContractError("Bundle: created_at is in the future: {}".format(bundle["created_at"]))
    if not isinstance(bundle["fields"], dict):
        raise ContractError("Bundle: fields must be a dict")
    for key in ("warnings", "notes"):
        lines = bundle.get(key)
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            raise ContractError("Bundle: {} must be a list of strings".format(key))
    for name, field in bundle["fields"].items():
        validate_field(name, field)
    _validate_name_mismatch(bundle["name_mismatch"], bundle["fields"].get("issuer_name"))


def _validate_name_mismatch(mismatch, issuer_name):
    """null, or {"given": the name the Reader gave (text, may be empty), "found": the stated
    issuer_name}: the Name mismatch as data (analyze/resolve.py), so nothing reads it out of
    the warning sentence."""
    if mismatch is None:
        return
    if not (isinstance(mismatch, dict) and set(mismatch) == {"given", "found"}
            and isinstance(mismatch["given"], str) and isinstance(mismatch["found"], str)):
        raise ContractError('Bundle: name_mismatch must be null or {"given": text, '
                            '"found": text}')
    if not (isinstance(issuer_name, dict) and issuer_name.get("status") in HAS_VALUE
            and issuer_name["value"] == mismatch["found"]):
        raise ContractError("Bundle: name_mismatch.found must be the stated issuer_name")
