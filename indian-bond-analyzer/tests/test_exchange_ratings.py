"""exchange_ratings: the Rating NSE or BSE shows for the ISIN. It is shown apart from the agencies'
own Ratings, labelled as the exchange's, and never scored (synthetic test data)."""

import copy
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
import sections  # noqa: E402
from analyze import exchange_ratings, facts  # noqa: E402
from tests import reportcases as cases  # noqa: E402

ISIN = "INE081A08314"
TODAY = datetime.date(2026, 12, 17)
ROW = {"agency": "acuite", "rating": "A/Stable",
       "source_url": "https://www.nseindia.com/get-quotes/bonds?symbol=X&series=N0",
       "fetched_at": "2026-12-15", "quote": "Credit Rating Acuite Rating A/Stable",
       "isin_quote": "Example Limited ({})".format(ISIN)}


def row(**changes):
    return dict(ROW, **changes)


def check(rows, isin=ISIN):
    return exchange_ratings.check(None if rows is None else {"exchange_ratings": rows}, isin,
                                  TODAY)


class CheckTest(unittest.TestCase):
    def refused(self, rows, words):
        with self.assertRaises(facts.FactsError) as ctx:
            check(rows)
        self.assertIn(words, str(ctx.exception))

    def test_a_good_row_is_kept_as_given(self):
        self.assertEqual(check([row()]), [dict(ROW, status="agent_found")])

    def test_no_key_and_an_empty_list_give_no_rows(self):
        self.assertEqual(check(None), [])
        self.assertEqual(check([]), [])

    def test_only_an_exchange_page_is_accepted(self):
        for url in ("https://www.angelone.in/bonds/x", "https://connect.acuite.in/x",
                    "https://nseindia.com.evil.example/x"):
            with self.subTest(url):
                self.refused([row(source_url=url)], "source_url")

    def test_the_isin_quote_must_hold_this_isin(self):
        self.refused([row(isin_quote="Example Limited (INE296A07RS9)")], "isin_quote")

    def test_the_quote_must_hold_the_whole_rating(self):
        self.refused([row(rating="AA/Stable")], "quote")
        self.refused([row(rating="A", quote="Acuite Rating A+")], "quote")
        self.refused([row(rating="A", quote="Acuite Rating AA")], "quote")

    def test_the_rating_must_hold_a_rating_symbol(self):
        self.refused([row(rating="Rating", quote="Acuite Rating A/Stable")], "rating")

    def test_the_quote_must_name_the_agency(self):
        self.refused([row(agency="crisil")], "agency")
        self.assertTrue(check([row(quote="ACUITE A/Stable")]))
        self.assertTrue(check([row(quote="Acuité A/Stable")]))

    def test_a_blog_or_forum_page_of_an_exchange_is_refused(self):
        for url in ("https://forum.nseindia.com/x", "https://www.nseindia.com/blog/x"):
            with self.subTest(url):
                self.refused([row(source_url=url)], "source_url")

    def test_a_quote_that_names_two_agencies_is_refused(self):
        both = "Rating A/Stable by CRISIL; Rating AA/Stable by Acuite"
        self.refused([row(quote=both)], "only")
        self.refused([row(agency="crisil", rating="AA/Stable", quote=both)], "only")
        self.assertTrue(check([row(rating="AA/Stable", quote="Rating AA/Stable by Acuite")]))

    def test_the_rating_must_stand_close_to_the_agency(self):
        self.refused([row(quote="Acuite is an agency. " + "x " * 40 + "Tranche A/Stable")], "close")

    def test_a_common_word_is_not_an_agency(self):
        self.refused([row(agency="care", rating="A/Stable", quote="Handle with care: A/Stable")],
                     "agency")
        self.refused([row(agency="indiaratings", rating="AA", quote="ind. Agri Limited AA")],
                     "agency")
        for name in ("CARE", "Care Edge Ratings", "CareEdge"):
            self.assertTrue(check([row(agency="care", rating="AA", quote=name + " AA")]))

    def test_the_words_a_filing_uses_for_india_ratings_are_known(self):
        self.assertTrue(check([row(
            agency="indiaratings", rating="IND AA/Stable",
            quote="NCD's have been rated as IND AA/Stable by India Rating & Research Private Limited.")]))

    def test_the_article_a_at_the_start_of_a_sentence_is_not_a_rating(self):
        self.refused([row(rating="A", quote="A Rating by Acuite is shown here")], "quote")
        self.refused([row(rating="A", quote="See below. A Rating by Acuite")], "quote")
        self.assertTrue(check([row(rating="A", quote="Acuite A")]))

    def test_a_short_term_rating_is_refused(self):
        self.refused([row(rating="A1+", quote="Acuite Rating A1+")], "short-term")
        self.refused([row(rating="A/Stable/A1", quote="Acuite A/Stable/A1")], "short-term")

    def test_an_unknown_agency_a_missing_and_an_extra_key_are_refused(self):
        self.refused([row(agency="brickwork")], "agency")
        self.refused([{k: v for k, v in ROW.items() if k != "isin_quote"}], "isin_quote")
        self.refused([row(note="x")], "note")
        self.refused({"acuite": row()}, "list")

    def test_a_fetch_date_after_today_and_a_shortened_quote_are_refused(self):
        self.refused([row(fetched_at="2026-12-25")], "fetched_at")
        self.refused([row(quote="Acuite Rating ... A/Stable")], "quote")

    def test_the_same_agency_twice_on_one_page_is_refused(self):
        self.refused([row(), row()], "twice")


