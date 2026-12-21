"""The websites every run must try, and what counts as having tried one (synthetic data)."""

import datetime
import json
import os
import re
import sys
import unittest
import unittest.mock

for folder in ("evals", "scripts"):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, folder)))

import report  # noqa: E402
from analyze import facts, searches, sites  # noqa: E402
import graders  # noqa: E402
from tests import reportcases as cases  # noqa: E402

ISIN = "INE081A08314"
ISSUER = "Example Agritech Limited"
NAMES = ["NSDL India Bond Info", "NSE", "BSE", "Acuité", "Infomerics", "CRISIL", "ICRA",
         "CARE Ratings", "India Ratings", "Moneycontrol", "Business Standard", "Economic Times"]


SAW = "Example Agritech Limited, INE081A08314: words the website showed"


def search(looked_at, result="nothing_found", topic="news", saw=SAW):
    one = {"topic": topic, "looked_at": looked_at, "searched_at": "2026-12-15", "result": result}
    return dict(one, saw=saw) if saw else one


def every_way(isin, issuer):
    """The records of every website, tried each way it has."""
    return [search(sites.record(one, isin, issuer, own)) for one in sites.SITES
            for own in ((True,) if one.no_web_search else (True, False))]


def shut(*looked_at):
    return [search(one, "unavailable") for one in looked_at]


def state(key, items=(), cited=(), issuer=ISSUER):
    found = {one.key: how for one, how in sites.status(items, cited, ISIN, issuer, False)}
    return found[key]


class ListTest(unittest.TestCase):
    def test_the_list_is_the_users(self):
        self.assertEqual([one.name for one in sites.SITES], NAMES)

    def test_every_site_is_one_a_fact_may_be_cited_from(self):
        for one in sites.SITES:
            url = "https://www.{}/x/y".format(one.hosts[0])
            self.assertTrue(facts.credible(url) or facts.registry_name(url), url)

    def test_a_government_bond_needs_only_the_sites_of_its_sections(self):
        found = sites.status((), (), "IN0020230085", None, True)
        self.assertEqual([one.name for one, _ in found],
                         ["NSDL India Bond Info", "Moneycontrol", "Business Standard",
                          "Economic Times"])


