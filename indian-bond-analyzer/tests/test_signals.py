"""Trust signals: the eight rules, computed from the rating history and the default history
(synthetic test data throughout; every quote starts with SYNTHETIC)."""

import copy
import datetime
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import compare, defaults, facts, screen, signals  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 17)
date = datetime.date
IDS = ["rating_gap", "agency_switch", "unaccepted_rating", "withdrawn_rating", "slow_mover",
       "issuer_not_cooperating", "sharp_drop", "high_rating_before_default"]
NCD = "Non-convertible debentures"
URLS = {"crisil": "https://www.crisilratings.com/en/rationale/{}.html",
        "icra": "https://www.icra.in/Rationale/{}",
        "care": "https://www.careratings.com/pr/{}",
        "indiaratings": "https://www.indiaratings.co.in/pr/{}",
        "acuite": "https://connect.acuite.in/pr/{}",
        "infomerics": "https://www.infomerics.com/pr/{}.pdf"}


def stated(agency, name, value, date):
    """A stated field. The page is a different one for each action date."""
    url = URLS[agency].format(date)
    if agency in ("acuite", "infomerics"):
        return {"value": value, "source_url": url, "fetched_at": "2026-12-15", "status": "ok"}
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": "SYNTHETIC: {} {}".format(name, value)}


def act(agency, date, rating=None, action=None, instrument=NCD):
    """One entry of a rating history."""
    fields = {"rating_date": stated(agency, "rating_date", date, date)}
    if rating is not None:
        fields["rating"] = stated(agency, "rating", rating, date)
    if action is not None:
        fields["action"] = stated(agency, "action", action, date)
    if instrument is not None:
        fields["instrument"] = stated(agency, "instrument", instrument, date)
    return {"fields": fields, "change": None}


def current_of(history):
    """The Ratings the pipeline would hold: the newest action that has a Rating, unless the
    agency's latest action is a withdrawal."""
    current = {}
    for agency, entries in history.items():
        latest = entries[-1]["fields"]
        if (latest.get("action") or {}).get("value", "").lower() == "withdrawn":
            continue
        rated = [e["fields"] for e in entries if "rating" in e["fields"]]
        if rated:
            current[agency] = dict(rated[-1])
    return current


def maturity(value="2031-03-31"):
    return {"maturity": {"value": value, "source_url": "https://www.indiabondinfo.nsdl.com/b",
                         "fetched_at": "2026-11-30", "status": "agent_found",
                         "quote": "SYNTHETIC: maturity " + value}}


def no_defaults():
    check = {"value": None, "source_url": "https://www.bseindia.com/x",
             "fetched_at": "2026-12-15", "status": "not_found"}
    return {"history": {"state": "not_found", "check": check, "rows": []},
            "payment_status": {"state": "not_found", "check": check, "rows": []}}


def signals_for(history, fields=None, defaults=None, given=None, thresholds=None,
                run_day=RUN_DAY):
    """{signal id: signal} for a rating history (the Ratings are taken from it)."""
    current = current_of(history)
    found, _ = signals.collect(
        current, history, compare.compare(current), defaults or no_defaults(),
        maturity() if fields is None else fields, given, run_day, thresholds=thresholds)
    return {signal["id"]: signal for signal in found}


class ShapeTest(unittest.TestCase):
    def test_there_are_always_eight_signals_in_a_fixed_order(self):
        found, _ = signals.collect({}, {}, compare.compare({}), no_defaults(), {}, None, RUN_DAY)
        self.assertEqual([s["id"] for s in found], IDS)
        for signal in found:
            self.assertEqual(set(signal), {"id", "state", "fact", "why", "evidence", "reason"})
            self.assertIn(signal["state"], ("fired", "not_fired", "not_checked"))
            self.assertTrue(signal["why"])

    def test_with_no_rating_history_the_history_rules_are_not_checked_with_a_reason(self):
        found = signals_for({})
        for name in ("rating_gap", "agency_switch", "slow_mover", "issuer_not_cooperating",
                     "sharp_drop", "withdrawn_rating"):
            self.assertEqual(found[name]["state"], "not_checked", name)
            self.assertTrue(found[name]["reason"], name)


class ContractTest(unittest.TestCase):
    def test_the_eight_signals_are_listed_in_this_order(self):
        self.assertEqual(list(signals.IDS), IDS)

    def test_what_the_rules_make_is_a_valid_bundle_section(self):
        for name, case in firing_cases().items():
            signals.validate(list(signals_of(case).values()))


