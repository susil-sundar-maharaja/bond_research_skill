"""Group companies (analyze/group.py, change 4, ADR 0007): the facts file's "group_entities"
checked (a relation stated in a quote that names both the Issuer and the entity, never inferred
from a shared name; one hop through a listed parent; the Issuer itself refused; the entity's
Ratings and warnings on trusted hosts, in the 12 months to the run day or evidence day, with the
guards of the stated warnings), the group signals the script computes, the bundle contract, the
Risk factor and the report subsection in section 5 (synthetic test data, no network)."""

import copy
import datetime
import unittest

from tests import test_stated_warnings as sws

import bundle  # noqa: E402  (sys.path is set by test_stated_warnings)
import clock  # noqa: E402
import report  # noqa: E402
import sections  # noqa: E402
from analyze import facts, group, group_lists, risk, screen, searches  # noqa: E402
from tests.bundles import empty_sections  # noqa: E402

RUN_DAY = sws.RUN_DAY  # 2026-12-17
ISSUER = "Acme Capital Limited"
PARENT = "Acme Holdings Limited"
SISTER = "Acme Roads Limited"
BANK = "Acme Small Finance Bank Limited"
ICRA_PARENT = "https://www.icra.in/Rationale/synthetic-parent"
ICRA_SISTER = "https://www.icra.in/Rationale/synthetic-sister"
CARE_BANK = "https://www.careratings.com/upload/CompanyFiles/PR/synthetic-bank.pdf"
BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/synthetic-group.pdf"
PARENT_QUOTE = ("Acme Capital Ltd. (ACL) is a wholly owned subsidiary of Acme Holdings Limited "
                "(AHL)")
SISTER_QUOTE = "Acme Roads Limited is a subsidiary of Acme Holdings Limited, its parent"
# One sentence that names the Issuer and the relation, from the bank's own rationale (the Jana
# pattern): it does not name the bank itself.
BANK_QUOTE = ("The rating remains constrained by elevated refinancing and repayment risks at "
              "the holding companies, Acme Capital Limited and Acme Investments Limited.")
DELAY_QUOTE = ("one day delay in redemption of commercial paper amounting to Rs.100 crore with "
               "redemption date of June 21, 2026")
GOOD = {
    "payment_delay": DELAY_QUOTE,
    "refinancing_risk": "The company faces high refinancing risk on its market borrowings.",
    "liquidity_stress": "The liquidity profile of the group company remains stretched.",
    "covenant_breach": "The company was in breach of financial covenants on its loans.",
    "insolvency": "An insolvency petition was filed before the NCLT against the company.",
    "rating_cut": "ICRA has downgraded the long-term rating of the company.",
}


def fields(name=ISSUER):
    return {"issuer_name": sws.stated(name, "https://www.indiabondinfo.nsdl.com/bonds/x")}


def rating(**over):
    """A group Rating; its quote holds the rating and the outlook or watch unless one is
    given."""
    base = {"agency": "icra", "rating": "[ICRA]BB", "outlook_or_watch": "Stable",
            "rating_date": "2026-07-18", "instrument": "Non-convertible debentures",
            "source_url": ICRA_PARENT, "fetched_at": "2026-12-16"}
    base.update(over)
    base.setdefault("quote", "Long-term rating {} ({}) assigned to the NCDs".format(
        base["rating"], base["outlook_or_watch"] or "no outlook"))
    return base