class TriedTest(unittest.TestCase):
    def test_nothing_recorded_is_untried(self):
        self.assertEqual({how for _, how in sites.status((), (), ISIN, ISSUER, False)},
                         {"untried"})

    def test_a_cited_page_is_the_best_proof(self):
        for key, url in (("moneycontrol", "https://www.moneycontrol.com/news/x"),
                         ("nsdl", "https://www.indiabondinfo.nsdl.com/"),
                         ("nse", "https://www.nseindia.com/get-quote/bonds?symbol=" + ISIN)):
            items = [search("https://" + sites.SITES[0].hosts[0], "unavailable")]
            self.assertEqual(state(key, items, (url,)), "cited")

    def test_an_exchange_filing_is_not_a_lookup_of_the_bond(self):
        """The Issuer's filing was read on NSE, its page of the Bond never: a Rating was missed."""
        cited = ("https://nsearchives.nseindia.com/x.pdf",)
        self.assertEqual(state("nse", (), cited), "partly")
        found = sites.status((), cited, ISIN, ISSUER, False)
        self.assertIn('NSE ("{} on nseindia.com")'.format(ISIN), sites.the_ask(found, ISIN, ISSUER))
        self.assertEqual(state("nse", [search(ISIN + " on nseindia.com", "read")], cited), "cited")
        self.assertEqual(state("nse", shut(ISIN + " on nseindia.com", "site:nseindia.com " + ISIN),
                               cited), "unavailable")

    def test_a_search_on_the_site_for_this_bond_or_issuer_counts(self):
        for words in ("site:moneycontrol.com Example Agritech", "site:moneycontrol.com " + ISIN,
                      "example agritech site:www.moneycontrol.com"):
            self.assertEqual(state("moneycontrol", [search(words)]), "one_way", words)

    def test_a_general_search_does_not_count_for_any_site(self):
        items = [search("Example Agritech news 2026"), search("Example Agritech Moneycontrol"),
                 search("Example Agritech CRISIL rating rationale", topic="crisil")]
        for key in ("moneycontrol", "crisil"):
            self.assertEqual(state(key, items), "untried")

    def test_a_search_on_the_site_for_something_else_does_not_count(self):
        for words in ("site:moneycontrol.com", "site:moneycontrol.com bonds limited",
                      "site:moneycontrol.com INE296A07RS9",
                      "site:moneycontrol.com.evil.example Example Agritech",
                      "site:notmoneycontrol.com Example Agritech"):
            self.assertEqual(state("moneycontrol", [search(words)]), "untried", words)

    def test_opening_a_front_page_or_the_wrong_page_does_not_count(self):
        self.assertEqual(state("indiaratings", [search("https://www.indiaratings.co.in/", "read")]),
                         "untried")
        for url in ("https://www.indiabondinfo.nsdl.com/",
                    "https://www.indiabondinfo.nsdl.com/CBDServices/#/data-reports/rating-action-cra"):
            for result in ("read", "nothing_found"):
                self.assertEqual(state("nsdl", [search(url, result)]), "untried")

    def test_the_isin_looked_up_on_an_official_site_counts(self):
        for key, host in (("nsdl", "indiabondinfo.nsdl.com"), ("bse", "www.bseindia.com"),
                          ("nse", "nseindia.com")):
            self.assertEqual(state(key, [search("{} on {}".format(ISIN, host))]), "nothing_found")
            self.assertEqual(state(key, [search("{} on https://{}/".format(ISIN, host), "read")]),
                             "read")
            # by ISIN only: the Issuer has other Bonds there
            self.assertEqual(state(key, [search("Example Agritech on " + host)]), "untried")

    def test_a_deep_page_of_an_agency_or_outlet_that_was_read_counts(self):
        url = "https://connect.acuite.in/fcompany-details/X/9th_Mar_26"
        self.assertEqual(state("acuite", [search(url, "read", topic="acuite")]), "read")

    def test_a_page_about_another_company_does_not_count(self):
        for url in ("https://www.moneycontrol.com/news/other-co-ltd-12345.html",
                    "https://www.moneycontrol.com/news/"):
            self.assertEqual(state("moneycontrol", [search(url, "read")]), "untried")
        url = "https://www.moneycontrol.com/news/example-agritech-profit-1.html"
        self.assertEqual(state("moneycontrol", [search(url, "read")]), "read")
        opaque = "https://www.icra.in/Rating/ShowRationalReportFilePdf/142102"
        self.assertEqual(state("icra", [search(opaque, "read")]), "untried")
        self.assertEqual(state("icra", [search(opaque, "read", topic="icra")]), "read")

    def test_the_whole_name_is_needed(self):
        for issuer, words in (("State Bank of India", "State Bank of Mauritius"),
                              ("HDFC Limited", "HDFC Bank"), ("REC Limited", "rec")):
            items = [search("site:moneycontrol.com " + words)]
            self.assertEqual(state("moneycontrol", items, issuer=issuer), "untried", words)

    def test_a_longer_isin_or_a_shut_out_site_does_not_count(self):
        self.assertEqual(state("nsdl", [search(ISIN + "5 on indiabondinfo.nsdl.com")]), "untried")
        self.assertEqual(state("moneycontrol", [search("-site:moneycontrol.com " + ISSUER)]),
                         "untried")

    def test_a_site_that_did_not_open_counts_and_says_so(self):
        for looked_at in ("https://www.bseindia.com/", ISIN + " on bseindia.com"):
            both = shut(looked_at, "site:bseindia.com " + ISIN)
            self.assertEqual(state("bse", both), "unavailable")
        items = [search(ISIN + " on bseindia.com", "unavailable"), search(ISIN + " on bseindia.com")]
        self.assertEqual(state("bse", items), "nothing_found")

    def test_an_unknown_issuer_needs_the_isin(self):
        self.assertEqual(state("crisil", [search("site:crisil.com Example")], issuer=None),
                         "untried")
        self.assertEqual(state("crisil", [search("site:crisil.com " + ISIN)], issuer=None),
                         "one_way")

    def test_a_short_issuer_name_works(self):
        for name, words in (("REC Limited", "REC Limited"), ("L&T Finance Limited", "L&T Finance"),
                            ("B N Agritech Limited", "BN Agritech"),
                            ("PNB Housing Finance Ltd", "PNB Housing Finance")):
            words = "site:icra.in " + words
            self.assertEqual(state("icra", [search(words)], issuer=name), "one_way", name)


