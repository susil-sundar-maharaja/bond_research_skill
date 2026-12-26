"""Group lists (ticket 22 Part A, ADR 0007 as amended 2026-12-26): a rating agency page's own
list of the companies it consolidates or combines makes every company on it a Group company,
by the script. The lists, the sentence and the abbreviation wording below are verbatim from two
public CRISIL rationales read on 2026-12-26 (the Yeemak report, ticket 22); the Issuer's own
Rating symbol and the Rating quotes are synthetic. No network."""

import contextlib
import copy
import datetime
import io
import json
import os
import tempfile
import unittest

from tests import test_stated_warnings as sws

import bundle  # noqa: E402  (sys.path is set by test_stated_warnings)
import report  # noqa: E402
import run  # noqa: E402
from analyze import facts, group, group_lists, searches, sites  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_DAY = datetime.date(2026, 12, 26)
ISSUER = "Yeemak Private Limited"
YPIPL = "Yeemak Precision Industries Private Limited"
CRISIL = "https://www.crisilratings.com/mnt/winshare/Ratings/RatingList/RatingDocs/"
ISSUER_URL = CRISIL + "YeemakPrivateLimited_September%2017_%202026_RR_405267.html"
PARENT_URL = CRISIL + "YeemakPrecisionIndustriesPrivateLimited_August%2004_%202026_RR_400481.html"
OTHER_URL = CRISIL + "SomeOtherCompany_RR_1.html"
HEADING = "Annexure – List of entities consolidated"
SENTENCE = ("For arriving at the ratings of YPIPL, Crisil Ratings has combined the business and "
            "financial risk profile of FLDEC Systems Private Limited (FLDEC), Afablez "
            "Semiconductor Private Limited (ASPL), Jeanuvs Private Limited (JPL), Yeemak IMAS LLP "
            "(YIMAS) and YPIPL as well as their subsidiaries, collectively referred to as the "
            "Jeanuvs group.")
FLDEC = "Subsidiary of Fldec Systems Private Limited"
PARENT_ROWS = [
    ("Fldec Systems Pvt Ltd", "Common management with operational and financial fungibility"),
    ("Afablez Semiconductor Pvt Ltd", None),
    ("Jeanuvs Pvt Ltd", None),
    ("Yeemak IMAS LLP", None),
    ("Vidvedaa PRG Aero and Ports Voyage Pvt Ltd", FLDEC),
    ("Vidveeda PRG Airport F and B Pvt Ltd", FLDEC),
    ("Vidveeda PRG Airport Retail TRZ Pvt Ltd", FLDEC),
    ("Yeemak Pvt Ltd", "Subsidiary of Yeemak Precision Industries Private Limited"),
    ("C J Polytech Pvt Ltd", "Subsidiary of Yeemak Private Limited"),
]
SIX = ("site:acuite.in OR site:infomerics.com OR site:crisilratings.com OR site:icra.in OR "
       "site:careratings.com OR site:indiaratings.co.in")


def rows(pairs):
    return [{"name": name, "rationale": rationale} for name, rationale in pairs]


def issuer_list(**over):
    base = {"source_url": ISSUER_URL, "fetched_at": "2026-12-26", "heading": HEADING,
            "rows": rows([("C J Polytech Private Limited", "Subsidiary of YPL")])}
    base.update(over)
    return base


def parent_list(**over):
    base = {"source_url": PARENT_URL, "fetched_at": "2026-12-26", "heading": HEADING,
            "rows": rows(PARENT_ROWS)}
    base.update(over)
    return base


def fields(name=ISSUER):
    return {"issuer_name": sws.stated(name, "https://www.indiabondinfo.nsdl.com/bonds/x")}


def own_ratings():
    """The Issuer's own Rating, read on the ISSUER page (symbol synthetic)."""
    return {"crisil": {"rating": sws.stated("Crisil A-", ISSUER_URL)}}


def given(lists=None, entities=None, **more):
    found = {"isin": "INE2O4L07016", "fields": {}}
    if lists is not None:
        found["group_lists"] = lists
    if entities is not None:
        found["group_entities"] = entities
    found.update(more)
    return found


def collect(lists=None, entities=None, ratings=None, run_day=RUN_DAY, **more):
    return group.collect(given(lists, entities, **more), fields(),
                         own_ratings() if ratings is None else ratings, run_day)


def section_of(lists=None, entities=None, **kwargs):
    return collect(lists, entities, **kwargs)[0]


def relations(section):
    return {one["name"]: one["relation"] for one in section["entities"]}


def rating(**over):
    base = {"agency": "crisil", "rating": "Crisil A", "outlook_or_watch": "Positive",
            "rating_date": "2026-08-04", "instrument": "Long Term Bank Facility",
            "source_url": PARENT_URL, "fetched_at": "2026-12-26",
            "quote": "Long Term Rating Crisil A/Positive (Upgraded from 'Crisil BBB+/Positive')"}
    base.update(over)
    return base


# The parent with the Rating its own page states (that page is one of the lists' pages).
RATED_PARENT = {"name": YPIPL, "ratings": [rating()]}
PREVIOUS = {"rating": "Crisil BBB+", "outlook_or_watch": "Positive", "rating_date": "2025-12-19",
            "quote": "19-12-25 Crisil BBB+/Positive"}


