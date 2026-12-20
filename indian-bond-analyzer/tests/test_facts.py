"""Checking the facts file: one Agent-found field, and the text screen it applies."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import agencies, facts, resolve  # noqa: E402

URL = "https://www.icra.in/Rationale/x"

TODAY = datetime.date(2026, 12, 17)  # the run day, pinned


def found(value, url=URL, status="agent_found"):
    field = {"value": value, "source_url": url, "fetched_at": "2026-12-01", "status": status}
    if status == "agent_found":
        field["quote"] = "SYNTHETIC: quote"
    return field


def sources(status="agent_found"):
    """Accept pages on icra.in for found and not_found fields."""
    rule = (lambda url: agencies.on_domains(url, ("icra.in",)),
            lambda url: "wrong site {!r}".format(url))
    return {"agent_found": rule, "not_found": rule}


def check(field, name="rating", **options):
    facts.check_field(name, field, "WHERE", sources(), TODAY, **options)


class FactsErrorTest(unittest.TestCase):
    def test_resolve_keeps_the_same_error_under_its_old_name(self):
        self.assertIs(resolve.FactsError, facts.FactsError)


class CheckFieldTest(unittest.TestCase):
    def test_a_field_on_an_accepted_page_passes(self):
        check(found("ICRA AA"))

    def test_a_field_the_contract_refuses_says_where_it_is(self):
        bad = found("ICRA AA")
        del bad["quote"]
        with self.assertRaisesRegex(facts.FactsError, r"^WHERE is not valid\. Field 'rating': quote"):
            check(bad)

    def test_the_contract_message_can_start_with_something_other_than_where(self):
        bad = found("ICRA AA")
        del bad["quote"]
        with self.assertRaisesRegex(facts.FactsError, r"^THE FILE is not valid\. "):
            check(bad, contract_where="THE FILE")

    def test_a_not_checked_field_with_a_source_is_refused(self):
        bad = found(None, URL, "not_checked")
        with self.assertRaisesRegex(facts.FactsError, "^WHERE: a not_checked field has no "
                                                      "source_url or fetched_at; both must be null"):
            check(bad)

    def test_ok_is_not_a_status_the_agent_may_give(self):
        bad = {"value": "x", "source_url": URL, "fetched_at": "2026-12-01", "status": "ok"}
        with self.assertRaisesRegex(facts.FactsError, "status must be one of agent_found, "
                                                      "not_found, not_checked, got 'ok'"):
            check(bad)

    def test_a_page_on_another_site_is_refused_with_the_callers_message(self):
        with self.assertRaisesRegex(facts.FactsError, "^wrong site 'https://example.com/x'$"):
            check(found("ICRA AA", "https://example.com/x"))

    def test_a_not_checked_field_has_no_source_to_check(self):
        check({"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"})

    def test_the_caller_can_refuse_a_status_after_the_contract_check(self):
        with self.assertRaisesRegex(facts.FactsError, "^no found here$"):
            check(found("ICRA AA"), refuse=lambda status: "no found here")

    def test_the_value_is_checked_only_for_a_found_field(self):
        def refuse(value):
            return "bad value {!r}".format(value)
        with self.assertRaisesRegex(facts.FactsError, "^bad value 'ICRA AA'$"):
            check(found("ICRA AA"), value=refuse)
        check(found(None, status="not_found"), value=refuse)


class ScreenTest(unittest.TestCase):
    """Agent text the report would repeat is screened for accusations and advice."""

    def refused(self, text, **options):
        field = found("ICRA AA")
        field["quote"] = text
        with self.assertRaises(facts.FactsError) as caught:
            check(field, **options)
        self.assertIn("WHERE", str(caught.exception))
        self.assertIn("quote", str(caught.exception))

    def refused_value(self, text):
        with self.assertRaises(facts.FactsError) as caught:
            check(found(text))
        self.assertIn("WHERE", str(caught.exception))
        self.assertIn("value", str(caught.exception))

    def accepted_quote(self, text):
        field = found("ICRA AA")
        field["quote"] = text
        check(field)

    def test_a_source_may_be_quoted_with_accusing_words_but_the_agent_may_not_say_them(self):
        # the skill never says it in its own voice; an exact quote is shown with its source
        for text in ("SEBI alleges fraud by the promoter", "bribery case filed", "defrauded"):
            with self.subTest(text=text):
                self.accepted_quote(text)
                self.refused_value(text)
        self.refused("SEBI alleges fraud; do not buy")  # advice is refused even in a quote

    def test_accusing_words_and_inflections_in_a_value_are_refused(self):
        for text in ("the issuer committed fraud", "defrauded investors", "he bribed an officer",
                     "bribing", "a cheater", "scamming people", "they were dishonest",
                     "deceived the agency", "lying about it", "two liars", "she lied",
                     "they told lies", "it was a lie"):
            with self.subTest(text=text):
                self.refused_value(text)

    def test_advice_phrases_in_a_quote_are_refused(self):
        for text in ("do not buy this", "Don't buy", "buy now", "safe to buy",
                     "safe to invest", "should hold this bond", "hold this bond", "sell now", "should sell",
                     "keep buying", "strong buy", "accumulate this bond", "we recommend this",
                     "we recommend that you buy", "avoid this bond", "time to sell", "keep holding",
                     "not safe to buy", "sell-now", "not-safe to buy", "do-not-buy", "Hold-this"):
            with self.subTest(text=text):
                self.refused(text)

    def test_accusing_words_joined_by_a_hyphen_are_refused_and_new_words_too(self):
        for text in ("fraud-related", "bribery-linked", "fraud-like", "a fraudster", "scamsters",
                     "swindled", "a swindler", "embezzled funds", "embezzlement", "swindle-case"):
            with self.subTest(text=text):
                self.refused_value(text)

    def test_stems_other_wrongdoing_words_and_disguises_are_refused_as_a_value(self):
        for text in ("fraudulently", "fraud2", "fraud_case", "brib3ry", "fr\u0430ud", "fr4ud",
                     "f r a u d", "f.r.a.u.d", "kickbacks", "a ponzi scheme", "money laundering",
                     "money-laundering", "diverted funds", "forgery", "forged papers",
                     "corruption", "misappropriated", "siphoned off", "br\u0456be",
                     "embezzlement", "FR\u0391UD"):
            with self.subTest(text=text):
                self.refused_value(text)

    def test_advice_in_a_quote_is_refused_even_when_disguised(self):
        for text in ("d\u043e not buy", "d0 not buy", "s\u0435ll now", "DO N0T BUY"):
            with self.subTest(text=text):
                self.refused(text)

    def test_real_wording_still_passes_after_the_folding(self):
        for text in ("Rating withdrawn", "the strength lies in its franchise", "Rs 3 crore",
                     "AA1+ outlook", "buy-back", "corrected figures", "a pony"):
            with self.subTest(text=text):
                check(found(text))

    def test_a_quote_longer_than_the_cap_is_refused_and_one_at_the_cap_is_not(self):
        field = found("ICRA AA")
        field["quote"] = "x" * 300
        check(field)
        field["quote"] = "x" * 301
        with self.assertRaisesRegex(facts.FactsError, r"WHERE.*quote.*300"):
            check(field)

    def test_lookalike_characters_and_hidden_characters_do_not_get_past(self):
        for text in ("FRAUD", "fr\u200baud", "\uff46\uff52\uff41\uff55\uff44"):
            with self.subTest(text=text):
                self.refused_value(text)
        for text in ("do\u00a0not\u00a0buy", "DON\u2019T BUY"):
            with self.subTest(text=text):
                self.refused(text)

    def test_ordinary_agency_wording_is_not_refused(self):
        for text in ("Buy-back of debentures approved", "the facility is on hold",
                     "hold-co structure", "a lie-in", "strength lies in its franchise",
                     "Rating withdrawn at the request of the Issuer", "shareholders", "holding company",
                     "Issuer Not Cooperating", "withheld consent", "Sellwood Finance Limited",
                     "the rating should hold at AA", "ability to accumulate reserves",
                     "not safe harbour", "we recommend the rating committee meet",
                     "a good buy-back", "hold-in-trust"):
            with self.subTest(text=text):
                field = found("ICRA AA")
                field["quote"] = text
                check(field)

    def test_the_value_and_the_items_of_a_list_value_are_screened_too(self):
        with self.assertRaisesRegex(facts.FactsError, "WHERE.*fraud"):
            check(found("committed fraud"))
        with self.assertRaisesRegex(facts.FactsError, "WHERE.*scam"):
            check(found(["strong franchise", "a scam"]))

    def test_a_field_that_is_not_agent_found_is_not_screened(self):
        check(found(None, URL, "not_found"))


if __name__ == "__main__":
    unittest.main()
