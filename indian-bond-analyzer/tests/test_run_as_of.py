"""The evidence day (run.main as_of=, for the eval harness): a run checked today about the
evidence of an earlier day. Every age and window counts to as_of (Data as of); every fetch date
counts to the real run day, so the pages keep the true day they were read (synthetic test data
throughout, no network)."""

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

import bundle  # noqa: E402
import clock  # noqa: E402
import run  # noqa: E402
from analyze import issuer_filings, news  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 19)   # the real day the pages were read
AS_OF = datetime.date(2025, 7, 31)      # the evidence day: the day before a default
COMPANY = "INE733E07KI9"
BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/synthetic-filing.pdf"
CRISIL = "https://www.crisilratings.com/en/regulatory-disclosures/x.html"
KINARA = ("Intimation of Breach of Covenant in respect of Non-Convertible Debentures under "
          "Regulation 51")


def filing(date, fetched_at="2026-12-19"):
    return {"category": "covenant_breach", "quote": KINARA, "date": date, "source_url": BSE,
            "fetched_at": fetched_at}


def agent(value, url, fetched_at="2026-12-19"):
    return {"value": value, "source_url": url, "fetched_at": fetched_at,
            "status": "agent_found", "quote": "SYNTHETIC: " + str(value)}


class AsOfCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.reports = os.path.join(self.dir, "reports")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_with(self, found, as_of=AS_OF, today=RUN_DAY):
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(dict({"isin": COMPANY, "fields": {}}, **found), f)
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([COMPANY, "--found", path, "--out", self.out,
                             "--report-dir", self.reports],
                            requirements_path=self.req, fetcher=fetcher, today=today,
                            as_of=as_of)
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            return json.load(f)


class EvidenceDayAfterTheRunDayTest(AsOfCase):
    def test_an_evidence_day_after_the_run_day_is_refused_and_leaves_no_bundle(self):
        code, err = self.run_with({}, as_of=datetime.date(2026, 12, 21))
        self.assertEqual(code, run.EXIT_USAGE, err)
        self.assertIn("2026-12-21", err)
        self.assertIn("after the run day", err)
        self.assertFalse(os.path.exists(self.out))
        self.assertFalse(os.path.exists(self.reports))


class WindowsCountToTheEvidenceDayTest(AsOfCase):
    """The 12-month windows and the "not after" dates count to as_of, not to the run day."""

    def test_a_filing_within_12_months_of_the_evidence_day_is_kept(self):
        code, err = self.run_with({"issuer_filings": [filing("2024-08-08", "2025-07-30")]})
        self.assertEqual(code, 0, err)
        section = self.read()["issuer_filings"]
        self.assertEqual(section["state"], "found")
        self.assertEqual([one["date"] for one in section["items"]], ["2024-08-08"])
        self.assertEqual(section["as_of"], "2025-07-31")

    def test_a_filing_more_than_12_months_before_the_evidence_day_is_refused(self):
        code, err = self.run_with({"issuer_filings": [filing("2024-07-30")]})
        self.assertEqual(code, 1, err)
        self.assertIn("2024-07-30 is before 2024-07-31", err)
        self.assertFalse(os.path.exists(self.out))

    def test_an_item_dated_after_the_evidence_day_is_refused_and_says_so(self):
        for found, where in (
                ({"issuer_filings": [filing("2025-08-01")]}, "issuer_filings[0].date"),
                ({"news": {"status": "agent_found", "items": [{
                    "category": "legal_or_default", "outlet": "Business Standard",
                    "date": "2025-08-01", "source_url": "https://www.business-standard.com/x",
                    "fetched_at": "2026-12-19", "quote": "SYNTHETIC missed payment"}]}},
                 "news.items[0].date"),
                ({"defaults": {"events": [{
                    "event_date": agent("2025-08-01", BSE), "kind": agent("default", BSE),
                    "description": agent("missed an interest payment", BSE)}]}},
                 "event_date"),
                ({"rating_history": {"crisil": [{
                    "rating_date": agent("2025-08-01", CRISIL),
                    "action": agent("Downgraded", CRISIL),
                    "rating": agent("CRISIL D", CRISIL)}]}},
                 "rating_date"),
                ({"trust_signals": {"unaccepted": [{
                    "rating_date": agent("2025-08-01", CRISIL), "agency": agent("crisil", CRISIL),
                    "description": agent("Rating not accepted by the Issuer", CRISIL)}]}},
                 "rating_date"),
                ({"issue_purpose": {"this_issue": {
                    "status": "agent_found", "source_url": BSE, "fetched_at": "2026-12-19",
                    "issue_date": "2025-08-01",
                    "objects": [{"quote": "Repayment of existing loans"}]}}},
                 "issue_date")):
            with self.subTest(where):
                code, err = self.run_with(found)
                self.assertEqual(code, 1, err)
                self.assertIn(where, err)
                self.assertIn("2025-08-01 is after Data as of (2025-07-31)", err)
                self.assertFalse(os.path.exists(self.out))

    def test_a_rating_14_months_before_the_run_day_is_current_on_the_evidence_day(self):
        given = {"crisil": {"rating": agent("CRISIL A-/Stable", CRISIL),
                            "rating_date": agent("2025-06-10", CRISIL)}}
        code, err = self.run_with({"ratings": given})
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["rating_ages"], {"crisil": "current"})
        self.assertFalse([w for w in data["warnings"] if "CRISIL" in w and "12 months" in w],
                         data["warnings"])

    def test_a_rating_and_financials_dated_after_the_evidence_day_are_warned_so(self):
        with open(os.path.join(TESTS, "fixtures", "financials", COMPANY + ".json")) as f:
            fields = json.load(f)["fields"]
        found = {"fields": fields,
                 "ratings": {"crisil": {"rating": agent("CRISIL A-/Stable", CRISIL),
                                        "rating_date": agent("2025-08-05", CRISIL)}},
                 "financials": {"period_end": "2025-09-30",
                                "metrics": {"revenue": agent("Rs. 5 Cr", BSE)}}}
        code, err = self.run_with(found)
        self.assertEqual(code, 0, err)
        warnings = self.read()["warnings"]
        for words in ("CRISIL Rating is dated 2025-08-05, which is after Data as of (2025-07-31)",
                      "dated 2025-09-30, which is after Data as of (2025-07-31)"):
            self.assertTrue(any(words in w for w in warnings), (words, warnings))