def warning(category="payment_delay", **over):
    base = {"category": category, "quote": GOOD[category], "date": "2026-06-28",
            "source_url": ICRA_PARENT, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def entity(**over):
    base = {"name": PARENT, "relation": "parent", "relation_quote": PARENT_QUOTE,
            "relation_source_url": ICRA_PARENT, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def sister(**over):
    base = {"name": SISTER, "relation": "sister", "via": PARENT, "relation_quote": SISTER_QUOTE,
            "relation_source_url": ICRA_SISTER, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def bank(**over):
    base = {"name": BANK, "relation": "subsidiary", "relation_quote": BANK_QUOTE,
            "relation_source_url": CARE_BANK, "fetched_at": "2026-12-16",
            "entity_quote": "Acme Small Finance Bank Limited",  # the page heading
            "ratings": [rating(agency="care", rating="CARE A", source_url=CARE_BANK)],
            "warnings": [warning("refinancing_risk", quote=BANK_QUOTE, source_url=CARE_BANK,
                                 date="2026-02-17")]}
    base.update(over)
    return base


CHECKED = {"status": "not_found", "source_url": "https://www.icra.in/Rationale/synthetic-own",
           "fetched_at": "2026-12-16"}


def given(entities, checked=None):
    found = {"isin": "INE000000000", "fields": {}}
    if entities is not None:
        found["group_entities"] = entities
    if checked is not None:
        found["group_entities_checked"] = checked
    return found


def collect(entities, checked=None, name=ISSUER, run_day=RUN_DAY, ratings=None, names=None):
    found = given(entities, checked)
    if names is not None:
        found["news_names"] = [{"name": one, "quote": "x", "source_url": ICRA_PARENT,
                                "fetched_at": "2026-12-16"} for one in names]
    return group.collect(found, fields(name), ratings or {}, run_day)


def section_of(entities, **kwargs):
    section, _, _ = collect(entities, **kwargs)
    return section


class AcceptedTest(unittest.TestCase):
    def test_a_parent_named_with_the_issuer_in_one_quote_is_kept_as_agent_found(self):
        section, notes, warnings = collect([entity()])
        self.assertEqual(section["state"], "found")
        self.assertEqual(section["as_of"], RUN_DAY.isoformat())
        (one,) = section["entities"]
        self.assertEqual((one["name"], one["relation"], one["status"], one["via"]),
                         (PARENT, "parent", "agent_found", None))
        self.assertEqual((one["ratings"], one["warnings"]), ([], []))
        self.assertEqual((notes, warnings), ([], []))
        group.validate(section, fields(), {})

    def test_the_relation_page_may_be_dated_after_the_evidence_day(self):
        # A relation is a standing fact: the page has no window, only its fetch date is checked.
        day = clock.evidence_day(datetime.date(2026, 8, 27), RUN_DAY)
        section = section_of([entity()], run_day=day)
        self.assertEqual(section["state"], "found")
        self.assertEqual(section["checked_on"], RUN_DAY.isoformat())
        group.validate(section, fields(), {})

    def test_a_sister_may_be_related_through_a_listed_parent_one_hop(self):
        section = section_of([entity(), sister()])
        self.assertEqual(section["entities"][1]["via"], PARENT)
        group.validate(section, fields(), {})

    def test_a_quote_from_the_entitys_own_rating_page_need_not_name_the_entity(self):
        section = section_of([bank()])
        (one,) = section["entities"]
        self.assertEqual(one["warnings"][0]["category"], "refinancing_risk")
        self.assertTrue(one["warnings"][0]["about_issuer"])
        group.validate(section, fields(), {})

    def test_each_warning_category_accepts_a_quote_with_its_required_words(self):
        for category, quote in GOOD.items():
            with self.subTest(category):
                section = section_of([entity(warnings=[warning(category, quote=quote)])])
                self.assertEqual(section["entities"][0]["warnings"][0]["category"], category)
                self.assertFalse(section["entities"][0]["warnings"][0]["about_issuer"])

    def test_every_listed_host_is_accepted_for_the_relation(self):
        for url in (ICRA_PARENT, BSE, "https://www.sebi.gov.in/filings/x.html",
                    "https://www.nseindia.com/x", "https://www.crisilratings.com/x"):
            with self.subTest(url):
                self.assertEqual(section_of([entity(relation_source_url=url)])["state"],
                                 "found")

    def test_and_and_ampersand_name_the_same_entity(self):
        quote = "Acme Capital Limited is a subsidiary of Acme & Sons Holdings Limited"
        section = section_of([entity(name="Acme and Sons Holdings Limited", relation_quote=quote)])
        self.assertEqual(section["state"], "found")

    def test_an_empty_list_with_the_page_checked_is_not_found(self):
        section, notes, _ = collect([], CHECKED)
        self.assertEqual((section["state"], section["entities"]), ("not_found", []))
        self.assertEqual(section["checked"], {"source_url": CHECKED["source_url"],
                                              "fetched_at": CHECKED["fetched_at"]})
        self.assertEqual(notes, [])
        group.validate(section, fields(), {})

    def test_absent_is_not_checked_with_a_note_for_the_agent(self):
        section, notes, _ = collect(None)
        self.assertEqual(section["state"], "not_checked")
        self.assertEqual(len(notes), 1)
        self.assertIn("group_entities", notes[0])
        self.assertIn("never", notes[0].lower())
        group.validate(section, fields(), {})

    def test_a_government_bond_gets_no_note(self):
        gov = dict(fields("Government of India"),
                   issuer_type=sws.stated("Government", "https://www.example.com/f"))
        section, notes, _ = group.collect(given(None), gov, {}, RUN_DAY)
        self.assertEqual((section["state"], notes), ("not_checked", []))


class RefusedTest(unittest.TestCase):
    def refused(self, entities, *words, checked=None, name=ISSUER, run_day=RUN_DAY,
                ratings=None, names=None):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(entities, checked, name=name, run_day=run_day, ratings=ratings,
                    names=names)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_a_relation_quote_that_does_not_name_the_issuer_is_refused(self):
        self.refused([entity(relation_quote="Acme Holdings Limited is the parent of the group")],
                     "Issuer")

    def test_a_relation_quote_that_does_not_name_the_entity_is_refused(self):
        self.refused([entity(relation_quote="Acme Capital Limited is a wholly owned subsidiary")],
                     PARENT)

    def test_a_relation_inferred_from_a_shared_name_is_refused(self):
        # Both names, no relation word: the relation would be inferred from the name.
        self.refused([entity(relation_quote="Acme Capital Limited and Acme Holdings Limited "
                                            "reported results")], "relation")

    def test_a_shorter_name_inside_the_other_does_not_count_as_naming_it(self):
        quote = "Acme Capital Limited is a subsidiary of its parent"
        self.refused([entity(name="Acme Limited", relation_quote=quote)], "Acme Limited")

    def test_a_negated_or_hypothetical_relation_is_refused(self):
        for quote in ("Acme Capital Limited is not a subsidiary of Acme Holdings Limited",
                      "Acme Capital Limited could become a subsidiary of Acme Holdings Limited"):
            with self.subTest(quote):
                self.refused([entity(relation_quote=quote)])

    def test_the_issuers_own_name_is_refused_as_an_entity(self):
        for name in (ISSUER, "Acme Capital Ltd", "the Acme Capital Limited", "ACME CAPITAL"):
            with self.subTest(name):
                self.refused([entity(name=name)], "Issuer itself")

    def test_a_name_of_only_generic_words_is_refused(self):
        self.refused([entity(name="Holdings Limited")], "kind of firm")

    def test_an_unknown_relation_and_unknown_keys_are_refused(self):
        self.refused([entity(relation="cousin")], "relation")
        self.refused([entity(extra="x")], "extra")
        self.refused([{k: v for k, v in entity().items() if k != "relation_quote"}],
                     "relation_quote")

    def test_the_relation_page_must_be_on_a_trusted_host(self):
        for url in ("https://www.example.com/x", "https://economictimes.indiatimes.com/x",
                    "https://blog.icra.in.example.org/x"):
            with self.subTest(url):
                self.refused([entity(relation_source_url=url)], "source_url")

    def test_a_fetch_date_after_the_run_day_is_refused(self):
        self.refused([entity(fetched_at="2026-12-20")], "after today")
        day = clock.evidence_day(datetime.date(2026, 8, 27), RUN_DAY)
        self.refused([entity(fetched_at="2026-12-20")], "after today", run_day=day)

    def test_a_via_must_be_a_listed_parent_with_a_direct_relation(self):
        self.refused([sister()], "via")  # the parent is not listed
        group_quote = "Acme Capital Limited and Acme Holdings Limited are group companies"
        self.refused([entity(relation="sister", relation_quote=group_quote), sister()],
                     "via")  # not a parent
        self.refused([entity(), sister(via=SISTER)], "via")  # itself
        self.refused([entity(), sister(relation="subsidiary")], "via")  # only sister/group

    def test_no_longer_chains_than_one_hop(self):
        cousin = sister(name="Acme Bridges Limited", relation="group_company", via=SISTER,
                        relation_quote="Acme Bridges Limited is a subsidiary of Acme Roads "
                                       "Limited")
        # One hop through a holding company with a direct relation is allowed ...
        holding = sister(relation="holding_company", via=None,
                         relation_quote="Acme Roads Limited is the holding company of Acme "
                                        "Capital Limited")
        self.assertEqual(section_of([holding, cousin])["state"], "found")
        # ... a hop through an entity that is itself related through another is not.
        self.refused([entity(), sister(), cousin], "via")

    def test_a_via_quote_must_name_the_parent_and_the_entity(self):
        self.refused([entity(), sister(relation_quote="Acme Roads Limited is a subsidiary of "
                                                      "the group")], PARENT)

    def test_an_entitys_own_page_must_be_one_of_its_listed_ratings(self):
        self.refused([bank(ratings=[])], BANK)

    # --- review of change 4 (S1 to S6) ------------------------------------------------------

    def test_s1_the_relation_word_must_join_the_two_names_in_one_clause(self):
        self.refused([entity(name="Acme Corp", relation="subsidiary",
                             relation_quote="Acme Capital Limited has a parent company overseas; "
                                            "Acme Corp is a bank.")], "relation")
        self.refused([entity(name=SISTER, relation="group_company",
                             relation_quote="Acme Capital Limited and Acme Roads Limited both "
                                            "raised funds; group company news.")], "relation")
        far = ("Acme Capital Limited reported results for the year with strong growth in "
               "loans and deposits across many states, parent Acme Holdings Limited")
        self.refused([entity(relation_quote=far)], "relation")

    def test_only_filler_words_stand_between_the_first_name_and_the_relation_word(self):
        # re-review of change 4: an unlisted company between them is the one related
        for quote in ("Acme Capital Limited lent to Gamma Ltd a subsidiary of Acme Holdings "
                      "Limited",
                      "Acme Capital Limited sold bonds to Gamma Ltd which is a subsidiary of "
                      "Acme Holdings Limited"):
            with self.subTest(quote):
                self.refused([entity(relation_quote=quote)], "relation")

    def test_a_bracketed_aside_or_a_year_may_stand_between_them(self):
        for quote in ("Acme Capital Ltd. (ACL, rated [ICRA]A (Stable)) was incorporated in 2004 "
                      "as a wholly owned subsidiary of Acme Holdings Limited",
                      "Acme Capital Limited (a step-down subsidiary of Acme Holdings Limited) "
                      "raised funds"):
            with self.subTest(quote):
                self.assertEqual(section_of([entity(relation_quote=quote)])["state"], "found")

    def test_a_past_relation_is_refused(self):
        for quote in ("Acme Capital Limited was formerly a subsidiary of Acme Holdings Limited",
                      "Acme Capital Limited, an erstwhile subsidiary of Acme Holdings Limited",
                      "Acme Capital Limited ceased to be a subsidiary of Acme Holdings Limited",
                      "Acme Capital Limited was earlier a subsidiary of Acme Holdings Limited"):
            with self.subTest(quote):
                self.refused([entity(relation_quote=quote)], "past relation")

    def test_s2_the_relation_must_match_the_direction_the_quote_states(self):
        quote = "Acme Holdings Limited is the parent of Acme Capital Limited."
        self.refused([entity(relation="subsidiary", relation_quote=quote)], "parent")
        self.assertEqual(section_of([entity(relation_quote=quote)])["state"], "found")
        child = "Acme Holdings Limited is a subsidiary of Acme Capital Limited."
        self.refused([entity(relation_quote=child)], "subsidiary")
        self.assertEqual(section_of([entity(relation="subsidiary", relation_quote=child)])[
            "state"], "found")
        undirected = "Acme Holdings Limited is a sister company of Acme Capital Limited."
        for relation in ("parent", "subsidiary", "holding_company"):
            with self.subTest(relation):
                self.refused([entity(relation=relation, relation_quote=undirected)],
                             "sister")
        self.assertEqual(section_of([entity(relation="sister", relation_quote=undirected)])[
            "state"], "found")

    def test_s3_an_own_page_quote_still_needs_the_entity_named_on_that_page(self):
        zed = entity(name="Zed Ltd", relation="subsidiary",
                     relation_quote="Acme Capital Limited has a subsidiary.",
                     relation_source_url=ICRA_SISTER, ratings=[rating(source_url=ICRA_SISTER)])
        self.refused([zed], "Zed Ltd")
        self.refused([dict(zed, entity_quote="Zed Ltd")], "relation")  # no stated relation
        self.refused([bank(entity_quote=None)], BANK)
        self.refused([bank(entity_quote="Another Bank Limited")], BANK)
        self.refused([bank(relation_source_url=ICRA_SISTER)], BANK)  # not its rating page
        named = bank(entity_quote=None, ratings=[rating(
            agency="care", rating="CARE A", source_url=CARE_BANK,
            quote="Acme Small Finance Bank Limited: CARE A (Stable)")])
        self.assertEqual(section_of([named])["state"], "found")

    def test_s3_the_page_side_never_fills_a_sentence_with_another_subject(self):
        other = bank(relation_quote="Acme Ventures Limited is a subsidiary of Acme Capital "
                                    "Limited.")
        self.refused([other], BANK)

    def test_s4_a_payment_delay_or_rating_cut_about_the_issuer_is_refused(self):
        quote = ("delay in redemption of commercial paper by the holding company Acme Capital "
                 "Limited")
        self.refused([entity(warnings=[warning(quote=quote)])], "defaults")
        cut = "CARE has downgraded the rating of Acme Capital Limited."
        self.refused([entity(warnings=[warning("rating_cut", quote=cut)])], "Ratings")

    def test_s5_the_issuers_own_rating_page_is_matched_after_normalising(self):
        own = {"icra": {"rating": sws.stated("[ICRA]A", ICRA_PARENT)}}
        for url in (ICRA_PARENT + "?x=1", ICRA_PARENT + "/", ICRA_PARENT + "#top",
                    ICRA_PARENT.replace("https://www.", "http://"),
                    ICRA_PARENT.replace("www.icra.in", "WWW.ICRA.IN")):
            with self.subTest(url):
                self.refused([entity(ratings=[rating(source_url=url)])], "Issuer's own",
                             ratings=own)
        by_id = {"icra": {"rating": sws.stated("[ICRA]A", "https://www.icra.in/R?Id=1")}}
        ok = section_of([entity(ratings=[rating(source_url="https://www.icra.in/R?Id=2")])],
                        ratings=by_id)
        self.assertEqual(ok["state"], "found")

    def test_s6_a_short_name_of_the_issuer_is_refused_as_an_entity(self):
        self.refused([entity(), entity(name="ACL", relation="sister",
                                       relation_quote="ACL and Acme Holdings Limited are group "
                                                      "companies")], "Issuer itself")
        self.refused([entity(name="Acme Cap")], "Issuer itself", names=["Acme Cap"])

    def test_s6_a_short_name_of_the_issuer_marks_a_warning_about_it(self):
        quote = "The rating is constrained by refinancing risk at the holding company ACL."
        found = section_of([entity(warnings=[warning("refinancing_risk", quote=quote)])])
        self.assertTrue(found["entities"][0]["warnings"][0]["about_issuer"])
        quote = "The rating is constrained by refinancing risk at the holding company Acme Cap."
        found = section_of([entity(warnings=[warning("refinancing_risk", quote=quote)])],
                           names=["Acme Cap"])
        self.assertTrue(found["entities"][0]["warnings"][0]["about_issuer"])

    def test_the_same_entity_twice_is_refused(self):
        self.refused([entity(), entity(name="Acme Holdings Ltd")], "twice")

    def test_at_most_fifteen_entities_and_five_warnings_each(self):
        many = [entity(name="Acme Holdings {} Limited".format(n),
                       relation_quote="Acme Capital Limited is a subsidiary of Acme Holdings "
                                      "{} Limited".format(n)) for n in "ABCDEFGHIJKLMNOP"]
        self.refused(many, "at most 15")
        warnings = [warning(quote=DELAY_QUOTE + " part " + n) for n in "ABCDEF"]
        self.refused([entity(warnings=warnings)], "at most 5")

    def test_a_warning_outside_the_window_or_after_the_day_is_refused(self):
        self.refused([entity(warnings=[warning(date="2025-12-16")])], "12 months")
        self.refused([entity(warnings=[warning(date="2026-12-19")])], "after today")
        day = clock.evidence_day(datetime.date(2026, 8, 27), RUN_DAY)
        self.refused([entity(warnings=[warning(date="2026-08-28")])], "after Data as of",
                     run_day=day)
        self.refused([entity(warnings=[warning(date="2025-08-26")])], "12 months", run_day=day)

    def test_a_rating_outside_the_window_or_after_the_day_is_refused(self):
        # Review of ticket 22 (W1): an older Rating is kept only as the newest of its agency.
        self.refused([entity(ratings=[rating(rating_date="2025-12-16"),
                                      rating(instrument="Bank loans")])], "12 months")
        day = clock.evidence_day(datetime.date(2026, 8, 27), RUN_DAY)
        self.refused([entity(ratings=[rating(rating_date="2026-09-01")])], "after Data as of",
                     run_day=day)

    def test_a_warning_without_its_required_words_is_refused(self):
        missing = {"payment_delay": "The company has a delay in its project work.",
                   "refinancing_risk": "Repayments are large and the risk is high.",
                   "liquidity_stress": "Liquidity is adequate.",
                   "covenant_breach": "The company breached its loan terms.",
                   "insolvency": "A petition was filed against the company.",
                   "rating_cut": "ICRA has downgraded its outlook on the sector."}
        for category, quote in missing.items():
            with self.subTest(category):
                self.refused([entity(warnings=[warning(category, quote=quote)])], category)

    def test_warning_guards_refuse_hypotheticals_negations_and_odd_text(self):
        for quote in ("A delay in redemption of commercial paper could occur.",
                      "There was no delay in redemption of commercial paper.",
                      "Delay in redemption\nof commercial paper",
                      "Del\u0430y in redemption of commercial paper"):
            with self.subTest(quote):
                self.refused([entity(warnings=[warning(quote=quote)])])

    def test_a_warning_page_must_be_an_agency_or_exchange(self):
        for url in ("https://www.sebi.gov.in/x", "https://www.livemint.com/x"):
            with self.subTest(url):
                self.refused([entity(warnings=[warning(source_url=url)])], "source_url")

    def test_a_warning_holding_advice_is_refused(self):
        self.refused([entity(warnings=[warning(quote=DELAY_QUOTE + ", so do not buy it")])])

    def test_a_rating_must_be_a_readable_long_term_symbol_on_its_agencys_site(self):
        self.refused([entity(ratings=[rating(rating="[ICRA]A1+")])], "long-term")
        self.refused([entity(ratings=[rating(rating="good")])], "long-term")
        self.refused([entity(ratings=[rating(source_url="https://www.careratings.com/x")])],
                     "source_url")
        self.refused([entity(ratings=[rating(agency="moodys")])], "agency")
        self.refused([entity(ratings=[rating(quote="The rating was assigned")])], "quote")

    def test_a_rating_quote_must_hold_the_stated_outlook_or_watch(self):
        self.refused([entity(ratings=[rating(outlook_or_watch="Negative",
                                             quote="Rated [ICRA]BB (Stable)")])], "Negative")

    def test_a_rating_read_from_a_page_of_the_issuers_own_rating_is_refused(self):
        own = {"icra": {"rating": sws.stated("[ICRA]A", ICRA_PARENT)}}
        self.refused([entity(ratings=[rating()])], "Issuer's own", ratings=own)

    def test_checked_rules_match_the_issuer_filings(self):
        self.refused([], "group_entities_checked")
        self.refused([entity()], "contradicts", checked=CHECKED)
        self.refused(None, "without", checked=CHECKED)
        self.refused([], "not_found", checked=dict(CHECKED, status="agent_found"))

    def test_no_issuer_name_refuses_the_list(self):
        with self.assertRaises(facts.FactsError) as ctx:
            group.collect(given([entity()]), {}, {}, RUN_DAY)
        self.assertIn("Issuer name", str(ctx.exception))


class SignalTest(unittest.TestCase):
    def signals(self, *entities):
        return {(one["signal"], one["entity"]) for one in group.signals(
            section_of(list(entities)))}

    def test_a_payment_delay_warning_is_a_default_or_delay_signal(self):
        self.assertEqual(self.signals(entity(warnings=[warning()])),
                         {("group_default_or_delay", PARENT)})

    def test_a_rating_in_the_c_band_or_d_is_a_default_or_delay_signal(self):
        for symbol in ("[ICRA]D", "[ICRA]C", "[ICRA]CCC+"):
            with self.subTest(symbol):
                one = entity(ratings=[rating(rating=symbol)])
                self.assertEqual(self.signals(one), {("group_default_or_delay", PARENT)})
        self.assertEqual(self.signals(entity(ratings=[rating(rating="[ICRA]B-")])), set())

    def test_two_notches_down_by_one_agency_on_one_instrument_is_a_downgrade(self):
        older = rating(rating="[ICRA]A", rating_date="2026-02-01")
        newer = rating(rating="[ICRA]BBB+")
        self.assertEqual(self.signals(entity(ratings=[older, newer])),
                         {("group_downgrade", PARENT)})
        one_notch = rating(rating="[ICRA]A-")
        self.assertEqual(self.signals(entity(ratings=[older, one_notch])), set())
        other = rating(rating="[ICRA]BBB+", instrument="Bank loans")
        self.assertEqual(self.signals(entity(ratings=[older, other])), set())
        upgrade = dict(older, rating_date="2026-08-01")
        self.assertEqual(self.signals(entity(ratings=[upgrade, dict(newer,
                                                                    rating_date="2026-02-01")])),
                         set())

    def test_the_reason_names_the_rating_cut_from_and_to(self):
        older = rating(rating="[ICRA]A", rating_date="2026-02-01")
        line = risk_lines(section_of([entity(ratings=[older, rating(rating="[ICRA]BBB+")])]))[0]
        self.assertIn("[ICRA]BBB+ by ICRA, down from [ICRA]A (2026-07-18, icra.in)",
                      line["group"]["reason"])

    def test_a_rating_cut_warning_is_a_downgrade(self):
        self.assertEqual(self.signals(entity(warnings=[warning("rating_cut")])),
                         {("group_downgrade", PARENT)})

    def test_a_negative_outlook_or_watch_of_the_newest_rating_is_negative_watch(self):
        for words in ("Negative", "Rating Watch Negative", "RWN", "Credit watch with negative "
                      "implications"):
            with self.subTest(words):
                one = entity(ratings=[rating(outlook_or_watch=words)])
                self.assertEqual(self.signals(one), {("group_negative_watch", PARENT)})
        for words in ("Stable", "Watch with developing implications", None):
            with self.subTest(words):
                self.assertEqual(self.signals(entity(ratings=[rating(outlook_or_watch=words)])),
                                 set())
        later = rating(rating_date="2026-09-01")
        self.assertEqual(self.signals(entity(ratings=[rating(outlook_or_watch="Negative",
                                                             rating_date="2026-02-01"),
                                                      later])), set())

    def test_stress_warnings_are_stated_stress(self):
        for category in ("refinancing_risk", "liquidity_stress", "covenant_breach", "insolvency"):
            with self.subTest(category):
                self.assertEqual(self.signals(entity(warnings=[warning(category)])),
                                 {("group_stated_stress", PARENT)})

    def test_a_warning_naming_the_issuer_is_stated_stress_about_the_issuer(self):
        found = group.signals(section_of([bank()]))
        self.assertEqual([(one["signal"], one["about_issuer"]) for one in found],
                         [("group_stated_stress", True)])


class StudyCasesTest(unittest.TestCase):
    """The shapes of the two defaults that warned through group companies (coordinator input,
    2026-12-19). The relation and warning sentences are the agencies' quoted words; the
    sister's relation sentence and the Ratings' quotes are made up for the test."""

    def test_ifin_holds_its_parent_and_a_sister_through_the_parent(self):
        day = clock.evidence_day(datetime.date(2018, 8, 27), RUN_DAY)
        icra_ifin = "https://www.icra.in/Rating/ShowRationalReportFilePdfViewer/73210"
        icra_itnl = "https://www.icra.in/Rating/ShowRationalReportFilePdf/71209"
        icra_itnl_own = "https://www.icra.in/Rating/ShowRationalReportFilePdfViewer/71792"
        care = "https://www.careratings.com/upload/CompanyFiles/PR/synthetic-ilfs.pdf"
        parent = {"name": "Infrastructure Leasing & Financial Services Limited",
                  "relation": "parent",
                  # dated 2018-09-17, after the evidence day: a relation has no window
                  "relation_quote": "IL&FS Financial Services Ltd. (IFIN) is a wholly owned "
                                    "subsidiary of Infrastructure Leasing and Financial Services "
                                    "Limited (IL&FS)",
                  "relation_source_url": icra_ifin, "fetched_at": "2026-12-16",
                  "ratings": [rating(rating="[ICRA]AA+", outlook_or_watch="&",
                                     rating_date="2018-08-16", source_url=icra_ifin),
                              rating(rating="[ICRA]AAA", outlook_or_watch="Stable",
                                     rating_date="2018-02-01", source_url=icra_ifin),
                              rating(agency="care", rating="CARE AA+",
                                     outlook_or_watch="Credit Watch with Negative Implications",
                                     rating_date="2018-08-16", source_url=care)]}
        # ITNL's own rationale names the parent "IL&FS Limited (IL&FS, ...)": the parent's
        # stated abbreviation "(IL&FS)" in IFIN's quote links it. ITNL's own abbreviation
        # needs a quote that states it after the full name (made up here: entity_quote).
        itnl = {"name": "IL&FS Transportation Networks Limited", "relation": "sister",
                "via": "Infrastructure Leasing & Financial Services Limited",
                "relation_quote": "ITNL was incorporated in 2000 as a wholly owned subsidiary of "
                                  "IL&FS Limited (IL&FS, rated [ICRA]AAA (Stable)/[ICRA]A1+) as a "
                                  "vehicle for housing and consolidating the surface "
                                  "transportation business of the IL&FS Group.",
                "relation_source_url": icra_itnl_own, "fetched_at": "2026-12-16",
                "entity_quote": "IL&FS Transportation Networks Limited (ITNL)",
                "ratings": [rating(agency="care", rating="CARE BB", outlook_or_watch="Negative",
                                   rating_date="2018-07-18", source_url=care)],
                "warnings": [{"category": "payment_delay", "quote": (
                    "one day delay in redemption of commercial paper amounting to Rs.100 crore "
                    "with redemption date of June 21, 2018"), "date": "2018-06-28",
                    "source_url": icra_itnl, "fetched_at": "2026-12-16"}]}
        section = section_of([parent, itnl], name="IL&FS Financial Services Limited",
                             run_day=day)
        self.assertEqual([one["relation"] for one in section["entities"]], ["parent", "sister"])
        group.validate(section, fields("IL&FS Financial Services Limited"), {})
        found = {(one["signal"], one["entity"]) for one in group.signals(section)}
        self.assertEqual(found, {
            ("group_negative_watch", parent["name"]),  # CARE; ICRA's "&" is not negative
            ("group_default_or_delay", itnl["name"]),
            ("group_negative_watch", itnl["name"])})  # AAA to AA+ is one notch: no downgrade

    def test_jana_holds_the_subsidiary_banks_sentence_as_relation_and_warning(self):
        day = clock.evidence_day(datetime.date(2026, 6, 29), RUN_DAY)
        care = ("https://www.careratings.com/upload/CompanyFiles/PR/"
                "202602140203_Jana_Small_Finance_Bank_Limited.pdf")
        sentence = ("The rating remains constrained by elevated refinancing and repayment risks "
                    "at the holding companies, Jana Capital Limited and Jana Holdings Limited.")
        bank_ = {"name": "Jana Small Finance Bank Limited", "relation": "subsidiary",
                 "relation_quote": sentence, "relation_source_url": care,
                 "fetched_at": "2026-12-16",
                 "entity_quote": "Jana Small Finance Bank Limited",  # the page heading
                 "ratings": [rating(agency="care", rating="CARE A", rating_date="2026-02-17",
                                    source_url=care,
                                    quote="Lower tier II 75.00 CARE A; Stable Reaffirmed")],
                 "warnings": [{"category": "refinancing_risk", "quote": sentence,
                               "date": "2026-02-17", "source_url": care,
                               "fetched_at": "2026-12-16"}]}
        section = section_of([bank_], name="Jana Capital Limited", run_day=day)
        self.assertEqual(section["entities"][0]["entity_quote"], bank_["entity_quote"])
        (found,) = group.signals(section)
        self.assertEqual((found["signal"], found["about_issuer"]),
                         ("group_stated_stress", True))


def risk_lines(group_section, ratings=None, stated=None):
    made = copy.deepcopy(empty_sections())
    made["ratings"] = ratings or sws.ratings(crisil=True)
    if stated is not None:
        made["stated_warnings"] = stated
    made["defaults"]["history"] = {"state": "not_found", "rows": [], "check": sws.stated(
        None, "https://www.bseindia.com/x", status="not_found")}
    del made["defaults"]["history"]["check"]["quote"]
    made["group_entities"] = group_section
    found = {name: sws.stated("x", "https://www.example.com/f") for name in (
        "issuer_business", "issuer_ownership", "coupon", "maturity", "issue_size")}
    found.update(fields(), issuer_type=sws.stated("NBFC", "https://www.example.com/f"),
                 security=sws.stated("secured", "https://www.example.com/f"),
                 listing=sws.stated("listed", "https://www.example.com/f"))
    result = risk.collect(made, found, sections.parts(dict(made, fields=found)))
    risk.validate(*result)
    return {line["factor"]: line for line in result[1]["breakdown"]}, result[1]


class RiskTest(unittest.TestCase):
    def test_the_factor_follows_the_filings_and_its_values_are_in_the_rubric(self):
        self.assertEqual(risk.FACTORS[risk.FACTORS.index("issuer_filings") + 1], "group")
        self.assertEqual((risk.RUBRIC["group_default_points"], risk.RUBRIC["group_signal_points"],
                          risk.RUBRIC["group_max"]), (12, 6, 18))

    def test_points_six_each_twelve_for_a_default_or_delay_at_most_eighteen(self):
        cases = (([warning("liquidity_stress")], [], 6),
                 ([warning("liquidity_stress"), warning("rating_cut")], [], 12),
                 ([warning()], [], 12),
                 ([warning(), warning("liquidity_stress")], [], 18),
                 ([warning(), warning("liquidity_stress"), warning("rating_cut")],
                  [rating(outlook_or_watch="Negative")], 18),
                 ([warning("liquidity_stress"), warning("rating_cut")],
                  [rating(outlook_or_watch="Negative")], 18))
        for warnings, ratings, points in cases:
            with self.subTest(points=points, n=len(warnings)):
                line = risk_lines(section_of([entity(warnings=warnings,
                                                     ratings=ratings)]))[0]["group"]
                self.assertEqual(line["points"], points)

    def test_two_entities_with_one_signal_count_it_once(self):
        two = [entity(warnings=[warning("liquidity_stress")]),
               sister(warnings=[warning("liquidity_stress", source_url=ICRA_SISTER)])]
        line = risk_lines(section_of(two))[0]["group"]
        self.assertEqual(line["points"], 6)
        self.assertIn(PARENT, line["reason"])
        self.assertIn(SISTER, line["reason"])

    def test_the_reason_names_entity_relation_signal_date_and_source(self):
        line = risk_lines(section_of([entity(warnings=[warning()])]))[0]["group"]
        for words in (PARENT, "parent", "Default or payment delay", "2026-06-28", "icra.in",
                      "other companies"):
            self.assertIn(words, line["reason"])
        self.assertEqual(line["evidence"], [ICRA_PARENT])

    def test_a_warning_about_the_issuer_is_labelled_in_the_reason(self):
        line = risk_lines(section_of([bank()]))[0]["group"]
        self.assertEqual(line["points"], 6)
        self.assertIn("about the Issuer, stated in a group company's source", line["reason"])

    def test_s4_a_warning_about_the_issuer_already_stated_by_its_agency_counts_once(self):
        stated = sws.collect([sws.item(category="refinancing_risk",
                                       quote=sws.GOOD["refinancing_risk"])],
                             sws.ratings(crisil=True))[0]
        lines = risk_lines(section_of([bank()]), stated=stated)[0]
        self.assertEqual(lines["stated_warnings"]["points"], 6)
        self.assertEqual(lines["group"]["points"], 0)
        self.assertIn("counted once", lines["group"]["reason"])
        other = bank(warnings=[warning("liquidity_stress", source_url=CARE_BANK)])
        self.assertEqual(risk_lines(section_of([other]), stated=stated)[0]["group"]["points"],
                         6)  # not about the Issuer: counted here

    def test_group_ratings_never_change_the_issuers_rating_lines(self):
        plain, _ = risk_lines(section_of(None))
        rated, _ = risk_lines(section_of([entity(ratings=[rating(rating="[ICRA]D",
                                                                 outlook_or_watch="Negative")])]))
        for factor in ("rating_level", "outlook_watch", "default_history"):
            self.assertEqual(plain[factor], rated[factor])
        self.assertEqual(rated["group"]["points"], 18)

    def test_not_found_and_not_checked_give_no_points_and_say_which(self):
        found = risk_lines(section_of([], checked=CHECKED))[0]["group"]
        self.assertEqual((found["points"], found["evidence"]), (0, [CHECKED["source_url"]]))
        self.assertIn("none", found["reason"].lower())
        unchecked = risk_lines(section_of(None))[0]["group"]
        self.assertEqual((unchecked["points"], unchecked["reason"]), (0, "Not checked."))
        quiet = risk_lines(section_of([entity()]))[0]["group"]
        self.assertEqual(quiet["points"], 0)
        self.assertEqual(quiet["evidence"], [ICRA_PARENT])

    def test_data_coverage_does_not_count_the_group(self):
        self.assertIn("group_entities", risk.NOT_COUNTED)


class ContractTest(unittest.TestCase):
    def test_the_bundle_contract_refuses_a_changed_section(self):
        good = section_of([entity(warnings=[warning()], ratings=[rating()]), sister()])
        group.validate(good, fields(), {})
        changes = [
            lambda s: s.update(state="not_found"),
            lambda s: s.update(extra=1),
            lambda s: s["entities"][0].update(name=ISSUER),
            lambda s: s["entities"][0].update(relation_quote="Acme Holdings Limited exists"),
            lambda s: s["entities"][0].update(relation_source_url="https://www.example.com/x"),
            lambda s: s["entities"][0]["warnings"][0].update(about_issuer=True),
            lambda s: s["entities"][0]["warnings"][0].update(date="2020-01-01"),
            lambda s: s["entities"][0]["warnings"][0].update(quote="Delay could happen."),
            lambda s: s["entities"][0]["ratings"][0].update(rating="[ICRA]A1+"),
            lambda s: s["entities"][0]["ratings"][0].update(status="ok"),
            lambda s: s["entities"][1].update(via="Nobody Limited"),
            lambda s: s.update(checked=CHECKED),
            lambda s: s.update(as_of="yesterday"),
        ]
        for change in changes:
            data = copy.deepcopy(good)
            change(data)
            with self.subTest(data=str(data)[:120]):
                with self.assertRaises(bundle.ContractError):
                    group.validate(data, fields(), {})

    def test_the_contract_refuses_a_rating_from_the_issuers_own_rating_page(self):
        good = section_of([entity(ratings=[rating()])])
        own = {"icra": {"rating": sws.stated("[ICRA]A", ICRA_PARENT)}}
        with self.assertRaises(bundle.ContractError):
            group.validate(good, fields(), own)

    def test_the_section_is_made_after_news_whose_short_names_it_reads(self):
        keys = [one.keys[0] for one in sections.SECTIONS]
        self.assertEqual(keys[keys.index("news") + 1], "group_entities")


# --- the report (a full run over the company fixture: Issuer Tata Steel Limited) --------------

TATA = "Tata Steel Limited"
EXAMPLE_PARENT = "Example Parent Holdings Limited"
ICRA_FIXTURE = sws.ICRA_FIXTURE  # the Issuer's own ICRA Rating page in the fixture


def tata_entity(**over):
    base = {"name": EXAMPLE_PARENT, "relation": "parent",
            "relation_quote": "Tata Steel Limited is a subsidiary of Example Parent Holdings "
                              "Limited",
            "relation_source_url": ICRA_PARENT, "fetched_at": "2026-12-16",
            "ratings": [rating(rating="[ICRA]BB", outlook_or_watch="Negative")],
            "warnings": [warning()]}
    base.update(over)
    return base


def company(entities=None, checked=None):
    found = sws.company()
    if entities is not None:
        found["group_entities"] = entities
    if checked is not None:
        found["group_entities_checked"] = checked
    return found


def subsection(text):
    start = text.index("#### Group companies")
    return text[start:text.index("### 6. News")]


class ReportTest(unittest.TestCase):
    def test_a_company_with_no_rating_given_reads_by_its_six_agency_search(self):
        # Ticket 22: "no long-term Rating found ..." after the search of all six agencies, else
        # Not checked.
        bare = tata_entity(ratings=[], warnings=[])
        part = subsection(report.render(sws.build(company([bare]))))
        self.assertIn("(Parent): Ratings: {}.".format(searches.NO_SEARCH), part)
        self.assertNotIn("Warnings about this company", part)
        found = company([bare])
        found["searches"] = [{"topic": "group_ratings", "looked_at": group_lists.search_words(
            EXAMPLE_PARENT), "searched_at": "2026-12-16", "result": "nothing_found",
            "saw": "Your search did not match any documents"}]
        self.assertIn("(Parent): no long-term Rating found at the six agencies.",
                      subsection(report.render(sws.build(found))))

    def test_an_entity_is_one_line_with_its_ratings_and_a_line_for_each_warning(self):
        data = sws.build(company([tata_entity()]))
        text = report.render(data)
        part = subsection(text)
        self.assertLess(text.index("#### Exchange and regulator filings"),
                        text.index("#### Group companies"))
        self.assertIn(report.GROUP_NOTE, part)
        lines = [one for one in part.splitlines() if one.strip().startswith("- ")]
        self.assertEqual(len(lines), 2)
        head, warned = lines
        for words in (EXAMPLE_PARENT, "(Parent)", "Agent-found", "[ICRA]BB (Negative) by ICRA",
                      "2026-07-18", "Counted as: Negative outlook or watch",
                      "<{}> (fetched 2026-12-16)".format(ICRA_PARENT)):
            self.assertIn(words, head)
        for words in ("Payment delay", "2026-06-28", "Counted as: Default or payment delay in "
                      "the group", "fetched 2026-12-16"):
            self.assertIn(words, warned)
        self.assertNotIn('"', part)  # the quotes are in section 10
        words = text[text.index("### Group companies: the words behind section 5"):
                     text.index("### Websites checked")]
        for quote in ('"Tata Steel Limited is a subsidiary of Example Parent Holdings Limited"',
                      '"{}"'.format(DELAY_QUOTE),
                      '"{}"'.format(rating(outlook_or_watch="Negative")["quote"])):
            self.assertIn(quote, words)
        table = [one for one in text.splitlines() if one.startswith("| Group companies")]
        self.assertEqual(len(table), 1)
        self.assertIn("| 18 |", table[0])
        check = next(one for one in text.splitlines() if one.startswith("- Check the group"))
        self.assertIn("See section 5", check)
        self.assertIn("other companies", check)
        self.assertIn("<{}>".format(ICRA_PARENT), text[text.index("### Sources used"):])

    def test_a_warning_about_the_issuer_is_labelled_so(self):
        quote = ("The rating remains constrained by refinancing risks at the holding company, "
                 "Tata Steel Limited.")
        one = tata_entity(name="Example Bank Limited", relation="subsidiary",
                          relation_quote=quote, relation_source_url=CARE_BANK,
                          entity_quote="Example Bank Limited",
                          ratings=[rating(agency="care", rating="CARE A", source_url=CARE_BANK)],
                          warnings=[warning("refinancing_risk", quote=quote,
                                            source_url=CARE_BANK)])
        text = report.render(sws.build(company([one])))
        line = next(one for one in subsection(text).splitlines() if "Refinancing risk" in one)
        self.assertIn("About the Issuer, stated in a group company's source", line)
        self.assertIn('named on the page as "Example Bank Limited"', text[text.index("## 10."):])

    def test_the_relation_is_shown_as_the_page_states_it_in_section_10(self):
        text = report.render(sws.build(company([tata_entity()])))
        self.assertIn('- {}: relation "Tata Steel Limited is a subsidiary of Example Parent '
                      'Holdings Limited". <{}> (fetched 2026-12-16).'.format(
                          EXAMPLE_PARENT, ICRA_PARENT), text[text.index("## 10."):])

    def test_an_empty_list_reads_not_found_with_the_label_and_the_checked_link(self):
        part = subsection(report.render(sws.build(company([], CHECKED))))
        self.assertIn("- Group companies: Not found. Checked: <{}> (fetched 2026-12-16)".format(
            CHECKED["source_url"]), part)

    def test_absent_reads_not_checked_and_is_listed_in_section_10(self):
        text = report.render(sws.build(company()))
        self.assertIn("- Group companies: {}.".format(searches.NO_SEARCH), subsection(text))
        unread = text[text.index("### What was not checked"):]
        self.assertIn("- Group companies: {}.".format(searches.NO_SEARCH), unread)
        self.assertNotIn("- Check the group", text)

    def test_the_summary_stays_within_ten_lines(self):
        data = sws.build(company([tata_entity()]))
        self.assertLessEqual(len(report.summary(data).splitlines()), 10)

    def test_the_fixed_text_holds_no_advice_or_accusation(self):
        texts = ([report.GROUP_NOTE, group.TITLE, group.ABOUT_ISSUER]
                 + list(group.RELATION_NAMES.values()) + list(group.CATEGORY_NAMES.values())
                 + list(group.CATEGORY_MEANINGS.values()) + list(group.SIGNAL_NAMES.values()))
        for text in texts:
            with self.subTest(text):
                self.assertEqual(screen.advice_matches(text), [])
                self.assertIsNone(screen.screen_message("fixed", "value", text))
                for word in ("fraud", "lied", "lying", "brib", "scam", "should", "must",
                             "safe"):
                    self.assertNotIn(word, text.lower())
        self.assertIn("does not say this Issuer will or will not pay", report.GROUP_NOTE)


if __name__ == "__main__":
    unittest.main()
