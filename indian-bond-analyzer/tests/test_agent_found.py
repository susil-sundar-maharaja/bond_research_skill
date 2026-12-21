"""Agent-found facts, checked the same way in every section: where each one may be read (the
named host sets) and a fetch date no later than the run day (synthetic test data throughout)."""

import datetime
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(TESTS, os.pardir, "scripts"))
sys.path.insert(0, os.path.join(TESTS, os.pardir))

from analyze import (agencies, compare, defaults, facts, financials, history, news,  # noqa: E402
                     purpose, resolve, signals)
from tests.fakeweb import make_fetcher  # noqa: E402
import bundle  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 1)   # the run day, pinned; India may be a day ahead (12-02)
LATE = "2026-12-05"                    # after the run day, but not after the wall clock
LATE_MESSAGE = r"\.fetched_at 2026-12-05 is after today\. Give the date you fetched the page\."
ISIN = "INE296A07RS9"
BSE = "https://www.bseindia.com/xml-data/corpfiling/x.pdf"
NSDL = "https://www.indiabondinfo.nsdl.com/bonds/x"
NEW_OUTLETS = ("livemint.com", "thehindubusinessline.com", "financialexpress.com",
               "thehindu.com")


def agent(value, url, fetched_at="2026-11-30", quote=None):
    return {"value": value, "source_url": url, "fetched_at": fetched_at,
            "status": "agent_found", "quote": quote or "SYNTHETIC: {}".format(value)}


def checked(url, fetched_at="2026-11-30"):
    return {"value": None, "source_url": url, "fetched_at": fetched_at, "status": "not_found"}


def company():
    return {"issuer_type": agent("normal company", NSDL)}


def bond_fact(url=NSDL, fetched_at="2026-11-30"):
    return resolve.resolve(ISIN, None, {"isin": ISIN, "fields": {
        "issuer_name": agent("SYNTHETIC Acme Finance Limited", url, fetched_at)}}, RUN_DAY)[1]


def event(url=BSE, fetched_at="2026-11-30"):
    return {"event_date": agent("2025-03-01", url, fetched_at),
            "kind": agent("default", url), "description": agent("missed a payment", url)}


def defaults_of(given):
    section, _, _ = defaults.collect({"defaults": given}, {}, {}, RUN_DAY)
    defaults.validate(section)
    return section


def ratings_of(given):
    with tempfile.TemporaryDirectory() as cache:
        fetcher, _ = make_fetcher({}, cache)
        return history.collect(ISIN, agent("SYNTHETIC Acme", NSDL), given, fetcher, RUN_DAY)


def figure_of(url, fetched_at="2026-11-30"):
    found = {"financials": {"period_end": "2026-03-31", "period_label": "FY26", "metrics": {
        "revenue": agent("Rs. 1,234 Cr", url, fetched_at, "Revenue was Rs. 1,234 Cr")}}}
    section, _, _ = financials.collect(found, company(), RUN_DAY)
    return section


def offer_document(url=BSE, fetched_at="2026-11-30", **more):
    this = {"status": "agent_found", "source_url": url, "fetched_at": fetched_at,
            "issue_date": "2026-06-10", "objects": [{"quote": "General corporate purposes"}]}
    found = {"issue_purpose": dict({"this_issue": this}, **more)}
    section, _, _ = purpose.collect(found, company(), RUN_DAY)
    return section


CRISIL_PAGE = "https://www.crisilratings.com/en/regulatory-disclosures/unaccepted.html"


def unaccepted_of(trust_signals):
    found, _ = signals.collect({}, {}, compare.compare({}), defaults_of({}), {},
                               {"trust_signals": trust_signals}, RUN_DAY)
    return {signal["id"]: signal for signal in found}["unaccepted_rating"]


