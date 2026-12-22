"""The Purpose check's money figures when only a table's heading states their unit, and an issue
size stated in full rupees (ticket 21; synthetic test data throughout)."""

import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
from analyze import facts, figures, financials, purpose  # noqa: E402
from tests import test_financials  # noqa: E402
from tests.test_purpose import (check, collect, earlier, fig, given, issue,  # noqa: E402
                                obj)

GROWTH = [obj("Capital expenditure for the new plant")]


def table(value, period_end, unit="INR in Lakhs", quote=None):
    found = fig(value, period_end)
    found["quote"] = quote or "SYNTHETIC: Total borrowings {} 1.00".format(value)
    found["unit_quote"] = unit
    return found


def growth(capex, debt, size="Rs 100 Cr"):
    return collect(given(issue("2025-06-10", GROWTH, size),
                         figures={"capex": capex, "debt": debt}))[0]


class HeadingTest(unittest.TestCase):
    def refused(self, figure, words, name="debt"):
        with self.assertRaises(facts.FactsError) as caught:
            collect(given(issue(), figures={name: [figure]}))
        self.assertIn("figures.{}[0]".format(name), str(caught.exception))
        self.assertIn(words, str(caught.exception))

    def test_wrong_units_are_refused(self):
        for unit in ("INR", "%", "times", "USD in million", "INR in Lakhs or Crores", "", None):
            self.refused(table("54,709.73", "2026-03-31", unit), "unit_quote")

    def test_mixed_units_are_refused(self):
        for quote in ("SYNTHETIC: borrowings of Rs 500 Cr", "SYNTHETIC: borrowings grew 500%"):
            self.refused(table("500", "2026-03-31", quote=quote), "unit_quote")
        self.refused(table("Rs 500 Cr", "2026-03-31", quote="SYNTHETIC: Rs 500 Cr"),
                     "unit_quote")
        self.refused(table("2.5%", "2026-03-31", quote="SYNTHETIC: 2.5%"), "unit_quote")

    def test_the_number_must_still_be_in_the_quote(self):
        self.refused(table("500", "2026-03-31", quote="SYNTHETIC: borrowings 501"),
                     "must be stated in the quote")

    def test_each_purpose_figure_takes_the_headings_words(self):
        for name in ("capex", "debt", "operating_cash_flow"):
            collect(given(issue(), figures={name: [table("54,709.73", "2026-03-31")]}))

    def test_a_lakh_heading_and_a_crore_heading_compare(self):
        # 40,000 lakh is Rs 400 Cr: capex rose from 100 to 400, and fell to 0.50.
        before = [table("100", "2025-03-31", "Rs. in Crores")]
        debt = [table("900", "2025-03-31", "Rs. in Crores"),
                table("90,000", "2026-03-31")]
        rose = growth(before + [table("40,000", "2026-03-31")], debt)
        self.assertEqual(check(rose, "growth_not_seen")["state"], "not_flagged")
        self.assertIn("Capex rose", check(rose, "growth_not_seen")["fact"])
        fell = growth(before + [table("50", "2026-03-31")], debt)
        self.assertNotIn("Capex rose", check(fell, "growth_not_seen")["fact"])

    def test_the_fact_and_the_evidence_show_the_heading_beside_the_number(self):
        found = check(growth([table("100", "2025-03-31"), table("40,000", "2026-03-31")],
                             [table("900", "2025-03-31"), table("800", "2026-03-31")]),
                      "growth_not_seen")
        self.assertIn('40,000 (unit, from the heading of its table: "INR in Lakhs")',
                      found["fact"])
        self.assertEqual([one.get("unit_quote") for one in found["evidence"]][:4],
                         ["INR in Lakhs"] * 4)

    def test_negative_cash_flow_in_a_table_is_read_as_negative(self):
        flows = [table("(1,234.50)", day, quote="SYNTHETIC: operating cash (1,234.50)")
                 for day in ("2025-03-31", "2026-03-31")]
        section = collect(given(
            issue("2025-06-10"), earlier(issue("2024-09-01"), issue("2024-05-01")),
            {"operating_cash_flow": flows}))[0]
        found = check(section, "issues_with_negative_cash_flow")
        self.assertEqual(found["state"], "flagged")
        self.assertIn("INR in Lakhs", found["fact"])

    def test_the_report_shows_the_heading_beside_the_number(self):
        flows = [table("(1,234.50)", day, quote="SYNTHETIC: operating cash (1,234.50)")
                 for day in ("2025-03-31", "2026-03-31")]
        section = collect(given(
            issue("2025-06-10"), earlier(issue("2024-09-01"), issue("2024-05-01")),
            {"operating_cash_flow": flows}))[0]
        data = {"isin": "INE000A07001", "fields": {}, "issue_purpose": section}
        self.assertIn('(1,234.50) (unit, from the heading of its table: "INR in Lakhs")',
                      "\n".join(report._purpose(data)))

    def test_the_bundle_contract_holds_the_same_rule(self):
        section = growth([table("100", "2025-03-31"), table("40,000", "2026-03-31")],
                         [table("900", "2025-03-31"), table("800", "2026-03-31")])
        purpose.validate(section)
        at = purpose.CHECK_IDS.index("growth_not_seen")
        for change in ({"unit_quote": "INR"}, {"unit_quote": "[x](https://x.example)"},
                       {"value": "Rs 5 Cr"}):
            changed = copy.deepcopy(section)
            changed["checks"][at]["evidence"][0].update(change)
            with self.assertRaises(bundle.ContractError, msg=change):
                purpose.validate(changed)


