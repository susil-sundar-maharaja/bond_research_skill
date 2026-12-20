"""Financials of an NBFC, HFC or bank: the ratio set follows the Issuer type (synthetic data)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import facts, financials, screen  # noqa: E402
from tests.test_financials import agent, collect, given, not_found  # noqa: E402

LENDER_SETS = {"NBFC": ("gnpa", "capital_adequacy"), "HFC": ("gnpa", "capital_adequacy"),
               "bank": ("gnpa", "crar", "nim")}


class RatioSetTest(unittest.TestCase):
    def test_the_set_is_chosen_from_the_issuer_type(self):
        for kind, names in LENDER_SETS.items():
            section, _, _ = collect(given({}), kind)
            self.assertTrue(section["applies"], kind)
            self.assertEqual([m["id"] for m in section["metrics"]], list(names), kind)

    def test_companies_keep_their_seven(self):
        for kind in ("normal company", "PSU"):
            section, _, _ = collect(given({}), kind)
            self.assertEqual([m["id"] for m in section["metrics"]], list(financials.METRIC_IDS))

    def test_each_issuer_type_has_its_ratio_set(self):
        for kind, names in LENDER_SETS.items():
            self.assertEqual(financials.METRIC_SETS[kind], names)
        for kind in ("normal company", "PSU"):
            self.assertEqual(financials.METRIC_SETS[kind], financials.METRIC_IDS)

    def test_every_lender_figure_has_a_label_and_a_neutral_explanation(self):
        for name in ("gnpa", "capital_adequacy", "crar", "nim"):
            self.assertIn(name, financials.LABELS)
            text = financials.EXPLANATIONS[name]
            self.assertIsNone(screen.screen_message("x", "value", text))
            for word in ("good", "bad", "safe", "healthy", "weak", "strong"):
                self.assertNotIn(word, text.lower())

    def test_a_figure_of_another_type_is_refused(self):
        with self.assertRaises(facts.FactsError):
            collect(given({"debt": agent("Rs. 5 Cr")}), "NBFC")
        with self.assertRaises(facts.FactsError):
            collect(given({"gnpa": agent("2.5%")}), "normal company")
        with self.assertRaises(facts.FactsError):
            collect(given({"nim": agent("3.1%")}), "HFC")
        with self.assertRaises(facts.FactsError):
            collect(given({"capital_adequacy": agent("21.4%")}), "bank")


class FiguresTest(unittest.TestCase):
    def test_nbfc_figures_come_back_with_source_quote_and_period(self):
        section, notes, warnings = collect(given({"gnpa": agent("2.5%"),
                                                  "capital_adequacy": agent("21.4%")}), "NBFC")
        self.assertEqual([m["state"] for m in section["metrics"]], ["found", "found"])
        self.assertEqual(section["metrics"][0]["value"], "2.5%")
        self.assertEqual(section["metrics"][0]["period_end"], "2026-03-31")
        self.assertEqual(section["as_of"], "2026-03-31")
        self.assertEqual((notes, warnings), ([], []))
        financials.validate(section)

    def test_bank_figures(self):
        section, _, _ = collect(given({"gnpa": agent("2.1%"), "crar": agent("16.8%"),
                                       "nim": agent("3.4%")}), "bank")
        self.assertEqual([m["value"] for m in section["metrics"]], ["2.1%", "16.8%", "3.4%"])
        financials.validate(section)

    def test_a_missing_figure_is_not_found_never_an_estimate(self):
        section, _, _ = collect(given({"gnpa": not_found(), "capital_adequacy": agent("21.4%")}),
                                "HFC")
        gnpa = section["metrics"][0]
        self.assertEqual((gnpa["state"], gnpa["value"]), ("not_found", None))
        financials.validate(section)

    def test_a_figure_not_given_is_not_checked_and_the_agent_is_asked_for_it(self):
        section, notes, _ = collect(given({"crar": agent("16.8%")}), "bank")
        self.assertEqual([m["state"] for m in section["metrics"]],
                         ["not_checked", "found", "not_checked"])
        self.assertTrue(any("nim" in n for n in notes))

    def test_no_financials_key_asks_for_the_lenders_figures_only(self):
        section, notes, _ = collect({}, "NBFC")
        self.assertEqual([m["state"] for m in section["metrics"]], ["not_checked"] * 2)
        self.assertIn("gnpa", notes[0])
        self.assertNotIn("interest_cover", notes[0])

    def test_a_percentage_is_needed_for_these_ratios(self):
        for value in ("2.5", "Rs. 25 Cr", "2.5 times"):
            with self.assertRaises(facts.FactsError, msg=value):
                collect(given({"gnpa": agent(value)}), "NBFC")

    def test_a_currency_sign_on_a_percentage_is_refused(self):
        for value in ("Rs 2.5%", "\u20b92.5%", "INR 2.5%", "rupees 2.5%", "rupee 2.5%"):
            with self.assertRaises(facts.FactsError, msg=value):
                collect(given({"gnpa": agent(value, quote="GNPA " + value)}), "NBFC")

    def test_an_estimate_is_refused_as_for_companies(self):
        with self.assertRaises(facts.FactsError):
            collect(given({"gnpa": agent("~2.5%")}), "NBFC")

    def test_the_number_must_be_in_the_quote(self):
        with self.assertRaises(facts.FactsError):
            collect(given({"nim": agent("3.4%", quote="net interest margin was 3.1%")}), "bank")


class OldDataTest(unittest.TestCase):
    def test_figures_older_than_twelve_months_warn(self):
        found = {"financials": {"period_end": "2025-03-31", "period_label": "FY25",
                                "metrics": {"gnpa": agent("2.5%")}}}
        section, _, warnings = collect(found, "NBFC")
        self.assertTrue(any(m["age"] == "old" for m in section["metrics"]))
        self.assertTrue(any("older than 12 months" in w and "GNPA" in w for w in warnings))


class OtherTypesTest(unittest.TestCase):
    def test_government_and_unknown_still_show_nothing(self):
        for kind in ("Government", None):
            section, notes, _ = collect(given({"gnpa": agent("2.5%")}), kind)
            self.assertFalse(section["applies"])
            self.assertEqual(section["metrics"], [])


if __name__ == "__main__":
    unittest.main()
