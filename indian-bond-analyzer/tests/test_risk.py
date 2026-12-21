"""Risk score, Risk band and Data coverage (analyze/risk.py), from small in-memory sections
(synthetic test data). The rubric is a first guess: the weights are in risk.RUBRIC."""

import copy
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import sections as section_list  # noqa: E402
from analyze import risk  # noqa: E402
from analyze.purpose import CHECK_IDS, CHECK_TITLES  # noqa: E402
from analyze.resolve import FACT_LABELS  # noqa: E402
from analyze.signals import IDS as SIGNAL_IDS, TITLES as SIGNAL_TITLES  # noqa: E402
from tests.bundles import empty_sections  # noqa: E402

URL = "https://www.example.com/page"
FACT_NAMES = tuple(FACT_LABELS)  # the nine Bond facts with the Issuer type


def field(value, status="agent_found", url=URL):
    entry = {"value": value, "source_url": url, "fetched_at": "2026-12-16", "status": status}
    if status == "agent_found":
        entry["quote"] = "SYNTHETIC: " + str(value)
    return entry


def not_checked():
    return {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


def make_fields(**values):
    """Every fact stated, except the given ones (a value of None means not checked)."""
    base = {name: field("x") for name in FACT_NAMES}
    base.update(issuer_type=field("NBFC"), security=field("secured"), listing=field("listed"))
    for name, value in values.items():
        base[name] = not_checked() if value is None else field(value)
    return base


def agency(rating, outlook=None, watch=None, instrument="Non-Convertible Debentures"):
    one = {name: not_checked() for name in ("rating", "outlook", "watch", "instrument")}
    one["rating"] = field(rating, url="https://agency.example/" + rating.replace("+", "p").replace(" ", "_"))
    if instrument:
        one["instrument"] = field(instrument)
    if outlook:
        one["outlook"] = field(outlook)
    if watch:
        one["watch"] = field(watch)
    return one


def make_sections(**given):
    """Sections with a stated Rating and a checked default history: 3 usable sections."""
    made = copy.deepcopy(empty_sections())
    made["ratings"] = {"crisil": agency("CRISIL AAA")}
    made["defaults"]["history"] = {"state": "not_found", "rows": [], "check": field(
        None, status="not_found")}
    for key, value in given.items():
        made[key] = value
    return made


def run(sections=None, fields=None, rubric=None):
    made = sections if sections is not None else make_sections()
    fields = fields if fields is not None else make_fields()
    return risk.collect(made, fields, section_list.parts(dict(made, fields=fields)), rubric)


class ScoreTest(unittest.TestCase):
    def test_a_top_rated_secured_listed_bond_is_low_with_zero_points(self):
        _, result = run()
        self.assertEqual((result["applies"], result["band"], result["score"]),
                         (True, "Low", 0))

    def points(self, result, factor):
        return next(f for f in result["breakdown"] if f["factor"] == factor)["points"]

    def test_each_rating_band_gives_its_points(self):
        table = (("AAA", 0), ("AA+", 5), ("AA-", 5), ("A", 12), ("BBB-", 22), ("BB", 35),
                 ("B+", 45), ("CCC+", 55), ("C", 55), ("D", 70))
        for symbol, points in table:
            with self.subTest(symbol):
                _, result = run(make_sections(ratings={"crisil": agency(symbol)}))
                self.assertEqual(self.points(result, "rating_level"), points)

    def test_the_worst_stated_rating_of_all_agencies_counts_and_is_named(self):
        both = {"crisil": agency("CRISIL AA"), "icra": agency("[ICRA]BBB+")}
        _, result = run(make_sections(ratings=both))
        factor = result["breakdown"][0]
        self.assertEqual((factor["factor"], factor["points"]), ("rating_level", 22))
        self.assertIn("icra", factor["reason"].lower())
        self.assertIn("[ICRA]BBB+", factor["reason"])
        self.assertEqual(factor["evidence"], ["https://agency.example/[ICRA]BBBp"])

    def test_a_short_term_or_unreadable_rating_is_not_read(self):
        for text in ("A1+", "not a rating"):
            with self.subTest(text):
                _, result = run(make_sections(ratings={"crisil": agency(text)}))
                self.assertEqual((result["band"], result["score"]), ("Insufficient data", None))

    def test_a_plain_d_counts_as_d(self):
        _, result = run(make_sections(ratings={"crisil": agency("D", instrument=None)}))
        self.assertEqual(self.points(result, "rating_level"), 70)


def factor(result, name):
    return next(f for f in result["breakdown"] if f["factor"] == name)


def signals(*fired):
    """The Trust signals with the given ids fired and every other one not fired."""
    return [{"id": name, "state": "fired" if name in fired else "not_fired",
             "fact": "A fact." if name in fired else "", "why": "A neutral line.",
             "evidence": [{"source_url": URL, "fetched_at": "2026-12-16"}] if name in fired else [],
             "reason": None} for name in SIGNAL_IDS]


def checks(**states):
    return [{"id": name, "state": states.get(name, "not_flagged"), "fact": "A fact.",
             "why": "A neutral line.", "reason": "A reason.",
             "evidence": [{"source_url": URL, "fetched_at": "2026-12-16"}]
             if states.get(name) == "flagged" else []} for name in CHECK_IDS]


def purpose(*check_list, stated="found"):
    base = empty_sections()["issue_purpose"]
    base.update(applies=True, checks=list(check_list))
    base["stated"] = dict(base["stated"], state=stated)
    return base


class FactorsTest(unittest.TestCase):
    def test_every_factor_is_listed_in_the_fixed_order_even_with_zero_points(self):
        _, result = run()
        self.assertEqual([f["factor"] for f in result["breakdown"]], list(risk.FACTORS))
        self.assertTrue(all(f["reason"] for f in result["breakdown"]))

    def test_a_bbb_minus_unsecured_bond_with_a_negative_outlook_is_moderate(self):
        _, result = run(make_sections(ratings={"crisil": agency("CRISIL BBB-", outlook="Negative")}),
                        make_fields(security="unsecured"))
        self.assertEqual([f["points"] for f in result["breakdown"]], [22, 8, 0, 0, 0, 0, 0, 0, 0, 5, 0])
        self.assertEqual((result["score"], result["band"]), (35, "Moderate"))

    def test_only_a_negative_outlook_or_watch_adds_points_once(self):
        for outlook, watch, points in (
                ("Stable", None, 0), ("Positive", None, 0), ("Developing", None, 0),
                ("negative", None, 8), (None, "Rating Watch with Negative Implications", 8),
                (None, "Watch Negative", 8), (None, "Watch with Developing Implications", 0),
                ("Negative", "Watch Negative", 8)):
            with self.subTest(outlook=outlook, watch=watch):
                _, result = run(make_sections(ratings={
                    "crisil": agency("CRISIL AA", outlook=outlook, watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], points)

    def test_a_negative_that_is_past_removed_or_only_part_of_a_longer_phrase_gives_no_points(self):
        for outlook, watch in (("Stable from Negative", None), ("Negative removed", None),
                               ("Positive (earlier Negative)", None),
                               (None, "Removed from Watch Negative"),
                               ("Stable (revised from Negative)", None),
                               ("Developing, withdrawn Negative", None),
                               ("Stable with negative bias", None)):
            with self.subTest(outlook=outlook, watch=watch):
                _, result = run(make_sections(ratings={
                    "crisil": agency("CRISIL AA", outlook=outlook, watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], 0)

    def test_a_negative_watch_wording_in_other_forms_gives_points(self):
        for watch in ("Under watch with negative implications", "Rating Watch Negative",
                      "CreditWatch with Negative Implications"):
            with self.subTest(watch=watch):
                _, result = run(make_sections(ratings={"crisil": agency("CRISIL AA", watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], 8)

    def test_was_after_the_negative_wording_still_gives_points_but_was_before_it_does_not(self):
        for outlook, watch, points in (("Negative outlook was assigned", None, 8),
                                       (None, "Rating Watch with Negative Implications was placed",
                                        8),
                                       (None, "Was on watch negative", 0),
                                       ("Was Negative, now Stable", None, 0)):
            with self.subTest(outlook=outlook, watch=watch):
                _, result = run(make_sections(ratings={
                    "crisil": agency("CRISIL AA", outlook=outlook, watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], points)

    def test_a_negative_now_that_mentions_its_history_still_gives_points(self):
        for outlook, watch in (("Negative (from Stable)", None),
                               ("Outlook revised to Negative", None),
                               ("Revised to Negative from Stable", None),
                               ("Outlook changed to Negative", None),
                               ("Outlook changed from Stable to Negative", None),
                               ("Moved from Positive to Negative", None),
                               ("Outlook: Negative", None), ("Outlook Negative", None),
                               ("Rating outlook negative", None),
                               (None, "Credit watch negative, previously Stable")):
            with self.subTest(outlook=outlook, watch=watch):
                _, result = run(make_sections(ratings={
                    "crisil": agency("CRISIL AA", outlook=outlook, watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], 8)

    def test_a_negative_that_is_denied_or_ended_gives_no_points(self):
        for outlook, watch in (("Not Negative", None), (None, "No negative watch"),
                               ("Stable, not negative", None), (None, "Watch negative removed"),
                               (None, "Rating watch with negative implications withdrawn"),
                               ("Revised from Negative to Stable", None)):
            with self.subTest(outlook=outlook, watch=watch):
                _, result = run(make_sections(ratings={
                    "crisil": agency("CRISIL AA", outlook=outlook, watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], 0)

    def test_each_agency_with_a_negative_outlook_or_watch_adds_8_up_to_24(self):
        names = ("crisil", "icra", "care", "indiaratings")
        for count, points in ((1, 8), (2, 16), (3, 24), (4, 24)):
            with self.subTest(agencies=count):
                ratings = {n: agency("AA", outlook="Negative") for n in names[:count]}
                ratings.update({n: agency("AA", outlook="Stable") for n in names[count:]})
                _, result = run(make_sections(ratings=ratings))
                self.assertEqual(factor(result, "outlook_watch")["points"], points)

    def test_an_agency_with_both_a_negative_outlook_and_watch_counts_once(self):
        ratings = {"crisil": agency("CRISIL AA", outlook="Negative", watch="Watch Negative"),
                   "icra": agency("[ICRA]AA", outlook="Negative")}
        _, result = run(make_sections(ratings=ratings))
        self.assertEqual(factor(result, "outlook_watch")["points"], 16)

    def test_the_reason_lists_each_agency_counted_with_its_wording_and_link(self):
        ratings = {"crisil": agency("CRISIL AA", outlook="Negative"),
                   "icra": agency("[ICRA]AA", watch="Rating Watch with Negative Implications"),
                   "care": agency("CARE AA", outlook="Stable")}
        _, result = run(make_sections(ratings=ratings))
        one = factor(result, "outlook_watch")
        self.assertEqual(one["points"], 16)
        self.assertIn("2 agencies", one["reason"])
        self.assertIn("crisil", one["reason"].lower())
        self.assertIn("icra", one["reason"].lower())
        self.assertNotIn("care", one["reason"].lower())
        self.assertEqual(one["evidence"], [URL])

    def test_only_an_agency_with_a_readable_long_term_rating_adds_outlook_points(self):
        # Review of change 1: the rubric counts "each agency whose current Rating states" a
        # negative outlook or watch; a short-term-only or unreadable Rating adds none.
        ratings = {"crisil": agency("CRISIL AA", outlook="Negative"),
                   "icra": agency("[ICRA]A1+", watch="Watch Negative", instrument="Commercial Paper"),
                   "care": agency("not a rating", outlook="Negative")}
        _, result = run(make_sections(ratings=ratings))
        one = factor(result, "outlook_watch")
        self.assertEqual(one["points"], 8)
        self.assertIn("1 agency", one["reason"])

    def test_rwn_is_a_negative_watch_but_rwp_and_rwe_and_past_rwn_are_not(self):
        for watch, points in (("RWN", 8), ("IND AA/RWN", 8), ("rwn", 8), ("RWP", 0),
                              ("RWE", 0), ("Removed from RWN", 0), ("from RWN", 0),
                              ("RWNX", 0)):
            with self.subTest(watch=watch):
                _, result = run(make_sections(ratings={
                    "india_ratings": agency("IND AA", watch=watch)}))
                self.assertEqual(factor(result, "outlook_watch")["points"], points)

    def test_the_outlook_reason_names_the_agency_and_the_stated_wording(self):
        _, result = run(make_sections(ratings={"icra": agency("[ICRA]AA", outlook="Negative")}))
        reason = factor(result, "outlook_watch")["reason"]
        self.assertIn("icra", reason.lower())
        self.assertIn("Negative", reason)
        self.assertEqual(factor(result, "outlook_watch")["evidence"], [URL])

    def test_a_found_default_history_adds_points_once_not_found_and_not_checked_none(self):
        row = {"kind": field("default")}
        found = {"state": "found", "check": None, "rows": [row, row]}
        none = {"state": "not_found", "rows": [], "check": field(None, status="not_found")}
        unchecked = {"state": "not_checked", "rows": [], "check": not_checked()}
        for history, points, word in ((found, 30, "found"), (none, 0, "none found"),
                                      (unchecked, 0, "Not checked")):
            with self.subTest(word):
                made = make_sections()
                made["defaults"]["history"] = history
                made["defaults"]["payment_status"] = dict(none)  # keeps Defaults usable
                _, result = run(made)
                one = factor(result, "default_history")
                self.assertEqual(one["points"], points)
                self.assertIn(word, one["reason"])
                if word == "Not checked":
                    self.assertNotIn("none", one["reason"].lower())

    def test_every_line_with_points_carries_its_evidence_links_once_in_stable_order(self):
        other = "https://www.example.com/other"
        made = make_sections(trust_signals=signals("rating_gap", "sharp_drop"),
                             issue_purpose=purpose(*checks(purpose_missing="flagged",
                                                           vague_purpose="flagged")))
        made["defaults"]["history"] = {"state": "found", "check": None, "rows": [
            {"kind": field("default", url=other), "date": field("2026-01-01", url=URL)},
            {"kind": field("default", url=other)}]}
        _, result = run(made)
        self.assertEqual(factor(result, "default_history")["evidence"], [other, URL])
        self.assertEqual(factor(result, "issue_purpose")["evidence"], [URL])
        self.assertEqual(factor(result, "trust_signals")["evidence"], [URL])

    def test_each_fired_trust_signal_adds_points_up_to_the_cap(self):
        ids = signals()
        for fired, points in ((0, 0), (1, 6), (3, 18), (4, 24), (6, 24)):
            with self.subTest(fired=fired):
                made = make_sections(trust_signals=signals(*[s["id"] for s in ids[:fired]]))
                _, result = run(made)
                self.assertEqual(factor(result, "trust_signals")["points"], points)
        made = make_sections(trust_signals=signals("rating_gap"))
        self.assertEqual(factor(run(made)[1], "trust_signals")["reason"],
                         "1 Trust signal(s) fired: Rating gap between agencies.")

    def test_not_checked_signals_give_no_points(self):
        made = make_sections(trust_signals=[dict(s, state="not_checked") for s in signals()])
        _, result = run(made)
        self.assertEqual(factor(result, "trust_signals")["points"], 0)

    def test_flagged_purpose_checks_add_points_but_cannot_verify_is_neither_pass_nor_fail(self):
        for flagged, points in ((1, 4), (2, 8), (5, 12)):
            with self.subTest(flagged=flagged):
                names = CHECK_IDS[:flagged]
                _, result = run(make_sections(issue_purpose=purpose(*checks(
                    **{name: "flagged" for name in names}))))
                self.assertEqual(factor(result, "issue_purpose")["points"], points)
        _, result = run(make_sections(issue_purpose=purpose(*checks(
            purpose_missing="cannot_verify", vague_purpose="cannot_verify",
            growth_not_seen="not_applicable"))))
        one = factor(result, "issue_purpose")
        self.assertEqual(one["points"], 0)
        self.assertIn("2", one["reason"])
        self.assertIn("could not be verified", one["reason"])

    def test_security_and_listing_adjust_the_score_only_when_stated(self):
        for security, listing, points in (("secured", "listed", (0, 0)),
                                          ("unsecured", "unlisted", (5, 3)),
                                          (None, None, (0, 0))):
            with self.subTest(security=security, listing=listing):
                _, result = run(fields=make_fields(security=security, listing=listing))
                self.assertEqual((factor(result, "security")["points"],
                                  factor(result, "listing")["points"]), points)
        _, result = run(fields=make_fields(security=None))
        self.assertIn("not stated", factor(result, "security")["reason"])

    def test_financials_and_news_give_no_points(self):
        made = make_sections()
        made["financials"].update(applies=True, metrics=[figure("found")])
        made["news"] = dict(made["news"], state="found")
        _, result = run(made)
        self.assertEqual(result["score"], 0)

    def test_a_total_over_100_gets_a_cap_line_so_the_breakdown_adds_up_to_exactly_100(self):
        made = make_sections(ratings={"crisil": agency("D", outlook="Negative")},
                             trust_signals=signals("rating_gap", "sharp_drop", "slow_mover",
                                                   "agency_switch"))
        made["defaults"]["history"] = {"state": "found", "check": None,
                                       "rows": [{"kind": field("rating_default")}]}
        _, result = run(made, make_fields(security="unsecured", listing="unlisted"))
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["band"], "High")
        self.assertEqual(result["breakdown"][-1]["factor"], "cap")
        self.assertLess(result["breakdown"][-1]["points"], 0)
        self.assertEqual(sum(f["points"] for f in result["breakdown"]), 100)

    def test_no_cap_line_when_the_total_is_within_100(self):
        _, result = run()
        self.assertNotIn("cap", [f["factor"] for f in result["breakdown"]])

    def test_the_band_changes_at_20_40_and_60(self):
        def band(rating, outlook=None, fired=(), flagged=0, **fields):
            made = make_sections(ratings={"crisil": agency(rating, outlook=outlook)},
                                 trust_signals=signals(*fired))
            if flagged:
                made["issue_purpose"] = purpose(*checks(purpose_missing="flagged"))
            result = run(made, make_fields(**fields))[1]
            return result["score"], result["band"]
        self.assertEqual(band("AA", "Negative", ["rating_gap"]), (19, "Low"))
        self.assertEqual(band("A", "Negative"), (20, "Moderate"))
        self.assertEqual(band("BB", flagged=1), (39, "Moderate"))
        self.assertEqual(band("BB", security="unsecured"), (40, "Elevated"))
        self.assertEqual(band("CCC", flagged=1), (59, "Elevated"))
        self.assertEqual(band("CCC", security="unsecured"), (60, "High"))

    def test_the_rubric_can_be_overridden(self):
        rubric = dict(risk.RUBRIC, unsecured_points=50)
        _, result = run(fields=make_fields(security="unsecured"), rubric=rubric)
        self.assertEqual((result["score"], result["band"]), (50, "Elevated"))

    def test_the_inputs_are_not_changed(self):
        made, fields = make_sections(), make_fields()
        before = copy.deepcopy((made, fields))
        run(made, fields)
        self.assertEqual((made, fields), before)


IDS = ["bond_facts", "ratings", "defaults", "financials", "issue_purpose", "news"]


def usable(coverage):
    return [one["id"] for one in coverage["sections"] if one["usable"]]


def figure(state):
    """One figure in the bundle's shape (financials.validate)."""
    source = state != "not_checked"
    return {"id": "gnpa", "label": "GNPA", "state": state,
            "value": "2.1%" if state == "found" else None,
            "source_url": URL if source else None,
            "fetched_at": "2026-12-16" if source else None,
            "quote": "SYNTHETIC" if state == "found" else None, "unit_quote": None,
            "period_end": None,
            "age": "undated" if state == "found" else None, "note": None,
            "explanation": "A plain line."}


def lender_financials(state):
    base = empty_sections()["financials"]
    base.update(applies=True, metrics=[figure(state)])
    return base


class CoverageTest(unittest.TestCase):
    def test_the_six_sections_are_listed_in_order_with_labels_and_reasons(self):
        coverage, _ = run()
        self.assertEqual([one["id"] for one in coverage["sections"]], IDS)
        self.assertEqual(coverage["total"], 6)
        self.assertEqual(coverage["usable"], 3)
        self.assertEqual(usable(coverage), ["bond_facts", "ratings", "defaults"])
        self.assertEqual(coverage["sections"][2]["label"], "Defaults and servicing")
        self.assertTrue(all(one["reason"] for one in coverage["sections"]))

    def test_bond_facts_are_usable_when_at_least_half_of_the_nine_are_stated(self):
        for stated, expected in ((4, False), (5, True)):
            with self.subTest(stated=stated):
                blank = {name: None for name in FACT_NAMES[stated:]}
                coverage, _ = run(fields=make_fields(**blank))
                self.assertEqual("bond_facts" in usable(coverage), expected)

    def test_ratings_are_usable_when_an_agency_states_a_rating(self):
        made = make_sections(ratings={"crisil": {"rating": not_checked()}})
        self.assertNotIn("ratings", usable(run(made)[0]))

    def test_a_short_term_only_rating_is_stated_but_the_reason_says_none_could_be_read(self):
        coverage, _ = run(make_sections(ratings={"crisil": agency("A1+")}))
        one = coverage["sections"][1]
        self.assertTrue(one["usable"])
        self.assertIn("long-term Rating could be read", one["reason"])

    def test_defaults_are_usable_when_history_or_payment_status_is_found_or_not_found(self):
        checked = {"state": "not_found", "rows": [], "check": field(None, status="not_found")}
        unchecked = {"state": "not_checked", "rows": [], "check": not_checked()}
        for history, payment, expected in ((unchecked, unchecked, False),
                                           (checked, unchecked, True),
                                           (unchecked, checked, True)):
            with self.subTest(expected=expected):
                made = make_sections()
                made["defaults"] = {"history": history, "payment_status": payment}
                self.assertEqual("defaults" in usable(run(made)[0]), expected)

    def test_financials_need_to_apply_and_have_a_checked_figure(self):
        for state, applies, expected in (("found", True, True), ("not_found", True, True),
                                         ("not_checked", True, False), ("found", False, False)):
            with self.subTest(state=state, applies=applies):
                made = make_sections(financials=dict(lender_financials(state), applies=applies))
                self.assertEqual("financials" in usable(run(made)[0]), expected)

    def test_issue_purpose_needs_to_apply_and_have_a_stated_purpose_or_a_checked_flag(self):
        cases = ((purpose(*checks(), stated="found"), True),
                 (purpose(*checks(), stated="not_found"), True),
                 (purpose(*checks(**{n: "cannot_verify" for n in CHECK_IDS}),
                          stated="not_checked"), False),
                 (purpose(*checks(), stated="not_checked"), True),   # checks not_flagged
                 (dict(purpose(*checks(), stated="found"), applies=False), False))
        for made_purpose, expected in cases:
            with self.subTest(expected=expected, stated=made_purpose["stated"]["state"]):
                coverage, _ = run(make_sections(issue_purpose=made_purpose))
                self.assertEqual("issue_purpose" in usable(coverage), expected)

    def test_news_is_usable_when_found_or_not_found_with_a_source_checked(self):
        base = empty_sections()["news"]
        page = {"source_url": URL, "fetched_at": "2026-12-16"}
        for state, checked, expected in (("found", None, True), ("not_found", page, True),
                                         ("not_found", None, False), ("not_checked", None, False)):
            with self.subTest(state=state, checked=checked):
                coverage, _ = run(make_sections(news=dict(base, state=state, checked=checked)))
                self.assertEqual("news" in usable(coverage), expected)


class InsufficientDataTest(unittest.TestCase):
    def test_exactly_three_usable_sections_with_a_readable_rating_is_scored(self):
        coverage, result = run()
        self.assertEqual(coverage["usable"], 3)
        self.assertEqual(result["band"], "Low")

    def test_two_usable_sections_give_insufficient_data_with_no_score(self):
        made = make_sections()
        made["defaults"]["history"] = {"state": "not_checked", "rows": [], "check": not_checked()}
        coverage, result = run(made)
        self.assertEqual(coverage["usable"], 2)
        self.assertEqual((result["band"], result["score"], result["breakdown"]),
                         ("Insufficient data", None, []))
        self.assertTrue(result["reason"])

    def test_no_readable_rating_gives_insufficient_data_even_with_every_section_usable(self):
        made = make_sections(ratings={"crisil": agency("A1+")},
                             financials=lender_financials("found"),
                             issue_purpose=purpose(*checks()),
                             news=dict(empty_sections()["news"], state="found"))
        coverage, result = run(made)
        self.assertEqual(coverage["usable"], 6)
        self.assertEqual((result["band"], result["score"]), ("Insufficient data", None))
        self.assertIn("Rating", result["reason"])

    def test_the_threshold_is_in_the_rubric(self):
        rubric = dict(risk.RUBRIC, min_usable_sections=4)
        self.assertEqual(run(rubric=rubric)[1]["band"], "Insufficient data")


class GovernmentTest(unittest.TestCase):
    def test_a_government_bond_is_not_applicable_but_coverage_is_still_shown(self):
        coverage, result = run(fields=make_fields(issuer_type="Government"))
        self.assertEqual(result, {"applies": False, "band": "Not applicable", "score": None,
                                  "breakdown": [],
                                  "reason": "Credit analysis does not apply to a Government bond."})
        self.assertEqual(coverage["total"], 6)


class ValidateTest(unittest.TestCase):
    def good(self, **over):
        coverage, result = run(**over)
        return coverage, result

    def bad(self, change, message):
        coverage, result = self.good()
        coverage, result = copy.deepcopy(coverage), copy.deepcopy(result)
        change(coverage, result)
        with self.assertRaises(bundle.ContractError) as ctx:
            risk.validate(coverage, result)
        self.assertIn(message, str(ctx.exception))

    def test_every_kind_of_result_is_valid(self):
        for args in ({}, {"fields": make_fields(issuer_type="Government")},
                     {"sections": make_sections(ratings={})}):
            coverage, result = run(**args)
            risk.validate(coverage, result)
        capped = make_sections(ratings={"crisil": agency("D", outlook="Negative")},
                               trust_signals=signals("rating_gap", "sharp_drop", "slow_mover",
                                                     "agency_switch"))
        capped["defaults"]["history"] = {"state": "found", "check": None, "rows": [{"kind": field("default")}]}
        coverage, result = run(capped, make_fields(security="unsecured", listing="unlisted"))
        self.assertEqual(result["breakdown"][-1]["factor"], "cap")
        risk.validate(coverage, result)

    def test_a_wrong_coverage_is_refused(self):
        self.bad(lambda c, r: c.update(usable=5), "usable")
        self.bad(lambda c, r: c.update(total=5), "total")
        self.bad(lambda c, r: c["sections"].reverse(), "order")
        self.bad(lambda c, r: c["sections"][0].update(usable="yes"), "usable")
        self.bad(lambda c, r: c.update(extra=1), "data_coverage")

    def test_a_wrong_risk_is_refused(self):
        self.bad(lambda c, r: r.update(score=7), "add up")
        self.bad(lambda c, r: r.update(band="Elevated"), "band")
        self.bad(lambda c, r: r.update(band="Safe"), "band")
        self.bad(lambda c, r: r.update(score=101), "0 to 100")
        self.bad(lambda c, r: r["breakdown"].reverse(), "order")
        self.bad(lambda c, r: r["breakdown"][0].update(points=1.5), "points")
        self.bad(lambda c, r: r["breakdown"].pop(), "order")
        self.bad(lambda c, r: r["breakdown"][0].update(reason=""), "reason")
        self.bad(lambda c, r: r.update(applies="yes"), "applies")

    def test_points_without_evidence_are_refused_except_the_cap_line(self):
        made = make_sections(ratings={"crisil": agency("BBB-", outlook="Negative")})
        coverage, result = run(made)
        broken = copy.deepcopy(result)
        factor(broken, "outlook_watch")["evidence"] = []
        with self.assertRaises(bundle.ContractError) as ctx:
            risk.validate(coverage, broken)
        self.assertIn("evidence", str(ctx.exception))

    def test_evidence_that_is_not_a_web_address_is_refused(self):
        made = make_sections(ratings={"crisil": agency("BBB-", outlook="Negative")})
        coverage, result = run(made)
        for junk in ("x", "ftp://example.com/a", "https://", "https://a b.com"):
            with self.subTest(junk=junk):
                broken = copy.deepcopy(result)
                factor(broken, "outlook_watch")["evidence"] = [junk]
                with self.assertRaises(bundle.ContractError) as ctx:
                    risk.validate(coverage, broken)
                self.assertIn("evidence", str(ctx.exception))

    def test_a_result_made_with_another_rubric_validates_with_that_rubric(self):
        rubric = dict(risk.RUBRIC, unsecured_points=50, bands=((40, "High"), (0, "Low")))
        coverage, result = run(fields=make_fields(security="unsecured"), rubric=rubric)
        self.assertEqual(result["band"], "High")
        risk.validate(coverage, result, rubric)
        with self.assertRaises(bundle.ContractError):
            risk.validate(coverage, result)

    def test_insufficient_data_and_not_applicable_have_no_score_and_no_breakdown(self):
        made = make_sections(ratings={})
        coverage, result = run(made)
        for change in (lambda r: r.update(score=0), lambda r: r.update(breakdown=[{}]),
                       lambda r: r.update(reason=None)):
            broken = copy.deepcopy(result)
            change(broken)
            with self.assertRaises(bundle.ContractError):
                risk.validate(coverage, broken)
        coverage, result = run(fields=make_fields(issuer_type="Government"))
        with self.assertRaises(bundle.ContractError):
            risk.validate(coverage, dict(result, score=0))


class StepTest(unittest.TestCase):
    def test_the_risk_section_makes_both_keys_from_the_earlier_ones(self):
        import datetime
        import sections
        at = [one.keys for one in sections.SECTIONS].index(("data_coverage", "risk"))
        risk_section = sections.SECTIONS[at]
        made = make_sections()
        context = sections.Context(None, make_fields(), "INE000000000",
                                   datetime.date(2026, 12, 17), None)
        for section in sections.SECTIONS[:at]:
            context.add(section, {key: made[key] for key in section.keys})
        data, notes, warnings = risk_section.step(context)
        self.assertEqual((sorted(data), notes, warnings), (["data_coverage", "risk"], [], []))
        self.assertEqual(data["risk"]["band"], "Low")
        risk_section.validate(data["data_coverage"], data["risk"])


class NoAdviceTest(unittest.TestCase):
    WORDS = re.compile(r"\b(safe|safer|safest|buy|buying|sell|selling|hold|holding|invest|"
                       r"investing|investment|recommend\w*|avoid)\b", re.I)

    def texts(self, coverage, result):
        yield result["band"]
        yield result["reason"] or ""
        for one in coverage["sections"]:
            yield one["label"]
            yield one["reason"]
        for line in result["breakdown"]:
            yield line["label"]
            yield line["reason"]

    def test_no_band_label_or_reason_uses_advice_words(self):
        for args in ({}, {"fields": make_fields(issuer_type="Government")},
                     {"sections": make_sections(ratings={})},
                     {"sections": make_sections(
                         ratings={"crisil": agency("D", outlook="Negative")},
                         trust_signals=signals("rating_gap"),
                         issue_purpose=purpose(*checks(purpose_missing="flagged")),
                         financials=lender_financials("found"),
                         news=dict(empty_sections()["news"], state="found"))},
                     {"fields": make_fields(security="unsecured", listing=None)}):
            for text in self.texts(*run(**args)):
                self.assertIsNone(self.WORDS.search(text), text)
        for name in ("Low", "Moderate", "Elevated", "High", "Insufficient data", "Not applicable"):
            self.assertIsNone(self.WORDS.search(name))


SNAPSHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "snapshots")


def saved(name):
    with open(os.path.join(SNAPSHOTS, name + ".json"), encoding="utf-8") as f:
        return json.load(f)["bundle"]


class FixtureBundlesTest(unittest.TestCase):
    def test_the_risk_fixtures_give_the_expected_band_and_score(self):
        for isin, band, score in (("INE062A08231", "Low", 0), ("INE081A08314", "Moderate", 35),
                                  ("INE296A07RS9", "High", 100),
                                  ("IN0020230085", "Not applicable", None),
                                  ("INE733E07KI9", "Insufficient data", None)):
            with self.subTest(isin):
                data = saved("risk_" + isin)
                self.assertEqual((data["risk"]["band"], data["risk"]["score"]), (band, score))
                risk.validate(data["data_coverage"], data["risk"])

    def test_the_defaulted_issuer_is_capped_and_the_breakdown_adds_up(self):
        lines = saved("risk_INE296A07RS9")["risk"]["breakdown"]
        self.assertEqual(lines[-1]["factor"], "cap")
        self.assertEqual(sum(line["points"] for line in lines), 100)

    def test_no_saved_bundle_uses_advice_words(self):
        screen = NoAdviceTest()
        names = [n for n in os.listdir(SNAPSHOTS) if n.endswith(".json")]
        self.assertGreater(len(names), 30)
        for name in names:
            data = saved(name[:-5])
            if data is None:
                continue
            for text in screen.texts(data["data_coverage"], data["risk"]):
                self.assertIsNone(NoAdviceTest.WORDS.search(text), (name, text))


if __name__ == "__main__":
    unittest.main()


class PlainReaderWordsTest(unittest.TestCase):
    """Reasons are Reader sentences: a check is named by the title its module gives it and a
    state by plain words, never by a raw id."""
    SNAKE = re.compile(r"\b[a-z]+_[a-z_]+\b")

    def test_fired_trust_signals_are_named_by_their_titles(self):
        _, result = run(make_sections(trust_signals=signals(*SIGNAL_IDS)))
        reason = factor(result, "trust_signals")["reason"]
        self.assertEqual(reason, "8 Trust signal(s) fired: {}.".format(
            ", ".join(SIGNAL_TITLES[name] for name in SIGNAL_IDS)))

    def test_flagged_purpose_checks_are_named_by_their_titles(self):
        _, result = run(make_sections(issue_purpose=purpose(*checks(
            refinancing_pattern="flagged", vague_purpose="flagged",
            growth_not_seen="cannot_verify"))))
        self.assertEqual(factor(result, "issue_purpose")["reason"],
                         "2 issue-purpose check(s) flagged: Refinancing pattern, Share with no "
                         "specific use; 1 could not be verified.")
        _, result = run(make_sections(issue_purpose=purpose(*checks(
            **{name: "flagged" for name in CHECK_IDS}))))
        for name in CHECK_IDS:
            self.assertIn(CHECK_TITLES[name], factor(result, "issue_purpose")["reason"])

    def test_coverage_reasons_say_not_checked_and_not_found_in_plain_words(self):
        made = make_sections(issue_purpose=purpose(*checks(**{
            name: "cannot_verify" for name in CHECK_IDS}), stated="not_checked"))
        coverage, _ = run(made)
        reasons = {one["id"]: one["reason"] for one in coverage["sections"]}
        self.assertEqual(reasons["defaults"],
                         "Default history: not found; payment status: not checked.")
        self.assertEqual(reasons["news"], "News: not checked.")
        self.assertEqual(reasons["issue_purpose"], "Stated purpose: not checked; 0 check(s) "
                         "judged.")

    def test_no_reason_holds_a_raw_id_or_state_word(self):
        made = make_sections(trust_signals=signals(*SIGNAL_IDS), issue_purpose=purpose(*checks(
            **{name: "flagged" for name in CHECK_IDS})))
        coverage, result = run(made)
        texts = [one["reason"] for one in coverage["sections"]]
        texts += [line["reason"] for line in result["breakdown"]]
        for text in texts:
            with self.subTest(text):
                self.assertEqual(self.SNAKE.findall(text), [])

    def test_a_check_id_its_module_does_not_name_is_shown_as_plain_words(self):
        made = make_sections(trust_signals=[dict(one, id="new_signal") if one["id"] == "rating_gap"
                                            else one for one in signals("rating_gap")])
        self.assertEqual(factor(run(made)[1], "trust_signals")["reason"],
                         "1 Trust signal(s) fired: new signal.")
