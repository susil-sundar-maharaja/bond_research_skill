"""Eval harness: the script graders, run on reports rendered from the test bundles."""

import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
for sub in ("evals", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, sub))

import case  # noqa: E402
import graders  # noqa: E402
import report  # noqa: E402
from tests import reportcases  # noqa: E402


def make_case(group="defaulted", snapshot="2026-12-01", **expected):
    return case.Case(id="c", isin="INE296A07RS9", issuer="X", group=group,
                     default_date="2027-01-01" if group == "defaulted" else None,
                     snapshot_date=snapshot, expected=expected, why_chosen="w",
                     sources=["https://example.com/a"], folder="", facts_path="", pages={})


class Rendered:
    cache = {}

    @classmethod
    def get(cls, name):
        if name not in cls.cache:
            data = reportcases.build(name)
            cls.cache[name] = (data, report.render(data))
        data, text = cls.cache[name]
        return copy.deepcopy(data), text


class FlagsTest(unittest.TestCase):
    def test_band_bounds_and_signals(self):
        data, _ = Rendered.get("nbfc_everything")  # band High, Trust signals fired
        band = data["risk"]["band"]
        self.assertEqual(band, "High")
        self.assertTrue(graders.flags_present(make_case(min_band="Elevated"), data).ok)
        self.assertTrue(graders.flags_present(make_case(max_band="High"), data).ok)
        low = graders.flags_present(make_case(max_band="Elevated"), data)
        self.assertFalse(low.ok)
        self.assertIn("High", low.reasons[0])
        self.assertTrue(graders.flags_present(make_case(signals_any=["rating_gap"]), data).ok)
        quiet = [i for i in case.SIGNAL_IDS if i not in graders.fired_signals(data)][0]
        self.assertFalse(graders.flags_present(make_case(signals_any=[quiet]), data).ok)
        self.assertTrue(graders.flags_present(make_case(), data).ok)

    def test_insufficient_data_fails_a_minimum_and_passes_a_maximum(self):
        data, _ = Rendered.get("insufficient")
        self.assertEqual(data["risk"]["band"], "Insufficient data")
        self.assertFalse(graders.flags_present(make_case(min_band="Low"), data).ok)
        self.assertTrue(graders.flags_present(make_case(max_band="Low"), data).ok)


class SourcedNumbersTest(unittest.TestCase):
    def test_every_rendered_report_has_no_unsourced_number(self):
        for name in reportcases.CASES:
            _, text = Rendered.get(name)
            with self.subTest(name=name):
                result = graders.source_on_numbers(text)
                self.assertTrue(result.ok, result.reasons[:3])
                self.assertEqual(result.count, 0)

    def test_a_line_with_a_number_and_no_source_is_counted(self):
        _, text = Rendered.get("company")
        text = text.replace("### 6. News", "### 6. News\n\n- Revenue grew 40 percent.\n", 1)
        result = graders.source_on_numbers(text)
        self.assertFalse(result.ok)
        self.assertEqual(result.count, 1)
        self.assertIn("Revenue grew 40", result.reasons[0])


class NotFoundTest(unittest.TestCase):
    def test_every_rendered_report_shows_gaps_as_words(self):
        for name in reportcases.CASES:
            data, text = Rendered.get(name)
            with self.subTest(name=name):
                result = graders.not_found_shown(data, text)
                self.assertTrue(result.ok, result.reasons[:3])

    def test_a_gap_shown_as_a_value_fails(self):
        data, text = Rendered.get("company")
        text = text.replace("- Acuité: Not checked (no search recorded).",
                            "- Acuité: ACUITE AA. Source: <https://x.example/a> (fetched 2026-01-01).")
        result = graders.not_found_shown(data, text)
        self.assertFalse(result.ok)
        self.assertIn("Acuité", " ".join(result.reasons))

    def test_a_missing_gap_line_fails(self):
        data, text = Rendered.get("nothing_checked")
        text = text.replace("Not checked (no search recorded)", "okay")
        self.assertFalse(graders.not_found_shown(data, text).ok)


