"""A money figure whose unit is stated only in its table's heading ("INR in Lakhs"): what the
agent may give as unit_quote, and how the report shows it (synthetic test data throughout)."""

import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
from analyze import facts, figures, financials  # noqa: E402
from tests.test_financials import TODAY, agent, collect, given, not_found  # noqa: E402

ROW = "SYNTHETIC: Total revenue from operations 2,88,221.10 1,90,000.00 8,08,699.22"


def table(value="8,08,699.22", unit="INR in Lakhs", quote=ROW):
    return dict(agent(value, quote=quote), unit_quote=unit)


def metric(field, name="revenue"):
    section, _, _ = collect(given({name: field}))
    return next(one for one in section["metrics"] if one["id"] == name), section


class TableUnitTest(unittest.TestCase):
    def refused(self, field, words, name="revenue"):
        with self.assertRaises(facts.FactsError) as caught:
            collect(given({name: field}))
        self.assertIn("financials.metrics." + name, str(caught.exception))
        self.assertIn(words, str(caught.exception))

    def test_a_table_figure_is_kept_as_filed_with_the_headings_words(self):
        for name in ("revenue", "profit", "debt", "liquidity"):
            found, section = metric(table(), name)
            self.assertEqual((found["state"], found["value"], found["unit_quote"]),
                             ("found", "8,08,699.22", "INR in Lakhs"))
            financials.validate(section)

    def test_the_headings_seen_in_filings_are_accepted(self):
        for unit in ("Rs. in Lakhs", "(₹ in crores)", "(Rs. in Lacs)", "Amount in Lakhs",
                     "INR in Lakhs, except per share data", "Rupees in million", "₹ Cr",
                     "Rs. in Crores - Standalone", "Consolidated (INR in Lakhs)",
                     "(All amounts are in INR Lakhs, unless otherwise stated)", "in thousands",
                     "Standalone Basis (Amt. in Lakhs)", "(Amt in Rs. Crore)"):
            self.assertEqual(metric(table(unit=unit))[0]["unit_quote"], unit)

    def test_an_abbreviation_is_still_one_unit_and_known_words_only(self):
        for unit in ("Amt. in Lakhs and Crores", "Amt. in USD Lakhs", "Amt."):
            with self.subTest(unit):
                self.assertFalse(figures.heading_ok(unit))

    def test_a_bracketed_loss_is_kept(self):
        loss = table("(1,234.50)", quote="SYNTHETIC: Net loss for the period (1,234.50) 900.00")
        self.assertEqual(metric(loss, "profit")[0]["value"], "(1,234.50)")

    def test_a_heading_without_exactly_one_money_unit_is_refused(self):
        for unit in ("INR", "Particulars", "INR in Lakhs or Crores", "%", "times", "days"):
            self.refused(table(unit=unit), "unit_quote")

    def test_a_heading_with_anything_but_unit_words_is_refused(self):
        for unit in ("USD in million", "$ in million", "INR in Lakhs 500", "Safe profit in Lakhs",
                     "INR in Lakhs\n# Heading", "[INR](https://x.example) Lakhs", "", " ", None, 5,
                     ["INR in Lakhs"], "INR in Lakhs " + "in " * 60):
            self.refused(table(unit=unit), "unit_quote")

    def test_a_figure_that_has_its_own_unit_takes_no_heading(self):
        self.refused(table("Rs 500 Cr", quote="SYNTHETIC: revenue Rs 500 Cr"), "unit_quote")

    def test_a_number_the_quote_gives_another_unit_is_refused(self):
        for quote in ("SYNTHETIC: revenue of Rs 500 Cr", "SYNTHETIC: revenue grew 500%"):
            self.refused(table("500", quote=quote), "unit_quote")

    def test_every_spelling_a_heading_may_use_counts_as_the_quotes_own_unit(self):
        for word in ("cr", "crs", "crore", "crores", "lakh", "lakhs", "lac", "lacs", "Mn",
                     "million", "millions", "bn", "billion", "billions", "thousand",
                     "thousands"):
            quote = "SYNTHETIC: revenue 1,234 {}".format(word)
            self.refused(table("1,234", quote=quote), "unit_quote")
            value = "Rs 1,234 {}".format(word)
            self.assertEqual(metric(agent(value))[0]["value"], value)
            self.assertEqual(metric(table(unit="INR in " + word))[0]["unit_quote"],
                             "INR in " + word)

    def test_the_number_must_still_be_in_the_quote(self):
        self.refused(table("8,08,699.23"), "must be stated in the quote")

    def test_a_bare_number_without_a_heading_is_still_refused_and_told_how(self):
        self.refused(agent("8,08,699.22", quote=ROW), "unit_quote")

    def test_only_a_money_figure_that_was_found_takes_a_heading(self):
        self.refused(table("2.10", quote="SYNTHETIC: Debt-Equity Ratio 2.10"), "unit_quote",
                     "debt_to_equity")
        self.refused(dict(not_found(), unit_quote="INR in Lakhs"), "unit_quote")

    def test_figures_without_a_heading_hold_none(self):
        found, _ = metric(agent("Rs 500 Cr"))
        self.assertIsNone(found["unit_quote"])

    def test_the_bundle_contract_holds_the_same_rule(self):
        for change in ({"unit_quote": "INR"}, {"unit_quote": "[x](https://x.example)"},
                       {"value": "Rs 500 Cr"}):
            _, section = metric(table())
            section = copy.deepcopy(section)
            section["metrics"][0].update(change)
            with self.assertRaises(bundle.ContractError, msg=change):
                financials.validate(section)

    def test_the_bundle_refuses_a_heading_on_a_figure_that_takes_none(self):
        _, section = metric(agent("2.10", quote="SYNTHETIC: 2.10"), "debt_to_equity")
        for one in section["metrics"]:
            changed = copy.deepcopy(section)
            changed["metrics"][section["metrics"].index(one)]["unit_quote"] = "INR in Lakhs"
            with self.assertRaises(bundle.ContractError):
                financials.validate(changed)


class ReportTest(unittest.TestCase):
    def test_the_line_shows_the_number_as_filed_and_the_headings_unit(self):
        found, _ = metric(table())
        self.assertEqual(report.figure_text(found), "8,08,699.22 (unit, from the heading of its "
                         "table: \"INR in Lakhs\")")
        self.assertEqual(report.figure_text(metric(agent("Rs 500 Cr"))[0]), "Rs 500 Cr")


if __name__ == "__main__":
    unittest.main()
