"""The pass bar. All thresholds are in THRESHOLDS. The first guess of 70 percent was revisited
after the eval runs of 2026-12-19/20: the user set it to 60 percent (5 defaulted cases, so one
case moves the share by 20 points)."""

import paths  # noqa: F401
import case

THRESHOLDS = {
    "defaulted_flagged_pct": 60,  # at least this share of defaulted cases is flagged
    "safe_high_max": 0,           # safe cases that show the High Risk band
    "unsourced_max": 0,           # numbers without a source, across all cases
    "relevant_signals": list(case.SIGNAL_IDS),  # optional global filter on a case's signals_any
}


def _flagged(row, relevant):
    """Elevated or High, or a Trust signal that fired, that the case expects (its signals_any)
    and that is on the relevant list."""
    expected = set(row.get("expected_signals", ())) & set(relevant)
    return row["band"] in ("Elevated", "High") or bool(set(row["fired"]) & expected)


# A case's own expected flag (flags_present) is what the defaulted share measures, so it never
# fails the bar a second time; every other grader must pass (user decision 2026-12-20).
SHARE_GRADERS = ("flags_present",)


def _failed_graders(row):
    """The graders that fail the bar for this case: every failed grader but the share's."""
    named = row.get("graders")
    if not named:
        return [] if row["graders_ok"] else ["grader"]
    return [name for name, one in named.items() if not one["ok"] and name not in SHARE_GRADERS]


def defaulted_flagged_pct(rows, relevant=None):
    relevant = THRESHOLDS["relevant_signals"] if relevant is None else relevant
    defaulted = [r for r in rows if r["group"] == "defaulted"]
    if not defaulted:
        return None
    return 100.0 * sum(1 for r in defaulted if _flagged(r, relevant)) / len(defaulted)


def judge(rows, thresholds=None):
    """rows: one dict per case: id, group, band, fired (Trust signal ids), graders_ok, unsourced.
    Returns {pass, failures, defaulted_flagged_pct, safe_high_count, unsourced_numbers}."""
    limits = dict(THRESHOLDS, **(thresholds or {}))
    pct = defaulted_flagged_pct(rows, limits["relevant_signals"])
    safe_high = sum(1 for r in rows if r["group"] == "safe" and r["band"] == "High")
    unsourced = sum(r["unsourced"] for r in rows)
    failures = []
    if pct is None:
        failures.append("no defaulted case was run, so the defaulted share cannot be judged")
    elif pct < limits["defaulted_flagged_pct"]:
        failures.append("defaulted cases flagged {:.0f} percent, below {}".format(
            pct, limits["defaulted_flagged_pct"]))
    if safe_high > limits["safe_high_max"]:
        failures.append("{} safe case(s) show High".format(safe_high))
    if unsourced > limits["unsourced_max"]:
        failures.append("{} unsourced number(s)".format(unsourced))
    for r in rows:
        bad = _failed_graders(r)
        if bad:
            failures.append("a grader failed for case {}: {}".format(r["id"], ", ".join(bad)))
    return {"pass": not failures, "failures": failures, "defaulted_flagged_pct": pct,
            "safe_high_count": safe_high, "unsourced_numbers": unsourced}