class ProofTest(unittest.TestCase):
    def test_one_record_is_a_try_of_one_website(self):
        every = " ".join("site:" + one.hosts[0] for one in sites.SITES)
        for words in (every + " " + ISSUER, every + " " + ISIN,
                      "site:moneycontrol.com {} on nseindia.com".format(ISIN)):
            found = sites.status([search(words)], (), ISIN, ISSUER, False)
            self.assertEqual({how for _, how in found}, {"untried"}, words)

    def test_a_page_read_must_show_the_issuer_or_the_isin(self):
        words = "site:moneycontrol.com " + ISSUER
        for saw, how in (("Sensex closes higher today", "untried"), ("EXAMPLE AGRITECH Q2", "read"),
                         ("Bond " + ISIN, "read")):
            self.assertEqual(state("moneycontrol", [search(words, "read", saw=saw)]), how, saw)

    def test_words_that_do_not_fit_the_result_are_refused(self):
        for result, saw in (("read", "No results found"), ("unavailable", "0 Result Found"),
                            ("nothing_found", "EXAMPLE: No results"), ("read", "xxxxxxxxx"),
                            ("read", "TODO TODO"), ("unavailable", "synthetic: error")):
            self.assertEqual(searches._fault(search("x y", result, saw=saw))[0], "saw", saw)
        for result, saw in (("nothing_found", "No data"), ("unavailable", "403"),
                            ("unavailable", "Timeout"), ("nothing_found", "0 Result Found")):
            self.assertIsNone(searches._fault(search("x y", result, saw=saw)), saw)

    def test_the_agent_cannot_speak_for_the_script(self):
        for saw in searches.SCRIPT_SAW.values():
            with self.assertRaises(facts.FactsError):
                searches.check({"searches": [search("x y", "read", saw=saw)]},
                               datetime.date(2026, 12, 15))

    def test_following_the_ask_always_ends(self):
        nse = "https://nsearchives.nseindia.com/x.pdf"
        for issuer in (ISSUER, None, "REC Limited", "Strong Buy Capital Limited", "A" * 290 + " Ltd"):
            for result in ("unavailable", "nothing_found"):
                for government in (False, True):
                    items = []
                    for _ in range(3):
                        found = sites.status(items, (nse,), ISIN, issuer, government)
                        ask = sites.the_ask(found, ISIN, issuer, items)
                        if ask is None:
                            break
                        items += [search(words, result) for words in
                                  re.findall(r'\("((?:site:|[^"]{1,280} on )[^"]*)"\)', ask)]
                    self.assertIsNone(ask, (issuer, result, government))
                    for one in items:
                        self.assertIsNone(searches._fault(one))

    def test_words_with_quote_marks_pass_the_graders(self):
        data = cases.build("insufficient")
        data["searches"] = [search("x y", saw='Search results for "BN" 12')]
        self.assertTrue(graders.source_on_numbers(report.render(data)).ok)

    def test_the_words_shown_cannot_add_markup_to_the_report(self):
        data = cases.build("insufficient")
        data["searches"] = [search("x y", saw="[Click](http://evil.example/x) <img src=x>")]
        text = report.render(data)
        self.assertNotIn("[Click](http", text)
        self.assertNotIn("<img", text)

    def test_a_try_without_the_words_the_website_showed_does_not_count(self):
        for result in ("read", "nothing_found", "unavailable"):
            self.assertEqual(state("moneycontrol", [
                search("site:moneycontrol.com " + ISSUER, result, saw=None),
                search(ISSUER + " on moneycontrol.com", result, saw=None)]), "untried")

    def test_one_failed_way_is_not_enough(self):
        web, own = "site:moneycontrol.com " + ISSUER, ISSUER + " on moneycontrol.com"
        for done, left in ((web, own), (own, web), ("https://www.moneycontrol.com/", web)):
            items = shut(done, done)
            self.assertEqual(state("moneycontrol", items), "one_way")
            ask = sites.the_ask(sites.status(items, (), ISIN, ISSUER, False), ISIN, ISSUER, items)
            self.assertIn('Moneycontrol ("{}")'.format(left), ask)
            self.assertEqual(state("moneycontrol", items + shut(left)), "unavailable")
            self.assertEqual(state("moneycontrol", items + [search(left)]), "nothing_found")

    def test_nsdl_has_only_its_own_search(self):
        self.assertEqual(state("nsdl", shut(ISIN + " on indiabondinfo.nsdl.com")), "unavailable")

    def test_the_script_proves_its_own_reads(self):
        fetcher = unittest.mock.Mock(was_read=lambda url: True)
        url = "https://connect.acuite.in/fcompany-details/X/9th_Mar_26"
        made = searches._script_reads({"rating_pages": {"acuite": url}}, fetcher,
                                      datetime.date(2026, 12, 15))
        self.assertEqual(state("acuite", made), "read")

    def test_the_words_shown_are_checked(self):
        good = search("site:moneycontrol.com x")
        self.assertIsNone(searches._fault(good))
        self.assertIsNone(searches._fault(search("x", saw=None)))
        for saw in ("", "   ", "no", 5, "x" * 301, "You should buy this bond now"):
            self.assertEqual(searches._fault(dict(good, saw=saw))[0], "saw", saw)
        self.assertEqual(searches._fault(dict(good, saw=good["looked_at"]))[0], "saw")


