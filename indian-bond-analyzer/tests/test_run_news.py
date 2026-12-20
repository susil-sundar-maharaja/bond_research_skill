"""Credible news through run.main, for five synthetic test ISINs (tests/fixtures/news) and a
facts file that gives no news."""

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
from analyze import facts, news  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

NBFC = "INE296A07RS9"     # one item in each category; a blog and a Reddit post dropped
PSU = "INE733E07KI9"      # the same story three ways: merged
COMPANY = "INE081A08314"  # searched, nothing found
HFC = "INE115A07QA1"      # every item from a source that is not credible
BANK = "INE062A08231"     # an accusing headline of a credible outlet; one old item
TODAY = datetime.date(2026, 12, 17)


class RunNewsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, isin, edit=None, folder="news"):
        with open(os.path.join(TESTS, "fixtures", folder, isin + ".json")) as f:
            found = json.load(f)
        if edit:
            edit(found)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, web = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher, today=TODAY)
        self.web = web
        return code, err.getvalue()

    def bundle(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def news(self, isin, edit=None):
        code, err = self.run_bond(isin, edit)
        self.assertEqual(code, 0, err)
        return self.bundle()["news"]


def rows(section):
    return [(group["category"], one["outlet"], one["date"]) for group in section["groups"]
            for one in group["items"]]


class FixtureTest(RunNewsCase):
    def test_an_nbfc_has_one_item_in_every_category_with_source_link_and_fetch_date(self):
        section = self.news(NBFC)
        self.assertEqual(section["state"], "found")
        self.assertEqual(rows(section), [
            ("results", "Business Standard", "2026-11-12"),
            ("rating_action", "CRISIL", "2026-09-05"),
            ("legal_or_default", "BSE", "2026-07-21"),
            ("issue_related", "NSE", "2026-08-30")])
        for group in section["groups"]:
            for one in group["items"]:
                self.assertTrue(one["url"].startswith("https://"))
                self.assertEqual((one["fetched_at"], one["status"]), ("2026-12-16", "agent_found"))

    def test_a_blog_and_a_reddit_post_never_appear_and_the_agent_is_told_their_hosts(self):
        self.news(NBFC)
        text = json.dumps(self.bundle()["news"])
        self.assertNotIn("blogspot", text)
        self.assertNotIn("reddit", text)
        self.assertNotIn("Is this NBFC", text)
        note = [n for n in self.bundle()["notes"] if n.startswith("News: 2 item(s)")]
        self.assertEqual(len(note), 1)
        self.assertIn("someblog.blogspot.com", note[0])
        self.assertIn("www.reddit.com", note[0])

    def test_the_same_story_from_two_outlets_and_a_tracking_copy_is_one_item(self):
        section = self.news(PSU)
        self.assertEqual(rows(section), [("results", "Moneycontrol", "2026-11-05"),
                                         ("issue_related", "Economic Times", "2026-10-14")])
        self.assertTrue(any("duplicate" in n for n in self.bundle()["notes"]))

    def test_a_company_with_nothing_found_says_no_reliable_news_found_with_the_page_checked(self):
        section = self.news(COMPANY)
        self.assertEqual(section["state"], "not_found")
        self.assertEqual(section["message"], "No reliable news found")
        self.assertEqual(section["checked"]["fetched_at"], "2026-12-16")
        self.assertEqual(section["groups"], [])

    def test_when_every_item_is_not_credible_the_report_says_no_reliable_news_found(self):
        section = self.news(HFC)
        self.assertEqual((section["state"], section["message"], section["groups"]),
                         ("not_found", "No reliable news found", []))
        note = [n for n in self.bundle()["notes"] if n.startswith("News: 4 item(s)")]
        self.assertIn("economictimes.indiatimes.com.evil.example.com", note[0])

    def test_a_credible_outlets_accusing_headline_is_shown_as_its_exact_words_with_a_link(self):
        section = self.news(BANK)
        self.assertEqual(rows(section), [("rating_action", "ICRA", "2026-05-20"),
                                         ("legal_or_default", "Reuters", "2026-06-10")])
        legal = section["groups"][1]["items"][0]
        self.assertIn("alleged fraud", legal["headline"])
        self.assertEqual(legal["url"], "https://www.reuters.com/business/finance/synthetic-bank-probe")
        self.assertTrue(any("12 months" in n for n in self.bundle()["notes"]))

    def test_no_script_reads_the_web_for_news(self):
        self.news(NBFC)
        for url in self.web.calls:
            for domain, _ in facts.CREDIBLE:
                if domain != "acuite.in":  # the Ratings section reads Acuite, not the news
                    self.assertNotIn(domain, url)


class NotGivenTest(RunNewsCase):
    def test_a_facts_file_without_news_is_not_checked_and_the_agent_is_told_what_to_do(self):
        code, err = self.run_bond(NBFC, folder="found")
        self.assertEqual(code, 0, err)
        data = self.bundle()
        self.assertEqual(data["news"]["state"], "not_checked")
        self.assertNotIn("No reliable news found", json.dumps(data["news"]))
        self.assertTrue(any(n.startswith('The facts file has no usable "news"')
                            for n in data["notes"]))

    def test_no_facts_file_at_all_is_not_checked(self):
        err = io.StringIO()
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([NBFC, "--out", self.out], requirements_path=self.req,
                            fetcher=fetcher, today=TODAY)
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(self.bundle()["news"]["state"], "not_checked")


class RefusedTest(RunNewsCase):
    def refused(self, edit, text):
        code, err = self.run_bond(NBFC, edit)
        self.assertEqual(code, 1)
        self.assertIn(text, err)
        self.assertFalse(os.path.exists(self.out))

    def test_a_date_after_the_run_day_stops_the_run_naming_the_item(self):
        def edit(found):
            found["news"]["items"][0]["date"] = "2026-12-25"
        self.refused(edit, "news.items[0].date 2026-12-25 is after today")

    def test_advice_in_a_headline_stops_the_run(self):
        def edit(found):
            found["news"]["items"][0]["quote"] = "Why investors should buy these bonds now"
        self.refused(edit, "should buy")

    def test_an_unknown_category_stops_the_run(self):
        def edit(found):
            found["news"]["items"][1]["category"] = "gossip"
        self.refused(edit, "news.items[1].category")


if __name__ == "__main__":
    unittest.main()
