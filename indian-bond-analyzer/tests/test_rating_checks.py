"""Checking the Ratings the agent gave in the facts file (rating_pages, ratings) and its rating
history (analyze/ratings.py)."""

import datetime
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import facts, ratings  # noqa: E402
from analyze.rating_fields import RATING_FIELDS  # noqa: E402

URL = "https://www.icra.in/Rationale/x"
CRISIL_URL = "https://www.crisilratings.com/en/rationale/x.html"

TODAY = datetime.date(2026, 12, 17)  # the run day, pinned


def found(value, url=URL, status="agent_found"):
    field = {"value": value, "source_url": url, "fetched_at": "2026-12-01", "status": status}
    if status == "agent_found":
        field["quote"] = "SYNTHETIC: quote"
    return field


def nothing_found(url):
    return {name: found(None, url, "not_found") for name in RATING_FIELDS}


class CheckRatingsTest(unittest.TestCase):
    def test_nothing_given_is_no_ratings(self):
        self.assertEqual(ratings.check_ratings(None, TODAY), {})

    def test_the_fields_the_agent_gave_come_back_by_agency(self):
        given = {"ratings": {"icra": {"rating": found("[ICRA]AA")}}}
        self.assertEqual(ratings.check_ratings(given, TODAY), given["ratings"])

    def test_a_page_address_may_be_given_only_for_a_script_agency(self):
        with self.assertRaisesRegex(facts.FactsError, r"rating_pages has 'icra'; only acuite, "
                                                      r"infomerics can be given a page address\."):
            ratings.check_ratings({"rating_pages": {"icra": "x"}}, TODAY)

    def test_a_script_agency_cannot_have_both_a_page_and_ratings(self):
        given = {"rating_pages": {"acuite": "x"},
                 "ratings": {"acuite": nothing_found("https://connect.acuite.in/x")}}
        with self.assertRaisesRegex(facts.FactsError, "both rating_pages.acuite and ratings.acuite"):
            ratings.check_ratings(given, TODAY)

    def test_a_script_agency_may_be_given_only_as_not_found_on_its_own_hosts(self):
        ratings.check_ratings({"ratings": {"acuite": nothing_found("https://connect.acuite.in/x")}}, TODAY)
        with self.assertRaisesRegex(facts.FactsError, "must be a page of connect.acuite.in itself"):
            ratings.check_ratings({"ratings": {"acuite": nothing_found("https://www.acuite.in/x")}}, TODAY)

    def test_the_rating_date_must_be_a_real_date(self):
        given = {"ratings": {"icra": {"rating_date": found("2026-13-45")}}}
        with self.assertRaisesRegex(facts.FactsError, r"ratings\.icra\.rating_date: value "
                                                      r"'2026-13-45' is not a date\. Give YYYY-MM-DD"):
            ratings.check_ratings(given, TODAY)