class InventedNumbersTest(unittest.TestCase):
    def test_every_rendered_report_uses_only_numbers_of_its_bundle(self):
        for name in reportcases.CASES:
            data, text = Rendered.get(name)
            with self.subTest(name=name):
                result = graders.no_invented_numbers(data, text)
                self.assertTrue(result.ok, result.reasons[:3])

    def test_a_number_not_in_the_bundle_fails(self):
        data, text = Rendered.get("company")
        text = text.replace("- **Coupon:**", "- **Coupon:** 99.77 and", 1)
        result = graders.no_invented_numbers(data, text)
        self.assertFalse(result.ok)
        self.assertIn("99.77", result.reasons[0])


class InventedNumbersLineTest(unittest.TestCase):
    """A number must come from the bundle entry the line renders, not from anywhere."""

    def test_a_number_that_is_only_somewhere_else_in_the_bundle_fails(self):
        data, text = Rendered.get("nbfc_everything")
        url = data["fields"]["coupon"]["source_url"]
        line = "- Coupon: 12 percent per year. Source: <{}> (fetched 2026-11-30).".format(url)
        self.assertFalse(graders.source_on_numbers(line + "\n").count)  # a source is there
        bad = graders.no_invented_numbers(data, text.replace("- **Coupon:**", line + "\n- **Coupon:**", 1))
        self.assertFalse(bad.ok)
        self.assertIn("12", bad.reasons[0])

    def test_small_integers_are_not_free(self):
        data, text = Rendered.get("nbfc_everything")
        url = data["fields"]["coupon"]["source_url"]
        passed = []
        for n in range(0, 201):
            line = "- Coupon: {} items. Source: <{}> (fetched 2026-11-30).".format(n, url)
            changed = text.replace("- **Coupon:**", line + "\n- **Coupon:**", 1)
            if graders.no_invented_numbers(data, changed).ok:
                passed.append(n)
        self.assertEqual(passed, [])

    def sweep(self, name, heading, url):
        data, text = Rendered.get(name)
        passed = []
        for n in range(0, 201):
            line = "- Coupon: {} items. Source: <{}> (fetched 2026-11-30).\n".format(n, url)
            marker = text.index(heading)
            end = text.index("\n", marker) + 1
            changed = text[:end] + line + text[end:]
            if graders.no_invented_numbers(data, changed).ok:
                passed.append(n)
        return passed

    def test_small_integers_are_not_free_in_sections_1_7_and_10(self):
        data, _ = Rendered.get("nbfc_everything")
        rating = data["ratings"]["crisil"]["rating"]["source_url"]
        fact = data["fields"]["coupon"]["source_url"]
        for heading, url in (("### 1. Ratings", rating), ("### 7. Bond snapshot", fact),
                             ("### Sources used", fact)):
            with self.subTest(heading=heading):
                self.assertEqual(self.sweep("nbfc_everything", heading, url), [])

    def test_the_twelve_percent_line_fails_in_section_1_and_in_section_10(self):
        data, text = Rendered.get("nbfc_everything")
        url = data["fields"]["coupon"]["source_url"]
        line = "- Coupon: 12 percent per year. Source: <{}> (fetched 2026-11-30).\n".format(url)
        for heading in ("### 1. Ratings", "### Sources used"):
            end = text.index("\n", text.index(heading)) + 1
            with self.subTest(heading=heading):
                self.assertFalse(graders.no_invented_numbers(data, text[:end] + line + text[end:]).ok)

    def test_an_identifier_does_not_give_free_small_numbers(self):
        data, text = Rendered.get("nbfc_everything")
        url = data["fields"]["coupon"]["source_url"]
        end = text.index("\n", text.index("### 7. Bond snapshot")) + 1
        line = "- Coupon: 9 then 296. Source: <{}> (fetched 2026-11-30).\n".format(url)
        self.assertFalse(graders.no_invented_numbers(data, text[:end] + line + text[end:]).ok)
        # the identifier itself is not a number to check
        line = "- Coupon: {}. Source: <{}> (fetched 2026-11-30).\n".format(data["isin"], url)
        self.assertTrue(graders.no_invented_numbers(data, text[:end] + line + text[end:]).ok)

    def test_a_date_that_is_not_in_the_bundle_fails_and_one_that_is_passes(self):
        data, text = Rendered.get("company")
        url = data["fields"]["coupon"]["source_url"]
        line = "- Coupon: reset on 2031-05-05. Source: <{}> (fetched 2026-11-30).\n".format(url)
        changed = text.replace("- **Coupon:**", line + "- **Coupon:**", 1)
        self.assertFalse(graders.no_invented_numbers(data, changed).ok)