class TheTwoCrisilListsTest(unittest.TestCase):
    """Acceptance: all nine companies other than the Issuer, each with its relation right."""

    def test_the_two_lists_alone_give_all_nine_companies_with_their_relations(self):
        section = section_of([issuer_list(), parent_list()])
        self.assertEqual(section["state"], "found")
        self.assertEqual(relations(section), {
            YPIPL: "parent",
            "C J Polytech Private Limited": "subsidiary",
            "Fldec Systems Pvt Ltd": "group_company",
            "Afablez Semiconductor Pvt Ltd": "group_company",
            "Jeanuvs Pvt Ltd": "group_company",
            "Yeemak IMAS LLP": "group_company",
            "Vidvedaa PRG Aero and Ports Voyage Pvt Ltd": "group_company",
            "Vidveeda PRG Airport F and B Pvt Ltd": "group_company",
            "Vidveeda PRG Airport Retail TRZ Pvt Ltd": "group_company"})
        self.assertNotIn(ISSUER, relations(section))
        self.assertNotIn("Yeemak Pvt Ltd", relations(section))
        group.validate(section, fields(), own_ratings())

    def test_the_parent_comes_first_and_each_company_keeps_its_list_rows(self):
        section = section_of([issuer_list(), parent_list()])
        first = section["entities"][0]
        self.assertEqual((first["name"], first["relation_quote"], first["via"]),
                         (YPIPL, None, None))
        self.assertEqual(first["relation_source_url"], PARENT_URL)
        self.assertEqual(first["listed"], [[1, 7]])  # the Issuer's own row names it
        polytech = next(one for one in section["entities"]
                        if one["name"].startswith("C J Polytech"))
        self.assertEqual(polytech["listed"], [[0, 0], [1, 8]])
        self.assertEqual(polytech["relation_source_url"], PARENT_URL)

    def test_the_issuers_own_page_proves_its_list_without_naming_the_issuer(self):
        section = section_of([issuer_list()])
        # "Subsidiary of YPL": no quote states that YPL is the Issuer, so no direction.
        self.assertEqual(relations(section), {"C J Polytech Private Limited": "group_company"})

    def test_a_list_that_names_the_issuer_is_proved_on_any_agency_page(self):
        section = section_of([parent_list()], ratings={})
        self.assertEqual(len(section["entities"]), 9)

    def test_the_issuers_short_name_makes_its_row_direction_readable(self):
        found = given([issuer_list()], news_names=[{
            "name": "YPL", "quote": "x", "source_url": ISSUER_URL, "fetched_at": "2026-12-26"}])
        section = group.collect(found, fields(), own_ratings(), RUN_DAY)[0]
        self.assertEqual(relations(section), {"C J Polytech Private Limited": "subsidiary"})

    def test_the_sentence_that_combines_the_group_is_a_list_too(self):
        listed = {"source_url": ISSUER_URL, "fetched_at": "2026-12-26", "sentence": SENTENCE,
                  "rows": rows([("FLDEC Systems Private Limited", None),
                                ("Afablez Semiconductor Private Limited", None),
                                ("Jeanuvs Private Limited", None),
                                ("Yeemak IMAS LLP", None)])}
        section = section_of([listed, parent_list()])
        self.assertEqual(len(section["entities"]), 9)
        fldec = next(one for one in section["entities"] if one["name"].lower().startswith(
            "fldec"))
        self.assertEqual(fldec["listed"], [[0, 0], [1, 0]])
        group.validate(section, fields(), own_ratings())


class RefusedTest(unittest.TestCase):
    def refused(self, *words, **kwargs):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(**kwargs)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_a_list_with_no_link_to_the_issuer_is_refused(self):
        other = parent_list(source_url=OTHER_URL, rows=rows([("Acme Roads Pvt Ltd", None),
                                                             ("Acme Ports Pvt Ltd", None)]))
        self.refused("group_lists[0]", "Issuer", lists=[other])

    def test_a_shared_name_word_is_no_link(self):
        other = parent_list(source_url=OTHER_URL,
                            rows=rows([("Yeemak Holdings Pvt Ltd", None)]))
        self.refused("group_lists[0]", "shared name", lists=[other])

    def test_a_list_naming_a_proved_parent_is_proved_one_hop_only(self):
        hop = parent_list(source_url=OTHER_URL, rows=rows([
            ("Zeta Tools Pvt Ltd", "Subsidiary of Yeemak Precision Industries Private Limited")]))
        section = section_of([parent_list(), hop])
        self.assertEqual(relations(section)["Zeta Tools Pvt Ltd"], "group_company")
        # One hop: a list that names only a company proved through that hop is refused.
        two = parent_list(source_url=CRISIL + "Third_RR_3.html", rows=rows([
            ("Omega Pvt Ltd", "Subsidiary of Zeta Tools Private Limited")]))
        self.refused("group_lists[2]", lists=[parent_list(), hop, two])

    def test_the_words_must_state_consolidation_or_combining(self):
        self.refused("consolidat", lists=[issuer_list(heading="Annexure – List of entities")])
        self.refused("not", lists=[issuer_list(heading="List of entities not consolidated")])

    def test_a_list_is_on_a_rating_agency_page(self):
        self.refused("source_url", lists=[issuer_list(
            source_url="https://www.bseindia.com/x.html")])

    def test_exactly_one_of_heading_and_sentence_and_saw_only_for_no_list(self):
        self.refused("heading", lists=[issuer_list(sentence=SENTENCE)])
        bare = issuer_list()
        del bare["heading"]
        self.refused("heading", lists=[bare])
        self.refused("saw", lists=[issuer_list(rows=[])])
        self.refused("saw", lists=[issuer_list(saw="Rating Rationale")])

    def test_every_row_of_a_sentence_list_is_named_in_the_sentence(self):
        listed = {"source_url": ISSUER_URL, "fetched_at": "2026-12-26", "sentence": SENTENCE,
                  "rows": rows([("FLDEC Systems Private Limited", None),
                                ("Zeta Tools Private Limited", None)])}
        self.refused("rows[1]", "sentence", lists=[listed])

    def test_a_row_whose_rationale_states_a_past_relation_is_refused(self):
        self.refused("ceased", lists=[issuer_list(rows=rows([
            ("C J Polytech Private Limited", "Ceased to be a subsidiary of YPL")]))])

    def test_a_shortened_sentence_is_refused(self):
        listed = {"source_url": ISSUER_URL, "fetched_at": "2026-12-26",
                  "sentence": "Crisil Ratings has combined the business ... of FLDEC Systems "
                              "Private Limited", "rows": rows([("FLDEC Systems Private Limited",
                                                                None)])}
        self.refused("shortened", lists=[listed])

    def test_a_row_given_twice_is_refused(self):
        self.refused("twice", lists=[issuer_list(rows=rows([
            ("C J Polytech Private Limited", None), ("C J Polytech Pvt Ltd", None)]))])

    def test_an_item_without_a_relation_quote_must_be_on_a_proved_list(self):
        self.refused("relation_quote", lists=[issuer_list()],
                     entities=[{"name": "Zeta Tools Private Limited",
                                "ratings": [rating(source_url=OTHER_URL)]}])

    def test_a_relation_given_by_hand_for_a_list_company_needs_its_quote(self):
        self.refused("relation", lists=[issuer_list()],
                     entities=[{"name": "C J Polytech Private Limited", "relation": "parent"}])