class FetchedAfterTheRunDayTest(unittest.TestCase):
    """No Agent-found fact may say it was fetched after the run day (clock.last_day): the agent
    gives the date it read the page, never a later one."""

    def assertLate(self, call):
        with self.assertRaisesRegex(facts.FactsError, LATE_MESSAGE):
            call()

    def test_a_bond_fact(self):
        self.assertEqual(bond_fact()["issuer_name"]["status"], "agent_found")
        self.assertLate(lambda: bond_fact(fetched_at=LATE))

    def test_a_rating_and_a_rating_action(self):
        rating = {"rating": agent("CRISIL AA/Stable", CRISIL_PAGE, LATE)}
        self.assertLate(lambda: ratings_of({"ratings": {"crisil": rating}}))
        action = {"rating_date": agent("2025-01-10", CRISIL_PAGE),
                  "action": agent("reaffirmed", CRISIL_PAGE, LATE)}
        self.assertLate(lambda: ratings_of({"rating_history": {"crisil": [action]}}))

    def test_a_figure_of_the_financials(self):
        self.assertEqual(figure_of(BSE)["metrics"][0]["state"], "found")
        self.assertLate(lambda: figure_of(BSE, LATE))

    def test_the_offer_document_and_the_figures_of_the_issue_purpose(self):
        offer_document()
        self.assertLate(lambda: offer_document(fetched_at=LATE))
        late_figure = {"status": "agent_found", "value": "Rs 250 Cr", "source_url": BSE,
                       "fetched_at": LATE, "period_end": "2026-03-31",
                       "quote": "Capex was Rs 250 Cr"}
        self.assertLate(lambda: offer_document(figures={"capex": [late_figure]}))
        self.assertLate(lambda: offer_document(earlier_issues={
            "status": "not_found", "source_url": BSE, "fetched_at": LATE}))

    def test_a_default_history_row_and_the_page_checked_for_none(self):
        self.assertEqual(defaults_of({"events": [event()]})["history"]["state"], "found")
        self.assertLate(lambda: defaults_of({"events": [event(fetched_at=LATE)]}))
        self.assertLate(lambda: defaults_of({"payment_status_status": checked(BSE, LATE)}))

    def test_a_rating_the_issuer_did_not_accept_and_the_page_checked_for_none(self):
        row = {"rating_date": agent("2025-08-12", CRISIL_PAGE),
               "agency": agent("crisil", CRISIL_PAGE, LATE),
               "description": agent("rating not accepted", CRISIL_PAGE)}
        self.assertLate(lambda: unaccepted_of({"unaccepted": [row]}))
        self.assertLate(lambda: unaccepted_of({"unaccepted_status": checked(CRISIL_PAGE, LATE)}))

    def test_news_as_before(self):
        item = {"category": "results", "outlet": "Mint", "date": "2026-11-10",
                "source_url": "https://www.livemint.com/companies/x", "fetched_at": LATE,
                "quote": "SYNTHETIC: Acme results"}
        self.assertLate(lambda: news.collect({"news": {"status": "agent_found", "items": [item]}},
                                             {}, RUN_DAY))

    def test_the_day_after_the_run_day_is_still_today_in_india(self):
        self.assertEqual(defaults_of({"events": [event(fetched_at="2026-12-02")]})["history"][
            "state"], "found")
        self.assertEqual(bond_fact(fetched_at="2026-12-02T20:00:00+05:30")["issuer_name"][
            "status"], "agent_found")


