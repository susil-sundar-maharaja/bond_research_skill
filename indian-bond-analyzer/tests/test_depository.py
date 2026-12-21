"""NSDL's bond pages as a source for the Rating shown for the ISIN and for the Stated
purpose, named as the depository's record and never as the offer document (synthetic data)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
from analyze import exchange_ratings, facts, purpose  # noqa: E402
from tests import reportcases as cases  # noqa: E402
from tests.test_exchange_ratings import ISIN, check as check_rows, row  # noqa: E402
from tests.test_purpose import (BSE, check, collect, earlier, given, issue, not_found,  # noqa: E402
                                obj)

NSDL = "https://www.indiabondinfo.nsdl.com/"
CDSL = "https://www.cdslindia.com/CorporateBond/SearchCbricsData.aspx"
SHOWN = row(source_url=NSDL, rating="Provisional A",
            quote="Acuite Ratings And Research Limited Provisional A Stable No Watch New",
            isin_quote="ISIN : {} | TYPE: DEBENTURES".format(ISIN))
WORDS = "To meet Working Capital Requirement and General Corporate Purpose"


class RatingTest(unittest.TestCase):
    def test_a_rating_on_a_depositorys_bond_page_is_kept_and_named_as_its(self):
        for url, name in ((NSDL, "NSDL"),):
            made = check_rows([dict(SHOWN, source_url=url)])
            exchange_ratings.validate(made, ISIN)
            self.assertEqual(exchange_ratings.site_name(url), name)

    def test_other_nsdl_pages_and_look_alikes_are_refused(self):
        for url in ("https://nsdl.co.in/x", "https://indiabondinfo.nsdl.com.evil.example/x",
                    "https://evil.example/indiabondinfo.nsdl.com"):
            with self.assertRaises(facts.FactsError):
                check_rows([dict(SHOWN, source_url=url)])

    def test_the_report_names_the_depository(self):
        data = cases.build("insufficient")
        data["exchange_ratings"] = exchange_ratings.check(
            {"exchange_ratings": [dict(SHOWN, isin_quote=data["isin"])]}, data["isin"],
            cases.TODAY)
        text = "\n".join(report._exchange_ratings(data))
        self.assertIn("Provisional A, as shown by NSDL.", text)
        self.assertIn("NSE, BSE or NSDL", text)


class CdslTest(unittest.TestCase):
    """CDSL was dropped: its bond search is behind a CAPTCHA."""

    def test_no_fact_may_be_cited_from_it(self):
        self.assertIsNone(facts.registry_name(CDSL))
        self.assertFalse(any("cdsl" in host for host in facts.DEPOSITORIES + facts.REGISTRIES))
        with self.assertRaises(facts.FactsError):
            check_rows([dict(SHOWN, source_url=CDSL)])
        with self.assertRaises(facts.FactsError):
            collect(given(issue(url=CDSL, objects=[obj(WORDS)])))


class PurposeTest(unittest.TestCase):
    def test_the_purpose_on_the_depositorys_page_is_named_as_its_record(self):
        section, _, _ = collect(given(issue(url=NSDL, objects=[obj(WORDS)])))
        purpose.validate(section)
        self.assertEqual(section["stated"]["state"], "found")
        facts_shown = " ".join((one["fact"] or "") + (one["reason"] or "")
                               for one in section["checks"])
        self.assertIn("NSDL's record of the Bond states the purpose", facts_shown)
        self.assertNotIn("offer document states", facts_shown.lower())

    def test_every_sentence_on_a_stated_purpose_names_its_source(self):
        for quote in ("General corporate purposes", WORDS):
            section, _, _ = collect(given(issue(url=NSDL, objects=[obj(quote)])))
            for name in ("purpose_missing", "vague_purpose"):
                one = check(section, name)
                self.assertIn("NSDL's record of the Bond", one["fact"] + (one["reason"] or ""))

    def test_an_offer_document_is_still_named_so(self):
        section, _, _ = collect(given(issue(url=BSE)))
        self.assertIn("The offer document states the purpose",
                      check(section, "purpose_missing")["fact"])

    def test_a_blank_on_the_depositorys_page_is_not_a_missing_purpose(self):
        with self.assertRaises(facts.FactsError):
            collect(given(not_found(NSDL)))
        section, _, _ = collect(given(not_found()))
        section["stated"]["source_url"] = NSDL
        with self.assertRaises(bundle.ContractError):
            purpose.validate(section)

    def test_a_size_or_share_is_never_read_on_the_depositorys_page(self):
        with self.assertRaises(facts.FactsError):
            collect(given(issue(url=NSDL, size="Rs 500 Cr")))
        for change in ({"issue_size": {"value": "Rs 500 Cr", "quote": "Rs 500 Cr"}},
                       {"objects": [dict(obj(WORDS, "30%"), classes=purpose.classify(WORDS))]}):
            section, _, _ = collect(given(issue(url=NSDL, objects=[obj(WORDS)])))
            section["stated"].update(change)
            with self.assertRaises(bundle.ContractError, msg=change) as caught:
                purpose.validate(section)
            self.assertIn("on NSDL", str(caught.exception))

    def test_an_earlier_issue_may_be_read_there_too(self):
        section, _, _ = collect(given(issue(), earlier(issue("2024-01-10", url=NSDL))))
        purpose.validate(section)

    def test_the_report_says_whose_record_it_is(self):
        self.assertEqual(report.purpose_source(NSDL), "NSDL's record of the issue")
        self.assertEqual(report.purpose_source(BSE), "Offer document")


if __name__ == "__main__":
    unittest.main()
