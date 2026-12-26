"""Every problem of a facts file is told in one message, so the agent can fix them together
(ticket 21; synthetic test data throughout)."""

import contextlib
import copy
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(TESTS)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import run  # noqa: E402
from analyze import resolve  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

TODAY = datetime.date(2026, 12, 17)
with open(os.path.join(SKILL, "references", "example-facts.json"), encoding="utf-8") as f:
    EXAMPLE = json.load(f)
AGENCY = "https://www.crisilratings.com/en/rationale/example-now.html"
NSE = "https://www.nseindia.com/get-quotes/bonds?symbol=EXAMPLE"


def example():
    found = copy.deepcopy(EXAMPLE)
    url = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-reg57.pdf"
    found["defaults"].pop("payment_status_status", None)
    found["defaults"]["payment_status"] = [{
        "due_date": field("2025-04-01", url), "status": field("paid on time", url)}]
    return found


def field(value, url=AGENCY, **more):
    return dict({"value": value, "source_url": url, "fetched_at": "2026-12-15",
                 "status": "agent_found", "quote": "EXAMPLE: {}".format(value)}, **more)


class Harness(unittest.TestCase):
    def run_with(self, found, require_searches=True):
        """(exit code, stderr, whether a bundle or a report was left)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path, out = os.path.join(tmp.name, "found.json"), os.path.join(tmp.name, "bundle.json")
        reports, req = os.path.join(tmp.name, "reports"), os.path.join(tmp.name, "req.txt")
        with open(path, "w") as f:
            json.dump(found, f)
        with open(req, "w") as f:
            f.write("")
        fetcher, _ = make_fetcher({}, os.path.join(tmp.name, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([found["isin"], "--found", path, "--out", out, "--report-dir",
                             reports], requirements_path=req, fetcher=fetcher, today=TODAY,
                            require_searches=require_searches)
        return code, err.getvalue(), os.path.exists(out) or os.path.exists(reports)

    def problems(self, found):
        code, err, made = self.run_with(found)
        self.assertEqual(code, 1, err)
        self.assertFalse(made, "a refused facts file leaves no bundle and no report")
        return re.findall(r"(?m)^\d+\. (.*)$", err), err

    def assert_listed(self, listed, *places):
        """One numbered problem for each place, in any order, and no other problem."""
        for place in places:
            self.assertEqual(len([one for one in listed if place in one]), 1,
                             "{}: {}".format(place, listed))
        self.assertEqual(len(listed), len(places), listed)


class TicketShapesTest(Harness):
    """The shape problems of the run that needed ten tries, all in one facts file."""

    def test_the_example_file_has_no_problem(self):
        code, err, made = self.run_with(example())
        self.assertEqual((code, made), (0, True), err)

    def test_problems_in_different_sections_are_listed_together(self):
        found = example()
        found["ratings"]["acuite"] = {"rating": {
            "value": None, "source_url": "https://connect.acuite.in/x",
            "fetched_at": "2026-12-15", "status": "not_found"}}
        metrics = found["financials"]["metrics"]
        metrics["gnpa"]["value"] = "8086.99 Rs. Crore"
        metrics["capital_adequacy"]["value"] = "99.9%"
        this = found["issue_purpose"]["this_issue"]
        this["issue_size"]["value"] = "INR 65,00,00,000/-"
        this["objects"][1]["share"] = "100%"
        found["issue_purpose"]["figures"] = {"debt": [dict(
            field("54,709.73 lakh"), period_end="2026-03-31", extra=1)]}
        found["exchange_ratings"] = [{
            "agency": "acuite", "rating": "A/Stable", "source_url": NSE,
            "fetched_at": "2026-12-15", "quote": "EXAMPLE: Acuite A",
            "isin_quote": "EXAMPLE: {}".format(found["isin"])}]
        listed, err = self.problems(found)
        self.assert_listed(listed, "ratings.acuite", "financials.metrics.gnpa",
                           "financials.metrics.capital_adequacy", "issue_size",
                           "objects[1].share", "figures.debt[0]", "exchange_ratings[0]")
        self.assertIn("7 problems", err)

    def test_one_problem_alone_is_told_as_before(self):
        found = example()
        found["financials"]["metrics"]["gnpa"]["value"] = "99.9%"
        listed, err = self.problems(found)
        self.assertEqual(listed, [])
        self.assertTrue(err.startswith("The facts file financials.metrics.gnpa"), err)


class EverySectionTest(Harness):
    def test_every_section_with_its_own_checks_takes_part(self):
        found = example()
        found["fields"]["coupon"]["source_url"] = "https://bonds.example.com/x"
        found["ratings"]["crisil"]["outlook"]["quote"] = "x" * 301
        found["rating_history"]["crisil"][0].pop("rating_date")
        found["defaults"]["events"][0]["kind"]["value"] = "late"
        found["trust_signals"]["unaccepted_status"]["source_url"] = "https://example.com/x"
        found["stated_warnings"] = [{"agency": "crisil"}]
        found["issuer_filings"] = [{"category": "covenant_breach"}]
        found["group_entities"] = [{"name": "Example Parent Limited"}]
        found["financials"]["metrics"]["gnpa"]["value"] = "99.9%"
        found["issue_purpose"]["this_issue"]["objects"][0]["share"] = "99%"
        found["news"]["items"][0]["category"] = "gossip"
        found["exchange_ratings"] = [{"agency": "crisil"}]
        found["searches"][0]["result"] = "maybe"
        listed, _ = self.problems(found)
        self.assert_listed(
            listed, "field 'coupon'", "ratings.crisil.outlook", "rating_history.crisil[0]",
            "defaults.events[0]", "trust_signals.unaccepted_status", "stated_warnings[0]",
            "issuer_filings[0]", "group_entities[0]", "financials.metrics.gnpa",
            "objects[0].share", "news.items[0]", "exchange_ratings[0]", "searches[0]")

    def test_two_faults_in_the_same_list_are_both_listed(self):
        found = example()
        found["news"]["items"][0]["category"] = "gossip"
        found["news"]["items"][1]["date"] = "yesterday"
        found["defaults"]["events"][0]["kind"]["value"] = "late"
        found["defaults"]["payment_status"][0]["due_date"]["value"] = "soon"
        found["issue_purpose"]["earlier_issues"]["issues"][0]["issue_date"] = "x"
        found["issue_purpose"]["earlier_issues"]["issues"][1]["issue_date"] = "y"
        listed, _ = self.problems(found)
        self.assert_listed(listed, "news.items[0]", "news.items[1]", "defaults.events[0]",
                           "defaults.payment_status[0]", "earlier_issues.issues[0]",
                           "earlier_issues.issues[1]")

    def test_a_stray_key_is_listed_with_the_rest(self):
        found = example()
        found["notes"] = "mine"
        found["news"]["items"][0]["category"] = "gossip"
        listed, _ = self.problems(found)
        self.assert_listed(listed, "nothing else", "news.items[0]")


class CausedByAnotherTest(Harness):
    """A problem that only another problem causes is not listed."""

    def test_a_faulty_rating_does_not_refuse_its_warning_too(self):
        found = example()
        found["ratings"]["crisil"]["rating"]["quote"] = "x" * 301
        found["stated_warnings"] = [{
            "agency": "crisil", "category": "liquidity_stress",
            "quote": "EXAMPLE: liquidity is stretched", "source_url": AGENCY,
            "fetched_at": "2026-12-15"}]
        listed, err = self.problems(found)
        self.assertEqual(listed, [], err)
        self.assertIn("ratings.crisil.rating", err)

    def test_a_faulty_issuer_name_does_not_refuse_what_names_the_issuer(self):
        for name in ({"quote": "x" * 301}, {"value": None}):
            found = example()
            found["fields"]["issuer_name"].update(name)
            found["news"]["items"][0].update(
                signal="regulatory_action",
                quote="EXAMPLE: RBI imposes penalty on Bajaj Finance")
            found["group_entities"] = [{
                "name": "Example Parent Holdings Limited", "relation": "parent",
                "relation_quote": "EXAMPLE: Bajaj Finance Limited is a subsidiary of Example "
                                  "Parent Holdings Limited",
                "relation_source_url": AGENCY, "fetched_at": "2026-12-15"}]
            listed, err = self.problems(found)
            self.assertEqual(listed, [], err)
            self.assertIn("'issuer_name'", err)

    def test_a_faulty_business_fact_still_checks_the_figures(self):
        for business in ({"value": "NBFC"}, {"quote": "x" * 301}):
            found = example()
            found["fields"]["issuer_business"].update(business)
            found["financials"]["metrics"]["gnpa"]["value"] = "99.9%"
            listed, _ = self.problems(found)
            self.assert_listed(listed, "'issuer_business'", "financials.metrics.gnpa")

    def test_a_faulty_fact_or_section_is_not_also_reported_as_never_searched(self):
        found = example()
        for one in found["searches"]:  # still tries of their websites, under another topic
            if one["topic"] in ("financials", "news", "crisil"):
                one["topic"] = "bond_facts"
        found["financials"]["metrics"]["gnpa"]["value"] = "99.9%"
        found["news"]["items"][0]["category"] = "gossip"
        found["ratings"]["crisil"]["rating"]["quote"] = "x" * 301
        listed, err = self.problems(found)
        self.assert_listed(listed, "financials.metrics.gnpa", "news.items[0]",
                           "ratings.crisil.rating")
        self.assertNotIn("No search with its proof", err)
        self.assertNotIn("websites were not tried", err)


class ReviewFindingsTest(Harness):
    """Found by the independent review of ticket 21."""

    def test_a_search_item_of_the_wrong_type_is_a_problem_not_a_crash(self):
        for key in ("topic", "result"):
            found = example()
            found["news"]["items"][0]["category"] = "gossip"
            found["searches"][0][key] = ["news"]
            listed, err = self.problems(found)
            self.assert_listed(listed, "news.items[0]", "searches[0]")

    def test_a_page_under_rating_pages_is_not_asked_for_when_the_ratings_are_faulty(self):
        found = example()
        url = "https://connect.acuite.in/fcompany-details/EXAMPLE/9th_Mar_26"
        found["rating_pages"] = {"acuite": url}
        found["ratings"].pop("acuite", None)
        found["searches"] = [one for one in found["searches"]  # a group company's search stays
                             if "acuite" not in one["looked_at"] or one["topic"] == "group_ratings"]
        found["ratings"]["crisil"]["rating"]["quote"] = "x" * 301
        listed, err = self.problems(found)
        self.assertEqual(listed, [], err)  # the one problem, and no ask beside it
        self.assertIn("ratings.crisil.rating", err)
        self.assertNotIn("websites were not tried", err)

    def test_a_faulty_part_does_not_hide_the_missing_topic_of_another_part(self):
        found = example()
        found["defaults"]["events"][0]["kind"]["value"] = "late"
        del found["defaults"]["payment_status"]
        found["ratings"]["crisil"]["rating"]["quote"] = "x" * 301
        found["ratings"].pop("care", None)
        found["searches"] = [one for one in found["searches"]
                             if one["topic"] not in ("payment_status", "care",
                                                     "default_history", "crisil")]
        for one in found["searches"]:
            self.assertNotIn(one["topic"], ("payment_status", "care"))
        listed, err = self.problems(found)
        asked = [one for one in listed if "No search with its proof" in one]
        self.assertEqual(len(asked), 1, err)
        said = asked[0].split("Look for each")[0]
        self.assertIn("payment_status", said)
        self.assertIn("care", said)
        self.assertNotIn("default_history", said)
        self.assertNotIn("crisil", said)


class GovernmentAskTest(unittest.TestCase):
    def test_a_government_bond_does_not_need_the_business_facts_to_be_given(self):
        import run
        given = {"fields": {name: {} for name in resolve.FACT_FIELDS
                            if name not in ("issuer_business", "issuer_ownership")}}
        self.assertTrue(run._given(given, "fields", None, government=True))
        self.assertFalse(run._given(given, "fields", None, government=False))


class GapsTest(Harness):
    def test_missing_topics_and_untried_websites_are_in_the_same_message(self):
        found = example()
        found["news"]["items"][0]["category"] = "gossip"
        del found["defaults"]["payment_status"]
        found["searches"] = [one for one in found["searches"]
                             if one["topic"] != "payment_status"
                             and "moneycontrol" not in one["looked_at"]]
        listed, err = self.problems(found)
        self.assert_listed(listed, "news.items[0]", "No search with its proof",
                           "websites were not tried")
        self.assertIn("payment_status", err)
        self.assertIn("Moneycontrol", err)

    def test_a_faulty_search_record_hides_the_gaps_it_would_answer(self):
        found = example()
        found["searches"][0]["result"] = "maybe"
        listed, err = self.problems(found)
        self.assertEqual(listed, [], err)
        self.assertIn("searches[0]", err)


if __name__ == "__main__":
    unittest.main()
