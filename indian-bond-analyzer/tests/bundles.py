"""A complete, valid bundle for tests: the envelope and every section, each with the least it
can hold (nothing checked, nothing found). Written out by hand, not made by the analyzers, so a
test of the contract does not lean on the code that builds a section. The ids, labels and fixed
texts the contract names are imported from the modules that own them (constants only, no
builder is called)."""

import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
from analyze import defaults, news, risk, signals  # noqa: E402

_NOT_CHECKED = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


def empty_sections():
    """Every section key with a valid, empty value."""
    return {
        "ratings": {},
        "rating_history": {},
        "rating_ages": {},
        "rating_comparison": {"pairs": [], "conflicts": []},
        "defaults": {group: {"state": "not_checked", "check": dict(_NOT_CHECKED), "rows": []}
                     for group in defaults.GROUPS},
        "trust_signals": [{"id": name, "state": "not_fired", "fact": "",
                           "why": "A neutral line.", "evidence": [], "reason": None}
                          for name in signals.IDS],
        "stated_warnings": {"state": "not_checked", "items": [], "checked": []},
        "issuer_filings": {"state": "not_checked", "as_of": "2026-12-17", "items": [],
                           "checked": None},
        "group_entities": {"state": "not_checked", "as_of": "2026-12-17", "entities": [],
                           "checked": None, "lists": [], "more": [],
                           "parent_checked": None},
        "earlier_bonds": {"state": "not_checked", "as_of": "2026-12-17", "bonds": [],
                          "complete": None, "checked": None},
        "financials": {"applies": False, "issuer_type": None, "period_end": None,
                       "period_label": None, "as_of": None, "metrics": []},
        "issue_purpose": {
            "applies": False, "issuer_type": None,
            "stated": {"state": "not_checked", "source_url": None, "fetched_at": None,
                       "issue_date": None, "issue_size": None, "objects": [], "classes": []},
            "earlier_issues": {"state": "not_checked", "source_url": None, "fetched_at": None,
                               "issues": []},
            "checks": [], "old_data": False},
        "news": {"state": "not_checked", "as_of": "2026-12-17",
                 "message": news.NOT_CHECKED_MESSAGE,
                 "checked": None, "groups": []},
        "data_coverage": {
            "sections": [{"id": name, "label": label, "usable": False, "reason": "Nothing checked."}
                         for name, label in risk.COVERAGE],
            "usable": 0, "total": len(risk.COVERAGE)},
        "risk": {"applies": True, "band": "Insufficient data", "score": None, "breakdown": [],
                 "reason": risk.NO_RATING_REASON},
        "exchange_ratings": [],
        "searches": [],
    }


def full_bundle(isin="INE000000000", **sections):
    """A new bundle with every section, the given ones in place of the empty ones."""
    data = bundle.new_bundle(isin)
    data.update(empty_sections())
    data.update(sections)
    return data
