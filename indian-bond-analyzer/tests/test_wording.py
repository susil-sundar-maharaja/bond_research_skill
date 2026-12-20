"""The no-advice wording check (rules.md rule 1): one checker for the report, SKILL.md and the
reference files, built on the advice screen of analyze/screen.py."""

import contextlib
import io
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(TESTS, os.pardir, "scripts"))
sys.path.insert(0, SCRIPTS)

import check_wording  # noqa: E402
from analyze import screen  # noqa: E402


class AdviceMatchesTest(unittest.TestCase):
    def test_buy_sell_hold_advice_is_found(self):
        for text in ("This bond is safe to buy.", "You should buy it today.",
                     "We recommend you sell before maturity.", "A good time to hold this bond.",
                     "It is time to hold.", "SAFE  TO  BUY", "safe-to-buy"):
            with self.subTest(text=text):
                self.assertTrue(screen.advice_matches(text))

    def test_more_advice_forms_are_found(self):
        for text in ("It is a safe investment.", "a safe bet", "safe to purchase",
                     "Consider buying this bond", "consider selling", "you may consider holding",
                     "a buy recommendation", "A sell recommendation", "hold recommendation",
                     "worth holding", "exit this bond now", "I would buy it", "not recommended for you"):
            with self.subTest(text=text):
                self.assertTrue(screen.advice_matches(text))

    def test_a_rating_word_after_a_buy_or_hold_phrase_is_still_advice(self):
        for text in ("BUY rating", "Strong Buy rating", "a hold rating", "you should hold this rating",
                     "do not buy rating", "sell rating"):
            with self.subTest(text=text):
                self.assertTrue(screen.advice_matches(text))

    def test_a_letter_straight_after_a_phrase_is_not_the_phrase(self):
        self.assertEqual(screen.advice_matches("the buy nowhere plan"), [])
        self.assertTrue(screen.advice_matches("buy now."))

    def test_the_back_and_rating_exemptions_are_narrow(self):
        self.assertEqual(screen.advice_matches("They did not buy it back now"), [])
        self.assertEqual(screen.advice_matches("able to hold this rating AAA"), [])
        # "back" does not excuse any other phrase, nor does "rating" after another phrase
        self.assertTrue(screen.advice_matches("time to buy back"))
        self.assertTrue(screen.advice_matches("sell this back"))
        self.assertTrue(screen.advice_matches("buy this rating"))

    def test_ordinary_agency_wording_stays_clean(self):
        for text in ("the Issuer has the ability to hold this rating", "They did not buy it back",
                     "The rating should hold", "consider the Issuer's liquidity",
                     "a recommendation of the committee", "buy-in from lenders"):
            with self.subTest(text=text):
                self.assertEqual(screen.advice_matches(text), [])

    def test_ordinary_words_in_agency_text_are_not_advice(self):
        for text in ("Before you buy, check these", "The rating should hold at AA.",
                     "ability to accumulate reserves", "a buy-back of shares",
                     "the account is on hold", "It does not tell you to buy, sell or hold."):
            with self.subTest(text=text):
                self.assertEqual(screen.advice_matches(text), [])

    def test_rating_rationale_english_with_hold_buy_sell_avoid_or_accumulate_is_not_advice(self):
        for text in ("Adequate liquidity; ability to hold on to market share",
                     "the company should hold on to its position", "ability to hold on to the rating",
                     "able to hold onto its customers", "expected to hold this level of margins",
                     "the company buys this raw material locally", "customers buy it in bulk",
                     "plans to sell this land parcel", "it sells this product in India",
                     "plans to sell it to a group company", "measures to avoid this risk",
                     "able to avoid it through hedging", "cash to accumulate on the balance sheet",
                     "losses accumulate on the books"):
            with self.subTest(text=text):
                self.assertEqual(screen.advice_matches(text), [])

    def test_the_same_verbs_said_to_the_reader_about_the_bond_are_still_advice(self):
        for text in ("You should hold on to this bond.", "hold on to this bond",
                     "hold on to your bonds", "Hold on to it.", "hold on to them",
                     "hold on to these NCDs", "hold onto this bond", "buy this bond",
                     "Buy this.", "buy it now", "sell it now", "sell this NCD", "sell this back",
                     "buy this rating", "avoid this bond", "Avoid it!", "accumulate on dips",
                     "accumulate this paper", "hold this bond", "Hold-this", "sells this bond",
                     "buys this debenture", "avoid this investment"):
            with self.subTest(text=text):
                self.assertTrue(screen.advice_matches(text))

    def test_the_object_phrases_fail_closed_any_other_object_is_still_advice(self):
        for text in ("hold on to this one", "sell this one", "sell it all", "sell it all now",
                     "buy this one now", "avoid this issuer", "avoid this company",
                     "accumulate on weakness", "hold on to it for the coupon",
                     "buy this for its yield", "buy this for safety", "buy it for yield",
                     "buy it for the long term", "buy this and hold", "buy this on dips",
                     "sell this at once", "sell it next year", "sell it next week",
                     "sell this before maturity", "sell it before the rating falls",
                     "hold this till maturity", "hold this until maturity",
                     "hold this to maturity", "hold this for the long term",
                     "hold this in your portfolio", "hold-this-bond", "buy-this-bond",
                     "sell it - now", "sell it \u2014 it is weak", "hold this \u2013 safe",
                     "hold this\u2014", "sell it (now)", "hold this / that",
                     "hold this bondholder", "hold on to market shares of this bond",
                     "hold on to its bonds", "sell this back", "buy this rating",
                     "to avoid this issue", "avoid this issue"):
            with self.subTest(text=text):
                self.assertTrue(screen.advice_matches(text))

    def test_the_exempt_objects_are_ordinary_rationale_english_only_after_their_own_verb(self):
        self.assertEqual(screen.advice_matches("the company buys this raw material"), [])
        self.assertTrue(screen.advice_matches("avoid this raw material"))  # not avoid's object
        self.assertTrue(screen.advice_matches("buy this risk"))            # not buy's object
        self.assertEqual(screen.advice_matches("They did not buy it back now"), [])
        self.assertTrue(screen.advice_matches("hold on to it back"))

    def test_accusing_words_are_not_advice(self):
        # a quote of a credible source may accuse (screen.screen_message); this is the advice check
        self.assertEqual(screen.advice_matches('SEBI order: "fraud" alleged'), [])


class CheckWordingCliTest(unittest.TestCase):
    def run_cli(self, *texts):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for at, text in enumerate(texts):
                path = os.path.join(tmp, "f{}.md".format(at))
                with open(path, "w") as f:
                    f.write(text)
                paths.append(path)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = check_wording.main(paths)
            return code, out.getvalue() + err.getvalue()

    def test_clean_files_pass(self):
        code, output = self.run_cli("# Before you buy, check these\n\nCheck the rating.\n")
        self.assertEqual(code, 0, output)

    def test_advice_fails_and_names_file_and_line(self):
        code, output = self.run_cli("fine\n\nThis one is safe to buy.\n")
        self.assertEqual(code, 1)
        self.assertIn("f0.md:3", output)
        self.assertIn("safe to buy", output)

    def test_every_file_is_checked(self):
        code, output = self.run_cli("fine\n", "you should buy\n")
        self.assertEqual(code, 1)
        self.assertIn("f1.md:1", output)

    def test_a_missing_file_is_an_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = check_wording.main(["/nonexistent/file.md"])
        self.assertEqual(code, 2)

    def test_no_files_is_a_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_wording.main([]), 2)


if __name__ == "__main__":
    unittest.main()
