"""Financials through run.main, for five synthetic test ISINs (tests/fixtures/financials)."""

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

import sections  # noqa: E402
import run  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

COMPLETE = "INE296A07RS9"  # normal company, FY26, all seven figures
PSU = "INE062A08231"      # PSU, some figures not_found, one not given
STALE = "INE081A08314"    # normal company, figures as of 2024-09-30
NOTHING = "INE733E07KI9"  # normal company, no "financials" in the facts file
HFC = "INE115A07QA1"      # HFC: GNPA and capital adequacy, both found
NBFC = "INE411A07B06"     # NBFC: GNPA found, capital adequacy not found
BANK = "INE522B08C09"     # bank: GNPA, CRAR and NIM
TODAY = datetime.date(2026, 12, 17)
IDS = ["revenue", "profit", "debt", "gearing", "debt_to_equity", "interest_cover", "liquidity"]


class RunFinancialsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, isin, edit=None):
        with open(os.path.join(TESTS, "fixtures", "financials", isin + ".json")) as f:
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

    def metrics(self):
        return {m["id"]: m for m in self.read()["financials"]["metrics"]}


class CurrentFinancialsTest(RunFinancialsCase):
    def test_a_normal_company_shows_all_seven_figures_with_source_and_date(self):
        code, err = self.run_bond(COMPLETE)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertTrue(section["applies"])
        self.assertEqual(section["issuer_type"], "normal company")
        self.assertEqual((section["period_end"], section["as_of"], section["period_label"]),
                         ("2026-03-31", "2026-03-31", "FY26"))
        self.assertFalse(any(m["age"] == "old" for m in section["metrics"]))
        self.assertEqual([m["id"] for m in section["metrics"]], IDS)
        interest = self.metrics()["interest_cover"]
        self.assertEqual(interest["state"], "found")
        self.assertEqual(interest["value"], "3.2 times")
        self.assertTrue(interest["source_url"].startswith("https://www.crisilratings.com/"))
        self.assertEqual(interest["fetched_at"], "2026-12-15")
        self.assertTrue(interest["quote"].startswith("SYNTHETIC"))
        self.assertEqual(self.read()["warnings"], [])

    def test_every_figure_has_a_one_line_plain_explanation_even_when_not_found(self):
        self.run_bond(PSU)
        for metric in self.read()["financials"]["metrics"]:
            self.assertTrue(metric["explanation"].strip(), metric["id"])
            self.assertNotIn("\n", metric["explanation"])
        self.assertIn("interest", self.metrics()["interest_cover"]["explanation"])


class MissingFiguresTest(RunFinancialsCase):
    def test_a_psu_shows_not_found_for_checked_figures_and_not_checked_for_the_rest(self):
        code, err = self.run_bond(PSU)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertEqual(section["issuer_type"], "PSU")
        found = self.metrics()
        self.assertEqual({k: found[k]["state"] for k in IDS},
                         {"revenue": "found", "profit": "found", "debt": "found",
                          "gearing": "not_found", "debt_to_equity": "found",
                          "interest_cover": "not_found", "liquidity": "not_checked"})
        for name in ("gearing", "interest_cover"):
            self.assertIsNone(found[name]["value"])
            self.assertTrue(found[name]["source_url"])
        self.assertIsNone(found["liquidity"]["value"])
        self.assertIsNone(found["liquidity"]["source_url"])
        with open(self.out) as f:
            notes = json.load(f)["notes"]
        self.assertTrue(any("liquidity" in note.lower() for note in notes))

    def test_no_financials_in_the_facts_file_is_not_checked_and_the_agent_is_told(self):
        code, err = self.run_bond(NOTHING)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertTrue(section["applies"])
        self.assertEqual({m["state"] for m in section["metrics"]}, {"not_checked"})
        self.assertEqual(len(section["metrics"]), 7)
        self.assertIsNone(section["period_end"])
        with open(self.out) as f:
            data = json.load(f)
        self.assertTrue(any('"financials"' in note for note in data["notes"]))
        self.assertEqual(data["warnings"], [])


class MixedPeriodsTest(RunFinancialsCase):
    def test_each_figure_shows_its_own_period_and_the_section_shows_the_oldest(self):
        code, err = self.run_bond(PSU)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        found = self.metrics()
        self.assertEqual(found["revenue"]["period_end"], "2026-03-31")
        self.assertEqual(found["debt_to_equity"]["period_end"], "2025-06-30")
        self.assertIsNone(found["gearing"]["period_end"])  # not_found: no figure, no period
        self.assertEqual((section["period_end"], section["as_of"]), ("2025-06-30", "2025-06-30"))
        self.assertTrue(any(m["age"] == "old" for m in section["metrics"]))

    def test_the_old_data_warning_names_only_the_old_figure(self):
        self.run_bond(PSU)
        old = [w for w in self.read()["warnings"] if "older than 12 months" in w]
        self.assertEqual(len(old), 1)
        self.assertIn("2025-06-30", old[0])
        self.assertIn("Debt to equity", old[0])
        self.assertNotIn("Revenue", old[0])

    def test_a_figure_note_is_shown_with_the_figure(self):
        self.run_bond(PSU)
        self.assertEqual(self.metrics()["revenue"]["note"], "consolidated, audited")
        self.assertIsNone(self.metrics()["profit"]["note"])


