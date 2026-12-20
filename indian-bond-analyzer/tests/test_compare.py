"""Comparing the Ratings of different agencies: gaps, flagged instruments, conflicting reasons."""

import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

from analyze import compare, ratings  # noqa: E402

NCD = "Non-Convertible Debentures (NCD)"


def field(value, status="agent_found"):
    if status in ("agent_found", "ok"):
        out = {"value": value, "source_url": "https://www.icra.in/x", "fetched_at": "2026-12-01",
               "status": status}
        if status == "agent_found":
            out["quote"] = "SYNTHETIC: quote"
        return out
    return {"value": None, "source_url": None, "fetched_at": None, "status": status}


def agency(rating=None, date=None, instrument=NCD, strengths=None, weaknesses=None):
    fields = {name: field(None, "not_checked") for name in ratings.RATING_FIELDS}
    if rating:
        fields["rating"] = field(rating)
        fields["rating_date"] = field(date) if date else field(None, "not_checked")
        fields["instrument"] = field(instrument) if instrument else field(None, "not_checked")
    if strengths:
        fields["strengths"] = field(strengths)
    if weaknesses:
        fields["weaknesses"] = field(weaknesses)
    return fields


def pair_of(result):
    assert len(result["pairs"]) == 1, result
    return result["pairs"][0]