class FetchDatesCountToTheRunDayTest(AsOfCase):
    """A page read today about the past keeps its true fetch date: fetched_at counts to the run
    day, never to as_of, and is never faked."""

    def test_pages_fetched_on_the_run_day_are_kept_in_every_section_that_checks_the_date(self):
        found = {"issuer_filings": [filing("2024-08-08", "2026-12-19")],
                 "news": {"status": "not_found", "source_url": "https://www.bseindia.com/x",
                          "fetched_at": "2026-12-19"}}
        code, err = self.run_with(found)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["issuer_filings"]["items"][0]["fetched_at"], "2026-12-19")
        self.assertEqual(data["news"]["checked"]["fetched_at"], "2026-12-19")
        for key in ("news", "issuer_filings"):
            self.assertEqual(data[key]["as_of"], "2025-07-31")
            self.assertEqual(data[key]["checked_on"], "2026-12-19")

    def test_a_fetch_date_after_the_run_day_is_still_refused(self):
        # The run day is pinned before the wall clock, so only the run clock can refuse it.
        code, err = self.run_with({"issuer_filings": [filing("2024-08-08", "2026-12-15")]},
                                  today=datetime.date(2026, 12, 10))
        self.assertEqual(code, 1, err)
        self.assertIn("fetched_at 2026-12-15 is after today", err)


class BundleContractTest(unittest.TestCase):
    """The sections that hold the day (news, issuer_filings) hold checked_on only for an evidence
    day, and the contract judges their dates and fetch dates as the run did."""

    DAY = clock.evidence_day(AS_OF, RUN_DAY)

    def sections(self, fetched_at="2026-12-19"):
        given = {"issuer_filings": [filing("2024-08-08", fetched_at)],
                 "news": {"status": "not_found", "source_url": "https://www.bseindia.com/x",
                          "fetched_at": fetched_at}}
        return ((news, news.collect(given, {}, self.DAY)[0]),
                (issuer_filings, issuer_filings.collect(given, {}, self.DAY)[0]))

    def test_a_section_made_on_an_evidence_day_passes(self):
        for module, section in self.sections():
            module.validate(section)

    def test_checked_on_must_be_a_date_after_as_of(self):
        for module, section in self.sections():
            for checked in ("2025-07-31", "2025-07-01", "later"):
                with self.subTest(module.__name__, checked=checked), \
                        self.assertRaisesRegex(bundle.ContractError, "as_of"):
                    module.validate(dict(section, checked_on=checked))

    def test_a_fetch_date_after_checked_on_is_refused(self):
        for module, section in self.sections():
            with self.subTest(module.__name__), self.assertRaises(bundle.ContractError):
                module.validate(dict(section, checked_on="2026-12-01"))


class HeaderTest(AsOfCase):
    """The report names both days: Data as of is the evidence day, and the header says the day
    it was checked on. The file is named by the run day, like created_at."""

    LINE = ("- Data as of: 2025-07-31. Checked on 2026-12-19 (UTC), using only evidence dated "
            "up to 2025-07-31; each fetched date is the day the page was read.")

    def test_the_header_gives_the_evidence_day_and_the_day_it_was_checked_on(self):
        code, err = self.run_with({})
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(self.reports), [COMPANY + "_2026-12-19.md"])
        with open(os.path.join(self.reports, COMPANY + "_2026-12-19.md")) as f:
            lines = f.read().splitlines()
        self.assertIn(self.LINE, lines)
        self.assertEqual([line for line in lines if line.startswith("- Data as of:")],
                         [self.LINE])

    def test_no_evidence_day_or_the_run_day_itself_gives_the_header_and_bundle_of_today(self):
        made = []
        for as_of in (None, RUN_DAY, RUN_DAY + datetime.timedelta(days=1)):
            code, err = self.run_with({}, as_of=as_of)
            self.assertEqual(code, 0, err)
            data = self.read()
            data.pop("created_at")
            with open(os.path.join(self.reports, COMPANY + "_2026-12-19.md")) as f:
                made.append((data, f.read()))
        self.assertEqual(made[0], made[1])
        self.assertEqual(made[0], made[2])
        self.assertNotIn("checked_on", made[0][0]["news"])
        self.assertIn("- Data as of: 2026-12-19 (UTC)\n", made[0][1])


if __name__ == "__main__":
    unittest.main()
