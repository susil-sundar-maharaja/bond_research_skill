"""Characterization snapshots: every facts fixture the run tests use, through run.main with a
pinned run day and a fake web. The exit code, the error text and the whole bundle (created_at
masked) must stay exactly as saved under tests/fixtures/snapshots/.

These guard refactors that must not change behaviour. When a change is meant to alter a bundle,
regenerate with SNAPSHOT_UPDATE=1 and review the diff of the saved files.
"""

import contextlib
import datetime
import glob
import io
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import run  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402
from tests import infomerics_pdfs

FIXTURES = os.path.join(TESTS, "fixtures")
SNAPSHOTS = os.path.join(FIXTURES, "snapshots")
TODAY = datetime.date(2026, 12, 17)
UPDATE = os.environ.get("SNAPSHOT_UPDATE") == "1"
FOLDERS = ("found", "defaults", "financials", "purpose", "signals", "news", "risk")

ACUITE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"
ACUITE_OLD_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/1st_Sep_25"
ACUITE_SEARCH = "https://connect.acuite.in/company-search?query=icl%20fincorp"
INFOMERICS_URL = "https://infomerics.com/admin/uploads/x.pdf"
ICRA_URL = "https://www.icra.in/Rationale/x"


def _bytes(*path):
    with open(os.path.join(FIXTURES, *path), "rb") as f:
        return f.read()


def _facts(*path):
    return json.loads(_bytes(*path))


def _icra(symbol, instrument, date):
    def field(value):
        return {"value": value, "source_url": ICRA_URL, "fetched_at": "2026-12-15",
                "status": "agent_found", "quote": "SYNTHETIC: " + str(value)[:40]}
    return {"rating": field(symbol), "instrument": field(instrument),
            "rating_date": field(date)}


def _cases():
    """(name, isin, facts or None, pages) for every snapshot."""
    cases = []
    for folder in FOLDERS:
        for path in sorted(glob.glob(os.path.join(FIXTURES, folder, "*.json"))):
            isin = os.path.splitext(os.path.basename(path))[0]
            cases.append(("{}_{}".format(folder, isin), isin, _facts(folder, isin + ".json"), {}))
    html = _bytes("acuite", "icl_fincorp_2026-03-09.html")
    old = html.replace(b"March 09, 2026", b"September 01, 2025").replace(
        b"ACUITE BBB- | Stable | Reaffirmed", b"ACUITE BB+ | Stable | Assigned")
    icl = "INE01CY077R3"
    cases.append(("ratings_acuite_page", icl,
                  dict(_facts("found", icl + ".json"), rating_pages={"acuite": ACUITE_URL}),
                  {ACUITE_URL: page(html)}))
    cases.append(("ratings_acuite_history_and_icra", icl,
                  dict(_facts("found", icl + ".json"),
                       rating_pages={"acuite": [ACUITE_URL, ACUITE_OLD_URL]},
                       ratings={"icra": _icra("[ICRA]BBB-", "NCD", "2026-01-15")}),
                  {ACUITE_URL: page(html), ACUITE_OLD_URL: page(old)}))
    cases.append(("ratings_acuite_search", icl, _facts("found", icl + ".json"),
                  {ACUITE_SEARCH: page(_bytes("acuite", "company_search_icl_fincorp.json"))}))
    cases.append(("ratings_no_facts", icl, None, {}))
    for name, isin, pdf in (("capri", "INE180C07072", "capri_global_2025-05-09.pdf"),
                            ("trust", "INE723X07141", "trust_investment_2025-09-24.pdf"),
                            ("embassy", "INE069I07454", "embassy_developments_2025-09-09.pdf")):
        if not infomerics_pdfs.PRESENT:
            break
        cases.append(("ratings_infomerics_" + name, isin,
                      {"isin": isin, "fields": {}, "rating_pages": {"infomerics": INFOMERICS_URL}},
                      {INFOMERICS_URL: (200, {}, _bytes("infomerics", pdf))}))
    return cases


class SnapshotTest(unittest.TestCase):
    def run_case(self, isin, found, pages):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bundle.json")
            req = os.path.join(tmp, "requirements.txt")
            with open(req, "w") as f:
                f.write("")
            argv = [isin, "--out", out]
            if found is not None:
                path = os.path.join(tmp, "found.json")
                with open(path, "w") as f:
                    json.dump(found, f)
                argv += ["--found", path]
            fetcher, _ = make_fetcher(pages, os.path.join(tmp, "cache"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = run.main(argv, requirements_path=req, fetcher=fetcher, today=TODAY)
            data = None
            if os.path.exists(out):
                with open(out) as f:
                    data = json.load(f)
                data["created_at"] = "<masked>"
            text = json.dumps({"exit": code, "stderr": err.getvalue(), "bundle": data},
                              indent=1, sort_keys=True, ensure_ascii=False)
            return text.replace(tmp, "<tmp>") + "\n"

    def test_every_fixture_gives_the_saved_bundle(self):
        cases = _cases()
        self.assertGreater(len(cases), 25)
        for name, isin, found, pages in cases:
            with self.subTest(name):
                got = self.run_case(isin, found, pages)
                path = os.path.join(SNAPSHOTS, name + ".json")
                if UPDATE:
                    os.makedirs(SNAPSHOTS, exist_ok=True)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(got)
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(got, f.read())


if __name__ == "__main__":
    unittest.main()