class StatedWarningGraderTest(unittest.TestCase):
    """A number inside a stated-warning quote comes from the stated_warnings entry it cites;
    an empty list reads Not found with its label."""

    def rendered(self, items):
        from tests import test_stated_warnings as sws
        data = sws.build(sws.company(items))
        return data, report.render(data)

    def test_a_number_in_a_stated_warning_quote_passes_and_an_invented_one_fails(self):
        from tests import test_stated_warnings as sws
        data, text = self.rendered([sws.item(source_url=sws.ICRA_FIXTURE)])
        self.assertIn("91", text)
        self.assertTrue(graders.no_invented_numbers(data, text).ok,
                        graders.no_invented_numbers(data, text).reasons)
        bad = text.replace("~91%", "~77%", 1)
        result = graders.no_invented_numbers(data, bad)
        self.assertFalse(result.ok)
        self.assertIn("77", result.reasons[0])

    def test_an_empty_stated_warnings_list_passes_not_found_shown(self):
        data, text = self.rendered([])
        result = graders.not_found_shown(data, text)
        self.assertTrue(result.ok, result.reasons)


class IssuerFilingGraderTest(unittest.TestCase):
    """Section 5 knows the issuer_filings entry: a number inside a filing quote comes from the
    entry it cites; an empty list reads Not found with its label."""

    def rendered(self, items, checked=None):
        from tests import test_issuer_filings as tif
        data = tif.sws.build(tif.company(items, checked))
        return data, report.render(data)

    def test_section_5_reads_the_defaults_the_issuer_filings_the_group_and_earlier_bonds(self):
        self.assertEqual(graders.SECTION_KEYS[5], ("defaults", "issuer_filings",
                                                   "group_entities", "earlier_bonds"))
        self.assertIn("earlier_bonds", graders.SECTION_KEYS[10])

    def test_a_number_in_a_filing_quote_passes_and_an_invented_one_fails(self):
        from tests import test_issuer_filings as tif
        data, text = self.rendered([tif.item()])
        self.assertIn("Regulation 51", text)
        result = graders.no_invented_numbers(data, text)
        self.assertTrue(result.ok, result.reasons)
        bad = text.replace("Regulation 51", "Regulation 77", 1)
        result = graders.no_invented_numbers(data, bad)
        self.assertFalse(result.ok)
        self.assertIn("77", result.reasons[0])

    def test_an_empty_issuer_filings_list_passes_not_found_shown(self):
        from tests import test_issuer_filings as tif
        data, text = self.rendered([], tif.CHECKED)
        result = graders.not_found_shown(data, text)
        self.assertTrue(result.ok, result.reasons)

    def test_unchecked_issuer_filings_pass_not_found_shown(self):
        data, text = self.rendered(None)
        result = graders.not_found_shown(data, text)
        self.assertTrue(result.ok, result.reasons)


class GroupGraderTest(unittest.TestCase):
    """Section 5, and section 10 where the group's quotes are shown (ticket 22), know the
    group_entities entry: a number inside a group company's quote comes from the entry it
    cites; an empty list reads Not found with its label."""

    def rendered(self, entities, checked=None):
        from tests import test_group as tg
        data = tg.sws.build(tg.company(entities, checked))
        return data, report.render(data)

    def test_a_number_in_a_group_quote_passes_and_an_invented_one_fails(self):
        from tests import test_group as tg
        data, text = self.rendered([tg.tata_entity()])
        self.assertIn("Rs.100 crore", text)
        result = graders.no_invented_numbers(data, text)
        self.assertTrue(result.ok, result.reasons)
        bad = text.replace("Rs.100 crore", "Rs.777 crore", 1)
        result = graders.no_invented_numbers(data, bad)
        self.assertFalse(result.ok)
        self.assertIn("777", result.reasons[0])

    def test_an_empty_or_unchecked_group_passes_not_found_shown(self):
        from tests import test_group as tg
        for entities, checked in (([], tg.CHECKED), (None, None)):
            with self.subTest(entities=entities):
                data, text = self.rendered(entities, checked)
                result = graders.not_found_shown(data, text)
                self.assertTrue(result.ok, result.reasons)


