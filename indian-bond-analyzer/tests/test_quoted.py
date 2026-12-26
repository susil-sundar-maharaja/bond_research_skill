"""Quoted facts (analyze/quoted.py): how one quote is read, whatever section it belongs to:
plain one-line text, casefolded words, the statement guards (no hypothetical word, no negation)
and the word-group check, each group at the start of a word (synthetic text, no network)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from analyze import quoted  # noqa: E402


class PlainWordsTests(unittest.TestCase):
    def test_text_is_casefolded_with_punctuation_and_symbols_as_one_space(self):
        self.assertEqual(quoted.plain_words("Breach, of  Covenant -- (NCD) 5% & more."),
                         "breach of covenant ncd 5 more")

    def test_accents_are_taken_off(self):
        self.assertEqual(quoted.plain_words("Caf\u00e9 r\u00e9sum\u00e9"), "cafe resume")

    def test_a_look_alike_letter_or_another_script_is_not_plain(self):
        self.assertIsNone(quoted.plain_words("Covenant br\u0435ach"))  # Cyrillic e
        self.assertIsNone(quoted.plain_words("\u0928\u092e\u0938\u094d\u0924\u0947"))

    def test_a_line_break_or_control_character_is_not_plain(self):
        self.assertIsNone(quoted.plain_words("one\ntwo"))
        self.assertIsNone(quoted.plain_words("one\u200btwo"))

    def test_a_value_that_is_not_text_is_not_plain(self):
        self.assertIsNone(quoted.plain_words(None))
        self.assertIsNone(quoted.plain_words(12))

    def test_the_plain_text_message_is_fixed(self):
        self.assertEqual(quoted.PLAIN_TEXT_FAULT,
                         "the quote must be plain text: one line, no control characters, and "
                         "plain letters (accents are fine, other scripts and look-alike letters "
                         "are not)")


class StatementFaultTests(unittest.TestCase):
    def fault(self, text, what="the weakness"):
        return quoted.statement_fault(quoted.plain_words(text), what)

    def test_a_present_statement_of_fact_has_no_fault(self):
        self.assertIsNone(self.fault("The company was in breach of covenants as of May 2025"))

    def test_a_hypothetical_word_is_refused_as_a_whole_word(self):
        self.assertIn("'if'", self.fault("Rating falls if liquidity weakens"))
        self.assertIsNone(self.fault("A gifted liquid asset"))

    def test_may_is_hypothetical_except_as_the_month(self):
        self.assertIn("'may'", self.fault("Liquidity may weaken"))
        self.assertIsNone(self.fault("Liquidity weak as of May 2025"))

    def test_a_negation_is_refused_and_names_the_thing_to_state(self):
        fault = self.fault("No covenant breach was reported", "the event")
        self.assertIn("'no', a negation", fault)
        self.assertIn("states the event itself", fault)

    def test_a_contraction_is_a_negation(self):
        self.assertIn("'t'", self.fault("The issuer didn't breach covenants"))

    def test_a_negation_inside_another_word_is_not_one(self):
        self.assertIsNone(self.fault("Notional covenant breach, nilgiri branch"))


class HypotheticalFaultTests(unittest.TestCase):
    def fault(self, text):
        return quoted.hypothetical_fault(quoted.plain_words(text))

    def test_a_hypothetical_word_is_refused_and_a_negation_is_not(self):
        self.assertIn("'could'", self.fault("The payment could be delayed"))
        self.assertIsNone(self.fault("The interest was not paid on the due date"))

    def test_the_month_may_is_not_hypothetical(self):
        self.assertIsNone(self.fault("Interest remained unpaid on 1 May 2025"))


class GroupsFaultTests(unittest.TestCase):
    GROUPS = (("covenant",), ("breach", "default"))

    def test_a_word_of_every_group_passes(self):
        self.assertIsNone(quoted.groups_fault("covenant_breach", "covenant breach found",
                                              self.GROUPS))

    def test_a_stem_matches_at_the_start_of_a_word_only(self):
        groups = (("rbi",),)
        self.assertIsNone(quoted.groups_fault("x", "order of rbi today", groups))
        self.assertIsNotNone(quoted.groups_fault("x", "a turbine order", groups))

    def test_a_group_missing_gives_the_need_message(self):
        self.assertEqual(quoted.groups_fault("covenant_breach", "covenant only", self.GROUPS),
                         "a covenant_breach quote must hold 'covenant' plus one of breach/default")

    def test_a_single_stem_group_message_uses_repr(self):
        self.assertEqual(quoted.groups_fault("c", "nothing", (("abc",),)),
                         "a c quote must hold 'abc'")

    def test_an_empty_group_is_never_held(self):
        self.assertIsNotNone(quoted.groups_fault("c", "any words at all", (("abc",), ())))


class EventFaultTests(unittest.TestCase):
    GROUPS = (("covenant",), ("breach",))

    def test_order_is_plain_then_statement_then_groups(self):
        self.assertEqual(quoted.event_fault("c", "br\u0435ach\n", self.GROUPS),
                         quoted.PLAIN_TEXT_FAULT)
        self.assertIn("hypothetical", quoted.event_fault("c", "if covenant", self.GROUPS))
        self.assertIn("must hold", quoted.event_fault("c", "covenant", self.GROUPS))
        self.assertIsNone(quoted.event_fault("c", "Covenant breach", self.GROUPS))


if __name__ == "__main__":
    unittest.main()