class OldDataTest(RunFinancialsCase):
    def test_figures_older_than_12_months_carry_an_old_data_warning(self):
        code, err = self.run_bond(STALE)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertTrue(any(m["age"] == "old" for m in data["financials"]["metrics"]))
        self.assertTrue(any("2024-09-30" in w and "older than 12 months" in w
                            for w in data["warnings"]), data["warnings"])

    def test_exactly_12_months_old_is_not_old(self):
        def edit(found):
            found["financials"]["period_end"] = "2025-12-17"
        self.run_bond(COMPLETE, edit)
        self.assertFalse(any(m["age"] == "old" for m in self.read()["financials"]["metrics"]))
        self.assertEqual(self.read()["warnings"], [])

    def test_one_day_over_12_months_is_old(self):
        def edit(found):
            found["financials"]["period_end"] = "2025-12-16"
        self.run_bond(COMPLETE, edit)
        self.assertTrue(any(m["age"] == "old" for m in self.read()["financials"]["metrics"]))

    def test_a_period_after_today_warns_and_a_bad_date_stops_the_run(self):
        def future(found):
            found["financials"]["period_end"] = "2027-03-31"
        self.run_bond(COMPLETE, future)
        self.assertTrue(any("after today" in w for w in self.read()["warnings"]))

        def bad(found):
            found["financials"]["period_end"] = "31/03/2026"
        code, err = self.run_bond(COMPLETE, bad)
        self.assertEqual(code, 1)
        self.assertIn("period_end", err)
        self.assertFalse(os.path.exists(self.out))

    def test_figures_without_a_period_date_warn_that_their_age_is_unknown(self):
        def edit(found):
            del found["financials"]["period_end"]
        code, err = self.run_bond(COMPLETE, edit)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertIsNone(section["as_of"])
        self.assertTrue(any("no period date" in w for w in self.read()["warnings"]))


class OtherIssuerTypesTest(RunFinancialsCase):
    def test_an_hfc_gets_gnpa_and_capital_adequacy(self):
        code, err = self.run_bond(HFC)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertTrue(section["applies"])
        self.assertEqual(section["issuer_type"], "HFC")
        self.assertEqual([(m["id"], m["state"], m["value"]) for m in section["metrics"]],
                         [("gnpa", "found", "2.5%"), ("capital_adequacy", "found", "21.4%")])
        self.assertFalse(any(m["age"] == "old" for m in section["metrics"]))

    def test_an_nbfc_missing_figure_shows_not_found(self):
        code, err = self.run_bond(NBFC)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertEqual(section["issuer_type"], "NBFC")
        self.assertEqual([(m["id"], m["state"]) for m in section["metrics"]],
                         [("gnpa", "found"), ("capital_adequacy", "not_found")])
        self.assertIsNone(section["metrics"][1]["value"])

    def test_a_bank_gets_gnpa_crar_and_nim(self):
        code, err = self.run_bond(BANK)
        self.assertEqual(code, 0, err)
        section = self.read()["financials"]
        self.assertEqual(section["issuer_type"], "bank")
        self.assertEqual([(m["id"], m["value"]) for m in section["metrics"]],
                         [("gnpa", "2.1%"), ("crar", "16.8%"), ("nim", "3.4%")])
        for metric in section["metrics"]:
            self.assertTrue(metric["explanation"])

    def test_old_lender_figures_show_a_warning(self):
        def edit(found):
            found["financials"]["period_end"] = "2024-03-31"
            found["financials"]["period_label"] = "FY24"
        code, err = self.run_bond(BANK, edit)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertTrue(any(m["age"] == "old" for m in data["financials"]["metrics"]))
        self.assertTrue(any("older than 12 months" in w for w in data["warnings"]))

    def test_a_company_figure_in_a_banks_facts_is_refused(self):
        def edit(found):
            found["financials"]["metrics"]["debt"] = found["financials"]["metrics"]["crar"]
        code, err = self.run_bond(BANK, edit)
        self.assertNotEqual(code, 0)

    def test_a_government_owned_company_is_a_psu_and_gets_the_ratios(self):
        code, err = self.run_bond(NOTHING, lambda f: f["fields"]["issuer_ownership"]
                                  .update(value="government"))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.read()["financials"]["issuer_type"], "PSU")


if __name__ == "__main__":
    unittest.main()
