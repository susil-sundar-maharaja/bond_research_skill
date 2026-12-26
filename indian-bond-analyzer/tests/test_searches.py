"""searches: the record of what the agent looked for. It tells "no search recorded" apart from
"source unavailable", and a real run is not finished while a section has neither a fact nor a
search (synthetic test data)."""

import contextlib
import copy
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "evals")))

import bundle  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from analyze import facts, searches, sites  # noqa: E402
from tests import reportcases as cases  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402

TODAY = datetime.date(2026, 12, 17)
FOUND = os.path.join(TESTS, "fixtures", "risk", "INE081A08314.json")


def item(topic="news", looked_at="Example Limited news 2026", searched_at="2026-12-15",
         result="nothing_found"):
    return {"topic": topic, "looked_at": looked_at, "searched_at": searched_at, "result": result,
            "saw": "Example Limited: words that came back"}


class CheckTest(unittest.TestCase):
    def refused(self, given, words):
        with self.assertRaises(facts.FactsError) as ctx:
            searches.check({"searches": given}, TODAY)
        self.assertIn(words, str(ctx.exception))

    def test_good_items_are_kept(self):
        given = [item(), item("crisil", "https://www.crisilratings.com/x", result="unavailable")]
        self.assertEqual(searches.check({"searches": given}, TODAY), given)
        self.assertEqual(searches.check(None, TODAY), [])

    def test_bad_items_are_refused_naming_the_place(self):
        self.refused({}, "list")
        self.refused(["x"], "searches[0]")
        self.refused([item(topic="weather")], "topic")
        self.refused([item(result="maybe")], "result")
        self.refused([item(looked_at=" ")], "looked_at")
        self.refused([item(looked_at="x" * 301)], "looked_at")
        self.refused([item(looked_at="https://")], "looked_at")
        self.refused([item(looked_at="you should buy this bond")], "looked_at")
        self.refused([item(searched_at="2026-12-25")], "searched_at")
        self.refused([item(searched_at="yesterday")], "searched_at")
        self.refused([dict(item(), extra=1)], "extra")
        self.refused([{"topic": "news"}], "looked_at")


class ReasonTest(unittest.TestCase):
    def test_the_three_reasons(self):
        self.assertEqual(searches.reason([], "news"), "Not checked (no search recorded)")
        self.assertEqual(searches.reason([item(result="unavailable")], "news"),
                         "Not checked (source unavailable)")
        for result in ("nothing_found", "read"):
            self.assertEqual(searches.reason([item(result=result)], "news"),
                             "Not checked (searched, no usable fact found)")
        mixed = [item(result="unavailable"), item(result="nothing_found")]
        self.assertEqual(searches.reason(mixed, "news"),
                         "Not checked (searched, no usable fact found)")

    def test_a_search_of_another_topic_does_not_count(self):
        self.assertEqual(searches.reason([item()], "crisil"), "Not checked (no search recorded)")


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.data = cases.build("nothing_checked")

    def test_with_no_record_nothing_is_called_unavailable(self):
        text = report.render(self.data)
        self.assertNotIn("source unavailable", text)
        self.assertIn("- CRISIL: Not checked (no search recorded).", text)

    def test_each_part_has_its_own_reason(self):
        self.data["searches"] = [item("crisil", result="unavailable"), item("icra")]
        text = report.render(self.data)
        self.assertIn("- CRISIL: Not checked (source unavailable).", text)
        self.assertIn("- ICRA: Not checked (searched, no usable fact found).", text)
        self.assertIn("- CARE Ratings: Not checked (no search recorded).", text)
        self.assertIn("- Rating from CRISIL: Not checked (source unavailable).", text)

    def test_the_searches_are_listed_for_the_reader(self):
        self.data["searches"] = [item()]
        block = report.render(self.data).split("### What was searched")[1].split("\n### ")[0]
        self.assertIn("- Searched for News: \"Example Limited news 2026\" on 2026-12-15. "
                      "Result: nothing found.", block)

    def test_no_record_says_so_in_the_list_and_at_the_top(self):
        text = report.render(self.data)
        self.assertIn("- No search is recorded.", text.split("### What was searched")[1])
        head = text.split("## Part 1")[0]
        self.assertIn("- Warning: No search is recorded for: Bond facts, ", head)

    def test_the_graders_accept_the_search_lines(self):
        import graders
        self.data["searches"] = [item(), item("crisil", "https://www.crisilratings.com/a?b=77")]
        text = report.render(self.data)
        for result in (graders.source_on_numbers(text),
                       graders.no_invented_numbers(self.data, text),
                       graders.not_found_shown(self.data, text)):
            self.assertTrue(result.ok, result.reasons)

    def test_the_contract_refuses_a_bad_item(self):
        self.data["searches"] = [item(topic="weather")]
        with self.assertRaises(bundle.ContractError):
            sections.validate(self.data)


class MissingTest(unittest.TestCase):
    def test_every_unread_part_with_no_search_is_missing(self):
        data = cases.build("nothing_checked")
        missing = searches.missing(data["searches"], sections.parts(data), False)
        # The Ratings of group companies are asked for company by company (group_lists.asks).
        self.assertEqual(set(missing), set(searches.TOPICS) - {"stated_warnings", "group_ratings"})
        data["searches"] = [item("news")]
        self.assertNotIn("news", searches.missing(data["searches"], sections.parts(data), False))

    def test_a_government_bond_needs_only_its_facts_and_news(self):
        data = cases.build("government")
        self.assertLessEqual(set(searches.missing([], sections.parts(data), True)),
                             {"bond_facts", "news"})

    def test_a_press_release_address_counts_as_the_scripts_own_search(self):
        data = cases.build("acuite_script")
        self.assertIn(("acuite", "read"), [(s["topic"], s["result"]) for s in data["searches"]])


