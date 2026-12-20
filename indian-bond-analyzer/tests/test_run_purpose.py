"""The issue purpose check through run.main, for five synthetic test ISINs
(tests/fixtures/purpose) and the existing ones that give no issue_purpose."""

import contextlib
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import sections  # noqa: E402
import run  # noqa: E402
from analyze import screen  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

NBFC = "INE296A07RS9"     # onward lending; four issues, all repaying borrowings
PSU = "INE733E07KI9"      # capex project; capex rose
COMPANY = "INE081A08314"  # growth stated but capex flat; every flag but purpose_missing
HFC = "INE115A07QA1"      # onward lending; no earlier issues
BANK = "INE062A08231"     # the offer document states no objects
GOVERNMENT = "IN0020230085"
TODAY = datetime.date(2026, 12, 17)
IDS = ["purpose_missing", "growth_not_seen", "refinancing_pattern", "vague_purpose",
       "issues_with_negative_cash_flow"]
# Words a check must never use: it states a match or a mismatch, never a claim about truth or intent.
FORBIDDEN = re.compile(r"\b(?:lie|lies|lying|liar|false|falsely|untrue|mislead\w*|honest\w*|"
                       r"truth\w*|fraud\w*|intent\w*|deceiv\w*)\b", re.I)


class RunPurposeCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, isin, edit=None, folder="purpose"):
        with open(os.path.join(TESTS, "fixtures", folder, isin + ".json")) as f:
            found = json.load(f)
        if edit:
            edit(found)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher, today=TODAY)
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def states(self, isin, edit=None):
        code, err = self.run_bond(isin, edit)
        self.assertEqual(code, 0, err)
        return {c["id"]: c["state"] for c in self.read()["issue_purpose"]["checks"]}


class FixtureFlagsTest(RunPurposeCase):
    def test_a_company_with_growth_stated_but_flat_capex_shows_every_flag(self):
        self.assertEqual(self.states(COMPANY), {
            "purpose_missing": "not_flagged", "growth_not_seen": "flagged",
            "refinancing_pattern": "flagged", "vague_purpose": "flagged",
            "issues_with_negative_cash_flow": "flagged"})

    def test_an_nbfc_that_repays_borrowings_in_every_issue_is_flagged_for_the_pattern_only(self):
        self.assertEqual(self.states(NBFC), {
            "purpose_missing": "not_flagged", "growth_not_seen": "not_applicable",
            "refinancing_pattern": "flagged", "vague_purpose": "not_flagged",
            "issues_with_negative_cash_flow": "not_applicable"})

    def test_a_psu_whose_capex_rose_matches_its_stated_purpose(self):
        states = self.states(PSU)
        self.assertEqual(states["growth_not_seen"], "not_flagged")
        section = self.read()["issue_purpose"]
        self.assertIn("Capex rose from Rs 20,000 Cr to Rs 26,000 Cr",
                      check(section, "growth_not_seen")["fact"])
        self.assertEqual(states["refinancing_pattern"], "cannot_verify")
        self.assertEqual(states["issues_with_negative_cash_flow"], "cannot_verify")
        self.assertTrue(any("earlier_issues" in note for note in self.read()["notes"]))

    def test_an_hfc_with_no_earlier_issues_has_no_pattern(self):
        states = self.states(HFC)
        self.assertEqual(states["refinancing_pattern"], "not_flagged")
        self.assertEqual(states["vague_purpose"], "not_flagged")

    def test_a_missing_stated_purpose_is_flagged_with_the_offer_document(self):
        states = self.states(BANK)
        self.assertEqual(states["purpose_missing"], "flagged")
        section = self.read()["issue_purpose"]
        self.assertEqual(section["stated"]["state"], "not_found")
        evidence = check(section, "purpose_missing")["evidence"]
        self.assertTrue(evidence[0]["source_url"].startswith("https://www.bseindia.com/"))

    def test_the_stated_purpose_is_in_the_bundle_with_its_classes(self):
        self.run_bond(COMPANY)
        stated = self.read()["issue_purpose"]["stated"]
        self.assertEqual(stated["classes"], ["growth_capex", "refinancing", "general_corporate"])
        self.assertEqual(len(self.read()["issue_purpose"]["earlier_issues"]["issues"]), 3)


def check(section, name):
    return next(item for item in section["checks"] if item["id"] == name)


class NotGivenTest(RunPurposeCase):
    def test_a_facts_file_without_issue_purpose_still_runs_and_asks_the_agent(self):
        code, err = self.run_bond(COMPANY, lambda found: found.pop("issue_purpose"))
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["issue_purpose"]["stated"]["state"], "not_checked")
        self.assertEqual({c["state"] for c in data["issue_purpose"]["checks"]},
                         {"cannot_verify"})
        self.assertTrue(any('"issue_purpose"' in note for note in data["notes"]))
        self.assertEqual(data["warnings"], [])

    def test_a_government_issuer_does_not_apply(self):
        code, err = self.run_bond(GOVERNMENT, folder="found")
        self.assertEqual(code, 0, err)
        section = self.read()["issue_purpose"]
        self.assertFalse(section["applies"])
        self.assertEqual(section["checks"], [])

    def test_a_bad_issue_purpose_stops_the_run_and_says_where(self):
        def spoil(found):
            found["issue_purpose"]["this_issue"]["source_url"] = "https://example.com/offer.pdf"
        code, err = self.run_bond(HFC, spoil)
        self.assertEqual(code, 1)
        self.assertIn("issue_purpose.this_issue", err)
        self.assertFalse(os.path.exists(self.out))


class WordingTest(RunPurposeCase):
    def test_no_check_text_accuses_advises_or_speaks_of_truth_or_intent(self):
        for isin in (NBFC, PSU, COMPANY, HFC, BANK):
            code, err = self.run_bond(isin)
            self.assertEqual(code, 0, err)
            for one in self.read()["issue_purpose"]["checks"]:
                for key in ("fact", "why", "reason"):
                    text = one[key] or ""
                    with self.subTest(isin=isin, check=one["id"], key=key):
                        self.assertIsNone(screen.screen_message("x", "value", text), text)
                        self.assertIsNone(FORBIDDEN.search(text), text)

    def test_the_company_check_wording_states_a_mismatch_with_the_figures(self):
        self.run_bond(COMPANY)
        growth = check(self.read()["issue_purpose"], "growth_not_seen")
        self.assertIn("do not match", growth["fact"])
        self.assertIn("Rs 1,200 Cr", growth["fact"])


if __name__ == "__main__":
    unittest.main()
