"""Credible news (analyze/news.py): the facts file's "news" checked, the credible outlets kept,
the rest dropped, and the bundle's "news" contract (synthetic test data, no network)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import sections  # noqa: E402
from analyze import news  # noqa: E402
from tests.bundles import full_bundle  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 17)
NOT_CHECKED = {"state": "not_checked", "as_of": "2026-12-17",
               "message": news.NOT_CHECKED_MESSAGE, "checked": None, "groups": []}


class NotCheckedTest(unittest.TestCase):
    def test_a_facts_file_without_news_is_not_checked_and_the_agent_is_told_what_to_search(self):
        section, notes, warnings = news.collect(None, {}, RUN_DAY)
        self.assertEqual(section, NOT_CHECKED)
        self.assertEqual(warnings, [])
        self.assertEqual(len(notes), 1)
        for word in ("news", "--found", "12 months", "10", "results", "rating_action",
                     "legal_or_default", "issue_related"):
            self.assertIn(word, notes[0])

    def test_not_checked_never_says_no_reliable_news_was_found(self):
        self.assertNotIn("No reliable news found", news.NOT_CHECKED_MESSAGE)
        self.assertIn("not", news.NOT_CHECKED_MESSAGE.lower())

    def test_the_step_reads_the_run_day_of_the_context(self):
        context = sections.Context(None, {}, "INE000000000", RUN_DAY, None)
        made, notes, warnings = news.step(context)
        self.assertEqual(made, {"news": NOT_CHECKED})

    def test_news_comes_before_the_group_and_the_risk_and_is_checked_by_its_own_validator(self):
        # the group section reads News's short names of the Issuer (review of change 4)
        order = [one.keys for one in sections.SECTIONS]
        at = order.index(("news",))
        self.assertEqual(order[at + 1:at + 4], [("group_entities",), ("earlier_bonds",),
                                                ("data_coverage", "risk")])
        last = sections.SECTIONS[at]
        self.assertIs(last.step, news.step)
        self.assertIs(last.validate, news.validate)
        news.validate(NOT_CHECKED)
        sections.validate(full_bundle())


def item(**over):
    base = {"category": "results", "outlet": "Economic Times", "date": "2026-11-10",
            "source_url": "https://economictimes.indiatimes.com/markets/story-1",
            "fetched_at": "2026-12-16", "quote": "SYNTHETIC: Acme Finance Q2 profit rises"}
    base.update(over)
    return base


def given(*items, **over):
    news_key = {"status": "agent_found", "source_url": None, "fetched_at": None,
                "items": list(items)}
    news_key.update(over)
    return {"news": news_key}


def collect(*items, **over):
    return news.collect(given(*items, **over), {}, RUN_DAY)


def shown(section):
    """(category, outlet, date, headline) of every item in the order the Reader sees them."""
    return [(group["category"], one["outlet"], one["date"], one["headline"])
            for group in section["groups"] for one in group["items"]]


class FoundTest(unittest.TestCase):
    def test_items_are_grouped_in_the_fixed_order_newest_first_each_with_its_source(self):
        section, notes, warnings = collect(
            item(category="issue_related", date="2026-10-01", quote="Issue opens",
                 source_url="https://www.nseindia.com/a/1", outlet="NSE"),
            item(category="results", date="2026-08-01", quote="Old results"),
            item(category="legal_or_default", date="2026-09-01", quote="Court order",
                 source_url="https://www.bseindia.com/x/2", outlet="BSE"),
            item(category="results", date="2026-11-10", quote="New results",
                 source_url="https://www.business-standard.com/r/3", outlet="Business Standard"),
            item(category="rating_action", date="2026-07-01", quote="Rating reaffirmed",
                 source_url="https://www.icra.in/Rationale/9", outlet="ICRA"))
        self.assertEqual(section["state"], "found")
        self.assertEqual([g["category"] for g in section["groups"]],
                         ["results", "rating_action", "legal_or_default", "issue_related"])
        self.assertEqual([one["headline"] for one in section["groups"][0]["items"]],
                         ["New results", "Old results"])
        first = section["groups"][0]["items"][0]
        self.assertEqual(first, {"status": "agent_found", "outlet": "Business Standard",
                                 "date": "2026-11-10", "headline": "New results",
                                 "url": "https://www.business-standard.com/r/3",
                                 "fetched_at": "2026-12-16"})
        self.assertIsNone(section["message"])
        self.assertEqual((section["as_of"], section["checked"]), ("2026-12-17", None))
        self.assertEqual((notes, warnings), ([], []))
        news.validate(section)

    def test_a_category_with_nothing_has_no_group(self):
        section, _, _ = collect(item(category="rating_action", outlet="CRISIL",
                                     source_url="https://www.crisilratings.com/en/x"))
        self.assertEqual([g["category"] for g in section["groups"]], ["rating_action"])

    def test_an_outlet_may_be_given_by_a_known_alias_and_is_shown_by_its_one_name(self):
        section, _, _ = collect(item(outlet="The Economic Times"),
                                item(outlet="  economic   TIMES ", quote="Another"))
        self.assertEqual({row[1] for row in shown(section)}, {"Economic Times"})

    def test_every_credible_host_is_accepted_with_its_outlet_and_subdomains_too(self):
        for url, outlet in (
                ("https://economictimes.indiatimes.com/a", "Economic Times"),
                ("https://m.economictimes.indiatimes.com/a", "Economic Times"),
                ("https://www.business-standard.com/a", "Business Standard"),
                ("https://www.livemint.com/a", "Mint"),
                ("https://www.thehindubusinessline.com/a", "BusinessLine"),
                ("https://www.financialexpress.com/a", "Financial Express"),
                ("https://www.reuters.com/a", "Reuters"),
                ("https://www.thehindu.com/a", "The Hindu"),
                ("https://www.moneycontrol.com/a", "Moneycontrol"),
                ("https://www.nseindia.com/a", "NSE"),
                ("https://www.bseindia.com/a", "BSE"),
                ("https://www.sebi.gov.in/a", "SEBI"),
                ("https://www.rbi.org.in/a", "RBI"),
                ("https://www.crisilratings.com/a", "CRISIL"),
                ("https://www.icra.in/a", "ICRA"),
                ("https://www.careratings.com/a", "CARE Ratings"),
                ("https://connect.acuite.in/a", "Acuit\u00e9"),
                ("https://www.infomerics.com/a", "Infomerics"),
                ("https://www.indiaratings.co.in/a", "India Ratings")):
            with self.subTest(url=url):
                section, _, _ = collect(item(source_url=url, outlet=outlet))
                self.assertEqual(section["state"], "found")

    def test_an_outlet_that_does_not_belong_to_the_host_is_refused(self):
        with self.assertRaises(news.FactsError) as ctx:
            collect(item(outlet="Reuters"))
        self.assertIn("news.items[0].outlet", str(ctx.exception))
        self.assertIn("economictimes.indiatimes.com", str(ctx.exception))


class ExcludedSourcesTest(unittest.TestCase):
    BAD = ("https://someblog.blogspot.com/2026/11/post", "https://medium.com/@x/post-1",
           "https://www.reddit.com/r/IndiaInvestments/comments/1", "https://x.com/user/status/1",
           "https://twitter.com/user/status/1", "https://www.facebook.com/p/1",
           "https://www.youtube.com/watch?v=1", "https://t.me/channel/1",
           "https://forum.example.org/thread/1", "https://unknownnews.example.com/a",
           "https://economictimes.indiatimes.com.evil.com/a",
           "https://evil.com/economictimes.indiatimes.com/a",
           "https://notbusiness-standard.com/a",
           "https://economictimes.indiatimes.com@evil.com/a",
           "https://blogs.economictimes.indiatimes.com/a")

    def test_a_non_credible_source_never_appears_and_the_agent_is_told_its_host(self):
        for url in self.BAD:
            with self.subTest(url=url):
                section, notes, _ = collect(item(), item(source_url=url, outlet="Reuters",
                                                         quote="Rumour mill"))
                self.assertEqual([row[3] for row in shown(section)],
                                 ["SYNTHETIC: Acme Finance Q2 profit rises"])
                self.assertEqual(len(notes), 1)
                self.assertIn("not a credible", notes[0])
                self.assertNotIn("Rumour mill", str(section))

    def test_a_forum_or_blog_path_on_a_credible_host_is_dropped_like_any_other(self):
        for path in ("/mcforum/topic/1", "/messageboard/x", "/blog/post", "/Blogs/post",
                     "/community/a", "/forum/a", "/discuss/a"):
            with self.subTest(path=path):
                section, notes, _ = collect(
                    item(), item(source_url="https://www.moneycontrol.com" + path,
                                 outlet="Moneycontrol", quote="Chat"))
                self.assertEqual(len(shown(section)), 1)
                self.assertIn("www.moneycontrol.com", notes[0])
                self.assertNotIn("mcforum", notes[0])

    def test_a_forum_path_written_in_a_disguised_way_is_still_dropped(self):
        for path in ("//blog/x", "/%62log/x", "/%2562log/x", "/./blog/x", "/a/../blog/x",
                     "/;x/blog", "/Message%42oard/x", "///forum", "/markets/blog/a",
                     "/a%2Fcommunity/x", "/blog;jsessionid=1/x"):
            with self.subTest(path=path):
                section, _, _ = collect(
                    item(), item(source_url="https://www.moneycontrol.com" + path,
                                 outlet="Moneycontrol", quote="Chat"))
                self.assertEqual(len(shown(section)), 1)

    def test_a_news_path_that_only_looks_near_a_forum_name_stays(self):
        section, _, _ = collect(item(source_url="https://www.moneycontrol.com/news/a/blog-b/c",
                                     outlet="Moneycontrol"))
        self.assertEqual(len(shown(section)), 1)

    def test_an_invalid_port_is_not_credible(self):
        section, _, _ = collect(item(), item(
            source_url="https://economictimes.indiatimes.com:99999999/a", quote="Port"))
        self.assertEqual(len(shown(section)), 1)

    def test_the_note_names_the_dropped_host_not_the_page(self):
        _, notes, _ = collect(item(), item(source_url="https://www.reddit.com/r/x/comments/1",
                                           outlet="Reuters"))
        self.assertIn("www.reddit.com", notes[0])
        self.assertNotIn("comments", notes[0])

    def test_when_every_item_is_dropped_the_report_says_no_reliable_news_found(self):
        section, notes, _ = collect(item(source_url="https://x.com/a/status/1", outlet="X"),
                                    item(source_url="https://unknown.example.com/a",
                                         outlet="Unknown"))
        self.assertEqual(section["state"], "not_found")
        self.assertEqual(section["message"], "No reliable news found")
        self.assertEqual((section["groups"], section["checked"]), ([], None))
        self.assertEqual(len(notes), 1)
        news.validate(section)


class NotFoundTest(unittest.TestCase):
    def test_not_found_with_a_page_that_was_checked_says_no_reliable_news_found(self):
        section, notes, _ = news.collect(
            {"news": {"status": "not_found", "items": [],
                      "source_url": "https://www.bseindia.com/corporates/ann.html",
                      "fetched_at": "2026-12-16"}}, {}, RUN_DAY)
        self.assertEqual(section, {
            "state": "not_found", "as_of": "2026-12-17", "message": "No reliable news found",
            "checked": {"source_url": "https://www.bseindia.com/corporates/ann.html",
                        "fetched_at": "2026-12-16"}, "groups": []})
        self.assertEqual(notes, [])
        news.validate(section)

    def test_not_found_needs_a_source_on_a_credible_host_and_no_items(self):
        base = {"status": "not_found", "items": [], "fetched_at": "2026-12-16",
                "source_url": "https://www.bseindia.com/a"}
        for change in ({"source_url": "https://www.reddit.com/r/x"}, {"source_url": None},
                       {"fetched_at": None}, {"items": [item()]}):
            with self.subTest(change=change):
                with self.assertRaises(news.FactsError):
                    news.collect({"news": dict(base, **change)}, {}, RUN_DAY)

    def test_not_checked_given_by_the_agent_is_the_same_as_not_given_and_needs_nothing(self):
        section, notes, _ = news.collect(
            {"news": {"status": "not_checked", "items": [], "source_url": None,
                      "fetched_at": None}}, {}, RUN_DAY)
        self.assertEqual(section, NOT_CHECKED)
        self.assertEqual(len(notes), 1)
        with self.assertRaises(news.FactsError):
            news.collect({"news": {"status": "not_checked", "items": [item()],
                                   "source_url": None, "fetched_at": None}}, {}, RUN_DAY)


class DuplicatesTest(unittest.TestCase):
    def test_the_same_url_in_another_spelling_is_one_item(self):
        urls = ("https://economictimes.indiatimes.com/markets/story-1",
                "http://www.economictimes.indiatimes.com/markets/story-1/",
                "https://economictimes.indiatimes.com/markets/story-1?utm_source=x&utm_medium=y",
                "https://economictimes.indiatimes.com/markets/story-1#comments")
        for url in urls[1:]:
            with self.subTest(url=url):
                section, notes, _ = collect(item(), item(source_url=url, quote="Different words"))
                self.assertEqual(len(shown(section)), 1)
                self.assertTrue(any("duplicate" in note for note in notes))

    def test_a_url_that_differs_in_a_real_query_or_path_is_another_item(self):
        section, _, _ = collect(
            item(source_url="https://economictimes.indiatimes.com/a?id=1", quote="One"),
            item(source_url="https://economictimes.indiatimes.com/a?id=2", quote="Two"),
            item(source_url="https://economictimes.indiatimes.com/b", quote="Three"))
        self.assertEqual(len(shown(section)), 3)

    def test_the_same_story_from_two_outlets_is_one_item_the_earliest_dated_wins(self):
        section, _, _ = collect(
            item(date="2026-11-12", outlet="Business Standard",
                 source_url="https://www.business-standard.com/a",
                 quote="Acme Finance: Q2 profit rises!"),
            item(date="2026-11-10", quote="ACME FINANCE Q2 PROFIT RISES"))
        self.assertEqual([(row[1], row[2]) for row in shown(section)],
                         [("Economic Times", "2026-11-10")])

    def test_on_the_same_date_the_outlet_earlier_in_the_credible_list_wins(self):
        section, _, _ = collect(
            item(outlet="Moneycontrol", source_url="https://www.moneycontrol.com/a",
                 quote="Same   headline"),
            item(outlet="Business Standard", source_url="https://www.business-standard.com/a",
                 quote="Same headline"))
        self.assertEqual([row[1] for row in shown(section)], ["Business Standard"])


class WindowAndCapTest(unittest.TestCase):
    def test_an_old_copy_does_not_swallow_a_recent_item_with_the_same_headline(self):
        section, notes, _ = collect(
            item(date="2025-01-01"),
            item(date="2026-11-01", outlet="Reuters", source_url="https://www.reuters.com/a"))
        self.assertEqual([(row[1], row[2]) for row in shown(section)],
                         [("Reuters", "2026-11-01")])
        self.assertEqual(len([n for n in notes if "12 months" in n]), 1)

    def test_two_stories_on_one_date_are_in_the_credible_list_order(self):
        section, _, _ = collect(
            item(outlet="Moneycontrol", source_url="https://www.moneycontrol.com/a",
                 quote="Story M"),
            item(outlet="Business Standard", source_url="https://www.business-standard.com/a",
                 quote="Story B"))
        self.assertEqual([row[1] for row in shown(section)], ["Business Standard", "Moneycontrol"])

    def test_an_item_older_than_12_months_is_dropped_with_a_note_and_exactly_12_months_stays(self):
        section, notes, _ = collect(
            item(date="2025-12-17", quote="Edge"),
            item(date="2025-12-16", quote="Too old", source_url="https://www.reuters.com/o",
                 outlet="Reuters"))
        self.assertEqual([row[3] for row in shown(section)], ["Edge"])
        self.assertTrue(any("12 months" in note for note in notes))

    def test_a_leap_day_run_counts_a_year_back_to_the_28th(self):
        section, _, _ = news.collect(
            given(item(date="2023-02-28", fetched_at="2024-02-28"),
                  item(date="2023-02-27", quote="Old", source_url="https://www.reuters.com/o",
                       outlet="Reuters", fetched_at="2024-02-28")), {}, datetime.date(2024, 2, 29))
        self.assertEqual(len(shown(section)), 1)

    def test_a_date_after_the_day_after_the_run_day_is_refused_and_that_day_is_allowed(self):
        collect(item(date="2026-12-18"))
        with self.assertRaises(news.FactsError) as ctx:
            collect(item(date="2026-12-19"))
        self.assertIn("after today", str(ctx.exception))

    def test_only_the_ten_newest_items_are_kept_and_the_agent_is_told(self):
        items = [item(date="2026-11-{:02d}".format(day), quote="Story {}".format(day),
                      source_url="https://economictimes.indiatimes.com/s/{}".format(day))
                 for day in range(1, 16)]
        section, notes, _ = collect(*items)
        rows = shown(section)
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0][2], "2026-11-15")
        self.assertEqual(rows[-1][2], "2026-11-06")
        self.assertTrue(any("10" in note and "newest" in note for note in notes))
        news.validate(section)

    def test_the_cap_counts_over_all_categories(self):
        cats = ("results", "rating_action", "legal_or_default", "issue_related")
        items = [item(category=cats[day % 4], date="2026-11-{:02d}".format(day),
                      quote="Story {}".format(day),
                      source_url="https://economictimes.indiatimes.com/s/{}".format(day))
                 for day in range(1, 13)]
        section, _, _ = collect(*items)
        self.assertEqual(sum(len(g["items"]) for g in section["groups"]), 10)
        self.assertNotIn("Story 1", [row[3] for row in shown(section)])
        self.assertNotIn("Story 2", [row[3] for row in shown(section)])


class FetchDateTest(unittest.TestCase):
    def test_a_fetch_date_after_the_run_day_is_refused_for_an_item_and_a_checked_page(self):
        with self.assertRaises(news.FactsError) as ctx:
            collect(item(fetched_at="2026-12-19"))
        self.assertIn("news.items[0].fetched_at", str(ctx.exception))
        self.assertIn("after today", str(ctx.exception))
        with self.assertRaises(news.FactsError) as ctx:
            news.collect({"news": {"status": "not_found", "items": [],
                                   "source_url": "https://www.bseindia.com/a",
                                   "fetched_at": "2026-12-19"}}, {}, RUN_DAY)
        self.assertIn("after today", str(ctx.exception))
        collect(item(fetched_at="2026-12-18"))


class RefusedFactsTest(unittest.TestCase):
    def refused(self, *items, text=None, **over):
        with self.assertRaises(news.FactsError) as ctx:
            collect(*items, **over)
        if text:
            self.assertIn(text, str(ctx.exception))
        return str(ctx.exception)

    def test_a_structural_fault_is_refused_naming_the_place(self):
        bad = item()
        del bad["fetched_at"]
        self.refused(bad, text="news.items[0]")
        self.refused(item(), item(category="gossip"), text="news.items[1].category")
        self.refused(item(date="10/11/2026"), text="news.items[0].date")
        self.refused(item(date="2026-02-30"), text="news.items[0].date")
        self.refused(item(source_url="ftp://economictimes.indiatimes.com/a"), text="source_url")
        self.refused(item(source_url="economictimes.indiatimes.com/a"), text="source_url")
        self.refused(item(quote=""), text="quote")
        self.refused(item(quote="x" * 301), text="quote")
        self.refused(item(fetched_at="2099-01-01"), text="fetched_at")
        self.refused(dict(item(), extra="x"), text="extra")
        self.refused("a string", text="news.items[0]")

    def test_the_news_object_itself_is_checked(self):
        self.refused(text="at least one item")  # agent_found with no items
        self.refused(item(), status="maybe", text="status")
        for bad in ({"status": "agent_found", "items": "x"}, [], "x", {"items": []},
                    {"status": "agent_found", "items": [item()], "other": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(news.FactsError):
                    news.collect({"news": bad}, {}, RUN_DAY)
        self.refused(*[item(quote="Story {}".format(i)) for i in range(51)], text="50")

    def test_agent_found_news_has_no_source_of_its_own(self):
        self.refused(item(), source_url="https://www.bseindia.com/a", text="source_url")

    def test_the_exact_words_of_a_credible_source_may_accuse_but_never_advise(self):
        section, _, _ = collect(item(quote="SEBI orders probe into alleged fraud at Acme",
                                     outlet="Reuters",
                                     source_url="https://www.reuters.com/a"))
        self.assertIn("fraud", shown(section)[0][3])
        news.validate(section)
        self.refused(item(quote="Analysts say investors should buy Acme bonds now"),
                     text="should buy")
        self.refused(item(quote="Acme bonds: safe to buy"), text="safe to buy")

    def test_news_is_given_by_the_agent_to_a_government_issuer_too_without_special_cases(self):
        section, _, _ = news.collect(given(item()), {"issuer_type": {"value": "Government"}},
                                     RUN_DAY)
        self.assertEqual(section["state"], "found")


class ValidateTest(unittest.TestCase):
    def valid(self):
        return collect(item(), item(category="rating_action", outlet="ICRA", date="2026-10-01",
                                    source_url="https://www.icra.in/Rationale/1",
                                    quote="Rating reaffirmed"))[0]

    def refused(self, edit, text=None):
        section = self.valid()
        edit(section)
        with self.assertRaises(bundle.ContractError) as ctx:
            news.validate(section)
        if text:
            self.assertIn(text, str(ctx.exception))

    def test_a_made_section_is_valid_and_so_is_the_whole_bundle(self):
        news.validate(self.valid())
        sections.validate(full_bundle(news=self.valid()))

    def test_a_section_with_a_wrong_shape_is_refused(self):
        self.refused(lambda s: s.pop("checked"), "exactly")
        self.refused(lambda s: s.update(extra=1), "exactly")
        self.refused(lambda s: s.update(state="maybe"), "state")
        self.refused(lambda s: s.update(as_of="17 Dec"), "as_of")
        self.refused(lambda s: s.update(message="No reliable news found"), "message")
        self.refused(lambda s: s.update(checked={"source_url": "https://www.bseindia.com/a",
                                                  "fetched_at": "2026-12-16"}), "checked")
        self.refused(lambda s: s.update(groups=[]), "groups")
        self.assertRaises(bundle.ContractError, news.validate, "x")

    def test_a_not_found_or_not_checked_section_must_say_so_and_hold_nothing(self):
        for state, message in (("not_found", news.NO_NEWS),
                               ("not_checked", news.NOT_CHECKED_MESSAGE)):
            ok = {"state": state, "as_of": "2026-12-17", "message": message, "checked": None,
                  "groups": []}
            news.validate(ok)
            for change in ({"message": None}, {"message": "Nothing"},
                           {"groups": self.valid()["groups"]}):
                with self.subTest(state=state, change=list(change)):
                    with self.assertRaises(bundle.ContractError):
                        news.validate(dict(ok, **change))
        with self.assertRaises(bundle.ContractError):
            news.validate({"state": "not_found", "as_of": "2026-12-17", "message": news.NO_NEWS,
                           "checked": {"source_url": "https://www.reddit.com/r/x",
                                       "fetched_at": "2026-12-16"}, "groups": []})

    def test_every_item_must_be_credible_dated_in_the_window_and_in_order(self):
        def first(s):
            return s["groups"][0]["items"][0]
        self.refused(lambda s: first(s).update(url="https://www.reddit.com/r/x"), "credible")
        self.refused(lambda s: first(s).update(outlet="Reuters"), "outlet")
        self.refused(lambda s: first(s).update(date="2025-12-16"), "12 months")
        self.refused(lambda s: first(s).update(date="2026-12-19"), "12 months")
        self.refused(lambda s: first(s).update(status="ok"), "agent_found")
        self.refused(lambda s: first(s).update(fetched_at="yesterday"), "fetched_at")
        self.refused(lambda s: first(s).update(headline=""), "headline")
        self.refused(lambda s: first(s).update(headline="Investors should buy this bond"),
                     "advice")
        self.refused(lambda s: first(s).pop("url"), "exactly")
        self.refused(lambda s: s["groups"].reverse(), "category")
        self.refused(lambda s: s["groups"][0].update(items=[]), "items")

    def test_items_are_newest_first_without_duplicates_and_at_most_ten(self):
        def same_group(s):
            one = s["groups"][0]["items"][0]
            s["groups"][0]["items"].append(dict(one, date="2026-11-11", url=one["url"] + "x",
                                                headline="Later"))
        self.refused(same_group, "newest first")

        def copy_url(s):
            one = s["groups"][0]["items"][0]
            s["groups"][0]["items"].append(dict(one, headline="Other words",
                                                url=one["url"] + "/?utm_source=a"))
        self.refused(copy_url, "duplicate")

        def copy_headline(s):
            one = s["groups"][1]["items"][0]
            s["groups"][1]["items"].append(dict(one, headline=one["headline"].upper(),
                                                url=one["url"] + "/2"))
        self.refused(copy_headline, "duplicate")

        def eleven(s):
            one = s["groups"][0]["items"][0]
            s["groups"][0]["items"] = [dict(one, url="{}/{}".format(one["url"], n),
                                            headline="Story {}".format(n)) for n in range(11)]
        self.refused(eleven, "at most 10")

    def test_a_forum_path_or_a_fetch_date_after_the_run_day_is_refused(self):
        self.refused(lambda s: s["groups"][0]["items"][0].update(
            url="https://www.moneycontrol.com/mcforum/t/1", outlet="Moneycontrol"), "credible")
        self.refused(lambda s: s["groups"][0]["items"][0].update(
            url="https://www.moneycontrol.com//%62log/t/1", outlet="Moneycontrol"), "credible")
        with self.assertRaises(bundle.ContractError):
            news.validate({"state": "not_found", "as_of": "2026-12-17", "message": news.NO_NEWS,
                           "checked": {"source_url": "https://www.bseindia.com/%62log/a",
                                       "fetched_at": "2026-12-16"}, "groups": []})
        self.refused(lambda s: s["groups"][0]["items"][0].update(fetched_at="2026-12-19"),
                     "fetched_at")
        section = self.valid()
        section["groups"][0]["items"][0]["fetched_at"] = "2026-12-18"
        news.validate(section)
        with self.assertRaises(bundle.ContractError):
            news.validate({"state": "not_found", "as_of": "2026-12-17", "message": news.NO_NEWS,
                           "checked": {"source_url": "https://www.bseindia.com/a",
                                       "fetched_at": "2026-12-19"}, "groups": []})

    def test_a_headline_of_a_credible_source_may_hold_accusing_words(self):
        section = self.valid()
        section["groups"][0]["items"][0]["headline"] = "Probe into alleged fraud at Acme"
        news.validate(section)


if __name__ == "__main__":
    unittest.main()
