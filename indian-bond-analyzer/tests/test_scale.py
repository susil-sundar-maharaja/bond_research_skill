"""The hidden notch scale: gaps and changes between symbols, never positions."""

import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

from analyze import scale  # noqa: E402

LONG = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-",
        "B+", "B", "B-", "CCC+", "CCC", "CCC-", "CC", "C", "D"]
SHORT = ["A1+", "A1", "A2+", "A2", "A3+", "A3", "A4+", "A4", "D"]


def gap(a, b, term="long"):
    return scale.notch_gap(scale.parse_symbol(a, term), scale.parse_symbol(b, term))


class ParseSymbolTest(unittest.TestCase):
    def test_every_long_term_symbol_is_one_notch_below_the_one_before(self):
        parsed = [scale.parse_symbol("CRISIL " + symbol, "long") for symbol in LONG]
        self.assertTrue(all(p is not None and p[0] == "long" for p in parsed), parsed)
        for before, after in zip(LONG, LONG[1:]):
            self.assertEqual(gap(before, after), 1, (before, after))

    def test_every_short_term_symbol_is_one_notch_below_the_one_before(self):
        for symbol in SHORT[:-1]:
            self.assertEqual(scale.parse_symbol("ICRA " + symbol)[0], "short", symbol)
        for before, after in zip(SHORT, SHORT[1:]):
            self.assertEqual(gap("ICRA " + before, "ICRA " + after, "short"), 1, (before, after))

    def test_agency_prefixes_brackets_spaces_and_case_are_accepted(self):
        for text in ("CRISIL AA+", "crisil aa+", "[ICRA]AA+", "[ICRA] AA+", "ICRA AA+", "CARE AA+",
                     "IND AA+", "ACUITE AA+", "ACUITE  AA+", "IVR AA+", "AA+", " Acuite AA+ "):
            with self.subTest(text=text):
                self.assertEqual(gap(text, "AAA"), 1)

    def test_provisional_and_a_trailing_qualifier_are_accepted(self):
        for text in ("Provisional CRISIL AA+", "CRISIL AA+ (CE)", "[ICRA]AA+(SO)",
                     "IND AA+ (Is)", "Provisional IND AA+(CE)"):
            with self.subTest(text=text):
                self.assertEqual(gap(text, "AAA"), 1)

    def test_a_plain_d_has_no_scale_unless_the_term_is_known(self):
        for text in ("D", "CRISIL D", "[ICRA]D", "Provisional IND D (CE)"):
            with self.subTest(text=text):
                self.assertIsNone(scale.parse_symbol(text))
                self.assertIsNone(scale.parse_symbol(text, None))
                self.assertEqual(scale.parse_symbol(text, "long")[0], "long")
                self.assertEqual(scale.parse_symbol(text, "short")[0], "short")
        self.assertTrue(scale.is_bare_d("CRISIL D"))
        self.assertFalse(scale.is_bare_d("CRISIL AA"))

    def test_the_gap_to_default_is_21_on_the_long_scale_and_8_on_the_short_scale(self):
        self.assertEqual(gap("AAA", "D"), 21)
        self.assertEqual(gap("A1+", "D", "short"), 8)

    def test_a_term_does_not_move_a_symbol_that_is_not_a_bare_d(self):
        self.assertEqual(scale.parse_symbol("AA+", "short")[0], "long")
        self.assertEqual(scale.parse_symbol("A1+", "long")[0], "short")

    def test_text_that_is_not_exactly_a_symbol_is_none(self):
        for text in ("Withdrawn", "", "garbage", "AA+ (RWN)", "AA++", "CRISIL", "CRISIL AA+ Stable",
                     "AAAA", "A5", "XYZ AA", "CRISIL AA+ | Stable", None, 5):
            with self.subTest(text=text):
                self.assertIsNone(scale.parse_symbol(text))


class NotchGapTest(unittest.TestCase):
    def test_a_plus_to_a_minus_is_two_notches(self):
        self.assertEqual(gap("AA+", "AA-"), 2)

    def test_the_gap_across_a_letter_boundary_is_one_notch(self):
        self.assertEqual(gap("A-", "BBB+"), 1)
        self.assertEqual(gap("AA-", "A+"), 1)

    def test_the_gap_is_the_same_both_ways_and_zero_for_equal_symbols(self):
        self.assertEqual(gap("BBB", "AA+"), 7)
        self.assertEqual(gap("AA+", "BBB"), 7)
        self.assertEqual(gap("BBB-", "IND BBB-"), 0)

    def test_short_and_long_symbols_have_no_gap(self):
        self.assertIsNone(gap("A1+", "AA+"))

    def test_an_unrecognised_symbol_has_no_gap(self):
        self.assertIsNone(scale.notch_gap(None, scale.parse_symbol("AA")))


if __name__ == "__main__":
    unittest.main()