class AddedRatingsTest(unittest.TestCase):
    def test_an_item_adds_ratings_to_a_list_company_without_a_relation_quote(self):
        section = section_of([issuer_list(), parent_list()], entities=[
            {"name": YPIPL, "ratings": [rating(previous=PREVIOUS)]}])
        parent = section["entities"][0]
        self.assertEqual((parent["name"], parent["relation"]), (YPIPL, "parent"))
        self.assertEqual(parent["ratings"][0]["previous"], PREVIOUS)
        self.assertEqual(len(section["entities"]), 9)
        group.validate(section, fields(), own_ratings())

    def test_an_item_with_a_relation_quote_wins_on_the_relation(self):
        quote = ("Jeanuvs Private Limited is the holding company of Yeemak Private Limited")
        section = section_of([parent_list()], entities=[
            {"name": "Jeanuvs Private Limited", "relation": "holding_company",
             "relation_quote": quote, "relation_source_url": PARENT_URL,
             "fetched_at": "2026-12-26"}])
        self.assertEqual(relations(section)["Jeanuvs Private Limited"], "holding_company")
        self.assertEqual(len(section["entities"]), 9)
        self.assertEqual(section["entities"][0]["listed"], [[0, 2]])

    def test_a_change_of_rating_is_worded_by_the_script(self):
        def words(previous):
            return group.change_words(dict(rating(), previous=previous))
        self.assertEqual(words(PREVIOUS), "upgraded from Crisil BBB+ (Positive) on 2025-12-19")
        down = dict(PREVIOUS, rating="Crisil AA", quote="19-12-25 Crisil AA/Positive")
        self.assertEqual(words(down), "downgraded from Crisil AA (Positive) on 2025-12-19")
        outlook = dict(PREVIOUS, rating="Crisil A", outlook_or_watch="Stable",
                       quote="19-12-25 Crisil A/Stable")
        self.assertEqual(words(outlook), "outlook was Stable on 2025-12-19")
        same = dict(PREVIOUS, rating="Crisil A", quote="19-12-25 Crisil A/Positive")
        self.assertIsNone(words(same))
        self.assertIsNone(group.change_words(rating()))

    def test_the_previous_rating_is_checked(self):
        def refused(previous, word):
            with self.assertRaises(facts.FactsError) as ctx:
                collect([parent_list()], [{"name": YPIPL,
                                           "ratings": [rating(previous=previous)]}])
            self.assertIn(word, str(ctx.exception))
        refused(dict(PREVIOUS, rating_date="2026-09-01"), "earlier")
        refused(dict(PREVIOUS, quote="19-12-25 Crisil A/Positive"), "Crisil BBB+")
        refused(dict(PREVIOUS, rating="[ICRA]A1+", quote="[ICRA]A1+"), "long-term")
        refused(dict(PREVIOUS, extra=1), "extra")
        # No 12-month limit on the previous Rating.
        old = dict(PREVIOUS, rating_date="2019-01-08", quote="08-01-19 Crisil BBB+/Positive")
        self.assertEqual(section_of([parent_list()], [{"name": YPIPL, "ratings": [
            rating(previous=old)]}])["state"], "found")

    def test_a_cut_from_the_previous_rating_counts_only_inside_the_window(self):
        def downgrades(day):
            previous = {"rating": "Crisil AA", "outlook_or_watch": "Stable", "rating_date": day,
                        "quote": "Crisil AA/Stable"}
            section = section_of([parent_list()], [{"name": YPIPL, "ratings": [
                rating(outlook_or_watch="Stable", quote="Crisil A/Stable",
                       instrument="Non-convertible debentures", previous=previous)]}])
            return [one for one in group.signals(section) if one["signal"] == "group_downgrade"]
        (found,) = downgrades("2026-01-10")
        self.assertIn("down from Crisil AA", found["what"])
        self.assertEqual(downgrades("2025-11-10"), [])  # before the 12 months to the run day

    def test_a_rating_dated_by_a_list_of_outstanding_ratings(self):
        listed = rating(agency="indiaratings", rating="IND A-", outlook_or_watch="Stable",
                        rating_date="2026-11", date_kind="list",
                        source_url="https://www.indiaratings.co.in/outstanding-ratings/x",
                        quote="IND A-/Stable")
        section = section_of([parent_list()], [{"name": YPIPL, "ratings": [listed]}])
        self.assertEqual(section["entities"][0]["ratings"][0]["date_kind"], "list")
        group.validate(section, fields(), own_ratings())
        with self.assertRaises(facts.FactsError):
            collect([parent_list()], [{"name": YPIPL, "ratings": [
                dict(listed, date_kind="action")]}])
        with self.assertRaises(facts.FactsError):
            collect([parent_list()], [{"name": YPIPL, "ratings": [
                dict(listed, date_kind="guess")]}])


class LimitTest(unittest.TestCase):
    def test_companies_over_the_limit_are_kept_as_not_looked_up(self):
        many = rows([("Yeemak Pvt Ltd", "Subsidiary of Yeemak Precision Industries Private "
                                        "Limited")]
                    + [("Unit {} Tools Pvt Ltd".format(n), None) for n in range(1, 21)])
        section = section_of([parent_list(rows=many)])
        self.assertEqual(len(section["entities"]), group.MAX_ENTITIES)
        self.assertEqual(group.MAX_ENTITIES, 15)
        self.assertEqual(len(section["more"]), 21 - group.MAX_ENTITIES)
        self.assertEqual(section["entities"][0]["name"], YPIPL)
        group.validate(section, fields(), own_ratings())


class ContractTest(unittest.TestCase):
    def test_a_hand_edited_bundle_is_refused(self):
        good = section_of([issuer_list(), parent_list()], entities=[
            {"name": YPIPL, "ratings": [rating(previous=PREVIOUS)]}])
        group.validate(good, fields(), own_ratings())
        changes = [
            lambda s: s["entities"].pop(),
            lambda s: s["entities"][1].update(relation="parent"),
            lambda s: s["entities"].append(dict(s["entities"][1], name="Zeta Pvt Ltd")),
            lambda s: s["lists"][1]["rows"].pop(),
            lambda s: s["lists"][0].update(heading="Annexure"),
            lambda s: s["entities"][0]["ratings"][0]["previous"].update(rating="Crisil AAA"),
            lambda s: s["entities"][0]["ratings"][0].update(date_kind="guess"),
            lambda s: s["entities"][2].update(listed=[]),
            lambda s: s.update(more=["Zeta Pvt Ltd"]),
            lambda s: s.pop("lists"),
        ]
        for change in changes:
            data = copy.deepcopy(good)
            change(data)
            with self.subTest(data=str(data)[:100]):
                with self.assertRaises(bundle.ContractError):
                    group.validate(data, fields(), own_ratings())