class ReportTest(unittest.TestCase):
    """What the Reader sees, from a whole run."""

    @classmethod
    def setUpClass(cls):
        cls.plain = cases.build("insufficient")
        cls.data = copy.deepcopy(cls.plain)
        isin = cls.data["isin"]
        cls.data["exchange_ratings"] = [
            dict(ROW, status="agent_found", isin_quote="Example ({})".format(isin))]
        cls.text = report.render(cls.data)

    def test_the_block_says_who_shows_it_and_that_it_is_not_scored(self):
        block = self.text.split("#### Rating shown by an exchange")[1].split("\n### ")[0]
        self.assertIn("Acuité", block)
        self.assertIn("A/Stable", block)
        self.assertIn("NSE", block)
        self.assertIn("Agent-found", block)
        self.assertIn("(fetched 2026-12-15)", block)
        self.assertIn("not counted in the Risk score", block)

    def shown(self, *rows):
        data = copy.deepcopy(self.data)
        data["exchange_ratings"] = [dict(data["exchange_ratings"][0], **one) for one in rows]
        return report.render(data), report.summary(data)

    def test_a_filing_is_named_as_a_filing_and_not_as_the_exchanges_own_word(self):
        url = "https://nsearchives.nseindia.com/content/debt/WDM/X.pdf"
        text, _ = self.shown({"source_url": url})
        self.assertIn("A/Stable, as stated in a filing on NSE. Agent-found", text)
        self.assertIn("A/Stable, as shown by NSE. Agent-found", self.text)

    def test_two_rows_that_differ_tell_the_reader_to_check_the_agency(self):
        text, _ = self.shown({}, {"rating": "AA/Stable", "agency": "indiaratings",
                                  "quote": "IND AA/Stable by India Ratings"})
        self.assertIn(report.EXCHANGE_RATINGS_DIFFER, text)
        self.assertNotIn(report.EXCHANGE_RATINGS_DIFFER, self.text)

    def test_the_line_on_rows_that_differ_speaks_of_the_wording_only(self):
        """A/Stable and A can be the same Rating: the line must be true for them too."""
        self.assertIn("same words", report.EXCHANGE_RATINGS_DIFFER)
        self.assertNotIn("do not show the same Rating", report.EXCHANGE_RATINGS_DIFFER)

    def test_the_chat_summary_names_it_as_not_scored(self):
        self.assertIn("Rating shown by an exchange or depository (not scored): Acuité A/Stable",
                      report.summary(self.data))
        self.assertNotIn("Rating shown by an exchange", report.summary(self.plain))

    def test_without_rows_there_is_no_block(self):
        self.assertNotIn("Rating shown by an exchange", report.render(self.plain))

    def test_risk_and_coverage_do_not_change(self):
        self.assertEqual(self.data["risk"], self.plain["risk"])
        ids = {one["id"] for one in self.data["data_coverage"]["sections"]}
        self.assertNotIn("exchange_ratings", ids)

    def test_the_grade_line_points_to_it_and_never_says_only_that_none_was_found(self):
        data = cases.build("nothing_checked")
        data["exchange_ratings"] = [
            dict(ROW, status="agent_found", isin_quote="Example ({})".format(data["isin"]))]
        text = report.render(data)
        line = next(l for l in text.splitlines() if "readable long-term Rating was" in l)
        self.assertIn("An exchange or depository shows a Rating", line)
        self.assertIn("- Check the Rating an exchange or depository shows, and its date,", text)

    def test_its_page_is_among_the_sources_used(self):
        used = self.text.split("### Sources used")[1].split("\n### ")[0]
        self.assertIn(ROW["source_url"], used)

    def test_the_contract_refuses_a_bad_row(self):
        for changes in ({"source_url": "https://x.example/a"}, {"isin_quote": "no isin"},
                        {"rating": "AAA"}, {"status": "ok"},
                        {"source_url": "https://forum.nseindia.com/x"}):
            with self.subTest(changes):
                data = copy.deepcopy(self.data)
                data["exchange_ratings"][0].update(changes)
                with self.assertRaises(bundle.ContractError):
                    sections.validate(data)


class RunTest(unittest.TestCase):
    def test_a_run_carries_the_row_and_leaves_the_risk_alone(self):
        before = cases.build("insufficient")
        cases.CASES["_exchange"] = cases.CASES["insufficient"]
        self.addCleanup(cases.CASES.pop, "_exchange")
        cases.EDITS["_exchange"] = lambda found: found.update(exchange_ratings=[
            row(isin_quote="Example ({})".format(before["isin"]))])
        self.addCleanup(cases.EDITS.pop, "_exchange")
        after = cases.build("_exchange")
        self.assertEqual(after["exchange_ratings"][0]["rating"], "A/Stable")
        self.assertEqual(after["risk"], before["risk"])
        self.assertEqual(after["data_coverage"], before["data_coverage"])
        self.assertEqual(after["ratings"], before["ratings"])


class NotFoundWordingTest(unittest.TestCase):
    def test_a_page_without_this_bond_is_never_said_to_prove_it_has_no_rating(self):
        data = cases.build("acuite_script")
        for field in data["ratings"]["acuite"].values():
            field.update(value=None, status="not_found")
        data["rating_ages"], data["rating_history"] = {}, {}
        line = next(l for l in report.render(data).splitlines() if l.startswith("- Acuité: Not found"))
        self.assertNotIn("no Rating exists", line)
        self.assertIn("does not show that the Bond has no Rating", line)


if __name__ == "__main__":
    unittest.main()
