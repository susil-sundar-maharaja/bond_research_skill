"""Reading a Rating (analyze/rating_reader.py): the one reader the rating history, the comparison,
the Trust signals and the default history share. Positions are checked only as Notch gaps from
the top of each scale (AAA, A1+), never as numbers of their own."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import rating_reader  # noqa: E402

LONG_NCD = "Long Term NCD"
NCD = "Non-Convertible Debentures"


def gap_from_top(text, instrument=None):
    """(term, notches below AAA or A1+) of a Rating, or None when it is not read."""
    reading = rating_reader.read(text, instrument)
    if reading is None:
        return None
    top = rating_reader.read("AAA" if reading.term == "long" else "A1+")
    return reading.term, rating_reader.notch_gap(reading, top)


class ReadTest(unittest.TestCase):
    CASES = (
        # symbols, with an agency, brackets, case, Provisional and a (CE) qualifier
        ("CRISIL AA+", None, ("long", 1)), ("[ICRA]BBB-", None, ("long", 9)),
        ("IND A-", None, ("long", 6)), ("CARE BB+ (CE)", None, ("long", 10)),
        ("Provisional CRISIL A", None, ("long", 5)), ("crisil aa", None, ("long", 2)),
        ("CCC+", None, ("long", 16)), ("CRISIL CCC", None, ("long", 17)),
        ("CRISIL CC", None, ("long", 19)), ("CRISIL C", None, ("long", 20)),
        # the Issuer Not Cooperating note and a * are not part of the symbol
        ("CRISIL BBB; Issuer Not Cooperating", None, ("long", 8)),
        ("[ICRA]BB-(Issuer Not Cooperating)", None, ("long", 12)),
        ("CRISIL BBB-*", None, ("long", 9)),
        # short term: from the symbol, whatever the instrument says
        ("CRISIL A1+", None, ("short", 0)), ("[ICRA]A2+", "Commercial paper", ("short", 2)),
        ("CRISIL A1+ (SO)", LONG_NCD, ("short", 0)),
        # a plain D needs the term from its instrument
        ("CRISIL D", None, None), ("CRISIL D", NCD, None),
        ("CRISIL D", LONG_NCD, ("long", 21)), ("CRISIL D", "Short term loans", ("short", 8)),
        ("CRISIL D; Issuer Not Cooperating", LONG_NCD, ("long", 21)),
        # outlook, watch and action words, unknown symbols and non-text are not read
        ("CRISIL AA/Stable", None, None), ("CRISIL AA (Stable)", None, None),
        ("CRISIL AA; Rating Watch with Negative Implications", None, None),
        ("CRISIL AA; Reaffirmed", None, None), ("CRISIL AAAA", None, None),
        ("CRISIL E", None, None), ("", None, None), (None, None, None), (5, None, None),
        ("A" * 300, None, None), ("CRISIL D" + " " * 300, LONG_NCD, None),
        ("CRISIL AA" + " " * 300, None, None),
    )

    def test_each_rating_text_is_read_on_its_scale_or_not_at_all(self):
        for text, instrument, want in self.CASES:
            with self.subTest(text=str(text)[:40], instrument=instrument):
                self.assertEqual(gap_from_top(text, instrument), want)

    def test_a_plain_d_is_known_with_or_without_the_note_and_never_from_a_longer_symbol(self):
        for text, want in (("CRISIL D", True), ("D", True), ("CRISIL D; Issuer Not Cooperating", True),
                           ("[ICRA]D*", True), ("CRISIL DD", False), ("CRISIL AA", False),
                           ("D and more", False), (None, False), (5, False)):
            with self.subTest(text=text):
                self.assertIs(rating_reader.is_plain_d(text), want)

    def test_investment_grade_is_bbb_minus_or_higher_on_the_long_scale(self):
        for text, want in (("CRISIL BBB-", True), ("CRISIL AAA", True), ("CRISIL BB+", False),
                           ("CRISIL A1+", False), ("CRISIL D", False)):
            with self.subTest(text=text):
                self.assertIs(rating_reader.at_least(rating_reader.read(text), "BBB-"), want)


class ReadAgencyTest(unittest.TestCase):
    def terms(self, ratings):
        return [reading.term if reading else None
                for reading in rating_reader.read_agency(ratings)]

    def test_a_plain_d_takes_the_one_scale_of_the_agencys_other_ratings_of_the_instrument(self):
        self.assertEqual(self.terms([("CRISIL BBB", NCD), ("CRISIL D", NCD)]), ["long", "long"])
        self.assertEqual(self.terms([("CRISIL D; Issuer Not Cooperating", NCD),
                                     ("CRISIL A2", "Commercial paper NCD")]),
                         [None, "short"])  # another instrument settles nothing

    def test_a_plain_d_with_no_context_or_both_scales_is_not_read(self):
        self.assertEqual(self.terms([("CRISIL D", NCD)]), [None])
        self.assertEqual(self.terms([("CRISIL D", NCD), ("CRISIL D", NCD)]), [None, None])
        self.assertEqual(self.terms([("CRISIL AA", NCD), ("CRISIL A1", NCD), ("CRISIL D", NCD)]),
                         ["long", "short", None])
        self.assertEqual(self.terms([("CRISIL AA", None), ("CRISIL D", None)]), ["long", None])

    def test_the_settled_d_is_at_the_bottom_of_its_scale(self):
        readings = rating_reader.read_agency([("CRISIL AAA", NCD), ("CRISIL D", NCD)])
        self.assertEqual(rating_reader.notch_gap(*readings), 21)


class ComparedTest(unittest.TestCase):
    def compared(self, a, b):
        return rating_reader.compared((a[0], a[1], rating_reader.read(*a)),
                                      (b[0], b[1], rating_reader.read(*b)))

    def test_two_ratings_on_the_same_scale_and_instrument_have_a_notch_gap(self):
        self.assertEqual(self.compared(("CRISIL AA-", NCD), ("[ICRA]A+", NCD)), (None, 1, 0))
        self.assertEqual(self.compared(("CRISIL BBB; Issuer Not Cooperating", NCD),
                                       ("[ICRA]A", NCD)), (None, 3, 1))
        self.assertEqual(self.compared(("CRISIL AA", NCD), ("[ICRA]AA", NCD)), (None, 0, None))

    def test_why_two_ratings_are_not_compared(self):
        for a, b, reason in (
                (("CRISIL D", NCD), ("[ICRA]AA", NCD), rating_reader.UNREAD_PLAIN_D),
                (("CRISIL D; Issuer Not Cooperating", NCD), ("[ICRA]AA", NCD),
                 rating_reader.UNREAD_PLAIN_D),
                (("CRISIL AA/Stable", NCD), ("[ICRA]AA", NCD), rating_reader.UNREAD),
                (("CRISIL A1", NCD), ("[ICRA]AA", NCD), rating_reader.TERMS_DIFFER),
                (("CRISIL AA", "Something"), ("[ICRA]AA", NCD), rating_reader.INSTRUMENT_UNKNOWN),
                (("CRISIL AA", "Secured NCD"), ("[ICRA]AA", NCD),
                 rating_reader.INSTRUMENTS_DIFFER)):
            with self.subTest(a=a, b=b):
                self.assertEqual(self.compared(a, b), (reason, None, None))


class StripIssuerNotCooperatingTest(unittest.TestCase):
    def test_the_note_and_its_separators_go_but_not_a_minus_of_the_symbol(self):
        for text, want in (("BBB- Issuer Not Cooperating", "BBB-"),
                           ("CRISIL D- Issuer Not Cooperating", "CRISIL D"),
                           ("CRISIL D-Issuer Not Cooperating", "CRISIL D"),
                           ("A- (Issuer Not Cooperating)", "A-"),
                           ("[ICRA]BB-(Issuer Not Cooperating)", "[ICRA]BB-"),
                           ("AA-/Issuer Not Cooperating", "AA-"),
                           ("BB+ - ISSUER NOT COOPERATING*", "BB+"),
                           ("Issuer Not Cooperating", ""), ("CRISIL AA", "CRISIL AA")):
            with self.subTest(text=text):
                self.assertEqual(rating_reader.strip_issuer_not_cooperating(text), want)

    def test_a_very_long_text_is_left_alone_and_quickly(self):
        import time
        text = "A" + " " * 20000 + "Issuer Not Cooperating" + " " * 20000 + "x"
        start = time.monotonic()
        self.assertEqual(rating_reader.strip_issuer_not_cooperating(text), text)
        self.assertLess(time.monotonic() - start, 1.0)



if __name__ == "__main__":
    unittest.main()