class PairComparisonTest(unittest.TestCase):
    def test_the_same_instrument_gets_a_notch_gap_a_date_gap_and_the_higher_agency(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA-", "2026-06-01"),
            "icra": agency("[ICRA]A+", "2026-06-11")})
        self.assertEqual(pair_of(result), {
            "agencies": ["crisil", "icra"], "compared": True, "not_compared_because": None,
            "higher": "crisil", "notch_gap": 1, "date_gap_days": 10})

    def test_the_higher_agency_is_the_one_with_the_better_rating_whatever_the_order(self):
        result = compare.compare({
            "crisil": agency("CRISIL BBB", "2026-06-01"),
            "icra": agency("[ICRA]AA", "2026-06-01")})
        pair = pair_of(result)
        self.assertEqual((pair["higher"], pair["notch_gap"], pair["date_gap_days"]),
                         ("icra", 6, 0))

    def test_equal_ratings_have_a_zero_gap_and_no_higher_agency(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01"), "care": agency("CARE AA", "2026-05-01")})
        pair = pair_of(result)
        self.assertEqual((pair["compared"], pair["higher"], pair["notch_gap"]),
                         (True, None, 0))

    def test_a_date_that_is_not_stated_leaves_only_the_date_gap_empty(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", None), "care": agency("CARE AA-", "2026-05-01")})
        pair = pair_of(result)
        self.assertEqual((pair["compared"], pair["notch_gap"], pair["date_gap_days"]),
                         (True, 1, None))

    def test_different_instruments_are_flagged_not_compared(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Secured Non-Convertible Debentures"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Unsecured Non-Convertible Debentures")})
        pair = pair_of(result)
        self.assertFalse(pair["compared"])
        self.assertIn("different instruments", pair["not_compared_because"])
        self.assertEqual((pair["higher"], pair["notch_gap"], pair["date_gap_days"]),
                         (None, None, None))

    def test_secured_and_the_same_instrument_with_an_extra_word_for_class_still_match(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Secured Redeemable NCD"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Secured Non Convertible Debentures")})
        self.assertTrue(pair_of(result)["compared"])

    def test_different_instrument_classes_are_not_compared(self):
        for other in ("Commercial Paper", "Long Term Bank Facilities", "Fixed Deposit"):
            with self.subTest(other=other):
                result = compare.compare({
                    "crisil": agency("CRISIL AA", "2026-06-01", NCD),
                    "icra": agency("[ICRA]AA", "2026-06-01", other)})
                self.assertFalse(pair_of(result)["compared"])

    def test_a_qualifier_on_one_side_only_is_a_different_instrument(self):
        for other in ("Subordinated NCD", "Tier II Bonds", "Perpetual Debentures",
                      "Market Linked Debentures", "Senior NCD", "Zero Coupon Bonds"):
            with self.subTest(other=other):
                result = compare.compare({
                    "crisil": agency("CRISIL AA", "2026-06-01", "NCD"),
                    "icra": agency("[ICRA]AA", "2026-06-01", other)})
                self.assertFalse(pair_of(result)["compared"])

    def test_an_unrecognised_or_missing_instrument_is_never_assumed_the_same(self):
        for text in ("Scheme of arrangement", None):
            with self.subTest(text=text):
                result = compare.compare({
                    "crisil": agency("CRISIL AA", "2026-06-01", NCD),
                    "icra": agency("[ICRA]AA", "2026-06-01", text)})
                pair = pair_of(result)
                self.assertFalse(pair["compared"])
                self.assertIn("instrument", pair["not_compared_because"])

    def test_two_unrecognised_instruments_are_not_compared_even_when_the_text_is_equal(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Scheme X"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Scheme X")})
        self.assertFalse(pair_of(result)["compared"])

    def test_a_short_term_and_a_long_term_rating_are_not_compared(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Commercial Paper"),
            "icra": agency("[ICRA]A1+", "2026-06-01", "Commercial Paper")})
        pair = pair_of(result)
        self.assertFalse(pair["compared"])
        self.assertIn("short-term", pair["not_compared_because"])

    def test_a_symbol_that_is_not_recognised_is_not_compared(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA (RWN)", "2026-06-01"),
            "icra": agency("[ICRA]AA", "2026-06-01")})
        pair = pair_of(result)
        self.assertFalse(pair["compared"])
        self.assertIn("symbol", pair["not_compared_because"])

    def test_agencies_with_no_stated_rating_are_left_out(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01"),
            "icra": agency(None), "care": agency(None)})
        self.assertEqual(result, {"pairs": [], "conflicts": []})

    def test_three_agencies_make_three_pairs(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01"), "icra": agency("[ICRA]AA", "2026-06-01"),
            "care": agency("CARE AA", "2026-06-01")})
        self.assertEqual([p["agencies"] for p in result["pairs"]],
                         [["crisil", "icra"], ["crisil", "care"], ["icra", "care"]])

    def test_the_comparison_never_contains_a_scale_position(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01"), "icra": agency("[ICRA]A+", "2026-06-01")})
        self.assertEqual(set(pair_of(result)), {
            "agencies", "compared", "not_compared_because", "higher", "notch_gap",
            "date_gap_days"})


class IssuerNotCooperatingTest(unittest.TestCase):
    def test_a_rating_with_the_issuer_not_cooperating_note_is_compared(self):
        for text in ("CRISIL BBB; Issuer Not Cooperating", "CRISIL BBB (Issuer Not Cooperating)*",
                     "CRISIL BBB/ISSUER NOT COOPERATING"):
            with self.subTest(text=text):
                pair = pair_of(compare.compare({"crisil": agency(text, "2026-06-01"),
                                                "icra": agency("[ICRA]A", "2026-06-11")}))
                self.assertEqual((pair["compared"], pair["notch_gap"], pair["higher"]),
                                 (True, 3, "icra"))

    def test_a_plain_d_with_the_note_is_still_a_plain_d(self):
        pair = pair_of(compare.compare({
            "crisil": agency("CRISIL D; Issuer Not Cooperating", "2026-06-01", "NCD"),
            "icra": agency("[ICRA]AA", "2026-06-01", "NCD")}))
        self.assertFalse(pair["compared"])
        self.assertIn("plain D", pair["not_compared_because"])


class BareDTest(unittest.TestCase):
    def test_a_plain_d_is_not_compared_unless_both_instruments_state_the_term(self):
        result = compare.compare({
            "crisil": agency("CRISIL D", "2026-06-01", "NCD"),
            "icra": agency("[ICRA]AA", "2026-06-01", "NCD")})
        pair = pair_of(result)
        self.assertFalse(pair["compared"])
        self.assertIn("D", pair["not_compared_because"])
        self.assertIsNone(pair["notch_gap"])

    def test_a_plain_d_against_aa_on_long_term_instruments_has_a_gap_of_19(self):
        result = compare.compare({
            "crisil": agency("CRISIL D", "2026-06-01", "Long Term Bank Facilities"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Long-term Bank Facilities")})
        pair = pair_of(result)
        self.assertEqual((pair["compared"], pair["notch_gap"], pair["higher"]), (True, 19, "icra"))

    def test_a_short_term_d_against_a_long_term_aa_never_has_a_gap(self):
        result = compare.compare({
            "crisil": agency("CRISIL D", "2026-06-01", "Short Term Bank Facilities"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Long Term Bank Facilities")})
        pair = pair_of(result)
        self.assertFalse(pair["compared"])
        self.assertIsNone(pair["notch_gap"])

    def test_a_term_on_one_side_only_makes_the_instruments_different(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Long Term Bank Facilities"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Bank Facilities")})
        self.assertFalse(pair_of(result)["compared"])


class ReasonsAboutOthersTest(unittest.TestCase):
    def test_items_about_a_group_period_or_basis_are_skipped(self):
        skipped = ("Parent liquidity is adequate", "Adequate liquidity in FY25",
                   "Adequate liquidity at March 2025", "Adequate liquidity in Q2",
                   "Adequate liquidity in H1", "Adequate liquidity over 12 months",
                   "Adequate standalone liquidity", "Adequate consolidated liquidity",
                   "Adequate liquidity of the promoter", "Adequate liquidity of subsidiary",
                   "Adequate group liquidity")
        for text in skipped:
            with self.subTest(text=text):
                result = compare.compare({
                    "crisil": agency("CRISIL AA", "2026-06-01", strengths=[text]),
                    "icra": agency("[ICRA]AA", "2026-06-01", weaknesses=["Stretched liquidity"])})
                self.assertEqual(result["conflicts"], [])


class ConflictTest(unittest.TestCase):
    def conflicts(self, a_items, b_items, a_section="strengths", b_section="weaknesses"):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", **{a_section: a_items}),
            "icra": agency("[ICRA]AA", "2026-06-01", **{b_section: b_items})})
        return result["conflicts"]

    def test_adequate_against_stretched_liquidity_is_a_conflict_between_two_agencies(self):
        found = self.conflicts(["Adequate liquidity position"], ["Stretched liquidity"])
        self.assertEqual(found, [{
            "topic": "liquidity", "agencies": ["crisil", "icra"],
            "texts": {"crisil": "Adequate liquidity position", "icra": "Stretched liquidity"}}])

    def test_the_section_is_not_used_for_the_polarity(self):
        found = self.conflicts(["Stretched liquidity"], ["Comfortable liquidity"],
                               "strengths", "strengths")
        self.assertEqual([c["topic"] for c in found], ["liquidity"])

    def test_the_same_polarity_is_not_a_conflict(self):
        self.assertEqual(self.conflicts(["Adequate liquidity"], ["Comfortable liquidity"]), [])

    def test_one_agency_saying_both_is_not_a_conflict(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", strengths=["Adequate liquidity"],
                             weaknesses=["Stretched liquidity"]),
            "icra": agency("[ICRA]AA", "2026-06-01")})
        self.assertEqual(result["conflicts"], [])

    def test_an_item_with_a_negation_is_skipped(self):
        self.assertEqual(self.conflicts(["Adequate liquidity"], ["Liquidity is not stretched"]), [])
        self.assertEqual(self.conflicts(["Adequate liquidity"], ["Lack of tight liquidity"]), [])

    def test_an_item_on_two_topics_is_skipped(self):
        self.assertEqual(self.conflicts(["Adequate liquidity"],
                                        ["Stretched liquidity and weak asset quality"]), [])

    def test_an_item_with_both_polarities_is_skipped(self):
        self.assertEqual(self.conflicts(["Adequate liquidity"],
                                        ["Stretched liquidity despite strong inflows"]), [])

    def test_different_topics_are_not_a_conflict(self):
        self.assertEqual(self.conflicts(["Adequate liquidity"], ["Weak asset quality"]), [])

    def test_inadequate_is_negative_not_positive(self):
        found = self.conflicts(["Adequate capital adequacy"], ["Inadequate capitalisation"])
        self.assertEqual([c["topic"] for c in found], ["capital adequacy"])

    def test_each_topic_keyword_family_is_recognised(self):
        cases = {"asset quality": "asset quality", "profitability": "profitability",
                 "gearing": "gearing", "debt coverage": "DSCR"}
        for topic, word in cases.items():
            with self.subTest(topic=topic):
                found = self.conflicts(["Strong " + word], ["Weak " + word])
                self.assertEqual([c["topic"] for c in found], [topic])

    def test_items_that_are_not_stated_are_ignored(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", strengths=["Adequate liquidity"]),
            "icra": dict(agency("[ICRA]AA", "2026-06-01"),
                         weaknesses=field(None, "not_found"))})
        self.assertEqual(result["conflicts"], [])