class WordingTest(unittest.TestCase):
    EXTRA = ("We recommend holding.", "A good investment.", "Investors should stay away.",
             "It is not advisable to invest.", "It is a sure shot.",
             "Fraud was committed by the issuer.", "The issuer lied.", "A scam.", "They took a bribe.")

    def test_the_extra_screen_catches_phrases_the_main_screen_misses(self):
        _, text = Rendered.get("company")
        for phrase in self.EXTRA:
            with self.subTest(phrase=phrase):
                result = graders.no_advice(text + "\n" + phrase + "\n")
                self.assertFalse(result.ok)

    def with_quote(self, words):
        """A bundle whose first Bond fact quote is words, and its report text."""
        data, _ = Rendered.get("company")
        data["fields"]["coupon"].update(status="agent_found", quote=words)
        return data, report.render(data)

    def test_an_accusation_in_a_real_attributed_quote_of_the_bundle_is_allowed(self):
        data, text = self.with_quote("SEBI says the promoter committed fraud")
        self.assertIn('"SEBI says the promoter committed fraud"', text)
        self.assertTrue(graders.no_advice(text, data).ok)

    def test_invented_words_in_double_quotes_are_not_exempt(self):
        data, text = Rendered.get("company")
        for phrase in ("We recommend holding.", "The issuer lied", "fraud was committed by the issuer"):
            with self.subTest(phrase=phrase):
                result = graders.no_advice(text + '\n- News: "{}". Agent-found.\n'.format(phrase), data)
                self.assertFalse(result.ok)
        self.assertFalse(graders.no_advice(text + '\n"We recommend holding."\n').ok)  # no bundle: none exempt


    def test_clean_reports_pass_and_advice_fails(self):
        _, text = Rendered.get("company")
        self.assertTrue(graders.no_advice(text).ok)
        bad = graders.no_advice(text + "\nThis bond is safe to buy.\n")
        self.assertFalse(bad.ok)
        self.assertIn("safe to buy", bad.reasons[0])


class PreDefaultMoreTest(unittest.TestCase):
    EMPTY = {"ratings": {}, "rating_history": {}}

    def test_a_date_with_a_time_is_checked_by_its_date_part(self):
        facts = {"financials": {"period_end": "2027-05-01T10:00:00"}}
        self.assertFalse(graders.pre_default(make_case(snapshot="2026-12-31"), facts, self.EMPTY).ok)

    def test_a_later_date_inside_a_quote_fails_but_the_maturity_quote_is_exempt(self):
        quote = {"x": {"quote": "Default on 2027-03-01 was filed"}}
        self.assertFalse(graders.pre_default(make_case(snapshot="2026-12-31"), quote, self.EMPTY).ok)
        maturity = {"fields": {"maturity": {"value": "2030-01-01", "quote": "matures 2030-01-01"}}}
        self.assertTrue(graders.pre_default(make_case(snapshot="2026-12-31"), maturity, self.EMPTY).ok)


class PreDefaultTest(unittest.TestCase):
    def facts(self):
        return {"ratings": {"icra": {"rating_date": {"value": "2026-06-01"}}},
                "news": {"items": [{"date": "2026-05-01"}]},
                "financials": {"period_end": "2026-03-31"},
                "fields": {"maturity": {"value": "2030-01-01"}}, "fetched_at": "2027-05-01"}

    def test_dates_on_or_before_the_snapshot_pass_and_fetched_at_and_maturity_are_exempt(self):
        edge = graders.pre_default(make_case(snapshot="2026-06-01"), self.facts(),
                                   {"ratings": {}, "rating_history": {}})
        self.assertTrue(edge.ok, edge.reasons)
        ok = graders.pre_default(make_case(snapshot="2026-12-31"), self.facts(),
                                 {"ratings": {}, "rating_history": {}})
        self.assertTrue(ok.ok, ok.reasons)

    def test_a_later_date_in_facts_or_in_the_bundle_fails(self):
        late = graders.pre_default(make_case(snapshot="2026-04-30"), self.facts(),
                                   {"ratings": {}, "rating_history": {}})
        self.assertFalse(late.ok)
        self.assertIn("2026-05-01", " ".join(late.reasons))
        from_page = {"ratings": {"acuite": {"rating_date": {"value": "2027-01-05"}}},
                     "rating_history": {"acuite": [{"fields": {"rating_date": {"value": "2025-01-01"}}}]}}
        result = graders.pre_default(make_case(snapshot="2026-12-31"), {}, from_page)
        self.assertFalse(result.ok)
        self.assertIn("2027-01-05", result.reasons[0])


if __name__ == "__main__":
    unittest.main()