class RatingGapTest(unittest.TestCase):
    def test_two_agencies_two_notches_apart_on_the_same_instrument_fire(self):
        found = signals_for({"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                             "icra": [act("icra", "2026-07-01", "[ICRA]A")]})["rating_gap"]
        self.assertEqual(found["state"], "fired")
        self.assertIn("CRISIL", found["fact"])
        self.assertIn("ICRA", found["fact"])
        self.assertIn("CRISIL AA-", found["fact"])
        self.assertIn("[ICRA]A", found["fact"])
        self.assertIn("2 notches", found["fact"])
        self.assertEqual({e["source_url"] for e in found["evidence"]},
                         {"https://www.crisilratings.com/en/rationale/2026-06-01.html",
                          "https://www.icra.in/Rationale/2026-07-01"})
        self.assertIsNone(found["reason"])

    def test_one_notch_apart_does_not_fire(self):
        found = signals_for({"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                             "icra": [act("icra", "2026-07-01", "[ICRA]A+")]})["rating_gap"]
        self.assertEqual(found["state"], "not_fired")

    def test_one_agency_only_is_not_checked(self):
        found = signals_for({"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")]})["rating_gap"]
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("two", found["reason"])

    def test_ratings_of_different_instruments_are_not_compared(self):
        found = signals_for({
            "crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
            "icra": [act("icra", "2026-07-01", "[ICRA]BBB", instrument="Commercial paper")]
        })["rating_gap"]
        self.assertEqual(found["state"], "not_checked")

    def test_a_pair_with_no_evidence_link_cannot_fire(self):
        history = {"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                   "icra": [act("icra", "2026-07-01", "[ICRA]A")]}
        current = current_of(history)
        for fields in current.values():
            for field in fields.values():
                field["source_url"] = None
        found, _ = signals.collect(current, history, compare.compare(current), no_defaults(),
                                   maturity(), None, RUN_DAY)
        self.assertEqual(found[0]["state"], "not_checked")
        self.assertEqual(found[0]["evidence"], [])


class AgencySwitchTest(unittest.TestCase):
    def history(self, new_rating="[ICRA]AA", new_date="2026-04-15", new_action="assigned"):
        return {"crisil": [act("crisil", "2025-01-10", "CRISIL A+", "assigned"),
                           act("crisil", "2026-03-01", action="Withdrawn")],
                "icra": [act("icra", new_date, new_rating, new_action)]}

    def test_a_higher_rating_from_another_agency_soon_after_a_withdrawal_fires(self):
        found = signals_for(self.history())["agency_switch"]
        self.assertEqual(found["state"], "fired")
        for text in ("CRISIL", "2026-03-01", "CRISIL A+", "ICRA", "2026-04-15", "[ICRA]AA"):
            self.assertIn(text, found["fact"])
        self.assertGreaterEqual(len(found["evidence"]), 2)

    def test_a_new_rating_that_is_not_higher_does_not_fire(self):
        self.assertEqual(signals_for(self.history("[ICRA]A+"))["agency_switch"]["state"],
                         "not_fired")

    def test_the_switch_window_is_ninety_days_after_the_withdrawal_and_never_before(self):
        self.assertEqual(signals_for(self.history(new_date="2026-05-30"))
                         ["agency_switch"]["state"], "fired")      # day 90
        self.assertEqual(signals_for(self.history(new_date="2026-05-31"))
                         ["agency_switch"]["state"], "not_fired")  # day 91
        before = signals_for(self.history(new_date="2026-02-20"))["agency_switch"]
        self.assertEqual(before["state"], "not_fired")             # 9 days before
        fired = signals_for(self.history())["agency_switch"]["fact"]
        self.assertNotIn("before", fired)

    def test_a_new_rating_long_after_the_withdrawal_does_not_fire(self):
        self.assertEqual(signals_for(self.history(new_date="2026-06-15"))
                         ["agency_switch"]["state"], "not_fired")

    def test_no_withdrawal_means_nothing_to_switch_from(self):
        found = signals_for({"crisil": [act("crisil", "2025-01-10", "CRISIL A+", "assigned")],
                             "icra": [act("icra", "2026-04-15", "[ICRA]AA", "assigned")]})
        self.assertEqual(found["agency_switch"]["state"], "not_fired")

    def test_a_withdrawal_with_no_other_agency_history_cannot_be_judged(self):
        found = signals_for({"crisil": self.history()["crisil"]})["agency_switch"]
        self.assertEqual(found["state"], "not_checked")

    def test_a_table_row_with_no_action_word_is_not_taken_as_the_first_rating(self):
        # Review of the F2 change: a rating history table may list only recent years, so its
        # earliest row is not known to be the agency's first Rating. Only "assigned" says so.
        history = self.history(new_action=None)
        self.assertNotIn("action", history["icra"][0]["fields"])
        self.assertEqual(signals_for(history)["agency_switch"]["state"], "not_fired")

    def test_a_later_action_of_the_new_agency_is_not_its_first(self):
        history = self.history(new_action="reaffirmed")
        self.assertEqual(signals_for(history)["agency_switch"]["state"], "not_fired")


class SameDayTest(unittest.TestCase):
    def test_issuer_not_cooperating_counts_after_a_plain_action_of_the_same_day(self):
        plain = act("icra", "2026-02-01", "[ICRA]BB", "downgraded")
        inc = act("icra", "2026-02-01", "[ICRA]BB", "Issuer Not Cooperating")
        for entries in ([plain, inc], [inc, plain]):
            found = signals_for({"icra": entries})["issuer_not_cooperating"]
            self.assertEqual(found["state"], "fired")
        later = act("icra", "2026-02-02", "[ICRA]BB", "reaffirmed")
        self.assertEqual(signals_for({"icra": [inc, later]})["issuer_not_cooperating"]["state"],
                         "not_fired")

    def test_two_plain_actions_of_one_day_give_the_same_result_in_either_order(self):
        up = act("crisil", "2026-03-01", "CRISIL AA", "upgraded")
        down = act("crisil", "2026-03-01", "CRISIL A", "downgraded")
        other = act("icra", "2025-07-01", "[ICRA]AAA", "assigned")
        first = signals_for({"crisil": [up, down], "icra": [other]})
        second = signals_for({"crisil": [down, up], "icra": [other]})
        # (the current Rating of the test harness is its last entry, so rating_gap is left out)
        for name in IDS[1:]:
            self.assertEqual(first[name], second[name], name)


class AgencySwitchUnknownInstrumentTest(unittest.TestCase):
    def test_a_withdrawal_whose_last_rating_has_no_instrument_is_not_checked(self):
        history = {"crisil": [act("crisil", "2025-01-10", "CRISIL A+", "assigned",
                                  instrument=None),
                              act("crisil", "2026-03-01", action="Withdrawn")],
                   "icra": [act("icra", "2026-04-15", "[ICRA]AA", "assigned")]}
        found = signals_for(history)["agency_switch"]
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("instrument", found["reason"])


class WithdrawnRatingTest(unittest.TestCase):
    def history(self, later=None):
        entries = [act("crisil", "2025-01-10", "CRISIL A+", "assigned"),
                   act("crisil", "2026-03-01", action="Withdrawn")]
        return {"crisil": entries + ([later] if later else [])}

    def test_a_withdrawn_rating_while_the_bond_is_outstanding_fires(self):
        found = signals_for(self.history())["withdrawn_rating"]
        self.assertEqual(found["state"], "fired")
        self.assertIn("CRISIL", found["fact"])
        self.assertIn("2026-03-01", found["fact"])
        self.assertIn("2031-03-31", found["fact"])
        urls = {e["source_url"] for e in found["evidence"]}
        self.assertIn("https://www.indiabondinfo.nsdl.com/b", urls)  # the maturity
        self.assertIn("https://www.crisilratings.com/en/rationale/2026-03-01.html", urls)

    def test_a_bond_that_has_matured_does_not_fire(self):
        found = signals_for(self.history(), fields=maturity("2026-06-30"))
        self.assertEqual(found["withdrawn_rating"]["state"], "not_fired")

    def test_a_later_rating_after_the_withdrawal_does_not_fire(self):
        later = act("crisil", "2026-05-01", "CRISIL A", "assigned")
        self.assertEqual(signals_for(self.history(later))["withdrawn_rating"]["state"],
                         "not_fired")

    def test_a_withdrawn_commercial_paper_rating_is_not_a_withdrawal_for_a_rated_debenture(self):
        history = {"crisil": [act("crisil", "2026-01-10", "CRISIL AA", "reaffirmed"),
                              act("crisil", "2025-06-01", "CRISIL A1+", "assigned",
                                  instrument="Commercial paper"),
                              act("crisil", "2026-03-01", action="Withdrawn",
                                  instrument="Commercial paper")]}
        self.assertEqual(signals_for(history)["withdrawn_rating"]["state"], "not_fired")

    def test_a_withdrawal_with_no_stated_instrument_fires_and_says_so(self):
        history = {"crisil": [act("crisil", "2025-01-10", "CRISIL A+", "assigned"),
                              act("crisil", "2026-03-01", action="Withdrawn", instrument=None)]}
        found = signals_for(history)["withdrawn_rating"]
        self.assertEqual(found["state"], "fired")
        self.assertIn("instrument is not stated", found["fact"])

    def test_a_withdrawal_and_a_rating_on_the_same_day_gives_one_answer_in_either_order(self):
        rated = act("crisil", "2026-03-01", "CRISIL A", "reaffirmed")
        ended = act("crisil", "2026-03-01", action="Withdrawn")
        for entries in ([rated, ended], [ended, rated]):
            found = signals_for({"crisil": entries})["withdrawn_rating"]
            self.assertEqual(found["state"], "fired")

    def test_a_maturity_that_is_not_stated_is_not_checked(self):
        found = signals_for(self.history(), fields={})["withdrawn_rating"]
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("maturity", found["reason"])

    def test_a_perpetual_bond_has_no_end_so_it_is_outstanding(self):
        found = signals_for(self.history(), fields=maturity("perpetual"))["withdrawn_rating"]
        self.assertEqual(found["state"], "fired")


class IssuerNotCooperatingTest(unittest.TestCase):
    def test_a_latest_action_of_issuer_not_cooperating_fires(self):
        history = {"icra": [act("icra", "2025-02-01", "[ICRA]BB", "assigned"),
                            act("icra", "2026-02-01", "[ICRA]BB", "Issuer Not Cooperating")]}
        found = signals_for(history)["issuer_not_cooperating"]
        self.assertEqual(found["state"], "fired")
        for text in ("ICRA", "2026-02-01", "Issuer Not Cooperating"):
            self.assertIn(text, found["fact"])
        self.assertTrue(found["evidence"])

    def test_an_older_issuer_not_cooperating_action_followed_by_a_later_one_does_not_fire(self):
        history = {"icra": [act("icra", "2025-02-01", "[ICRA]BB", "Issuer Not Cooperating"),
                            act("icra", "2026-02-01", "[ICRA]BB+", "upgraded")]}
        self.assertEqual(signals_for(history)["issuer_not_cooperating"]["state"], "not_fired")

    def test_a_current_rating_text_that_carries_it_fires_without_any_history(self):
        fields = {"rating": stated("care", "rating", "CARE BB; ISSUER NOT COOPERATING", "2026-01-05"),
                  "as_published": stated("care", "as_published",
                                         "CARE BB; Issuer Not Cooperating", "2026-01-05"),
                  "rating_date": stated("care", "rating_date", "2026-01-05", "2026-01-05")}
        found, _ = signals.collect({"care": fields}, {}, compare.compare({"care": fields}),
                                   no_defaults(), maturity(), None, RUN_DAY)
        self.assertEqual(found[5]["state"], "fired")
        self.assertIn("CARE Ratings", found[5]["fact"])

    def test_no_history_and_no_ratings_is_not_checked(self):
        self.assertEqual(signals_for({})["issuer_not_cooperating"]["state"], "not_checked")


class SlowMoverTest(unittest.TestCase):
    def history(self, b_entries=None, down_on="2026-01-10"):
        return {"crisil": [act("crisil", "2025-06-01", "CRISIL AA", "assigned"),
                           act("crisil", down_on, "CRISIL A", "downgraded")],
                "icra": b_entries or [act("icra", "2025-07-01", "[ICRA]AA", "assigned")]}

    def test_another_agency_still_higher_after_the_wait_fires(self):
        found = signals_for(self.history())["slow_mover"]
        self.assertEqual(found["state"], "fired")
        for text in ("CRISIL", "CRISIL A", "2026-01-10", "ICRA", "[ICRA]AA", "90 days"):
            self.assertIn(text, found["fact"])
        self.assertGreaterEqual(len(found["evidence"]), 2)

    def test_the_other_agency_lowering_its_rating_in_time_does_not_fire(self):
        b = [act("icra", "2025-07-01", "[ICRA]AA", "assigned"),
             act("icra", "2026-03-01", "[ICRA]A", "downgraded")]
        self.assertEqual(signals_for(self.history(b))["slow_mover"]["state"], "not_fired")

    def test_the_other_agency_lowering_inside_the_wait_but_still_higher_fires(self):
        b = [act("icra", "2025-07-01", "[ICRA]AA", "assigned"),
             act("icra", "2026-02-01", "[ICRA]AA-", "downgraded")]
        self.assertEqual(signals_for(self.history(b))["slow_mover"]["state"], "fired")

    def test_the_other_agency_must_have_been_at_or_above_the_first_ones_old_rating(self):
        b = [act("icra", "2025-07-01", "[ICRA]A+", "assigned")]  # below AA before the downgrade
        self.assertEqual(signals_for(self.history(b))["slow_mover"]["state"], "not_fired")

    def test_a_downgrade_is_judged_once_the_wait_is_over_not_a_day_before(self):
        for day, state in ((date(2026, 4, 9), "not_checked"), (date(2026, 4, 10), "fired"),
                           (date(2026, 4, 11), "fired")):  # 89, 90 and 91 days after 2026-01-10
            self.assertEqual(signals_for(self.history(), run_day=day)["slow_mover"]["state"],
                             state, day)

    def test_the_other_agency_not_higher_does_not_fire(self):
        b = [act("icra", "2025-07-01", "[ICRA]A", "assigned")]
        self.assertEqual(signals_for(self.history(b))["slow_mover"]["state"], "not_fired")

    def test_a_downgrade_less_than_the_wait_ago_is_not_checked_yet_and_says_so(self):
        found = signals_for(self.history(down_on="2026-10-01"))["slow_mover"]
        self.assertEqual(found["state"], "not_checked")
        self.assertEqual(found["reason"], "the 90-day wait is not over yet")

    def test_a_recent_downgrade_that_the_other_agency_followed_is_not_fired(self):
        b = [act("icra", "2025-07-01", "[ICRA]AA", "assigned"),
             act("icra", "2026-10-15", "[ICRA]A", "downgraded")]
        self.assertEqual(signals_for(self.history(b, down_on="2026-10-01"))["slow_mover"]
                         ["state"], "not_fired")

    def test_another_instrument_is_not_the_same_instrument(self):
        b = [act("icra", "2025-07-01", "[ICRA]AA", "assigned", instrument="Commercial paper")]
        self.assertEqual(signals_for(self.history(b))["slow_mover"]["state"], "not_fired")

    def test_one_agency_only_is_not_checked(self):
        found = signals_for({"crisil": self.history()["crisil"]})["slow_mover"]
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("two", found["reason"])


class SharpDropTest(unittest.TestCase):
    def steps(self, *rows, agency="crisil"):
        return {agency: [act(agency, day, rating, instrument=instrument)
                         for day, rating, instrument in rows]}

    def test_several_steps_adding_up_to_the_limit_within_a_year_fire(self):
        found = signals_for(self.steps(("2025-12-01", "CRISIL AA-", NCD),
                                       ("2026-04-01", "CRISIL A+", NCD),
                                       ("2026-09-01", "CRISIL A-", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "fired")
        for text in ("CRISIL", "CRISIL AA-", "2025-12-01", "CRISIL A-", "2026-09-01",
                     "3 notches"):
            self.assertIn(text, found["fact"])
        self.assertEqual(len(found["evidence"]), 2)  # one link for each page

    def test_the_same_fall_spread_over_more_than_a_year_does_not_fire(self):
        found = signals_for(self.steps(("2024-01-01", "CRISIL AA-", NCD),
                                       ("2025-06-01", "CRISIL A+", NCD),
                                       ("2026-09-01", "CRISIL A-", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "not_fired")

    def test_one_day_past_twelve_months_does_not_fire(self):
        found = signals_for(self.steps(("2025-09-01", "CRISIL AA-", NCD),
                                       ("2026-09-02", "CRISIL A-", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "not_fired")
        found = signals_for(self.steps(("2025-09-01", "CRISIL AA-", NCD),
                                       ("2026-09-01", "CRISIL A-", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "fired")

    def test_two_actions_on_one_day_are_not_a_fall_in_either_order(self):
        rows = [("2026-03-01", "CRISIL AA-", NCD), ("2026-03-01", "CRISIL A-", NCD)]
        for order in (rows, list(reversed(rows))):
            self.assertEqual(signals_for(self.steps(*order))["sharp_drop"]["state"],
                             "not_fired")

    def test_a_fall_to_a_plain_d_is_read_on_the_scale_of_the_agencys_other_ratings(self):
        found = signals_for(self.steps(("2026-01-01", "CRISIL AAA", NCD),
                                       ("2026-06-01", "CRISIL D", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "fired")
        self.assertIn("CRISIL D", found["fact"])

    def test_a_rating_carrying_issuer_not_cooperating_is_still_read(self):
        found = signals_for(self.steps(
            ("2026-01-01", "CRISIL AAA", NCD),
            ("2026-06-01", "CRISIL BB+ (Issuer Not Cooperating)", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "fired")

    def test_issuer_not_cooperating_is_cut_off_without_losing_a_minus_of_the_symbol(self):
        cases = (("crisil", "CRISIL AAA", "CRISIL AA-/Issuer Not Cooperating", 3),
                 ("crisil", "CRISIL A", "CRISIL BBB- Issuer Not Cooperating", 4),
                 ("icra", "[ICRA]A", "[ICRA]BB-(Issuer Not Cooperating)", 7),
                 ("crisil", "CRISIL AAA", "CRISIL AA-; Issuer Not Cooperating", 3),
                 ("crisil", "CRISIL AAA", "CRISIL BB+ (Issuer Not Cooperating)", 10),
                 ("crisil", "CRISIL AAA", "CRISIL BB+ - Issuer Not Cooperating*", 10))
        for agency, before, after, notches in cases:
            with self.subTest(after=after):
                found = signals_for(self.steps(("2026-01-01", before, NCD),
                                               ("2026-06-01", after, NCD),
                                               agency=agency))["sharp_drop"]
                self.assertEqual(found["state"], "fired")
                self.assertIn("fell {} notches".format(notches), found["fact"])

    def test_a_plain_d_with_nothing_to_tell_its_scale_is_not_guessed(self):
        found = signals_for(self.steps(("2026-06-01", "CRISIL D", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "not_checked")

    def test_a_dated_rating_the_tool_cannot_read_makes_the_rules_not_checked(self):
        history = {"crisil": [act("crisil", "2026-01-01", "CRISIL AAA"),
                              act("crisil", "2026-06-01", "CRISIL XYZ")],
                   "icra": [act("icra", "2026-02-01", "[ICRA]AA"),
                            act("icra", "2026-03-01", "[ICRA]AA")]}
        found = signals_for(history, defaults=defaults_with(event_row("2026-12-01", "default")))
        for name in ("sharp_drop", "slow_mover", "high_rating_before_default"):
            self.assertEqual(found[name]["state"], "not_checked", name)
            self.assertIn("a Rating symbol is not one this tool recognises",
                          found[name]["reason"], name)
        withdrawn = {"crisil": [act("crisil", "2026-01-01", "CRISIL XYZ"),
                                act("crisil", "2026-03-01", action="Withdrawn")],
                     "icra": [act("icra", "2026-04-01", "[ICRA]AA", "assigned")]}
        self.assertEqual(signals_for(withdrawn)["agency_switch"]["state"], "not_checked")

    def test_a_smaller_fall_does_not_fire(self):
        found = signals_for(self.steps(("2026-01-01", "CRISIL AA-", NCD),
                                       ("2026-06-01", "CRISIL A", NCD)))["sharp_drop"]
        self.assertEqual(found["state"], "not_fired")

    def test_ratings_of_different_instruments_are_not_added_together(self):
        found = signals_for(self.steps(("2026-01-01", "CRISIL AA-", NCD),
                                       ("2026-06-01", "CRISIL A-", "Commercial paper")))
        self.assertEqual(found["sharp_drop"]["state"], "not_fired")

    def test_no_history_is_not_checked(self):
        self.assertEqual(signals_for({})["sharp_drop"]["state"], "not_checked")


def event_row(day, kind, url="https://www.reuters.com/synthetic/x"):
    def field(value):
        return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
                "status": "agent_found", "quote": "SYNTHETIC: " + str(value)}
    return {"event_date": field(day), "kind": field(kind), "description": field("SYNTHETIC")}


def defaults_with(*rows):
    section = no_defaults()
    section["history"] = {"state": "found", "check": None, "rows": list(rows)}
    return section


class QuotedSourceTest(unittest.TestCase):
    def test_a_quote_of_a_source_stays_in_the_evidence_and_never_in_the_fact_or_why(self):
        said = "SEBI alleges fraud by the promoter"
        row = event_row("2026-05-10", "default")
        for name in ("event_date", "kind", "description"):
            row[name] = dict(row[name], quote=said)
        found = signals_for({"crisil": [act("crisil", "2026-01-15", "CRISIL AA-", "assigned")]},
                            defaults=defaults_with(row))["high_rating_before_default"]
        self.assertEqual(found["state"], "fired")
        self.assertIn(said, [e.get("quote") for e in found["evidence"]])
        self.assertTrue(all(e["source_url"] for e in found["evidence"]))
        self.assertNotIn("fraud", found["fact"] + found["why"])
        self.assertNotIn(said, found["fact"])


class HighRatingBeforeDefaultTest(unittest.TestCase):
    def check(self, history, *rows, **kwargs):
        return signals_for(history, defaults=defaults_with(*rows), **kwargs)[
            "high_rating_before_default"]

    def test_an_investment_grade_rating_within_six_months_before_a_default_fires(self):
        found = self.check({"crisil": [act("crisil", "2026-01-15", "CRISIL AA-", "reaffirmed")]},
                           event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "fired")
        for text in ("CRISIL", "CRISIL AA-", "2026-01-15", "115 days", "2026-05-10", "default"):
            self.assertIn(text, found["fact"])
        urls = {e["source_url"] for e in found["evidence"]}
        self.assertIn("https://www.reuters.com/synthetic/x", urls)
        self.assertIn("https://www.crisilratings.com/en/rationale/2026-01-15.html", urls)

    def test_a_payment_delay_counts_too(self):
        found = self.check({"icra": [act("icra", "2026-01-15", "[ICRA]BBB-", "assigned")]},
                           event_row("2026-05-10", "payment_delay"))
        self.assertEqual(found["state"], "fired")
        self.assertIn("payment delay", found["fact"])

    def test_the_six_month_window_includes_its_edge_day_and_not_the_day_before(self):
        edge = self.check({"crisil": [act("crisil", "2025-11-10", "CRISIL AA-", "assigned")]},
                          event_row("2026-05-10", "default"))
        past = self.check({"crisil": [act("crisil", "2025-11-09", "CRISIL AA-", "assigned")]},
                          event_row("2026-05-10", "default"))
        self.assertEqual((edge["state"], past["state"]), ("fired", "not_fired"))

    def test_a_rating_on_the_day_of_the_default_is_not_before_it(self):
        found = self.check({"crisil": [act("crisil", "2026-05-10", "CRISIL AA-", "assigned")]},
                           event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "not_fired")

    def test_a_rating_older_than_six_months_does_not_fire(self):
        found = self.check({"crisil": [act("crisil", "2025-10-01", "CRISIL AA-", "assigned")]},
                           event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "not_fired")

    def test_a_rating_below_investment_grade_does_not_fire(self):
        found = self.check({"crisil": [act("crisil", "2026-01-15", "CRISIL BB+", "assigned")]},
                           event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "not_fired")

    def test_a_short_term_rating_is_not_a_long_term_investment_grade_rating(self):
        found = self.check({"crisil": [act("crisil", "2026-01-15", "CRISIL A1+", "assigned",
                                           instrument="Commercial paper")]},
                           event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "not_fired")

    def test_an_agencys_own_rating_of_d_is_not_a_default_for_its_own_earlier_rating(self):
        history = {"crisil": [act("crisil", "2026-01-01", "CRISIL BBB", "assigned"),
                              act("crisil", "2026-03-01", "CRISIL D", "downgraded")]}
        own_d = event_row("2026-03-01", "rating_default",
                          url="https://www.crisilratings.com/en/rationale/2026-03-01.html")
        self.assertEqual(self.check(history, own_d)["state"], "not_fired")
        history["icra"] = [act("icra", "2026-01-10", "[ICRA]BBB+", "assigned")]
        found = self.check(history, own_d)
        self.assertEqual(found["state"], "fired")
        self.assertIn("ICRA", found["fact"])
        self.assertNotIn("CRISIL BBB", found["fact"])

    def test_the_event_is_named_with_the_default_kind_wording_the_report_uses(self):
        history = {"icra": [act("icra", "2026-01-10", "[ICRA]BBB+", "assigned")]}
        for kind in ("default", "payment_delay", "rating_default"):
            with self.subTest(kind):
                found = self.check(history, event_row("2026-03-01", kind,
                                   url="https://www.crisilratings.com/en/rationale/x.html"))
                self.assertEqual(found["state"], "fired")
                self.assertIn("before the {} ".format(defaults.KIND_NAMES[kind]), found["fact"])
        found = self.check(history, event_row("2026-03-01", "rating_default",
                           url="https://www.crisilratings.com/en/rationale/x.html"))
        self.assertIn("before the rating default (a Rating of D) published by CRISIL on "
                      "2026-03-01", found["fact"])

    def test_no_events_found_is_not_fired_and_unread_sources_are_not_checked(self):
        history = {"crisil": [act("crisil", "2026-01-15", "CRISIL AA-", "reaffirmed")]}
        self.assertEqual(signals_for(history)["high_rating_before_default"]["state"],
                         "not_fired")
        unread = no_defaults()
        unread["history"] = {"state": "not_checked", "check": {
            "value": None, "source_url": None, "fetched_at": None, "status": "not_checked"},
            "rows": []}
        found = signals_for(history, defaults=unread)["high_rating_before_default"]
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("default", found["reason"])

    def test_an_event_with_no_rating_history_is_not_checked(self):
        found = self.check({}, event_row("2026-05-10", "default"))
        self.assertEqual(found["state"], "not_checked")
        self.assertIn("Rating history", found["reason"])


def given_trust(**parts):
    return {"trust_signals": parts}


CRISIL_PAGE = "https://www.crisilratings.com/en/regulatory-disclosures/unaccepted.html"


def agent(value, url=CRISIL_PAGE):
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": "SYNTHETIC: " + str(value)}


def unaccepted(day="2025-08-12", who="crisil", text="SYNTHETIC: rating not accepted by the Issuer",
               url=CRISIL_PAGE):
    return {"rating_date": agent(day, url), "agency": agent(who, url),
            "description": agent(text, url)}


def marker(status, url=None):
    return {"value": None, "source_url": url, "fetched_at": "2026-12-15" if url else None,
            "status": status}


class UnacceptedRatingTest(unittest.TestCase):
    def check(self, given):
        return signals_for({}, given=given)["unaccepted_rating"]

    def test_rows_the_agent_found_fire_with_each_rows_own_link(self):
        found = self.check(given_trust(unaccepted=[unaccepted()]))
        self.assertEqual(found["state"], "fired")
        for text in ("CRISIL", "2025-08-12", "SYNTHETIC: rating not accepted by the Issuer"):
            self.assertIn(text, found["fact"])
        self.assertEqual([e["source_url"] for e in found["evidence"]], [CRISIL_PAGE])
        self.assertTrue(found["evidence"][0]["quote"].startswith("SYNTHETIC"))

    def test_no_trust_signals_in_the_facts_file_is_not_checked_and_the_agent_is_told_where(self):
        for given in (None, {}):
            found, notes = signals.collect({}, {}, compare.compare({}), no_defaults(), {}, given,
                                           RUN_DAY)
            signal = found[2]
            self.assertEqual(signal["state"], "not_checked")
            self.assertTrue(signal["reason"])
            self.assertEqual(len(notes), 1)
            for text in ("trust_signals", "CRISIL", "ICRA", "CARE", "Acuit", "India Ratings",
                         "Infomerics", "NonAcceptedRating"):
                self.assertIn(text, notes[0])

    def test_checked_and_none_listed_is_not_fired_for_the_four_agencies_only(self):
        found = self.check(given_trust(unaccepted_status=marker("not_found",
                                                                 "https://www.icra.in/x")))
        self.assertEqual(found["state"], "not_fired")
        self.assertIn("The agent reports checking www.icra.in", found["reason"])
        self.assertIn("not covered", found["reason"])
        self.assertNotIn("CRISIL", found["reason"])  # one page is not four lists

    def test_an_unreadable_source_is_not_checked(self):
        found = self.check(given_trust(unaccepted_status=marker("not_checked")))
        self.assertEqual(found["state"], "not_checked")

    def test_a_marker_next_to_rows_is_refused(self):
        with self.assertRaises(facts.FactsError) as caught:
            self.check(given_trust(unaccepted=[unaccepted()],
                                   unaccepted_status=marker("not_found", CRISIL_PAGE)))
        self.assertIn("unaccepted_status", str(caught.exception))

    def test_a_source_that_is_not_the_agencys_own_site_is_refused(self):
        with self.assertRaises(facts.FactsError) as caught:
            self.check(given_trust(unaccepted=[unaccepted(url="https://www.icra.in/x")]))
        self.assertIn("crisil", str(caught.exception))

    def test_words_that_accuse_or_advise_are_refused_in_the_description_and_the_quotes(self):
        for text in ("Issuer committed fraud; do not buy", "a scam", "safe to buy", "bribery",
                     "Sell now", "he was lying"):
            with self.assertRaises(facts.FactsError, msg=text) as caught:
                self.check(given_trust(unaccepted=[unaccepted(text=text)]))
            self.assertIn("description", str(caught.exception))
        quoted = unaccepted()
        quoted["rating_date"] = dict(quoted["rating_date"], quote="you should buy this now")
        with self.assertRaises(facts.FactsError) as caught:
            self.check(given_trust(unaccepted=[quoted]))
        self.assertIn("quote", str(caught.exception))
        # a source's own accusing words may be quoted: they show only in the evidence quote
        said = unaccepted()
        said["description"] = dict(said["description"], quote="SEBI alleges fraud by the promoter")
        found = self.check(given_trust(unaccepted=[said]))
        self.assertEqual(found["state"], "fired")
        self.assertEqual(found["evidence"][0]["quote"], "SEBI alleges fraud by the promoter")
        self.assertNotIn("fraud", found["fact"] + found["why"])
        # ordinary words that only contain those letters are fine
        self.check(given_trust(unaccepted=[unaccepted(text="Shareholders withheld consent")]))

    def test_a_row_with_no_source_link_is_refused(self):
        bad = unaccepted()
        bad["description"] = dict(bad["description"], source_url=None)
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(unaccepted=[bad]))

    def test_an_agency_with_no_public_page_is_refused(self):
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(unaccepted=[unaccepted(
                who="infomerics", url="https://www.infomerics.com/x")]))

    def test_a_row_that_is_not_agent_found_or_is_too_long_or_in_the_future_is_refused(self):
        bad = unaccepted()
        bad["description"] = dict(bad["description"], status="ok")
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(unaccepted=[bad]))
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(unaccepted=[unaccepted(text="x" * 201)]))
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(unaccepted=[unaccepted(day="2999-01-01")]))
        with self.assertRaises(facts.FactsError):
            self.check(given_trust(something_else=[]))


def firing_cases():
    """{signal id: kwargs for signals_for} in which that signal fires."""
    crisil = [act("crisil", "2025-06-01", "CRISIL AA", "assigned"),
              act("crisil", "2026-01-10", "CRISIL A", "downgraded")]
    return {
        "rating_gap": {"history": {"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                                   "icra": [act("icra", "2026-07-01", "[ICRA]A")]}},
        "agency_switch": {"history": AgencySwitchTest().history()},
        "unaccepted_rating": {"history": {}, "given": given_trust(unaccepted=[unaccepted()])},
        "withdrawn_rating": {"history": WithdrawnRatingTest().history()},
        "slow_mover": {"history": {"crisil": crisil,
                                   "icra": [act("icra", "2025-07-01", "[ICRA]AA", "assigned")]}},
        "issuer_not_cooperating": {"history": {"icra": [
            act("icra", "2026-02-01", "[ICRA]BB", "Issuer Not Cooperating")]}},
        "sharp_drop": {"history": {"crisil": [act("crisil", "2025-12-01", "CRISIL AA-"),
                                              act("crisil", "2026-09-01", "CRISIL A-")]}},
        "high_rating_before_default": {
            "history": {"crisil": [act("crisil", "2026-01-15", "CRISIL AA-", "reaffirmed")]},
            "defaults": defaults_with(event_row("2026-05-10", "default"))},
    }


def signals_of(case, **extra):
    case = dict(case)
    return signals_for(case.pop("history"), **dict(case, **extra))


class EveryRuleTest(unittest.TestCase):
    def test_each_rule_fires_in_its_own_case_with_fact_why_and_a_link(self):
        for name, case in firing_cases().items():
            signal = signals_of(case)[name]
            self.assertEqual(signal["state"], "fired", name)
            self.assertTrue(signal["fact"].strip(), name)
            self.assertTrue(signal["why"].strip(), name)
            self.assertTrue(signal["evidence"], name)
            for link in signal["evidence"]:
                self.assertTrue(link["source_url"].startswith("https://"), name)
                self.assertTrue(link["fetched_at"], name)

    def test_without_a_source_link_on_the_fields_behind_it_a_signal_cannot_fire(self):
        for name, case in firing_cases().items():
            if name == "unaccepted_rating":
                continue  # the facts-file check refuses a row with no source; tested above
            stripped = copy.deepcopy(case)

            def strip(node):
                if isinstance(node, dict):
                    if "source_url" in node:
                        node["source_url"] = None
                    for child in node.values():
                        strip(child)
                elif isinstance(node, list):
                    for child in node:
                        strip(child)
            strip(stripped)
            kwargs = {key: value for key, value in stripped.items() if key != "history"}
            if name == "withdrawn_rating":
                kwargs["fields"] = maturity()
                kwargs["fields"]["maturity"]["source_url"] = None
            signal = signals_for(stripped["history"], **kwargs)[name]
            self.assertEqual(signal["state"], "not_checked", name)
            self.assertEqual(signal["evidence"], [], name)
            self.assertEqual(signal["fact"], "", name)

    def test_a_not_fired_or_not_checked_signal_never_states_a_fact(self):
        for signal in signals_for({}).values():
            self.assertEqual(signal["fact"], "")

    def test_the_same_input_gives_the_same_output_and_is_not_changed(self):
        for name, case in firing_cases().items():
            before = copy.deepcopy(case)
            first, second = signals_of(case), signals_of(case)
            self.assertEqual(first, second)
            self.assertEqual(list(first), IDS)
            self.assertEqual(case, before, name)

    def test_the_agencys_order_in_the_input_does_not_change_the_output(self):
        history = {"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                   "icra": [act("icra", "2026-07-01", "[ICRA]A")]}
        flipped = dict(reversed(list(history.items())))
        self.assertEqual(signals_for(history), signals_for(flipped))


class ThresholdsTest(unittest.TestCase):
    def test_the_thresholds_are_in_one_dict_with_the_first_guesses(self):
        self.assertEqual(signals.THRESHOLDS, {
            "GAP_NOTCHES": 2, "SWITCH_DAYS": 90, "SLOW_DAYS": 90, "DROP_NOTCHES": 3,
            "DROP_MONTHS": 12, "DEFAULT_MONTHS": 6})

    def test_an_unknown_threshold_is_refused_and_the_defaults_are_not_changed(self):
        before = dict(signals.THRESHOLDS)
        with self.assertRaises(ValueError):
            signals_for({}, thresholds={"GAP_NOTCH": 3})
        with self.assertRaises(ValueError):
            signals_for({}, thresholds={"GAP_NOTCHES": 0})
        signals_for({}, thresholds={"GAP_NOTCHES": 5})
        self.assertEqual(signals.THRESHOLDS, before)

    def changed(self, name, **override):
        """The state of signal name in its firing case with the thresholds overridden."""
        return signals_of(firing_cases()[name], thresholds=override)[name]["state"]

    def test_each_threshold_changes_the_outcome_when_overridden(self):
        self.assertEqual(self.changed("rating_gap", GAP_NOTCHES=3), "not_fired")
        self.assertEqual(self.changed("agency_switch", SWITCH_DAYS=30), "not_fired")
        self.assertEqual(self.changed("slow_mover", SLOW_DAYS=400), "not_checked")
        self.assertEqual(self.changed("sharp_drop", DROP_NOTCHES=4), "not_fired")
        self.assertEqual(self.changed("sharp_drop", DROP_MONTHS=6), "not_fired")
        self.assertEqual(self.changed("high_rating_before_default", DEFAULT_MONTHS=3),
                         "not_fired")

    def test_a_looser_threshold_makes_a_quiet_case_fire(self):
        history = {"crisil": [act("crisil", "2026-06-01", "CRISIL AA-")],
                   "icra": [act("icra", "2026-07-01", "[ICRA]A+")]}
        self.assertEqual(signals_for(history)["rating_gap"]["state"], "not_fired")
        self.assertEqual(signals_for(history, thresholds={"GAP_NOTCHES": 1})["rating_gap"]
                         ["state"], "fired")


# The program's own list (also used to screen agent-supplied text), plus more for our own text.
BANNED = screen.ACCUSING_WORDS + (
    "hide", "hiding", "hid", "manipulate", "manipulated", "manipulation", "shady", "suspicious",
    "suspect", "blame", "corrupt", "deceive", "deceived", "wrongdoing", "guilty")
ADVICE = screen.ADVICE_PHRASES + (
    "buy", "sell", "hold", "invest", "recommend", "recommended", "should", "advise", "advice",
    "avoid", "safe")


class WordingTest(unittest.TestCase):
    def all_texts(self):
        texts = list(signals.WHY.values())
        cases = firing_cases()
        cases["withdrawn_rating_perpetual"] = dict(
            cases["withdrawn_rating"], fields=maturity("perpetual"))
        for case in cases.values():
            for signal in signals_of(case).values():
                texts += [signal["fact"], signal["why"], signal["reason"] or ""]
        for signal in signals_for({}).values():
            texts += [signal["fact"], signal["why"], signal["reason"] or ""]
        return texts

    def test_no_signal_text_accuses_anyone(self):
        pattern = re.compile(r"\b(?:{})\b".format("|".join(BANNED)), re.I)
        for text in self.all_texts():
            self.assertIsNone(pattern.search(text), text)

    def test_no_signal_text_gives_buy_sell_or_hold_advice(self):
        pattern = re.compile(r"\b(?:{})\b".format("|".join(ADVICE)), re.I)
        for text in self.all_texts():
            self.assertIsNone(pattern.search(text), text)

    def test_every_signal_has_one_fixed_why_line_of_one_sentence(self):
        for name in IDS:
            self.assertEqual(signals.WHY[name].count(". "), 0, name)
            self.assertTrue(signals.WHY[name].endswith("."), name)
        self.assertEqual(set(signals.WHY), set(IDS))
        for case_name, case in firing_cases().items():
            self.assertEqual(signals_of(case)[case_name]["why"], signals.WHY[case_name])


if __name__ == "__main__":
    unittest.main()