class CheckerTest(unittest.TestCase):
    """Rule 5: an abbreviation may end with ";" and a ";" inside brackets ends no clause."""

    def test_an_abbreviation_ended_by_a_semicolon_is_read(self):
        item = {"name": YPIPL, "relation": "parent",
                "relation_quote": "YPL is a wholly owned subsidiary of YPIPL, which is a part of "
                                  "the Jeanuvs group.",
                "entity_quote": "its ultimate parent, Yeemak Precision Industries Private "
                                "Limited (YPIPL; ‘Crisil A/Positive’)",
                "relation_source_url": ISSUER_URL, "fetched_at": "2026-12-26"}
        found = given(entities=[item], news_names=[{
            "name": "YPL", "quote": "x", "source_url": ISSUER_URL, "fetched_at": "2026-12-26"}])
        section = group.collect(found, fields(), own_ratings(), RUN_DAY)[0]
        self.assertEqual(relations(section), {YPIPL: "parent"})

    def test_a_semicolon_inside_brackets_does_not_end_the_clause(self):
        item = {"name": YPIPL, "relation": "parent",
                "relation_quote": "Yeemak Private Limited (YPL; rated Crisil A-) is a wholly "
                                  "owned subsidiary of Yeemak Precision Industries Private Limited",
                "relation_source_url": ISSUER_URL, "fetched_at": "2026-12-26"}
        self.assertEqual(relations(section_of(entities=[item])), {YPIPL: "parent"})


# --- the gates of the command line (require_searches) ------------------------------------------

def search(name, **over):
    base = {"topic": "group_ratings", "looked_at": "{} {}".format(name, SIX),
            "searched_at": "2026-12-26", "result": "nothing_found",
            "saw": "Your search did not match any documents"}
    base.update(over)
    return base


def bundle_of(section, searched=(), ratings=None):
    return {"fields": fields(), "ratings": own_ratings() if ratings is None else ratings,
            "group_entities": section, "searches": list(searched), "news": {"names": []}}


class GateTest(unittest.TestCase):
    def test_an_agency_with_an_issuer_rating_needs_its_page_in_the_lists(self):
        section = section_of([parent_list()], ratings={})
        (ask, *_) = group_lists.asks(bundle_of(section))
        for words in ("CRISIL", "group_lists", "rows: []", "saw"):
            self.assertIn(words, ask)
        names = [one["name"] for one in section["entities"]]
        done = [search(name) for name in names]
        self.assertEqual(group_lists.asks(bundle_of(section_of(
            [issuer_list(), parent_list()], [RATED_PARENT]), done)), [])
        # A page with no list on it covers the agency too, when what it showed names the
        # Issuer (the Rating may have been read on another page of the agency).
        empty = issuer_list(source_url=OTHER_URL, rows=[],
                            saw="Yeemak Private Limited: Rating Rationale")
        del empty["heading"]
        self.assertEqual(group_lists.asks(bundle_of(section_of(
            [empty, parent_list()], [RATED_PARENT]), done)), [])
        self.assertTrue(group_lists.asks(bundle_of(section_of(
            [dict(empty, saw="Rating Rationale"), parent_list()]), done)))

    def test_a_rated_parent_needs_the_list_on_its_own_rating_page(self):
        section = section_of([issuer_list()], entities=[{
            "name": YPIPL, "relation": "parent",
            "relation_quote": "Yeemak Private Limited is a wholly owned subsidiary of Yeemak "
                              "Precision Industries Private Limited",
            "relation_source_url": ISSUER_URL, "fetched_at": "2026-12-26",
            "ratings": [rating()]}])
        done = [search(one["name"]) for one in section["entities"]]
        (ask,) = group_lists.asks(bundle_of(section, done))
        self.assertIn(YPIPL, ask)
        self.assertIn(PARENT_URL, ask)

    def test_each_company_looked_up_needs_one_search_of_all_six_agencies(self):
        section = section_of([issuer_list(), parent_list()], [RATED_PARENT])
        names = [one["name"] for one in section["entities"]]
        (ask,) = group_lists.asks(bundle_of(section, [search(name) for name in names[1:]]))
        self.assertIn("group_ratings", ask)
        self.assertIn('"{} {}"'.format(names[0], SIX), ask)
        five = SIX.replace("site:infomerics.com OR ", "")
        self.assertTrue(group_lists.asks(bundle_of(section, [search(names[0], looked_at="{} {}"
                                                                   .format(names[0], five))]
                                                   + [search(n) for n in names[1:]])))
        self.assertTrue(group_lists.asks(bundle_of(section, [
            {k: v for k, v in search(n).items() if k != "saw"} for n in names])))

    def test_the_six_agency_search_is_a_valid_record_and_no_website_try(self):
        items = searches.check({"searches": [search("C J Polytech Pvt Ltd"),
                                             search("Jeanuvs Pvt Ltd")]}, RUN_DAY)
        self.assertEqual(len(items), 2)
        self.assertLessEqual(len(search(
            "Vidvedaa PRG Aero and Ports Voyage Pvt Ltd")["looked_at"]), searches.MAX_LOOKED_AT)
        found = dict((site.key, how) for site, how in sites.status(
            items, (), "INE2O4L07016", ISSUER, False))
        self.assertTrue(all(how == "untried" for how in found.values()))
        self.assertIn("group_ratings", searches.TOPICS)

    def test_a_government_bond_is_never_asked(self):
        section = section_of([parent_list()])
        data = bundle_of(section)
        data["fields"] = dict(fields("Government of India"),
                              issuer_type=sws.stated("Government", "https://www.example.com/f"))
        self.assertEqual(group_lists.asks(data), [])