class BothWaysTest(unittest.TestCase):
    def test_a_web_search_that_finds_nothing_is_not_a_visit(self):
        """Some search tools ignore "site:", so nothing found there says little."""
        web, own = "site:moneycontrol.com " + ISSUER, ISSUER + " on moneycontrol.com"
        self.assertEqual(state("moneycontrol", [search(web)]), "one_way")
        self.assertEqual(state("moneycontrol", [search(own)]), "nothing_found")
        self.assertEqual(state("moneycontrol", [search(web)] + shut(own)), "nothing_found")
        self.assertEqual(state("moneycontrol", [search(web, "read")]), "read")


class SameWordsTest(unittest.TestCase):
    def check(self, *items):
        return searches.check({"searches": list(items)}, datetime.date(2026, 12, 15))

    def test_one_proof_cannot_be_pasted_for_many_websites(self):
        three = ["site:{} {}".format(one, ISSUER) for one in ("icra.in", "acuite.in", "crisil.com")]
        with self.assertRaisesRegex(facts.FactsError, "same words"):
            self.check(*(search(one, saw="Nothing to show") for one in three))
        with self.assertRaisesRegex(facts.FactsError, "same words"):
            self.check(*(search(one, "read") for one in three[:2]))
        self.check(*(search(one, saw="Nothing to show") for one in three[:2]))
        self.check(*(search(one, saw="No results for {}".format(one)) for one in three))
        self.check(*(search(one, "unavailable", saw="Timeout") for one in three))
        self.check(search(three[0], "read"), search(ISSUER + " on icra.in", "read"))

    def test_one_error_cannot_be_pasted_for_every_website(self):
        five = ["site:{} {}".format(one.hosts[0], ISSUER) for one in sites.SITES[:5]]
        self.check(*(search(one, "unavailable", saw="Timeout") for one in five[:4]))
        with self.assertRaisesRegex(facts.FactsError, "search words or the page title"):
            self.check(*(search(one, "unavailable", saw="Timeout") for one in five))

    def test_the_reason_comes_from_the_proved_looks_only(self):
        mixed = [search("x y", "unavailable"), search("x z", saw=None)]
        self.assertEqual(searches.reason(mixed, "news"), searches.UNAVAILABLE)

    def test_two_co_in_websites_are_two_websites(self):
        with self.assertRaisesRegex(facts.FactsError, "indiaratings.co.in"):
            self.check(search("https://www.example.co.in/a", "read"),
                       search("https://www.indiaratings.co.in/b", "read"))
        self.check(search("https://nsearchives.nseindia.com/a.pdf", "read"),
                   search("https://www.nseindia.com/b", "read"))

    def test_real_names_and_numbers_are_not_filler(self):
        for saw in ("NA Finance Limited rating", "Todo Finance Ltd", "Showing 2.0 results"):
            self.assertIsNone(searches._fault(search("x y", "read", saw=saw)), saw)
        self.assertEqual(searches._fault(search("x y", "read", saw="n/a"))[0], "saw")

    def test_a_search_with_no_proof_is_not_called_a_search(self):
        self.assertEqual(searches.reason([search("x y", saw=None)], "news"), searches.UNPROVED)
        self.assertEqual(searches.reason([search("x y")], "news"), searches.NOT_SETTLED)

    def test_the_ask_says_what_to_do_with_a_short_name(self):
        ask = sites.the_ask(sites.status((), (), ISIN, ISSUER, False), ISIN, ISSUER)
        self.assertIn("only a short name", ask)

    def test_the_topic_ask_names_the_exchanges_only_for_filings(self):
        self.assertNotIn("both exchanges", searches.the_ask(["News"]))
        self.assertIn("both exchanges", searches.the_ask([searches.label("issuer_filings")]))