class NoAdviceOfARefusedKeyTest(unittest.TestCase):
    """A message may offer unit_quote only where the section takes it."""

    def message(self, make):
        with self.assertRaises(facts.FactsError) as caught:
            make()
        return str(caught.exception)

    def test_issue_size_and_share_are_never_told_to_give_unit_quote(self):
        size = issue(size="1,000")
        share = issue(objects=[obj("General corporate purposes of 250 in total", "250")])
        for this in (size, share):
            self.assertNotIn("unit_quote", self.message(lambda: collect(given(this))))

    def test_where_unit_quote_is_offered_it_is_accepted(self):
        bare = fig("500", "2026-03-31")
        for name in ("capex", "debt", "operating_cash_flow"):
            self.assertIn("unit_quote", self.message(
                lambda: collect(given(issue(), figures={name: [bare]}))))
            collect(given(issue(), figures={name: [dict(bare, unit_quote="INR in Lakhs")]}))
        metric = test_financials.agent("500", quote="SYNTHETIC: 500")
        for name in financials.NEEDS_UNIT:
            self.assertIn("unit_quote", self.message(lambda: test_financials.collect(
                test_financials.given({name: metric}))))


class FullRupeeTest(unittest.TestCase):
    def sized(self, value, quote, share="Rs 65 Cr", objects=None):
        this = issue(objects=objects or [obj("General corporate purposes of Rs 65 Cr", share)])
        this["issue_size"] = {"value": value, "quote": quote}
        return collect(given(this))[0]

    def refused(self, value, quote):
        with self.assertRaises(facts.FactsError) as caught:
            self.sized(value, quote)
        self.assertIn("issue_size", str(caught.exception))

    def test_a_full_rupee_issue_size_is_used_in_the_shares_of_the_issue(self):
        for value, quote in (
                ("INR 65,00,00,000", "SYNTHETIC: aggregating up to INR 65,00,00,000/- only"),
                ("Rs. 65,00,00,000", "SYNTHETIC: Rs. 65,00,00,000 (Rupees Sixty Five Crore)"),
                ("\u20b9650000000", "SYNTHETIC: issue of \u20b9 650000000")):
            section = self.sized(value, quote, share="Rs 13 Cr", objects=[
                obj("General corporate purposes of Rs 13 Cr", "Rs 13 Cr")])
            found = check(section, "vague_purpose")
            self.assertEqual((found["state"], section["stated"]["issue_size"]["value"]),
                             ("not_flagged", value))  # 13 of 65 Cr is 20 per cent
        big = self.sized("INR 65,00,00,000", "SYNTHETIC: INR 65,00,00,000", objects=[
            obj("General corporate purposes of Rs 26 Cr", "Rs 26 Cr")])
        self.assertEqual(check(big, "vague_purpose")["state"], "flagged")  # 40 per cent

    def test_the_document_must_state_it_in_rupees(self):
        self.refused("INR 65,00,00,000", "SYNTHETIC: issue of 65,00,00,000 units")
        self.refused("65,00,00,000", "SYNTHETIC: INR 65,00,00,000")

    def test_a_number_the_quote_counts_in_another_unit_is_refused(self):
        self.refused("Rs 65,00,000", "SYNTHETIC: Rs 65,00,000 lakh")
        self.refused("Rs 65,00,000", "SYNTHETIC: Rs 65,00,000 thousand")

    def test_a_unit_anywhere_in_the_quote_refuses_the_full_rupee_reading(self):
        for quote in ("SYNTHETIC: (Rs in lakhs) Total issue size Rs 2,50,00,000",
                      "SYNTHETIC: (Amount in Rs crore) Total issue Rs 2,50,00,000",
                      "SYNTHETIC: Rs 2,50,00,000 (in thousands)",
                      "SYNTHETIC: (\u20b9 in '000) Total issue \u20b9 2,50,00,000",
                      "SYNTHETIC: Amount in Rs. 000s: Rs 2,50,00,000",
                      "SYNTHETIC: (Rupees in lakhs only) Rs 2,50,00,000",
                      "SYNTHETIC: (Amounts in Rupees ten lakhs) Total Rs 2,50,00,000",
                      "SYNTHETIC: (Figures in Rs one lakh) Total Rs 2,50,00,000",
                      "SYNTHETIC: Amount in INR one crore: Rs 2,50,00,000"):
            self.refused("Rs 2,50,00,000", quote)

    def test_the_amount_spelled_out_in_words_is_no_unit(self):
        for words in ("(Rupees Sixty Five Crore only)", "(Indian Rupees Sixty-Five Crores Only)",
                      "Rupees sixty five crore only", "(Rupees Sixty Five Crore)"):
            self.sized("INR 65,00,00,000", "SYNTHETIC: INR 65,00,00,000/- " + words)

    def test_the_refusal_says_what_a_full_rupee_quote_must_leave_out(self):
        with self.assertRaises(facts.FactsError) as caught:
            self.sized("Rs 2,50,00,000", "SYNTHETIC: (Rs in lakhs) Rs 2,50,00,000")
        self.assertIn("names no unit", str(caught.exception))
        self.assertNotIn("unit_quote", str(caught.exception))

    def test_a_small_bare_rupee_figure_is_not_read_as_an_issue_size(self):
        # A table row such as "Rs. 650" is counted in the unit of its heading, not in rupees.
        self.refused("Rs 650", "SYNTHETIC: Issue size Rs. 650")
        self.refused("Rs 99,99,999", "SYNTHETIC: Rs 99,99,999")  # below one crore

    def test_a_different_number_is_still_refused(self):
        self.refused("INR 65,00,00,000", "SYNTHETIC: INR 66,00,00,000")

    def test_shares_and_figures_do_not_take_full_rupees(self):
        with self.assertRaises(facts.FactsError):
            collect(given(issue(objects=[obj("General corporate purposes INR 65,00,00,000",
                                             "INR 65,00,00,000")])))
        with self.assertRaises(facts.FactsError):
            collect(given(issue(), figures={"debt": [fig("INR 65,00,00,000", "2026-03-31")]}))

    def test_rupees_in_crore(self):
        self.assertEqual(figures.rupees_in_crore("INR 65,00,00,000", "INR 65,00,00,000"), 65.0)
        self.assertIsNone(figures.rupees_in_crore("INR 65 Cr", "INR 65 Cr"))


if __name__ == "__main__":
    unittest.main()