class CheckRatingHistoryTest(unittest.TestCase):
    def row(self, **fields):
        row = {"rating_date": found("2025-01-15"), "action": found("Assigned")}
        row.update(fields)
        return row

    def test_nothing_given_is_no_history(self):
        self.assertEqual(ratings.check_rating_history(None, TODAY), {})

    def test_a_row_comes_back_with_its_action_as_the_one_word(self):
        given = {"rating_history": {"icra": [self.row(action=found("Rating Reaffirmed"))]}}
        rows = ratings.check_rating_history(given, TODAY)
        self.assertEqual(rows["icra"][0]["action"]["value"], "Reaffirmed")

    def test_a_row_needs_a_stated_date(self):
        row = self.row()
        del row["rating_date"]
        with self.assertRaisesRegex(facts.FactsError, r"rating_history\.icra\[0\]\.rating_date "
                                                      r"must be given with status agent_found"):
            ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)

    def test_a_rating_history_table_row_with_no_action_word_is_kept_without_one(self):
        # An agency's rating history table states a date and the Rating, but no action word.
        row = {"rating_date": found("2017-07-26", CRISIL_URL),
               "rating": found("CRISIL BBB+", CRISIL_URL),
               "instrument": found("Non Convertible Debentures", CRISIL_URL)}
        rows = ratings.check_rating_history({"rating_history": {"crisil": [row]}}, TODAY)
        self.assertNotIn("action", rows["crisil"][0])
        self.assertEqual(rows["crisil"][0]["rating"]["value"], "CRISIL BBB+")

    def test_an_action_given_as_not_checked_or_not_found_is_left_out_of_the_row(self):
        for status in ("not_checked", "not_found"):
            url = None if status == "not_checked" else URL
            field = {"value": None, "source_url": url, "fetched_at": url and "2026-12-01",
                     "status": status}
            row = {"rating_date": found("2017-07-26"), "rating": found("[ICRA]BBB+"),
                   "action": field}
            rows = ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)
            self.assertNotIn("action", rows["icra"][0], status)

    def test_an_action_that_is_given_still_needs_exactly_one_known_word(self):
        row = self.row(rating=found("[ICRA]A"), action=found("Rating revised"))
        with self.assertRaisesRegex(facts.FactsError, r"rating_history\.icra\[0\]\.action: value "
                                                      r"'Rating revised' must hold exactly one of"):
            ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)

    def test_a_row_with_neither_an_action_word_nor_a_rating_is_refused(self):
        for row in ({"rating_date": found("2017-07-26")},
                    {"rating_date": found("2017-07-26"),
                     "action": {"value": None, "source_url": None, "fetched_at": None,
                                "status": "not_checked"}},
                    {"rating_date": found("2017-07-26"), "rating": found(None, URL, "not_found")}):
            with self.assertRaisesRegex(facts.FactsError, r"rating_history\.icra\[0\] states "
                                                          r"neither an action word nor a Rating"):
                ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)

    def test_a_rating_with_its_outlook_or_watch_after_a_slash_is_refused_with_what_to_give(self):
        # Rating history tables print "CRISIL BBB+/Watch Negative": the symbol is not read from
        # such text (no guess), so the agent is told to give the symbol alone.
        for text, symbol in (("CRISIL BBB+/Watch Negative", "CRISIL BBB+"),
                             ("CRISIL A/Negative", "CRISIL A"),
                             ("CRISIL A- / Watch Developing", "CRISIL A-")):
            row = {"rating_date": found("2017-07-26", CRISIL_URL),
                   "rating": found(text, CRISIL_URL)}
            with self.subTest(text=text), self.assertRaisesRegex(
                    facts.FactsError,
                    r"rating_history\.crisil\[0\]\.rating: value '{}' holds more than the Rating "
                    r"symbol\. Give only the symbol as published \(here '{}'\)".format(
                        re.escape(text), re.escape(symbol))):
                ratings.check_rating_history({"rating_history": {"crisil": [row]}}, TODAY)

    def test_a_rating_with_the_issuer_not_cooperating_note_is_still_accepted(self):
        row = self.row(rating=found("[ICRA]D/Issuer Not Cooperating"),
                       action=found("Issuer Not Cooperating"))
        ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)

    def test_an_action_word_inside_the_rating_of_a_row_with_no_action_is_refused(self):
        # The word is stated by the source, so the agent gives it as the action; the script
        # never reads a withdrawal out of the rating text.
        for text in ("Withdrawn", "CRISIL BBB/Stable (Withdrawn)"):
            row = {"rating_date": found("2017-07-26", CRISIL_URL),
                   "rating": found(text, CRISIL_URL)}
            with self.subTest(text=text), self.assertRaisesRegex(
                    facts.FactsError,
                    r"rating_history\.crisil\[0\]\.rating: value '{}' holds the action word "
                    r"'Withdrawn'\. Give it in action".format(re.escape(text))):
                ratings.check_rating_history({"rating_history": {"crisil": [row]}}, TODAY)

    def test_a_field_a_row_may_not_have_is_named_with_its_place(self):
        row = self.row(strengths=found(["x"]))
        with self.assertRaisesRegex(facts.FactsError, r"rating_history\.icra\[0\]\.strengths is "
                                                      r"not a field the agent may give"):
            ratings.check_rating_history({"rating_history": {"icra": [row]}}, TODAY)

    def test_a_script_agency_has_no_history_from_the_agent(self):
        with self.assertRaisesRegex(facts.FactsError, "the script reads acuite"):
            ratings.check_rating_history({"rating_history": {"acuite": []}}, TODAY)

    def test_one_action_word_is_found_in_the_published_text(self):
        self.assertEqual(ratings.one_action_word("[ICRA]AA; Reaffirmed"), "Reaffirmed")
        self.assertIsNone(ratings.one_action_word("assigned and upgraded"))
        self.assertIsNone(ratings.one_action_word(None))


if __name__ == "__main__":
    unittest.main()