class TopicProofTest(unittest.TestCase):
    """A fresh agent recorded filings as unavailable without looking, to save time."""

    def closed(self, topic, *items):
        return searches.settled([dict(one, topic=topic) for one in items], topic)

    def test_a_topic_needs_the_words_that_came_back(self):
        for topic in searches.TOPICS:
            self.assertFalse(self.closed(topic, search("x y", "read", saw=None)), topic)
        self.assertTrue(self.closed("news", search("x y")))

    def test_one_failed_look_does_not_close_a_topic(self):
        self.assertFalse(self.closed("news", *shut("x y")))
        self.assertFalse(self.closed("news", *shut("x y", "x y")))
        self.assertTrue(self.closed("news", *shut("x y", "z")))

    def test_filings_are_looked_for_on_the_exchanges(self):
        nse, bse = ISSUER + " on nseindia.com", "site:bseindia.com " + ISSUER
        for topic in ("payment_status", "issuer_filings", "issue_purpose"):
            self.assertFalse(self.closed(topic, search("not searched on BSE or NSE (time limit)")))
            self.assertFalse(self.closed(topic, search(nse)))
            self.assertFalse(self.closed(topic, *shut(nse, nse)))
            self.assertTrue(self.closed(topic, search(nse, "read")))
            self.assertTrue(self.closed(topic, search(nse), *shut(bse)))
            self.assertTrue(self.closed(topic, search(
                "https://nsearchives.nseindia.com/content/x.pdf", "read")))


class AskTest(unittest.TestCase):
    def test_the_ask_names_each_site_with_the_record_to_give(self):
        text = sites.the_ask(sites.status((), (), ISIN, ISSUER, False), ISIN, ISSUER)
        self.assertIn('NSDL India Bond Info ("{} on indiabondinfo.nsdl.com")'.format(ISIN), text)
        self.assertIn('Moneycontrol ("site:moneycontrol.com {}")'.format(ISSUER), text)

    def test_the_records_it_names_are_records_that_count(self):
        for issuer in (ISSUER, None, "", "Limited", "Pvt Ltd", "  ", "Foo site:bar.com Limited",
                       "B N Agritech Limited", "State Bank of India", "REC Limited",
                       "Mahindra & Mahindra Financial Services Limited", "Life on Mars Limited"):
            items = every_way(ISIN, issuer)
            self.assertEqual({how for _, how in sites.status(items, (), ISIN, issuer, False)},
                             {"nothing_found"}, issuer)


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cases.build("insufficient")

    def test_the_report_lists_every_site_and_how_it_went(self):
        data = json.loads(json.dumps(self.data))
        data["searches"] = [search(data["isin"] + " on moneycontrol.com"),
                            search(data["isin"] + " on bseindia.com", "unavailable"),
                            search("site:bseindia.com " + data["isin"], "unavailable")]
        text = report.render(data)
        block = text.split("### Websites checked")[1].split("\n### ")[0]
        for name in NAMES:
            self.assertIn("| {} | ".format(name), block)
        self.assertIn("| Moneycontrol | Searched, nothing found |", block)
        self.assertIn("| BSE | Could not be opened, by web search or in a browser |", block)
        self.assertIn('Result: nothing found. It showed: "{}".'.format(SAW), text)
        self.assertTrue(graders.source_on_numbers(text).ok)
        self.assertIn("| Economic Times | Not tried |", block)
        self.assertIn("- Warning: These websites were not tried, or not searched for this Bond: ", text)
        self.assertIn("- Check these websites yourself, which could not be opened: BSE.", text)

    def test_a_page_cited_only_for_a_group_company_is_no_try(self):
        data = cases.build("company")
        with unittest.mock.patch.object(report.sections, "parts", return_value={
                "group_entities": [unittest.mock.Mock(sources=(("https://www.icra.in/x", "2026-12-15"),))]}):
            self.assertEqual(report._cited_for_bond(data), ())

    def test_a_full_record_gives_no_warning(self):
        data = json.loads(json.dumps(self.data))
        data["searches"] = every_way(data["isin"], None)
        text = report.render(data)
        self.assertNotIn("were not tried", text)
        self.assertIn("Websites checked: 12 of 12 tried", text)
        self.assertIn("Websites checked: 12 of 12 tried", report.summary(data))


if __name__ == "__main__":
    unittest.main()
