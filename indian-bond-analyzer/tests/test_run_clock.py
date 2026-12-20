"""One run clock: every date check of a run judges "after today" by the run day (today=, a UTC
date), never by the wall clock. The run day is pinned in the past, so each date below is fine by
the real clock but after the run day (synthetic test data throughout)."""

import contextlib
import datetime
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

RUN_DAY = datetime.date(2025, 1, 1)
LATER = "2025-06-01"  # after the run day + 1, before the real day
FETCHED = "2024-12-31"  # the pages were read before the run day (a later fetch is refused)
COMPANY = "INE733E07KI9"
BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/x.pdf"
ICRA = "https://www.icra.in/Rationale/x"
CRISIL = "https://www.crisilratings.com/en/regulatory-disclosures/x.html"
ACUITE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"


def agent(value, url):
    return {"value": value, "source_url": url, "fetched_at": FETCHED,
            "status": "agent_found", "quote": "SYNTHETIC: " + str(value)}


def company_fields():
    with open(os.path.join(TESTS, "fixtures", "financials", COMPANY + ".json")) as f:
        fields = json.load(f)["fields"]
    return {name: dict(field, fetched_at=FETCHED) for name, field in fields.items()}


class RunClockCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_with(self, found, pages=None, today=RUN_DAY):
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher(pages or {}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([found["isin"], "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher, today=today)
        return code, err.getvalue()

    def refused(self, found, *words):
        code, err = self.run_with(found)
        self.assertEqual(code, 1, err)
        self.assertIn("after today", err)
        for word in words:
            self.assertIn(word, err)
        self.assertFalse(os.path.exists(self.out))

    def read(self):
        with open(self.out) as f:
            return json.load(f)


class FactsAfterTheRunDayTest(RunClockCase):
    """A date the agent gave that is after the run day is refused, in every section."""

    def test_an_older_rating_action(self):
        row = {"rating_date": agent(LATER, ICRA), "action": agent("Assigned", ICRA),
               "rating": agent("[ICRA]A", ICRA)}
        self.refused({"isin": COMPANY, "fields": {}, "rating_history": {"icra": [row]}},
                     "rating_history.icra[0].rating_date")

    def test_a_default_event(self):
        event = {"event_date": agent(LATER, BSE), "kind": agent("default", BSE),
                 "description": agent("missed an interest payment", BSE)}
        self.refused({"isin": COMPANY, "fields": {}, "defaults": {"events": [event]}},
                     "event_date")

    def test_a_payment_status_disclosure(self):
        row = {"due_date": agent(LATER, BSE), "status": agent("paid on time", BSE)}
        self.refused({"isin": COMPANY, "fields": {}, "defaults": {"payment_status": [row]}},
                     "due_date")

    def test_an_unaccepted_rating(self):
        row = {"rating_date": agent(LATER, CRISIL), "agency": agent("crisil", CRISIL),
               "description": agent("Rating not accepted by the Issuer", CRISIL)}
        self.refused({"isin": COMPANY, "fields": {},
                      "trust_signals": {"unaccepted": [row]}}, "rating_date")

    def test_an_offer_document(self):
        issue = {"status": "agent_found", "source_url": BSE, "fetched_at": FETCHED,
                 "issue_date": LATER, "objects": [{"quote": "Repayment of existing loans"}]}
        self.refused({"isin": COMPANY, "fields": {}, "issue_purpose": {"this_issue": issue}},
                     "issue_date")


class WarnedAfterTheRunDayTest(RunClockCase):
    """A stated date after the run day is not refused here, but is never read as current."""

    def test_a_press_release_page_dated_after_the_run_day_is_not_read(self):
        with open(os.path.join(TESTS, "fixtures", "acuite", "icl_fincorp_2026-03-09.html"),
                  "rb") as f:
            html = f.read()
        found = {"isin": "INE01CY077R3", "fields": {}, "rating_pages": {"acuite": ACUITE_URL}}
        code, err = self.run_with(found, {ACUITE_URL: page(html)},
                                  today=datetime.date(2026, 1, 1))
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["ratings"]["acuite"]["rating"]["status"], "error")
        self.assertTrue(any(ACUITE_URL in note and "after today" in note
                            for note in data["notes"]), data["notes"])

    def test_an_agent_found_rating(self):
        given = {"crisil": {"rating": agent("CRISIL AA", CRISIL),
                            "rating_date": agent(LATER, CRISIL)}}
        code, err = self.run_with({"isin": COMPANY, "fields": {}, "ratings": given})
        self.assertEqual(code, 0, err)
        self.assertTrue(any("CRISIL" in w and "after today" in w for w in self.read()["warnings"]))

    def test_a_financial_figure(self):
        found = {"isin": COMPANY, "fields": company_fields(), "financials": {
            "period_end": LATER, "metrics": {"revenue": agent("Rs. 5 Cr", BSE)}}}
        code, err = self.run_with(found)
        self.assertEqual(code, 0, err)
        self.assertTrue(any("Revenue" in w and "after today" in w
                            for w in self.read()["warnings"]), self.read()["warnings"])


if __name__ == "__main__":
    unittest.main()