class WarningsTest(unittest.TestCase):
    def test_a_pair_not_compared_for_its_instruments_gets_one_neutral_warning(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Secured NCD"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Unsecured NCD")})
        warnings = compare.warnings(result)
        self.assertEqual(len(warnings), 1)
        self.assertIn("CRISIL", warnings[0])
        self.assertIn("ICRA", warnings[0])
        self.assertIn("not compared", warnings[0])

    def test_a_conflict_gets_one_warning_that_quotes_both_agencies(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", strengths=["Adequate liquidity"]),
            "icra": agency("[ICRA]AA", "2026-06-01", weaknesses=["Stretched liquidity"])})
        warnings = compare.warnings(result)
        self.assertEqual(len(warnings), 1)
        for text in ("CRISIL", "ICRA", "Adequate liquidity", "Stretched liquidity", "liquidity"):
            self.assertIn(text, warnings[0])

    def test_a_clean_comparison_has_no_warnings(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01"), "icra": agency("[ICRA]AA", "2026-06-01")})
        self.assertEqual(compare.warnings(result), [])

    def test_the_warnings_are_plain_text_for_the_bundle(self):
        result = compare.compare({
            "crisil": agency("CRISIL AA", "2026-06-01", "Secured NCD"),
            "icra": agency("[ICRA]AA", "2026-06-01", "Unsecured NCD")})
        self.assertTrue(all(isinstance(w, str) for w in compare.warnings(result)))


class CompareOutputIsValidTest(unittest.TestCase):
    """Whatever Ratings it is given, compare() gives a comparison that compare.validate accepts
    (the bundle contract is derived from the shape compare gives)."""
    SYMBOLS = ("ACUITE AA", "IVR AA-", "[ICRA]AA+ (Stable)", "CRISIL AA/Stable",
               "CRISIL AA-/Stable; Issuer Not Cooperating", "CARE D", "D", "[ICRA]D",
               "CRISIL A1+", "[ICRA]A1", "IND A1+", "ICRA BBB (INC)", "xyz weird",
               "Provisional CRISIL AA")
    DATES = ((None, None), ("2026-01-01", None), ("2026-01-01", "2025-05-05"),
             ("2026-01-01", "2026-01-01"))
    INSTRUMENTS = ((NCD, NCD), ("NCD", "Commercial paper"),
                   ("short term debt", "long term bank facilities"), (None, None))

    def test_every_generated_pair_of_ratings_gives_a_valid_comparison(self):
        import itertools
        tried = 0
        for a, b in itertools.permutations(self.SYMBOLS, 2):
            for (day_a, day_b), (kind_a, kind_b) in itertools.product(self.DATES,
                                                                       self.INSTRUMENTS):
                found = {"acuite": agency(a, day_a, kind_a,
                                          strengths=["Liquidity is adequate"]),
                         "icra": agency(b, day_b, kind_b, weaknesses=["Liquidity is stretched"])}
                tried += 1
                with self.subTest(a=a, b=b, dates=(day_a, day_b), kinds=(kind_a, kind_b)):
                    compare.validate(compare.compare(found), found)
        self.assertGreater(tried, 2000)


if __name__ == "__main__":
    unittest.main()
