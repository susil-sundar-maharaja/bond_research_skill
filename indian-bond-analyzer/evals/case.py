"""A golden case: evals/cases/<id>/case.json, facts.json and an optional pages/ folder (see
evals/README.md). load(folder) checks the case and gives a Case; CaseError names the fault.

snapshot_date is the evidence day of the case's run: run_evals.py passes it to run.main as as_of,
so every age and window counts to it while every fetch date counts to the real run day."""

import collections
import datetime
import json
import os
import re

import paths  # noqa: F401
import bundle
from analyze import risk, signals

GROUPS = ("defaulted", "safe", "borderline")
BANDS = risk.BANDS[:4]  # Low < Moderate < Elevated < High
SIGNAL_IDS = tuple(signals.TITLES)
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
KEYS = {"id", "isin", "issuer", "group", "default_date", "snapshot_date", "expected",
        "why_chosen", "sources"}
EXPECTED_KEYS = {"max_band", "min_band", "signals_any", "note"}
INDEX = "index.json"
MAX_SIGNALS = 4  # more makes a defaulted case too easy to flag

Case = collections.namedtuple("Case", "id isin issuer group default_date snapshot_date expected "
                                       "why_chosen sources folder facts_path pages")


class CaseError(Exception):
    pass


def _date(text):
    try:
        return datetime.date.fromisoformat(text) if isinstance(text, str) and \
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) else None
    except ValueError:
        return None


def _text(data, key):
    if not (isinstance(data.get(key), str) and data[key].strip()):
        raise CaseError("{} must be a non-empty text".format(key))
    return data[key]


def _check(data, folder_name):
    if not isinstance(data, dict) or set(data) != KEYS:
        raise CaseError("case.json must be an object with exactly: {}".format(
            ", ".join(sorted(KEYS))))
    if not (isinstance(data["id"], str) and ID.fullmatch(data["id"])):
        raise CaseError("id must be letters, digits, _ or - (no path characters)")
    if data["id"] != folder_name:
        raise CaseError("id {!r} must equal the folder name {!r}".format(data["id"], folder_name))
    for key in ("isin", "issuer", "why_chosen"):
        _text(data, key)
    if data["group"] not in GROUPS:
        raise CaseError("group must be one of {}".format(", ".join(GROUPS)))
    snapshot = _date(data["snapshot_date"])
    if snapshot is None:
        raise CaseError("snapshot_date must be YYYY-MM-DD")
    if data["group"] == "defaulted":
        default = _date(data["default_date"])
        if default is None:
            raise CaseError("default_date must be YYYY-MM-DD for a defaulted case")
        if snapshot >= default:
            raise CaseError("snapshot_date must be before default_date")
    elif data["default_date"] is not None:
        raise CaseError("default_date must be null unless the group is defaulted")
    expected = data["expected"]
    if not isinstance(expected, dict) or not set(expected) <= EXPECTED_KEYS:
        raise CaseError("expected may hold only: {}".format(", ".join(sorted(EXPECTED_KEYS))))
    for key in ("max_band", "min_band"):
        if key in expected and expected[key] not in BANDS:
            raise CaseError("expected.{} must be one of {}".format(key, ", ".join(BANDS)))
    if "min_band" in expected and "max_band" in expected and \
            BANDS.index(expected["min_band"]) > BANDS.index(expected["max_band"]):
        raise CaseError("expected.min_band is above expected.max_band")
    if "signals_any" in expected:
        some = expected["signals_any"]
        if not (isinstance(some, list) and some and all(s in SIGNAL_IDS for s in some)):
            raise CaseError("expected.signals_any must list Trust signal ids: {}".format(
                ", ".join(SIGNAL_IDS)))
    if len(expected.get("signals_any") or ()) > MAX_SIGNALS:
        raise CaseError("expected.signals_any may list at most {} signals".format(MAX_SIGNALS))
    if data["group"] == "defaulted" and not expected.get("signals_any"):
        raise CaseError("a defaulted case must give expected.signals_any (the Trust signals "
                        "that should fire before the default)")
    if "note" in expected and not isinstance(expected["note"], str):
        raise CaseError("expected.note must be text")
    sources = data["sources"]
    if not (isinstance(sources, list) and sources and all(bundle.valid_url(s) for s in sources)):
        raise CaseError("sources must be a non-empty list of http(s) URLs")


def _pages(folder):
    """{url: bytes} from pages/index.json (url -> file name inside pages/)."""
    root = os.path.join(folder, "pages")
    index = os.path.join(root, INDEX)
    if not os.path.exists(index):
        return {}
    try:
        with open(index, encoding="utf-8") as f:
            mapping = json.load(f)
    except (OSError, ValueError) as error:
        raise CaseError("pages/index.json cannot be read: {}".format(error))
    if not isinstance(mapping, dict):
        raise CaseError("pages/index.json must map a URL to a file name")
    pages = {}
    for url, name in mapping.items():
        path = os.path.realpath(os.path.join(root, str(name)))
        if not bundle.valid_url(url) or not isinstance(name, str) \
                or os.path.dirname(path) != os.path.realpath(root) or not os.path.isfile(path):
            raise CaseError("pages/index.json entry {!r} must name a file inside pages/".format(url))
        with open(path, "rb") as f:
            pages[url] = f.read()
    return pages


def load(folder):
    folder = os.path.abspath(folder)
    try:
        with open(os.path.join(folder, "case.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as error:
        raise CaseError("case.json cannot be read: {}".format(error))
    _check(data, os.path.basename(folder))
    facts = os.path.join(folder, "facts.json")
    if not os.path.isfile(facts):
        raise CaseError("facts.json is missing")
    return Case(folder=folder, facts_path=facts, pages=_pages(folder), **data)


def load_all(cases_dir, only=None):
    """Every case in cases_dir, sorted by id; only (a list of ids) keeps those, and an unknown id
    is an error. A bad case raises CaseError naming it."""
    found = []
    if os.path.isdir(cases_dir):
        for name in sorted(os.listdir(cases_dir)):
            folder = os.path.join(cases_dir, name)
            if os.path.isdir(folder):
                try:
                    found.append(load(folder))
                except CaseError as error:
                    raise CaseError("case {}: {}".format(name, error))
    if only:
        known = {c.id for c in found}
        missing = [i for i in only if i not in known]
        if missing:
            raise CaseError("no such case: {}".format(", ".join(missing)))
        found = [c for c in found if c.id in only]
    return found
