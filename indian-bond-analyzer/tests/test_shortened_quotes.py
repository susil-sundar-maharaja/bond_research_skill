"""A quote is the page's exact words: one the agent shortened with "..." is refused."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "scripts"))

import bundle  # noqa: E402
from analyze import facts, purpose  # noqa: E402

PAGE = "https://www.nseindia.com/x"
SHORTENED = ("INE296A07RS9 ... Crisil AAA/Stable", "INE296A07RS9 \u2026 Crisil AAA/Stable",
             "Issue size [...] Rs 10 Crores")


class ShortenedQuoteTest(unittest.TestCase):
    def field(self, quote):
        return {"status": "agent_found", "value": "Crisil AAA", "source_url": PAGE,
                "fetched_at": "2026-12-01", "quote": quote}

    def test_a_field_quote_with_an_ellipsis_is_refused(self):
        for quote in SHORTENED:
            with self.subTest(quote=quote):
                with self.assertRaisesRegex(bundle.ContractError, "exact words"):
                    bundle.validate_field("rating", self.field(quote))

    def test_a_single_full_stop_is_fine(self):
        bundle.validate_field("rating", self.field("Rated Crisil AAA/Stable."))

    def test_an_object_of_the_issue_with_an_ellipsis_is_refused(self):
        with self.assertRaisesRegex(facts.FactsError, "exact words"):
            purpose._check_object({"quote": "To repay ... loans", "share": None}, "objects[1]",
                                  None, None)


if __name__ == "__main__":
    unittest.main()
