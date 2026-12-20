"""Defaults and servicing history through run.main, for five synthetic test ISINs."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import sections  # noqa: E402
import run  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

DEFAULTER_ONE = "INE296A07RS9"
DEFAULTER_TWO = "INE062A08231"  # also has a CRISIL D Rating
DELAYED = "INE081A08314"
CLEAN = "INE733E07KI9"
UNREACHABLE = "INE115A07QA1"


class RunDefaultsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, isin, fixture=None, edit=None):
        """Run for isin with a defaults fixture (or the facts file `edit` makes of it)."""
        with open(os.path.join(TESTS, "fixtures", "defaults", (fixture or isin) + ".json")) as f:
            found = json.load(f)
        if edit:
            edit(found)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, web = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher)
        self.web = web
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data["defaults"]


def table(group, *names):
    return [tuple(row[name]["value"] for name in names) for row in group["rows"]]


class DefaultedIssuersTest(RunDefaultsCase):
    def test_a_defaulted_issuer_shows_its_events_with_dates_and_sources(self):
        code, err = self.run_bond(DEFAULTER_ONE)
        self.assertEqual(code, 0, err)
        history = self.read()["history"]
        self.assertEqual(history["state"], "found")
        self.assertEqual(table(history, "event_date", "kind"),
                         [("2024-04-01", "default"), ("2024-09-30", "payment_delay")])
        first = history["rows"][0]["kind"]
        self.assertEqual(first["status"], "agent_found")
        self.assertTrue(first["source_url"].startswith("https://www.bseindia.com/"))
        self.assertTrue(first["quote"].startswith("SYNTHETIC"))
        # defaults are read by the agent; the script never requests an exchange page
        self.assertFalse([url for url in self.web.calls if "nseindia" in url or "bseindia" in url])

    def test_the_payment_status_disclosure_of_the_same_issuer_is_shown(self):
        self.run_bond(DEFAULTER_ONE)
        disclosures = self.read()["payment_status"]
        self.assertEqual(table(disclosures, "due_date", "status"),
                         [("2024-04-01", "not paid")])

    def test_a_default_grade_rating_adds_a_rating_default_event_from_the_rating_itself(self):
        code, err = self.run_bond(DEFAULTER_TWO)
        self.assertEqual(code, 0, err)
        history = self.read()["history"]
        self.assertEqual(table(history, "event_date", "kind"),
                         [("2023-11-15", "default"), ("2023-11-20", "rating_default")])
        derived = history["rows"][1]["kind"]
        self.assertEqual(derived["source_url"],
                         "https://www.crisilratings.com/en/rationale/synthetic-two.html")
        # the agent said it checked the exchanges and found no disclosure
        self.assertEqual(self.read()["payment_status"]["state"], "not_found")


class OtherIssuersTest(RunDefaultsCase):
    def test_a_payment_delay_comes_with_its_payment_status_disclosures_oldest_first(self):
        code, err = self.run_bond(DELAYED)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(table(data["history"], "event_date", "kind"),
                         [("2025-03-31", "payment_delay")])
        self.assertEqual(table(data["payment_status"], "due_date", "status"),
                         [("2025-03-31", "delayed"), ("2025-09-30", "paid on time")])

    def test_a_clean_issuer_is_not_found_with_the_page_that_was_checked(self):
        code, err = self.run_bond(CLEAN)
        self.assertEqual(code, 0, err)
        data = self.read()
        for group in ("history", "payment_status"):
            self.assertEqual(data[group]["state"], "not_found")
            self.assertEqual(data[group]["rows"], [])
            self.assertEqual(data[group]["check"]["status"], "not_found")
            self.assertTrue(data[group]["check"]["source_url"])

    def test_unreachable_sources_are_not_checked_with_no_source(self):
        code, err = self.run_bond(UNREACHABLE)
        self.assertEqual(code, 0, err)
        data = self.read()
        for group in ("history", "payment_status"):
            self.assertEqual(data[group]["state"], "not_checked")
            self.assertIsNone(data[group]["check"]["source_url"])

    def test_a_facts_file_with_no_defaults_is_not_checked_and_the_agent_is_told(self):
        def drop(found):
            del found["defaults"]
        code, err = self.run_bond(CLEAN, edit=drop)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["history"]["state"], "not_checked")
        self.assertEqual(data["payment_status"]["state"], "not_checked")
        with open(self.out) as f:
            self.assertTrue(any('"defaults"' in note for note in json.load(f)["notes"]))

    def test_a_contradiction_stops_the_run_and_writes_no_bundle(self):
        def contradict(found):
            def agent(value):
                return {"value": value, "source_url": "https://www.bseindia.com/x",
                        "fetched_at": "2026-12-15", "status": "agent_found",
                        "quote": "SYNTHETIC: quote"}
            found["defaults"]["events"] = [{"event_date": agent("2024-01-01"),
                                            "kind": agent("default"),
                                            "description": agent("SYNTHETIC")}]
        code, err = self.run_bond(CLEAN, edit=contradict)
        self.assertEqual(code, 1)
        self.assertIn("history_status", err)
        self.assertIn("contradicts", err)
        self.assertFalse(os.path.exists(self.out))

    def test_the_rest_of_the_bundle_is_unchanged(self):
        self.run_bond(CLEAN)
        with open(self.out) as f:
            data = json.load(f)
        self.assertEqual(data["fields"]["issuer_name"]["value"], "Synthetic Clean Issuer Limited")
        self.assertIn("ratings", data)
        self.assertIn("rating_history", data)


if __name__ == "__main__":
    unittest.main()