class ScriptReadsTest(unittest.TestCase):
    """The script's own read of a press release: read or unavailable is about the page, never
    about whether a Rating came out of it."""
    URL = "https://connect.acuite.in/fcompany-details/X/1st_Jan_26"

    def made(self, pages):
        with tempfile.TemporaryDirectory() as tmp:
            fetcher, _ = make_fetcher(pages, tmp)
            fetcher.get("acuite", self.URL)
            return searches._script_reads({"rating_pages": {"acuite": self.URL}}, fetcher, TODAY)

    def test_a_page_that_was_read_but_gave_no_rating_is_not_called_unavailable(self):
        self.assertEqual(self.made({self.URL: page(b"<html>old layout</html>")})[0]["result"],
                         "read")

    def test_a_page_that_could_not_be_read_is_unavailable(self):
        self.assertEqual(self.made({})[0]["result"], "unavailable")


class GapWordingTest(unittest.TestCase):
    def test_news_gives_one_reason_only(self):
        data = cases.build("nothing_checked")
        data["searches"] = [item("news", result="unavailable")]
        block = report.render(data).split("### 6. News")[1].split("\n## ")[0]
        self.assertIn("- News: Not checked (source unavailable).", block)
        self.assertNotIn("it was not searched", block)

    def test_the_graders_skip_only_a_whole_search_line(self):
        import graders
        text = "## Part 1\n- Searched for a profit of 77 crore\n"
        self.assertTrue(list(graders._lines_to_check(text)))
        text = "## Part 1\n- Searched for News: \"X 77\" on 2026-12-15. Result: nothing found.\n"
        self.assertFalse(list(graders._lines_to_check(text)))


class RunTest(unittest.TestCase):
    """run.main(require_searches=True) is what the command line does."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.req = os.path.join(self.dir, "requirements.txt")
        open(self.req, "w").close()

    def call(self, found, **kwargs):
        argv = ["INE081A08314", "--out", os.path.join(self.dir, "b.json"),
                "--report-dir", os.path.join(self.dir, "reports")]
        if found is not None:
            path = os.path.join(self.dir, "found.json")
            with open(path, "w") as f:
                json.dump(found, f)
            argv += ["--found", path]
        out, err = io.StringIO(), io.StringIO()
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run.main(argv, fetcher=fetcher, requirements_path=self.req, today=TODAY,
                            require_searches=True, **kwargs)
        return code, out.getvalue(), err.getvalue()

    def facts(self):
        with open(FOUND) as f:
            return json.load(f)

    def test_an_unfinished_facts_file_makes_no_report_and_names_what_to_search(self):
        code, _, err = self.call(self.facts())
        self.assertEqual(code, 1)
        self.assertIn("news", err)
        self.assertIn("searches", err)
        self.assertEqual(sorted(os.listdir(self.dir)),
                         [n for n in ("cache", "found.json", "requirements.txt")
                          if os.path.exists(os.path.join(self.dir, n))])

    def test_a_search_for_every_gap_lets_the_report_through(self):
        found = self.facts()
        found["searches"] = [item(topic, words, result="unavailable")
                             for topic in searches.TOPICS
                             for words in ("Tata Steel Limited on nseindia.com",
                                           "Tata Steel Limited on bseindia.com")]
        code, _, err = self.call(found)  # every topic searched, but not on the websites named
        self.assertEqual(code, 1)
        self.assertIn('Moneycontrol ("site:moneycontrol.com Tata Steel Limited")', err)
        found["searches"] += [dict(item("news", sites.record(one, "INE081A08314",
                                                             "Tata Steel Limited", own)),
                                   saw="No results on " + one.name) for one in sites.SITES
                              for own in ((True,) if one.no_web_search else (True, False))]
        code, out, err = self.call(found)
        self.assertEqual(code, 1)  # the ICRA rationale's group list is still to read
        self.assertIn("group_lists", err)
        found["group_lists"] = [{"source_url": found["ratings"]["icra"]["rating"]["source_url"],
                                 "fetched_at": "2026-12-15", "rows": [],
                                 "saw": "Tata Steel Limited: rationale"}]
        code, out, err = self.call(found)
        self.assertEqual(code, 1)  # and whether it has a parent company (review of ticket 22)
        self.assertIn("group_parent_checked", err)
        found["group_parent_checked"] = {"status": "not_found", "source_url": found[
            "group_lists"][0]["source_url"], "fetched_at": "2026-12-15",
            "saw": "Tata Steel Limited: promoters and their shareholding"}
        code, out, err = self.call(found)
        self.assertEqual(code, 0, err)
        self.assertIn("Report saved:", out)

    def test_the_first_pass_with_no_facts_file_still_runs(self):
        code, out, err = self.call(None)
        self.assertEqual(code, 0, err)
        self.assertIn("searches", out)
        self.assertIn('NSDL India Bond Info ("INE081A08314 on indiabondinfo.nsdl.com")', out)

    def test_the_command_line_requires_the_searches(self):
        # The command line goes through run.start, which must never turn the rule off.
        with open(run.__file__) as f:
            self.assertIn("sys.exit(start(sys.argv[1:]))", f.read())
        with mock.patch.object(run, "main", return_value=0) as main:
            run.start(["INE081A08314"])
        self.assertIs(main.call_args.kwargs["require_searches"], True)


if __name__ == "__main__":
    unittest.main()