class CredibleOutletTest(unittest.TestCase):
    """One Credible outlet list: a Default history record may cite every named news outlet
    News may cite."""

    def test_a_default_history_record_may_cite_every_credible_news_outlet(self):
        for host in facts.NEWS_OUTLETS + NEW_OUTLETS:
            with self.subTest(host=host):
                url = "https://www.{}/companies/news/x".format(host)
                section = defaults_of({"events": [event(url)]})
                self.assertEqual(section["history"]["state"], "found")

    def test_a_default_history_record_may_cite_an_agency_or_sebi_but_not_an_aggregator(self):
        for host in facts.AGENCIES + ("sebi.gov.in", "indiabondinfo.nsdl.com"):
            with self.subTest(host=host):
                section = defaults_of({"events": [event("https://{}/x".format(host))]})
                self.assertEqual(section["history"]["state"], "found")
        for url in ("https://news.google.com/x", "https://www.rbi.org.in/x"):
            with self.subTest(url=url):
                with self.assertRaises(facts.FactsError):
                    defaults_of({"events": [event(url)]})

    def test_news_may_cite_the_same_outlets(self):
        for host in facts.NEWS_OUTLETS:
            names = dict(facts.CREDIBLE)[host]
            item = {"category": "results", "outlet": names[0], "date": "2026-11-10",
                    "source_url": "https://www.{}/companies/x".format(host),
                    "fetched_at": "2026-11-30", "quote": "SYNTHETIC: Acme results " + host}
            with self.subTest(host=host):
                section, _, _ = news.collect({"news": {"status": "agent_found",
                                                       "items": [item]}}, {}, RUN_DAY)
                self.assertEqual(section["state"], "found")

    def test_a_page_of_no_listed_outlet_is_refused_and_the_message_lists_the_outlets(self):
        with self.assertRaisesRegex(facts.FactsError, r"livemint\.com.*thehindu\.com"):
            defaults_of({"events": [event("https://somebondblog.example/x")]})

    BLOG_PAGES = ("https://forum.livemint.com/x", "https://blogs.economictimes.indiatimes.com/a",
                  "https://www.moneycontrol.com/mcforum/topic/1",
                  "https://www.business-standard.com/blog/x",
                  "https://www.livemint.com/community/t/1", "https://www.reuters.com/%62log/x",
                  "https://www.thehindu.com//blog/x", "https://www.financialexpress.com/./forum/x")

    def test_a_blog_or_forum_page_of_an_outlet_is_never_a_default_history_source(self):
        for url in self.BLOG_PAGES:
            with self.subTest(url=url):
                with self.assertRaisesRegex(facts.FactsError, "event_date: source_url must be"):
                    defaults_of({"events": [event(url)]})
                with self.assertRaisesRegex(facts.FactsError, "history_status: source_url"):
                    defaults_of({"history_status": checked(url)})

    def test_a_blog_or_forum_page_of_an_outlet_is_refused_in_the_bundle_too(self):
        nothing = {"value": None, "source_url": None, "fetched_at": None,
                   "status": "not_checked"}
        for url in self.BLOG_PAGES:
            found = {"history": {"state": "found", "check": None, "rows": [event(url)]},
                     "payment_status": {"state": "not_checked", "check": nothing, "rows": []}}
            gone = {"history": {"state": "not_found", "check": checked(url), "rows": []},
                    "payment_status": found["payment_status"]}
            for section in (found, gone):
                with self.subTest(url=url, state=section["history"]["state"]):
                    with self.assertRaisesRegex(bundle.ContractError, "source_url"):
                        defaults.validate(section)

    def test_an_article_of_an_outlet_and_any_exchange_or_agency_page_stay_accepted(self):
        for url in ("https://www.livemint.com/companies/news/acme-defaults-1.html",
                    "https://m.economictimes.indiatimes.com/markets/bonds/x",
                    "https://www.bseindia.com/blog/x", "https://www.icra.in/forum/x"):
            with self.subTest(url=url):
                self.assertEqual(defaults_of({"events": [event(url)]})["history"]["state"],
                                 "found")

    def test_an_empty_group_names_its_own_marker_to_give_instead(self):
        for given, marker in (({"events": {}}, '"history_status"'),
                              ({"payment_status": {}}, '"payment_status_status"')):
            with self.subTest(marker=marker):
                with self.assertRaisesRegex(facts.FactsError, "give " + marker + " instead"):
                    defaults_of(given)
        with self.assertRaisesRegex(facts.FactsError, 'give "unaccepted_status" instead'):
            unaccepted_of({"unaccepted": {}})

    def test_a_payment_status_disclosure_is_read_from_the_exchanges_only(self):
        for url in (BSE, "https://nsearchives.nseindia.com/corporate/x.pdf"):
            row = {"due_date": agent("2025-03-31", url), "status": agent("paid on time", url)}
            self.assertEqual(defaults_of({"payment_status": [row]})["payment_status"]["state"],
                             "found")
        url = "https://www.livemint.com/x"
        row = {"due_date": agent("2025-03-31", url), "status": agent("paid on time", url)}
        with self.assertRaisesRegex(facts.FactsError, "one of nseindia.com, bseindia.com, got"):
            defaults_of({"payment_status": [row]})