class CommandLineTest(unittest.TestCase):
    """Acceptance: a facts file that lists one company of the group is refused, saying what to
    do (references/example-facts.json passes the command line's checks as it is)."""

    def run_with(self, found):
        with tempfile.TemporaryDirectory() as tmp:
            path, req = os.path.join(tmp, "found.json"), os.path.join(tmp, "req.txt")
            with open(path, "w") as f:
                json.dump(found, f)
            with open(req, "w") as f:
                f.write("")
            fetcher, _ = make_fetcher({}, os.path.join(tmp, "cache"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = run.main([found["isin"], "--found", path, "--out",
                                 os.path.join(tmp, "b.json"), "--report-dir",
                                 os.path.join(tmp, "reports")], requirements_path=req,
                                fetcher=fetcher, today=datetime.date(2026, 12, 17),
                                require_searches=True)
        return code, err.getvalue()

    def test_a_facts_file_without_the_agencies_lists_is_refused_with_what_to_do(self):
        with open(os.path.join(SKILL, "references", "example-facts.json")) as f:
            example = json.load(f)
        code, err = self.run_with(example)
        self.assertEqual(code, 0, err)
        del example["group_lists"]
        code, err = self.run_with(example)
        self.assertEqual(code, 1)
        self.assertIn("group_lists", err)
        self.assertIn("CRISIL", err)
        self.assertEqual(err.count("Not finished"), 1, err)


class ReportTest(unittest.TestCase):
    def lines(self, section, searched=()):
        made = bundle_of(section, searched)
        return report.group_lines(made), report.group_words(made)

    def test_each_company_is_one_short_line_with_its_change_note(self):
        section = section_of([issuer_list(), parent_list()], entities=[
            {"name": YPIPL, "ratings": [rating(previous=PREVIOUS)]},
            {"name": "Jeanuvs Pvt Ltd", "ratings": [rating(
                rating="Crisil BBB", outlook_or_watch="Stable", quote="Crisil BBB/Stable",
                source_url=CRISIL + "Jeanuvs_RR_2.html",
                previous=dict(PREVIOUS, rating="Crisil BBB", outlook_or_watch="Stable",
                              quote="Crisil BBB/Stable"))]}])
        names = [one["name"] for one in section["entities"]]
        shown, words = self.lines(section, [search(n) for n in names[2:]])
        heads = [one for one in shown if one.startswith("- **")]
        self.assertEqual(len(heads), 9)
        parent = heads[0]
        for part in ("**{}** (Parent)".format(YPIPL), "Crisil A (Positive)", "2026-08-04",
                     "upgraded from Crisil BBB+ (Positive) on 2025-12-19", "Agent-found",
                     "<{}> (fetched 2026-12-26)".format(PARENT_URL)):
            self.assertIn(part, parent)
        self.assertNotIn('"', parent)  # no quotes in section 5
        jeanuvs = next(one for one in heads if "Jeanuvs" in one)
        self.assertNotIn("graded", jeanuvs)
        self.assertNotIn("outlook was", jeanuvs)
        afablez = next(one for one in heads if "Afablez" in one)
        self.assertIn("(Group company): no long-term Rating found at the six agencies.", afablez)
        self.assertIn("<{}> (fetched 2026-12-26)".format(PARENT_URL), afablez)
        # The relation words and the Rating quotes are in section 10.
        text = "\n".join(words)
        for part in (HEADING, '"Subsidiary of Yeemak Private Limited"', rating()["quote"],
                     PREVIOUS["quote"]):
            self.assertIn(part, text)

    def test_a_company_with_no_search_reads_not_checked(self):
        section = section_of([issuer_list()])
        shown, _ = self.lines(section)
        head = next(one for one in shown if one.startswith("- **"))
        self.assertIn("Ratings: {}".format(searches.NO_SEARCH), head)

    def test_names_over_the_limit_are_shown_in_one_line(self):
        many = rows([("Unit {} Tools Pvt Ltd".format(n), None) for n in range(1, 19)]
                    + [("Yeemak Pvt Ltd", None)])
        shown, _ = self.lines(section_of([parent_list(rows=many)]))
        (line,) = [one for one in shown if "not looked up" in one]
        for n in (16, 17, 18):
            self.assertIn("Unit {} Tools Pvt Ltd".format(n), line)
        self.assertIn("<{}>".format(PARENT_URL), line)

    def test_the_whole_report_shows_the_lists(self):
        found = sws.company()  # the Issuer is Tata Steel Limited: its own row is the link
        tata = [("Tata Steel Ltd", one[1]) if one[0] == "Yeemak Pvt Ltd" else one
                for one in PARENT_ROWS]
        found["group_lists"] = [parent_list(fetched_at="2026-12-16", rows=rows(tata))]
        text = report.render(sws.build(found))
        part = text[text.index("#### Group companies"):text.index("### 6. News")]
        self.assertEqual(len([one for one in part.splitlines() if one.startswith("- **")]), 9)
        tail = text[text.index("## 10."):]
        self.assertIn(HEADING, tail)



# --- the review of Part A (2026-12-27) ----------------------------------------------------------

NO_PARENT = {"status": "not_found", "source_url": ISSUER_URL, "fetched_at": "2026-12-26",
             "saw": "Yeemak Private Limited is promoted by Mr. A and Mr. B"}


def names(section):
    return [one["name"] for one in section["entities"]]


class ParentGateTest(unittest.TestCase):
    """B1: with a stated Issuer Rating, a parent among the companies, or group_parent_checked."""

    def asks(self, section, ratings=None):
        done = [search(name) for name in names(section)]
        return group_lists.asks(bundle_of(section, done, ratings))

    def test_only_the_subsidiary_listed_and_no_parent_is_asked_for_the_parent(self):
        (ask,) = self.asks(section_of([issuer_list()]))
        for words in ("Parent or holding company", "analytical approach", "support",
                      "promoter", "shareholding", "group_parent_checked", "saw"):
            self.assertIn(words, ask)

    def test_a_parent_made_by_the_lists_settles_it(self):
        self.assertEqual(self.asks(section_of([issuer_list(), parent_list()],
                                              [RATED_PARENT])), [])

    def test_a_stated_check_settles_it_and_is_shown_in_section_ten(self):
        section = section_of([issuer_list()], group_parent_checked=NO_PARENT)
        self.assertEqual(section["parent_checked"], {key: NO_PARENT[key] for key in (
            "source_url", "fetched_at", "saw")})
        self.assertEqual(self.asks(section), [])
        group.validate(section, fields(), own_ratings())
        text = "\n".join(report.group_words(bundle_of(section)))
        self.assertIn(NO_PARENT["saw"], text)
        self.assertIn(ISSUER_URL, text)
        bad = copy.deepcopy(section)
        bad["parent_checked"]["saw"] = "Rating Rationale"
        with self.assertRaises(bundle.ContractError):
            group.validate(bad, fields(), own_ratings())

    def test_the_check_alone_is_kept_with_no_group_company(self):
        section = section_of(group_parent_checked=NO_PARENT)
        self.assertEqual(section["state"], "not_checked")
        self.assertEqual(section["parent_checked"]["saw"], NO_PARENT["saw"])

    def test_the_check_is_refused_when_a_parent_is_given(self):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([issuer_list(), parent_list()], group_parent_checked=NO_PARENT)
        self.assertIn("group_parent_checked", str(ctx.exception))

    def test_the_check_is_itself_checked(self):
        for change, word in ((dict(status="found"), "not_found"),
                             (dict(saw="Rating Rationale"), "Issuer"),
                             (dict(source_url="https://www.example.com/x"), "source_url"),
                             (dict(extra=1), "extra")):
            with self.subTest(change=change):
                with self.assertRaises(facts.FactsError) as ctx:
                    collect([issuer_list()], group_parent_checked=dict(NO_PARENT, **change))
                self.assertIn(word, str(ctx.exception))

    def test_no_stated_issuer_rating_or_a_government_bond_is_not_asked(self):
        section = section_of([parent_list()], ratings={})
        section["entities"] = [one for one in section["entities"]
                               if one["relation"] != "parent"]
        self.assertEqual([one for one in self.asks(section, ratings={})
                          if "Parent or holding" in one], [])


class RowNameAsideTest(unittest.TestCase):
    """B2: a bracketed aside after a row's name is not part of the name."""

    def test_the_issuer_with_an_aside_is_the_issuer(self):
        for aside in ("(Issuer)", "(YPL)", "(Rated entity)"):
            with self.subTest(aside=aside):
                section = section_of([issuer_list(rows=rows([
                    ("Yeemak Private Limited " + aside, "Subsidiary of " + YPIPL),
                    ("Zed Tools Pvt Ltd", None)]))])
                self.assertEqual(relations(section), {YPIPL: "parent",
                                                      "Zed Tools Pvt Ltd": "group_company"})

    def test_a_company_is_shown_by_its_name_without_the_aside(self):
        section = section_of([issuer_list(rows=rows([
            ("Zed Industries Pvt Ltd (formerly Zed Tools Pvt Ltd)", None),
            ("Hind Works Limited(HWL)", None)]))])
        self.assertEqual(names(section), ["Zed Industries Pvt Ltd", "Hind Works Limited"])
        group.validate(section, fields(), own_ratings())


class ParentTargetTest(unittest.TestCase):
    """B3: "Subsidiary of X" makes X the parent only when X is one company: a full legal name
    or a name already known."""

    def parent_of(self, rationale, more=()):
        section = section_of([issuer_list(rows=rows([("Yeemak Private Limited", rationale)]
                                                     + list(more)))])
        return [one["name"] for one in section["entities"] if one["relation"] == "parent"]

    def test_one_full_legal_name_is_the_parent_with_a_trailing_bracket_or_share_cut(self):
        for rationale in (YPIPL, YPIPL + " (YPIPL)", YPIPL + " (100%)", YPIPL + " 100%",
                          YPIPL + "."):
            with self.subTest(rationale=rationale):
                self.assertEqual(self.parent_of("Subsidiary of " + rationale), [YPIPL])
        self.assertEqual(self.parent_of("Subsidiary of Larsen and Toubro Limited"),
                         ["Larsen and Toubro Limited"])

    def test_anything_else_gives_no_parent_and_no_new_company(self):
        for rationale in ("the Promoter Group", "Foo Ltd and Bar Ltd",
                          "Foo Ltd; 51% held by Zed", "XYZ", "Foo Ltd, 51% held by Zed",
                          "Yeemak Precision Industries Private Limited's subsidiary"):
            with self.subTest(rationale=rationale):
                self.assertEqual(self.parent_of("Subsidiary of " + rationale), [])
                section = section_of([issuer_list(rows=rows([
                    ("Yeemak Private Limited", "Subsidiary of " + rationale),
                    ("Zed Tools Pvt Ltd", None)]))])
                self.assertEqual(names(section), ["Zed Tools Pvt Ltd"])

    def test_the_name_is_shown_as_published(self):
        self.assertEqual(self.parent_of("Subsidiary of Yeemak Precision Industries Pvt. Ltd."),
                         ["Yeemak Precision Industries Pvt. Ltd."])

    def test_a_known_abbreviation_is_the_company_it_stands_for(self):
        found = given([issuer_list(rows=rows([("Yeemak Private Limited", "Subsidiary of YPIPL"),
                                              ("Zed Tools Pvt Ltd", None)])), parent_list()])
        section = group.collect(found, fields(), own_ratings(), RUN_DAY)[0]
        self.assertEqual(relations(section)[YPIPL], "parent")

    def test_no_hop_through_a_generic_parent(self):
        hop = parent_list(source_url=OTHER_URL, rows=rows([
            ("Random Works Ltd", "Subsidiary of the Promoter Group")]))
        with self.assertRaises(facts.FactsError):
            collect([issuer_list(rows=rows([("Yeemak Private Limited",
                                             "Subsidiary of the Promoter Group")])), hop])

    def test_a_share_after_the_issuer_still_makes_a_subsidiary(self):
        section = section_of([parent_list(rows=rows([
            ("Yeemak Pvt Ltd", "Subsidiary of " + YPIPL),
            ("Zed Tools Pvt Ltd", "Subsidiary of Yeemak Private Limited (51%)")]))])
        self.assertEqual(relations(section)["Zed Tools Pvt Ltd"], "subsidiary")

    def test_a_bare_subsidiary_on_the_issuers_own_page_is_a_group_company(self):
        for rationale in ("Subsidiary", "Wholly owned subsidiary", "Step-down subsidiary"):
            with self.subTest(rationale=rationale):
                section = section_of([issuer_list(rows=rows([("Zed Tools Pvt Ltd",
                                                              rationale)]))])
                self.assertEqual(relations(section), {"Zed Tools Pvt Ltd": "group_company"})


class DisagreeingListsTest(unittest.TestCase):
    """B4: two lists that state opposite directions give a group company, never a crash."""

    def test_opposite_directions_give_a_group_company(self):
        one = issuer_list(rows=rows([("Yeemak Private Limited",
                                      "Subsidiary of Foo Bar Industries Private Limited")]))
        two = parent_list(source_url=CRISIL + "FooBar_RR_2.html", rows=rows([
            ("Foo Bar Industries Pvt Ltd", "Subsidiary of Yeemak Private Limited")]))
        section = section_of([one, two])
        (company,) = section["entities"]
        self.assertEqual(company["relation"], "group_company")
        group.validate(section, fields(), own_ratings())


class OlderRatingTest(unittest.TestCase):
    """W1: the newest Rating of an agency stays shown when it is older than 12 months, marked,
    and counts for no group signal."""

    IMAS = CRISIL + "YeemakIMASLLP_November%2029_%202024_RR_352647.html"

    def old(self, **over):
        return rating(**dict(dict(rating="Crisil BBB-", outlook_or_watch="Stable",
                                  rating_date="2024-11-29", source_url=self.IMAS,
                                  quote="Crisil BBB-/Stable"), **over))

    def test_the_newest_one_of_an_agency_is_shown_and_marked(self):
        section = section_of([parent_list()], [{"name": "Yeemak IMAS LLP",
                                                "ratings": [self.old()]}])
        imas = next(one for one in section["entities"] if one["name"] == "Yeemak IMAS LLP")
        self.assertEqual(imas["ratings"][0]["rating_date"], "2024-11-29")
        group.validate(section, fields(), own_ratings())
        line = next(one for one in report.group_lines(bundle_of(section))
                    if "Yeemak IMAS LLP" in one)
        self.assertIn("Crisil BBB- (Stable) by CRISIL, dated 2024-11-29, older than 12 months",
                      line)

    def test_an_older_one_behind_a_newer_one_of_the_same_agency_is_refused(self):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([parent_list()], [{"name": "Yeemak IMAS LLP", "ratings": [
                self.old(), rating(source_url=self.IMAS, instrument="NCD")]}])
        self.assertIn("older than the 12 months", str(ctx.exception))

    def test_an_older_one_counts_for_no_signal(self):
        default = self.old(rating="Crisil D", outlook_or_watch=None, quote="Crisil D")
        section = section_of([parent_list()], [{"name": "Yeemak IMAS LLP",
                                                "ratings": [default]}])
        self.assertEqual(group.signals(section), [])

    def test_no_rating_found_names_the_six_agencies(self):
        section = section_of([issuer_list()])
        (line, *_) = report.group_lines(bundle_of(section, [search("C J Polytech Private "
                                                                   "Limited")]))
        self.assertIn("no long-term Rating found at the six agencies", line)


class ProofByRationaleTest(unittest.TestCase):
    """W2: a list proved only by a rationale naming the Issuer proves only its rows "Subsidiary
    of <the Issuer>"; a negated one proves nothing."""

    def test_only_the_rows_that_are_its_subsidiaries_are_taken(self):
        listed = parent_list(source_url=OTHER_URL, rows=rows([
            ("Acme Roads Pvt Ltd", "Subsidiary of Yeemak Private Limited"),
            ("Totally Unrelated Pvt Ltd", None),
            ("Other Unrelated Ltd", "Joint venture of Yeemak Private Limited")]))
        section = section_of([listed], ratings={})
        self.assertEqual(relations(section), {"Acme Roads Pvt Ltd": "subsidiary"})
        group.validate(section, fields(), {})

    def test_a_mention_or_a_negation_alone_proves_nothing(self):
        for rationale in ("Joint venture of Yeemak Private Limited",
                          "Not a subsidiary of Yeemak Private Limited"):
            with self.subTest(rationale=rationale):
                with self.assertRaises(facts.FactsError):
                    collect([parent_list(source_url=OTHER_URL, rows=rows([
                        ("Acme Roads Pvt Ltd", rationale)]))], ratings={})


class NoteTest(unittest.TestCase):
    def test_the_note_is_true_for_companies_the_lists_make(self):
        self.assertNotIn("each shown with a quote", report.GROUP_NOTE)
        self.assertIn("list", report.GROUP_NOTE)
        self.assertIn("does not say this Issuer will or will not pay", report.GROUP_NOTE)


class MonthDateTest(unittest.TestCase):
    """W4: a month-only list date is never ordered against a day of the same month."""

    def listed(self, **over):
        return rating(**dict(dict(agency="indiaratings", rating="IND AA",
                                  outlook_or_watch="Stable", rating_date="2026-11",
                                  date_kind="list", instrument="Non-convertible debentures",
                                  source_url="https://www.indiaratings.co.in/x",
                                  quote="IND AA/Stable"), **over))

    def test_no_downgrade_between_a_month_and_a_day_of_it(self):
        day = self.listed(rating="IND A", rating_date="2026-11-20", quote="IND A/Stable",
                          source_url="https://www.indiaratings.co.in/y")
        del day["date_kind"]
        section = section_of([parent_list()], [{"name": YPIPL,
                                                "ratings": [self.listed(), day]}])
        self.assertEqual([one for one in group.signals(section)
                          if one["signal"] == "group_downgrade"], [])

    def test_a_previous_rating_in_the_same_month_is_refused(self):
        previous = {"rating": "IND AAA", "outlook_or_watch": "Stable", "rating_date": "2026-11-05",
                    "quote": "IND AAA/Stable"}
        with self.assertRaises(facts.FactsError) as ctx:
            collect([parent_list()], [{"name": YPIPL,
                                       "ratings": [self.listed(previous=previous)]}])
        self.assertIn("month", str(ctx.exception))


class EmptyItemsTest(unittest.TestCase):
    """W7: an empty group_entities next to lists that name companies adds nothing."""

    def test_an_empty_list_of_items_beside_the_lists_is_nothing_to_add(self):
        section = section_of([issuer_list()], entities=[])
        self.assertEqual(section["state"], "found")
        self.assertIn("adds nothing", group._the_ask(RUN_DAY))


class SearchesTogetherTest(unittest.TestCase):
    def test_several_records_together_may_cover_the_six_agencies(self):
        name = "Zed Tools Pvt Ltd"
        items = [search(name, looked_at=name + " site:acuite.in OR site:infomerics.com OR "
                                               "site:crisilratings.com"),
                 search(name, looked_at=name + " on icra.in"),
                 search(name, looked_at=name + " site:careratings.com"),
                 search(name, looked_at=name + " on indiaratings.co.in")]
        self.assertEqual(group_lists.searched(items, name), "searched")
        self.assertIsNone(group_lists.searched(items[:3], name))
        self.assertIsNone(group_lists.searched(items, "Other Tools Pvt Ltd"))

    def test_a_group_company_search_on_a_website_is_no_try_of_it_for_the_issuer(self):
        name = "Yeemak Private Limited Holdings Ltd"
        items = searches.check({"searches": [search(name, looked_at=name + " on "
                                                    "crisilratings.com")]}, RUN_DAY)
        found = dict((site.key, how) for site, how in sites.status(
            items, (), "INE2O4L07016", ISSUER, False))
        self.assertEqual(found["crisil"], "untried")


class TwinsTest(unittest.TestCase):
    def test_an_llp_and_a_company_of_the_same_name_are_two(self):
        section = section_of([issuer_list(rows=rows([("Zed Industries Pvt Ltd", None),
                                                     ("Zed Industries LLP", None)]))])
        self.assertEqual(names(section), ["Zed Industries Pvt Ltd", "Zed Industries LLP"])
        group.validate(section, fields(), own_ratings())
        with self.assertRaises(facts.FactsError):
            collect([issuer_list(rows=rows([("Zed Pvt Ltd", None),
                                            ("Zed Private Limited", None)]))])

    def test_an_llp_named_like_the_issuer_is_another_company(self):
        section = section_of([issuer_list(rows=rows([("Yeemak LLP", None)]))])
        self.assertEqual(names(section), ["Yeemak LLP"])


class YeemakCommandLineTest(unittest.TestCase):
    """B1 at the command line: the Yeemak group with only C J Polytech is refused; the honest
    full file passes (the example facts file, renamed to the Issuer of the two lists)."""

    def facts_with(self, lists):
        with open(os.path.join(SKILL, "references", "example-facts.json")) as f:
            text = f.read()
        found = json.loads(text.replace("Bajaj Finance Limited", ISSUER).replace(
            "Bajaj Finance", "Yeemak"))
        found.pop("group_entities", None)
        found["searches"] = [one for one in found["searches"]
                             if one["topic"] != "group_ratings"]
        own = found["ratings"]["crisil"]["rating"]["source_url"]
        icra = next(one for one in found["group_lists"] if "icra" in one["source_url"])
        found["group_lists"] = [dict(one, source_url=own if one["source_url"] == ISSUER_URL
                                     else one["source_url"], fetched_at="2026-12-16")
                                for one in lists] + [icra]
        section = group.collect(found, found["fields"] and fields(), {
            "crisil": {"rating": sws.stated("Crisil A-", own)}}, RUN_DAY)[0]
        found["searches"] += [search(name, searched_at="2026-12-16") for name in names(section)]
        return found

    def test_only_the_subsidiary_is_refused_and_the_full_file_passes(self):
        code, err = CommandLineTest.run_with(self, self.facts_with([issuer_list()]))
        self.assertEqual(code, 1, err)
        self.assertIn("Parent or holding company", err)
        self.assertEqual(err.count("Not finished"), 1, err)
        full = self.facts_with([issuer_list(), parent_list()])
        code, err = CommandLineTest.run_with(self, full)
        self.assertEqual(code, 1, err)
        self.assertIn("own rating page", err)
        none = search(YPIPL, looked_at=PARENT_URL, saw="Short Term Rating Crisil A1",
                      searched_at="2026-12-16")
        code, err = CommandLineTest.run_with(self, dict(
            full, searches=full["searches"] + [none]))
        self.assertEqual(code, 0, err)
        full["group_entities"] = [{"name": YPIPL, "ratings": [rating(fetched_at="2026-12-16")]}]
        code, err = CommandLineTest.run_with(self, full)
        self.assertEqual(code, 0, err)


# --- the second review of ticket 22 (2026-12-27) -----------------------------------------------


class OwnRatingPageTest(unittest.TestCase):
    """W1: a company whose own rating page was given as a list page never reads "no Rating
    found": its Rating is asked for."""

    def asks(self, entities=None, more=()):
        section = section_of([issuer_list(), parent_list()], entities=entities)
        return group_lists.asks(bundle_of(section, [
            search(name) for name in names(section)] + list(more)))

    def test_a_company_whose_own_rating_page_was_read_needs_its_rating(self):
        (ask,) = self.asks()
        self.assertIn(YPIPL, ask)
        self.assertIn(PARENT_URL, ask)
        self.assertNotIn("Jeanuvs", ask)
        self.assertEqual(self.asks([RATED_PARENT]), [])

    def test_a_record_that_the_page_holds_no_long_term_rating_settles_it(self):
        none = search(YPIPL, looked_at=PARENT_URL, saw="Short Term Rating Crisil A1")
        self.assertEqual(self.asks(more=[none]), [])
        self.assertTrue(self.asks(more=[dict(none, looked_at=ISSUER_URL)]))

    def test_the_page_of_a_longer_name_is_not_the_company(self):
        for name, url, own in ((YPIPL, PARENT_URL, True), ("Yeemak Pvt Ltd", PARENT_URL, False),
                               ("Yeemak Pvt Ltd", ISSUER_URL, True),
                               ("Yeemak Pvt Ltd", "https://www.icra.in/Rationale/Show?Id=1", False)):
            with self.subTest(name=name, url=url):
                self.assertEqual(group_lists.is_page_of(url, name), own)


class ParentCheckWordsTest(unittest.TestCase):
    """W2: the words of group_parent_checked state who owns the Issuer, never a parent."""

    def check(self, saw):
        return section_of([issuer_list()], group_parent_checked=dict(NO_PARENT, saw=saw))

    def test_words_that_state_a_parent_or_no_owner_are_refused(self):
        for saw in ("Yeemak Private Limited is a wholly owned subsidiary of Yeemak Precision "
                    "Industries Private Limited",
                    "Yeemak Private Limited", "Yeemak Private Limited: Rating Rationale",
                    "The holding company of Yeemak Private Limited is owned by Mr. A",
                    "Yeemak Private Limited is supported by its parent and its promoters",
                    "Yeemak Private Limited is owned by Foo Industries Private Limited",
                    "Foo Industries Private Limited holds 100% of Yeemak Private Limited",
                    "Yeemak Private Limited is not listed; its promoter is a subsidiary of Foo"):
            with self.subTest(saw):
                with self.assertRaises(facts.FactsError) as ctx:
                    self.check(saw)
                self.assertIn("group_parent_checked", str(ctx.exception))

    def test_honest_words_are_kept(self):
        for saw in ("Yeemak Private Limited is promoted by Mr. A and Mr. B",
                    "Yeemak Private Limited has no holding company",
                    "Yeemak Private Limited is not a subsidiary of any company",
                    "The Government of India holds 51% of the shares of Yeemak Private Limited",
                    "Yeemak Private Limited is owned by the Rao family",
                    "Yeemak Private Limited is a central public sector enterprise",
                    "Yeemak Private Limited is controlled by its founder Mr. A",
                    "Yeemak Private Limited: promoters' shareholding is 100%"):
            with self.subTest(saw):
                self.assertEqual(self.check(saw)["parent_checked"]["saw"], saw)


class PastRelationTest(unittest.TestCase):
    """W3: only a past relation to the group is refused, never a row that is there now."""

    def relation(self, rationale):
        return relations(section_of([issuer_list(rows=rows([
            ("C J Polytech Private Limited", rationale)]))]))["C J Polytech Private Limited"]

    def test_a_current_row_with_an_old_name_or_the_word_earlier_is_kept(self):
        self.assertEqual(self.relation("Subsidiary of Yeemak Private Limited (formerly Yeemak "
                                       "Siwoo Private Limited)"), "subsidiary")
        for rationale in ("Subsidiary of Foo Industries Private Limited (formerly Bar Ltd)",
                          "Common management and earlier advances",
                          "Subsidiary of Foo Limited, formerly known as Bar Limited",
                          "Formerly an associate, now a subsidiary of YPL",
                          "Previously associate; currently subsidiary of YPL"):
            with self.subTest(rationale):
                self.assertEqual(self.relation(rationale), "group_company")

    def test_a_past_relation_is_still_refused(self):
        for rationale in ("Ceased to be a subsidiary of YPL", "Former subsidiary of YPL",
                          "Erstwhile wholly owned subsidiary", "Formerly part of the group",
                          "Earlier a subsidiary of YPL", "Subsidiary of YPL (ceased in 2025)",
                          "Was a subsidiary of YPL until 2025", "Subsidiary of YPL till March 2025",
                          "Sold by YPL in 2025", "Divested by YPL", "Merged into YPL",
                          "No longer part of the group", "Now no longer a subsidiary",
                          "Exited the group in 2025", "Ex-subsidiary of YPL"):
            with self.subTest(rationale):
                with self.assertRaises(facts.FactsError):
                    self.relation(rationale)


if __name__ == "__main__":
    unittest.main()
