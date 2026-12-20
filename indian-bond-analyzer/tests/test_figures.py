"""The figure reader (analyze/figures.py): one Agent-found figure checked with its quote, money
figures read in crore, and percentages (synthetic test data throughout)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import facts, figures  # noqa: E402

BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/x.pdf"
TODAY = datetime.date(2026, 12, 17)


def agent(value, url=BSE, quote=None):
    quote = quote or "SYNTHETIC: stated {}".format(value)
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": quote}


class FigureReaderTest(unittest.TestCase):
    """check_figure, amount_in_crore and is_percentage: the figure rules Financials and the issue
    purpose check share."""

    def field(self, value, quote=None):
        return agent(value, quote=quote)

    def test_check_figure_accepts_a_money_figure_stated_in_its_quote(self):
        figures.check_figure("capex", self.field("Rs 250 Cr", "Capex was Rs 250 Cr in FY26"),
                             "where", TODAY, needs_unit=True)

    def test_check_figure_refuses_a_money_figure_without_a_unit(self):
        with self.assertRaisesRegex(facts.FactsError, "unit"):
            figures.check_figure("capex", self.field("250", "Capex was 250 in FY26"),
                                 "where", TODAY, needs_unit=True)

    def test_check_figure_refuses_a_value_the_quote_does_not_state(self):
        with self.assertRaisesRegex(facts.FactsError, "stated in the quote"):
            figures.check_figure("capex", self.field("Rs 250 Cr", "Capex was Rs 300 Cr"),
                                 "where", TODAY, needs_unit=True)

    def test_amount_in_crore_converts_each_unit_and_sign(self):
        cases = {"Rs 1,200 Cr": 1200, "Rs. 50 lakh": 0.5, "(Rs 50 Cr)": -50, "-3 million": -0.3,
                 "2 billion": 200, "10,000 thousand": 1}
        for text, crore in cases.items():
            self.assertAlmostEqual(figures.amount_in_crore(text), crore, msg=text)

    def test_amount_in_crore_is_none_without_a_scale_unit(self):
        for text in ("Rs 500", "5%", "3.2 times", "no number"):
            self.assertIsNone(figures.amount_in_crore(text), text)

    def test_is_percentage_is_one_figure_in_per_cent_with_no_currency(self):
        for text in ("2.5%", "2.5 per cent", "18.4 percent"):
            self.assertTrue(figures.is_percentage(text), text)
        for text in ("Rs 5%", "5 Cr", "3.2 times", "2% to 3%", "no number"):
            self.assertFalse(figures.is_percentage(text), text)


if __name__ == "__main__":
    unittest.main()