class HostSetTest(unittest.TestCase):
    """One behaviour test for each named host set."""

    def test_agencies_every_agency_domain_backs_a_bond_fact_when_a_depository_cannot_be_read(self):
        for key in agencies.all_keys():
            for domain in agencies.domains(key):
                with self.subTest(domain=domain):
                    self.assertEqual(bond_fact("https://www.{}/x".format(domain))[
                        "issuer_name"]["status"], "agent_found")

    def test_nse_pages_open_at_nseindia_in_too(self):
        for url in ("https://www.nseindia.in/x", "https://nsearchives.nseindia.in/x.pdf"):
            with self.subTest(url=url):
                self.assertEqual(bond_fact(url)["issuer_name"]["status"], "agent_found")
                self.assertTrue(facts.on_sites(url, facts.EXCHANGES[:1]))
                self.assertEqual(facts.credible(url), facts.credible("https://www.nseindia.com/x"))
                self.assertFalse(facts.on_sites(url, facts.EXCHANGES[1:]))
        self.assertFalse(facts.on_sites("https://nseindia.in.evil.example/x", facts.EXCHANGES))
        self.assertIsNone(facts.credible("https://forum.nseindia.in/x"))

    def test_exchanges_bse_and_nse_back_a_bond_fact_a_figure_and_an_offer_document(self):
        for url in (BSE, "https://www.nseindia.com/x"):
            with self.subTest(url=url):
                self.assertEqual(bond_fact(url)["issuer_name"]["status"], "agent_found")
                self.assertEqual(figure_of(url)["metrics"][0]["state"], "found")
                self.assertEqual(offer_document(url)["stated"]["state"], "found")

    def test_only_nsdl_may_say_a_bond_fact_does_not_exist(self):
        for url in (NSDL, "https://nsdl.co.in/x"):
            fields = resolve.resolve(ISIN, None, {"isin": ISIN, "fields": {
                "coupon": checked(url)}}, RUN_DAY)[1]
            self.assertEqual(fields["coupon"]["status"], "not_found")
        with self.assertRaisesRegex(facts.FactsError, "not_found needs a page of NSDL"):
            resolve.resolve(ISIN, None, {"isin": ISIN, "fields": {"coupon": checked(BSE)}},
                            RUN_DAY)

    def test_documents_a_figure_may_come_from_an_agency_an_exchange_or_sebi_only(self):
        for url in ("https://www.icra.in/x", "https://www.sebi.gov.in/x", BSE):
            self.assertEqual(figure_of(url)["metrics"][0]["state"], "found")
        for url in ("https://www.rbi.org.in/x", "https://www.livemint.com/x"):
            with self.subTest(url=url):
                with self.assertRaisesRegex(facts.FactsError, "sebi.gov.in"):
                    figure_of(url)

    def test_regulators_sebi_and_rbi_are_credible_for_news(self):
        for host, outlet in (("sebi.gov.in", "SEBI"), ("rbi.org.in", "RBI")):
            item = {"category": "legal_or_default", "outlet": outlet, "date": "2026-11-10",
                    "source_url": "https://www.{}/x".format(host), "fetched_at": "2026-11-30",
                    "quote": "SYNTHETIC: order about Acme"}
            section, _, _ = news.collect({"news": {"status": "agent_found", "items": [item]}},
                                         {}, RUN_DAY)
            self.assertEqual(section["state"], "found")


if __name__ == "__main__":
    unittest.main()
