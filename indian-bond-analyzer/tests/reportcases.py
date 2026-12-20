"""Bundles for the report tests: every case runs run.main over the facts fixtures with a fake
web (no network), like tests/test_snapshots.py, and gives the validated bundle."""

import contextlib
import datetime
import io
import json
import os
import sys
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import run  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402

FIXTURES = os.path.join(TESTS, "fixtures")
TODAY = datetime.date(2026, 12, 17)
LATER = datetime.date(2028, 6, 1)  # Ratings and figures dated 2026 are then older than a year
# The ICRA Rating (2026-06-01) is still within a year, the issue purpose figures (newest
# 2026-03-31) are not.
PURPOSE_OLD = datetime.date(2027, 5, 1)

NBFC = "INE296A07RS9"
COMPANY = "INE081A08314"
GOVERNMENT = "IN0020230085"
PSU = "INE733E07KI9"
BANK = "INE062A08231"
HFC = "INE115A07QA1"
ICL = "INE01CY077R3"

# name -> (isin, facts folders merged in order, --issuer, run day)
CASES = {
    "company": (COMPANY, ["risk"], None, TODAY),
    "nbfc_everything": (NBFC, ["found", "risk", "signals", "purpose", "news"], None, TODAY),
    "government": (GOVERNMENT, ["risk"], None, TODAY),
    "insufficient": (PSU, ["risk"], None, TODAY),
    "nothing_checked": (ICL, [], None, TODAY),
    "figures": (HFC, ["found", "financials"], None, TODAY),
    "figures_company": (COMPANY, ["risk", "financials"], None, TODAY),
    "defaults": (NBFC, ["found", "defaults"], None, TODAY),
    "bank": (BANK, ["risk"], None, TODAY),
    "old_and_mismatch": (COMPANY, ["risk", "financials"], "Totally Different Limited", LATER),
    "no_news": (HFC, ["found", "news"], None, TODAY),
    "acuite_script": (ICL, ["found"], None, TODAY),  # read from an Acuite page by script: ok
    "purpose_old": (COMPANY, ["risk", "purpose"], None, PURPOSE_OLD),
    "rating_undated": (COMPANY, ["risk"], None, TODAY),
    "rating_future": (COMPANY, ["risk"], None, TODAY),
    "financials_undated": (COMPANY, ["risk", "financials"], None, TODAY),
    "financials_future": (COMPANY, ["risk", "financials"], None, TODAY),
    # two agencies that describe liquidity differently, and a third for another instrument
    "conflict": (NBFC, ["found", "risk", "signals"], None, TODAY),
}


def _no_rating_date(found):
    del found["ratings"]["icra"]["rating_date"]


def _future_rating_date(found):
    day = (TODAY + datetime.timedelta(days=5)).isoformat()
    found["ratings"]["icra"]["rating_date"].update(value=day, quote="SYNTHETIC: " + day)


def _no_period_end(found):
    del found["financials"]["period_end"]


def _future_period_end(found):
    found["financials"]["period_end"] = (TODAY + datetime.timedelta(days=5)).isoformat()


def _agent_field(value, url):
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": "SYNTHETIC: " + str(value)[:40]}


def _conflicting_reasons(found):
    icra, crisil = "https://www.icra.in/Rationale/x", "https://www.crisilratings.com/x"
    found["ratings"]["crisil"]["strengths"] = _agent_field(["Liquidity is adequate"], crisil)
    found["ratings"]["icra"]["weaknesses"] = _agent_field(["Liquidity is stretched"], icra)
    care = "https://www.careratings.com/x"
    found["ratings"]["care"] = {"rating": _agent_field("CARE A1+", care),
                                "instrument": _agent_field("Commercial paper", care),
                                "rating_date": _agent_field("2026-05-01", care)}


# name -> a change made to the merged facts before the run
EDITS = {"rating_undated": _no_rating_date, "rating_future": _future_rating_date,
         "financials_undated": _no_period_end, "financials_future": _future_period_end,
         "conflict": _conflicting_reasons}
ACUITE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"


def facts_for(isin, folders):
    merged = {}
    for folder in folders:
        with open(os.path.join(FIXTURES, folder, isin + ".json")) as f:
            merged.update(json.load(f))
    return merged or None


def _pages(name):
    if name != "acuite_script":
        return {}, {}
    with open(os.path.join(FIXTURES, "acuite", "icl_fincorp_2026-03-09.html"), "rb") as f:
        return {ACUITE_URL: page(f.read())}, {"rating_pages": {"acuite": ACUITE_URL}}


def build(name, extra_argv=()):
    """Run the case; return its bundle (a dict). extra_argv goes after the ISIN."""
    isin, folders, issuer, today = CASES[name]
    pages, more = _pages(name)
    found = facts_for(isin, folders)
    if more:
        found = dict(found, **more)
    if name in EDITS:
        EDITS[name](found)
    with tempfile.TemporaryDirectory() as tmp:
        out, req = os.path.join(tmp, "bundle.json"), os.path.join(tmp, "requirements.txt")
        with open(req, "w") as f:
            f.write("")
        argv = [isin, "--out", out] + list(extra_argv)
        if found is not None:
            path = os.path.join(tmp, "found.json")
            with open(path, "w") as f:
                json.dump(found, f)
            argv += ["--found", path]
        if issuer:
            argv += ["--issuer", issuer]
        fetcher, _ = make_fetcher(pages, os.path.join(tmp, "cache"))
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            code = run.main(argv, requirements_path=req, fetcher=fetcher, today=today)
        if code != 0:
            raise AssertionError("case {} exited {}".format(name, code))
        with open(out) as f:
            return json.load(f)
