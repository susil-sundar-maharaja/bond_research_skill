"""Financials of a normal company or PSU: what the agent may give and how it is checked
(synthetic test data throughout)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
from analyze import facts, financials, screen  # noqa: E402

BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/x.pdf"
TODAY = datetime.date(2026, 12, 17)
COMPANY = {"value": "normal company", "source_url": "https://x", "fetched_at": "2026-12-15",
           "status": "agent_found", "quote": "q"}


def agent(value, url=BSE, quote=None):
    quote = quote or "SYNTHETIC: stated {}".format(value)
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": quote}


def not_found(url=BSE):
    return {"value": None, "source_url": url, "fetched_at": "2026-12-15", "status": "not_found"}


def given(metrics, **more):
    return {"financials": dict({"period_end": "2026-03-31", "period_label": "FY26",
                                "metrics": metrics}, **more)}


def collect(found, kind="normal company"):
    return financials.collect(found, {"issuer_type": dict(COMPANY, value=kind)}, TODAY)


class ShapeTest(unittest.TestCase):
    def test_every_figure_of_every_ratio_set_has_a_label_and_an_explanation(self):
        every = {name for ids in financials.METRIC_SETS.values() for name in ids}
        self.assertEqual(set(financials.EXPLANATIONS), every)
        self.assertEqual(set(financials.LABELS), every)

    def test_explanations_give_no_advice_or_judgement(self):
        for text in financials.EXPLANATIONS.values():
            self.assertIsNone(screen.screen_message("x", "value", text))
            for word in ("good", "bad", "safe", "healthy", "weak", "strong"):
                self.assertNotIn(word, text.lower())

    def test_what_the_agent_gave_comes_back_with_its_source_and_a_period(self):
        section, notes, warnings = collect(given({"revenue": agent("Rs. 1,234 Cr")}))
        revenue = section["metrics"][0]
        self.assertEqual((revenue["id"], revenue["state"], revenue["value"], revenue["source_url"]),
                         ("revenue", "found", "Rs. 1,234 Cr", BSE))
        self.assertEqual(revenue["quote"], "SYNTHETIC: stated Rs. 1,234 Cr")
        self.assertEqual(section["as_of"], "2026-03-31")
        self.assertEqual(warnings, [])

    def test_a_plain_number_is_accepted_as_given(self):
        section, _, _ = collect(given({"debt_to_equity": agent(0.85)}))
        self.assertEqual(section["metrics"][4]["value"], 0.85)


class RefusedTest(unittest.TestCase):
    def refused(self, found, text=None):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(found)
        if text:
            self.assertIn(text, str(ctx.exception))

    def test_a_source_on_another_site_is_refused(self):
        self.refused(given({"revenue": agent("Rs. 5 Cr", url="https://example.com/x")}),
                     "source_url")
        self.refused(given({"revenue": not_found("https://example.com/x")}), "source_url")

    def test_a_figure_with_no_quote_is_refused(self):
        field = agent("Rs. 5 Cr")
        del field["quote"]
        self.refused(given({"revenue": field}))

    def test_accusing_or_advising_words_are_refused(self):
        self.refused(given({"revenue": agent("Rs. 5 Cr of fraud")}), "fraud")
        self.refused(given({"profit": agent("Rs. 5 Cr", quote="you should buy now")}))

    def test_an_estimate_is_refused_as_a_figure(self):
        for text in ("approx. Rs. 500 Cr", "~Rs. 500 Cr", "estimated 0.9 times",
                     "around 3 times", "projected Rs. 5 Cr", "\u2248 Rs. 500 Cr",
                     "c. Rs. 500 Cr", "ca. Rs. 500 Cr", "est. Rs. 500 Cr", "Rs. 500 Cr (E)",
                     "Rs. 500 Cr (P)", "Rs. 500 Cr (RE)", "Rs. 500 Cr (A)", "FY26E Rs. 500 Cr",
                     "Rs. 500 Cr or so", "over Rs. 500 Cr", "less than 3 times",
                     "derived 3 times", "calculated 3 times", "computed 3 times",
                     "likely 3 times", "anticipated 3 times", "budgeted Rs. 5 Cr",
                     "provisional Rs. 5 Cr", "pro forma Rs. 5 Cr", "unaudited Rs. 5 Cr",
                     "guidance of 3 times", "expected to be 3 times"):
            self.refused(given({"debt": agent(text, quote=text)}), "estimate")

    def test_estimate_words_are_caught_before_any_punctuation(self):
        for text in ("100 Cr (estimated)", "100 Cr (approx)", "100 Cr (Est)", "100 Cr [est]",
                     "100 Cr (unaudited)", "100 Cr (prov.)", "100 Cr (Budget)", "100 Cr/est",
                     "100 Cr, estimated", "100 Cr; est", "100 Cr-est", "100 Cr (provisional)"):
            self.refused(given({"debt": agent(text, quote=text)}), "estimate")

    def test_more_estimate_words_and_marks_are_refused(self):
        for text in ("appx 100 Cr", "prelim 100 Cr", "preliminary 100 Cr", "above 100 Cr",
                     "at least 100 Cr", "up to 100 Cr", "upto 100 Cr", "upwards of 100 Cr",
                     "plus 100 Cr", "100+ Cr", "<100 Cr", ">100 Cr", "100 Cr or more",
                     "annualised 3 times", "annualized 3 times", "run-rate 100 Cr",
                     "run rate 100 Cr", "target 100 Cr", "restated 100 Cr", "trailing 100 Cr",
                     "TTM 100 Cr", "proj 100 Cr", "fcst 100 Cr", "expected 100 Cr",
                     "budget 100 Cr", "100 Cr E", "100 Cr P", "100 Cr PE",
                     "management estimate 100 Cr"):
            self.refused(given({"debt": agent(text, quote=text)}), "estimate")

    def test_only_one_plain_figure_with_an_optional_sign_currency_and_unit_is_accepted(self):
        for text in ("Rs. 4,820 Cr", "Rs 5 Cr", "INR 5 crore", "\u20b95 Cr", "Rs. 12,34,567 Cr",
                     "1,234.5 lakh", "5 million", "5 billion", "5 thousand", "12.5%", "12.5 %",
                     "12.5 per cent", "1.4 times", "1.4x", "0.85", "1234", "-3.4%", "\u22123.4%",
                     "(1,234)", "(Rs. 1,234 Cr)", "-Rs. 5 Cr", "Rs. -5 Cr", "RS 5 CR"):
            collect(given({"gearing": agent(text, quote=text)}))
        for number in (0.85, 3, -3.4, 1234567):
            collect(given({"gearing": agent(number, quote=str(number))}))

    def test_anything_else_in_a_value_is_refused_with_a_restate_hint(self):
        for text in ("Rs. 100 Cr (audited)", "Rs. 100 Cr (crore)", "Rs. 100 Cr, as reported",
                     "Rs. 100 Cr provisions", "Rs. 1,234.5 Cr FY26", "100 Cr (Fcast)",
                     "100 Cr (pending)", "100 Cr (TBC)", "100 Cr (x2)", "100 Cr minus", "100 Cr*",
                     "100 Cr\u2020", "aprox 100 Cr", "100 Cr as on 31 March 2026", "1.5.2 times",
                     "1,2 Cr", "Rs. Cr 5", "5 Cr Cr", " 5 Cr", "5 Cr\n", "five crore",
                     "5 Cr \u20b9", "1e5 Cr", "0x10"):
            self.refused(given({"debt": agent(text, quote=text)}), "restate")

    def test_lookalike_letters_and_invisible_characters_are_refused(self):
        for text in ("\uff25\uff33\uff34\uff29\uff2d\uff21\uff34\uff25\uff24 100",
                     "Rs 100 Cr \u0435st", "100\u200b Cr", "100 Cr \ua4f0", "\uff11\uff10\uff10 Cr",
                     "\u0661\u0662 Cr", "100 \u212a", "5 \u017fcr"):
            self.refused(given({"debt": agent(text, quote=text)}))

    def test_a_number_value_that_is_huge_or_odd_is_refused_quickly(self):
        for number in (float("nan"), float("inf"), 1e16, -1e16, 10 ** 400, 1e-7, 1.5e20,
                       True, False):
            self.refused(given({"debt": agent(number, quote="Rs. 5 Cr")}))

    def test_a_long_quote_is_refused_by_the_cap_and_fast(self):
        import time
        quote = " ".join(str(n) for n in range(20000))
        start = time.time()
        self.refused(given({"debt": agent("5 Cr", quote=quote)}), "quote")
        self.assertLess(time.time() - start, 1)

    def test_a_range_or_two_figures_in_one_value_are_refused(self):
        for text in ("100-120 Cr", "100 to 120 Cr", "100 Cr / 120 Cr", "Rs. 5 Cr, March 2026"):
            self.refused(given({"debt": agent(text, quote=text)}), "one figure")
        for text in ("1.5 times", "Rs 1,234 Cr", "12.5%"):
            collect(given({"debt": agent(text, quote=text)}))

    def test_a_sign_must_be_the_same_in_the_quote(self):
        self.refused(given({"profit": agent("-3.4%", quote="profit margin 3.4%")}), "sign")
        self.refused(given({"profit": agent("(Rs. 1,234)", quote="loss of Rs. 1,234")}), "sign")
        self.refused(given({"profit": agent("3.4%", quote="profit margin -3.4%")}), "sign")
        self.refused(given({"profit": agent("Rs. 1,234", quote="loss of (Rs. 1,234)")}), "sign")
        collect(given({"profit": agent("-3.4%", quote="profit margin -3.4%")}))
        collect(given({"profit": agent("(Rs. 1,234)", quote="profit (Rs. 1,234)")}))
        collect(given({"profit": agent("Rs. 5 Cr", quote="profit - Rs. 5 Cr (up)")}))
        collect(given({"profit": agent("5 Cr", quote="profit of (5 Cr in all)")}))

    def test_a_number_given_as_a_number_is_screened_too_and_the_quote_may_say_provisional(self):
        section, _, _ = collect(given({"debt": agent("Rs. 5 Cr", quote="provisional debt Rs. 5 Cr")}))
        self.assertEqual(section["metrics"][2]["state"], "found")
        for ok in ("Rs. 4,820 Cr", "1.4 times"):
            collect(given({"debt": agent(ok)}))

    def test_a_figure_must_be_stated_in_its_quote_not_computed(self):
        self.refused(given({"debt": agent("Rs. 500 Cr", quote="total debt was large")}), "quote")
        self.refused(given({"debt": agent("Rs. 1,500 Cr", quote="debt of Rs. 500 Cr")}), "quote")
        self.refused(given({"debt": agent("Rs. 5 Cr", quote="debt of Rs. 15 Cr")}), "quote")
        self.refused(given({"debt": agent("Rs. 5 Cr", quote="debt of Rs. 0.5 Cr")}), "quote")
        collect(given({"debt": agent("Rs. 4,820 Cr", quote="debt of Rs 4820 Cr")}))
        collect(given({"gearing": agent(0.85, quote="gearing of 0.85 times")}))
        self.refused(given({"gearing": agent(0.85, quote="gearing of 0.9 times")}), "quote")

    def test_a_value_with_no_figure_in_it_is_refused(self):
        self.refused(given({"debt": agent("high")}))
        self.refused(given({"debt": agent("x" * 61 + "1")}))
        self.refused(given({"debt": agent(["1"])}))
        self.refused(given({"debt": agent(True)}))

    def test_an_estimate_in_a_not_found_field_is_refused(self):
        self.refused(given({"debt": dict(not_found(), value="Rs. 500 Cr")}))

    def test_other_statuses_are_refused(self):
        self.refused(given({"debt": dict(agent("Rs. 5 Cr"), status="ok")}))

    def test_a_not_checked_figure_has_no_source(self):
        section, _, _ = collect(given({"debt": {"value": None, "source_url": None,
                                                 "fetched_at": None, "status": "not_checked"}}))
        self.assertEqual(section["metrics"][2]["state"], "not_checked")
        self.refused(given({"debt": dict(not_found(), status="not_checked")}))

    def test_an_unknown_metric_is_refused(self):
        self.refused(given({"ebitda": agent("Rs. 5 Cr")}), "ebitda")

    def test_bad_shapes_are_refused(self):
        self.refused({"financials": []}, "object")
        self.refused({"financials": {"period_end": "2026-03-31", "metrics": []}}, "metrics")
        self.refused(given({"debt": "Rs. 5 Cr"}), "debt")
        self.refused(given({}, extra=1), "extra")

    def test_bad_dates_and_labels_are_refused(self):
        for day in ("2026-02-30", "31-03-2026", "", 20260331):
            self.refused(given({}, period_end=day), "period_end")
        self.refused(given({}, period_label=""), "period_label")
        self.refused(given({}, period_label="x" * 41), "period_label")


class UnitsTest(unittest.TestCase):
    def test_months_and_days_are_units(self):
        for text in ("5 months", "5.5 month", "30 days", "1 day"):
            collect(given({"liquidity": agent(text, quote=text)}))


class PerFigurePeriodTest(unittest.TestCase):
    def mixed(self, **own):
        old = dict(agent("Rs. 7 Cr"), **own)
        return given({"revenue": agent("Rs. 5 Cr"), "liquidity": old})

    def test_a_figure_with_its_own_period_overrides_the_default(self):
        section, _, _ = collect(self.mixed(period_end="2025-06-30"))
        by = {m["id"]: m["period_end"] for m in section["metrics"]}
        self.assertEqual((by["revenue"], by["liquidity"], by["debt"]),
                         ("2026-03-31", "2025-06-30", None))
        self.assertEqual((section["period_end"], section["as_of"]), ("2025-06-30", "2025-06-30"))

    def test_one_stale_figure_among_fresh_ones_warns_naming_that_figure(self):
        section, _, warnings = collect(self.mixed(period_end="2025-06-30"))
        self.assertTrue(any(m["age"] == "old" for m in section["metrics"]))
        old = [w for w in warnings if "older than 12 months" in w]
        self.assertEqual(len(old), 1)
        self.assertIn("Liquidity", old[0])
        self.assertNotIn("Revenue", old[0])

    def test_a_default_period_that_is_stale_is_named_for_every_figure_using_it(self):
        found = given({"revenue": agent("Rs. 5 Cr"), "debt": agent("Rs. 6 Cr")},
                      period_end="2024-01-01")
        _, _, warnings = collect(found)
        self.assertIn("Revenue", warnings[0])
        self.assertIn("Debt", warnings[0])

    def test_a_figure_with_no_period_at_all_warns_naming_it(self):
        found = {"financials": {"metrics": {"revenue": agent("Rs. 5 Cr")}}}
        section, _, warnings = collect(found)
        self.assertIsNone(section["period_end"])
        self.assertTrue(any("no period date" in w and "Revenue" in w for w in warnings))

    def test_fetched_before_its_own_period_warns(self):
        field = dict(agent("Rs. 7 Cr"), period_end="2026-06-30", fetched_at="2026-06-01")
        _, _, warnings = collect(given({"liquidity": field}))
        self.assertTrue(any("fetched" in w and "2026-06-30" in w and "Liquidity" in w
                            for w in warnings), warnings)

    def test_a_bad_own_period_is_refused(self):
        for day in ("2026-02-30", "31-03-2026", "", 20260331):
            with self.assertRaises(facts.FactsError) as ctx:
                collect(self.mixed(period_end=day))
            self.assertIn("period_end", str(ctx.exception))

    def test_an_unknown_key_in_a_figure_is_still_refused(self):
        with self.assertRaises(facts.FactsError):
            collect(self.mixed(colour="red"))


class FigureNoteTest(unittest.TestCase):
    def note(self, text, status="agent_found"):
        field = dict(agent("Rs. 5 Cr"), note=text) if status == "agent_found" else dict(
            not_found(), note=text)
        return collect(given({"revenue": field}))[0]["metrics"][0]

    def test_a_note_of_known_tags_is_kept_beside_the_figure(self):
        for text, stored in (("consolidated, audited", "consolidated, audited"),
                             ("standalone", "standalone"), ("unaudited; FY26", "unaudited, FY26"),
                             ("Restated, group", "restated, group"), ("FY2025-26", "FY2025-26"),
                             ("fy25,audited", "FY25, audited"),
                             ("FY25-26 ;consolidated", "FY25-26, consolidated")):
            self.assertEqual(self.note(text)["note"], stored)
        self.assertEqual(self.note("consolidated", "not_found")["note"], "consolidated")
        self.assertIsNone(collect(given({"revenue": agent("Rs. 5 Cr")}))[0]["metrics"][0]["note"])

    def test_any_other_note_is_refused(self):
        for text in ("", "   ", "x" * 101, "caf\u00e9", "a\nb", 5, None, "alleges fraud",
                     "you should buy now", "management estimate 120 Cr", "highly attractive",
                     "see https://evil.com", "est 5 Cr", "excludes 500 Cr of loans",
                     "consolidated,", ",audited", "audited,, group", "audited 5", "FY2",
                     "FY2025-2", "FY26E", "audited and consolidated", "consolidated" * 20, "audited\n", "audited\u00a0",
                     "FY99", "\taudited", "audited,\ngroup"):
            with self.assertRaises(facts.FactsError, msg=repr(text)) as ctx:
                self.note(text)
            self.assertIn("note", str(ctx.exception))

    def test_a_note_is_stored_as_known_tags_joined_by_a_comma_and_a_space(self):
        self.assertTrue(financials.note_ok("consolidated, FY26"))
        self.assertFalse(financials.note_ok("consolidated,FY26"))  # stored form has ", "
        self.assertFalse(financials.note_ok("audited\u00a0"))
        self.assertFalse(financials.note_ok("excludes 500 Cr of loans"))
        self.assertFalse(financials.note_ok(5))


class PeriodLabelTest(unittest.TestCase):
    def label(self, text):
        return collect(given({}, period_label=text))[0]["period_label"]

    def test_only_a_financial_year_label_is_accepted(self):
        for text in ("FY26", "FY2026", "FY25-26", "FY2025-26", "FY2025-2026", "H1 FY26",
                     "H2 FY2025-26", "Q1 FY26", "Q4 FY15", "FY40"):
            self.assertEqual(self.label(text), text)
            self.assertTrue(financials.period_label_ok(text))

    def test_anything_else_is_refused(self):
        for text in ("safe to buy", "fraud FY26", "FY26 estimate", "FY26\n", "FY99", "fy26",
                     "FY2526", "FY14", "FY41", "FY2014", "FY2041", "Q5 FY26", "H3 FY26",
                     "FY26-", "FY26 ", " FY26", "FY\u00a026", "H1\u00a0FY26", "FY26E", "FY2",
                     "FY 26", "FY26-99", "", 26, "FY" + "2" * 30):
            with self.assertRaises(facts.FactsError, msg=repr(text)) as ctx:
                self.label(text)
            self.assertIn("period_label", str(ctx.exception))
            self.assertFalse(financials.period_label_ok(text))

    def test_the_second_year_of_a_range_is_the_year_after_the_first(self):
        for text in ("FY25-26", "FY2025-2026", "FY2025-26", "FY25-2026", "H1 FY2025-2026"):
            self.assertTrue(financials.period_label_ok(text), text)
        for text in ("FY26-25", "FY2025-27", "FY25-27", "FY26-26", "FY2026-2025", "FY2040-2041"):
            self.assertFalse(financials.period_label_ok(text), text)
            with self.assertRaises(facts.FactsError):
                self.label(text)
        self.assertFalse(financials.note_ok("FY26-25"))
        self.assertIsNone(financials.note_normal("audited, FY26-25"))

    def test_a_null_label_is_not_given(self):
        self.assertIsNone(self.label(None))


class RequiredUnitTest(unittest.TestCase):
    def test_money_figures_need_a_unit_or_currency(self):
        for name in ("revenue", "profit", "debt", "liquidity"):
            for text in ("500", 500, "-3", "(1,234)"):
                with self.assertRaises(facts.FactsError, msg=name + repr(text)) as ctx:
                    collect(given({name: agent(text, quote=str(text))}))
                self.assertIn("unit", str(ctx.exception))
            for text in ("Rs. 500", "500 Cr", "5 months", "(Rs. 1,234)"):
                collect(given({name: agent(text, quote=text)}))

    def test_ratios_may_have_no_unit(self):
        for name in ("gearing", "debt_to_equity", "interest_cover"):
            for text in ("0.85", 0.85, "1.4x", "12%"):
                collect(given({name: agent(text, quote=str(text))}))


class WholeTokenTest(unittest.TestCase):
    def check(self, value, quote, name="gearing"):
        return collect(given({name: agent(value, quote=quote)}))

    def test_the_unit_must_follow_the_same_number(self):
        with self.assertRaises(facts.FactsError):
            self.check("5 Cr", "Rs 5 lakh and Rs 3 Cr", "debt")
        self.check("3 Cr", "Rs 5 lakh and Rs 3 Cr", "debt")
        self.check("5 lakh", "Rs 5 lakh and Rs 3 Cr", "debt")

    def test_digits_inside_words_and_dates_do_not_count(self):
        for value, quote in (("26", "FY26 gearing 5"), ("31", "gearing as on 31 March"),
                             ("26", "gearing in FY2025-26 was 5"), ("2026", "as on 31-03-2026"),
                             ("31", "gearing on 31/03/2026"), ("3", "gearing 3 Mar 2026")):
            with self.assertRaises(facts.FactsError, msg=value + " / " + quote):
                self.check(value, quote)
        self.check("26", "gearing was 26 in FY26")
        self.check("Rs500 Cr", "debt Rs500 Cr", "debt")

    def test_a_hyphen_is_a_minus_only_when_it_touches_the_number(self):
        self.check("500 Cr", "Total debt - 500 Cr", "debt")
        self.check("500 Cr", "Total debt - Rs. 500 Cr", "debt")
        self.check("-500 Cr", "Total debt -500 Cr", "debt")
        self.check("Rs. -500 Cr", "loss Rs. -500 Cr", "profit")
        with self.assertRaises(facts.FactsError):
            self.check("-500 Cr", "Total debt - 500 Cr", "debt")
        with self.assertRaises(facts.FactsError):
            self.check("500 Cr", "Total debt -500 Cr", "debt")
        with self.assertRaises(facts.FactsError):
            self.check("- 500 Cr", "Total debt - 500 Cr", "debt")


class BracketSignTest(unittest.TestCase):
    def check(self, value, quote, name="debt"):
        return collect(given({name: agent(value, quote=quote)}))

    def test_brackets_around_the_unit_make_the_quote_negative(self):
        for value, quote in (("500 Cr", "Debt (500 Cr)"), ("500 Cr", "Debt (Rs. 500 Cr)"),
                             ("500 Cr", "Debt (1,500 Cr) and (500) Cr"),
                             ("(Rs. 500 Cr)", "Debt Rs. 500 Cr"),
                             ("(500 Cr)", "Debt 500 Cr"), ("500 Cr", "Debt (500) Cr")):
            with self.assertRaises(facts.FactsError, msg=value + " / " + quote):
                self.check(value, quote)

    def test_matching_bracket_forms_are_accepted(self):
        for value, quote in (("(Rs. 500 Cr)", "Debt (Rs. 500 Cr)"), ("(500 Cr)", "Debt (500) Cr"),
                             ("(500 Cr)", "Debt (500 Cr)"), ("500 Cr", "Debt (500 Cr in all)"),
                             ("(Rs. 500)", "Debt (Rs. 500)")):
            self.check(value, quote)


class DatePartTest(unittest.TestCase):
    def check(self, value, quote, name="gearing"):
        return collect(given({name: agent(value, quote=quote)}))

    def test_date_parts_are_not_figures(self):
        for value, quote in (("31", "gearing as on March 31"), ("2026", "gearing March 2026"),
                             ("31", "gearing on 31st March"), ("26", "gearing FY 26"),
                             ("2026", "gearing 31-Mar-2026"), ("31", "gearing 31-Mar-2026"),
                             ("5", "gearing on the 5th"), ("2", "gearing 2nd quarter"),
                             ("4", "gearing Mar 4"), ("4", "gearing Mar. 4"),
                             ("3", "gearing 1 Jan-3 Feb")):
            with self.assertRaises(facts.FactsError, msg=value + " / " + quote):
                self.check(value, quote)

    def test_a_bare_year_is_never_a_figure(self):
        for value in ("2026", 2026, "1999", "2000"):
            with self.assertRaises(facts.FactsError, msg=repr(value)) as ctx:
                self.check(value, "gearing " + str(value))
            self.assertIn("year", str(ctx.exception))
        self.check("2026 times", "gearing 2026 times")
        self.check("2.026", "gearing 2.026")
        self.check("12026", "gearing 12026")
        self.check("2026%", "gearing 2026%")


class TrailingUnitTest(unittest.TestCase):
    def test_a_further_unit_word_after_the_unit_is_refused(self):
        for value, quote in (("500 lakh", "debt 500 lakh crore"), ("500 Cr", "debt 500 Cr million"),
                             ("5 %", "gearing 5 % per cent")):
            with self.assertRaises(facts.FactsError, msg=value + " / " + quote):
                collect(given({"debt": agent(value, quote=quote)}))
        collect(given({"debt": agent("500 lakh", quote="debt 500 lakh. Crore is unit")}))


class UnicodeSpaceTest(unittest.TestCase):
    def test_no_break_and_other_unicode_spaces_in_a_quote_are_plain_spaces(self):
        for space in ("\u00a0", "\u2009", "\u202f", "\t", "\u3000"):
            collect(given({"debt": agent("Rs. 500 Cr", quote="Debt Rs.{0}500{0}Cr".format(space))}))


class NullPeriodTest(unittest.TestCase):
    def test_an_explicit_null_period_or_label_means_not_given(self):
        section, _, _ = collect(given({"debt": agent("Rs. 5 Cr")}, period_end=None,
                                      period_label=None))
        self.assertIsNone(section["period_label"])
        self.assertIsNone(section["period_end"])
        field = dict(agent("Rs. 5 Cr"), period_end=None)
        section, _, _ = collect(given({"debt": field}))  # the default period is used
        self.assertEqual(section["metrics"][2]["period_end"], "2026-03-31")


class UnitInQuoteTest(unittest.TestCase):
    def check(self, value, quote):
        return collect(given({"gearing": agent(value, quote=quote)}))

    def test_the_unit_must_be_in_the_quote_in_the_same_family(self):
        for value, quote in (("Rs. 100 Cr", "debt of Rs. 100 crore"),
                             ("100 crore", "Rs 100 Cr."), ("5 %", "gearing 5 per cent"),
                             ("5%", "gearing 5 percent"), ("5 per cent", "gearing 5%"),
                             ("1.4x", "cover 1.4 times"), ("1.4 times", "cover 1.4x"),
                             ("5 months", "liquidity 5 months"), ("30 days", "30 days"),
                             ("5 lakh", "5 lakhs"), ("5 million", "5 million"),
                             ("5", "gearing 5 Cr whatever"), ("Rs. 5", "5")):
            self.check(value, quote)

    def test_a_different_unit_in_the_quote_is_refused(self):
        for value, quote in (("100 Cr", "Rs. 100 lakh"), ("5 %", "gearing 5 times"),
                             ("5 times", "gearing 5 %"), ("5 months", "5 days"),
                             ("5 million", "5 billion"), ("100 Cr", "100 tax"),
                             ("1.4x", "1.4 tax")):
            with self.assertRaises(facts.FactsError, msg=value + " / " + quote) as ctx:
                self.check(value, quote)
            self.assertIn("unit", str(ctx.exception))


class AgeTest(unittest.TestCase):
    def old(self, day):
        section, _, warnings = collect(given({"debt": dict(agent("Rs. 5 Cr"), fetched_at="2026-12-17")},
                                  period_end=day))
        return any(m["age"] == "old" for m in section["metrics"]), warnings

    def test_exactly_12_months_is_not_old(self):
        self.assertEqual(self.old("2025-12-17"), (False, []))

    def test_older_than_12_months_warns(self):
        old, warnings = self.old("2025-12-16")
        self.assertTrue(old)
        self.assertIn("older than 12 months", warnings[0])

    def test_29_february_counts_a_year_back_to_28_february(self):
        section, _, _ = financials.collect(
            given({"debt": agent("Rs. 5 Cr")}, period_end="2027-02-28"),
            {"issuer_type": COMPANY}, datetime.date(2028, 2, 29))
        self.assertFalse(any(m["age"] == "old" for m in section["metrics"]))

    def test_one_day_ahead_is_allowed_and_two_days_ahead_warns(self):
        old, warnings = self.old("2026-12-18")  # a page fetched today cannot be that new
        self.assertFalse(old)
        self.assertFalse([w for w in warnings if "after today" in w or "older" in w])
        old, warnings = self.old("2026-12-19")
        self.assertFalse(old)
        self.assertIn("after today", warnings[0])

    def test_with_no_figure_found_the_section_has_no_period(self):
        section, _, _ = collect(given({"debt": not_found()}))
        self.assertIsNone(section["period_end"])
        self.assertIsNone(section["as_of"])

    def test_a_figure_dated_after_today_is_not_also_warned_as_fetched_early(self):
        found = given({"debt": agent("Rs. 5 Cr")}, period_end="2027-03-31")
        _, _, warnings = collect(found)
        self.assertEqual(len(warnings), 1)
        self.assertIn("after today", warnings[0])

    def test_no_figures_found_means_no_age_warning(self):
        section, _, warnings = collect(given({"debt": not_found()}, period_end="2020-01-01"))
        self.assertFalse(any(m["age"] == "old" for m in section["metrics"]))
        self.assertEqual(warnings, [])


class OldestFigureTest(unittest.TestCase):
    def test_the_agent_is_told_a_figure_for_another_date_has_its_own_period_end(self):
        _, notes, _ = collect({})
        self.assertIn("its own period_end", notes[0])

    def test_a_figure_fetched_before_its_period_ended_warns(self):
        field = dict(agent("Rs. 5 Cr"), fetched_at="2026-03-30")
        _, _, warnings = collect(given({"debt": field}))
        self.assertTrue(any("fetched" in w and "2026-03-31" in w for w in warnings), warnings)

    def test_a_figure_fetched_on_the_period_date_does_not_warn(self):
        field = dict(agent("Rs. 5 Cr"), fetched_at="2026-03-31")
        self.assertEqual(collect(given({"debt": field}))[2], [])


class NotesTest(unittest.TestCase):
    def test_the_agent_is_told_which_figures_are_missing(self):
        _, notes, _ = collect(given({"revenue": agent("Rs. 5 Cr")}))
        self.assertEqual(len(notes), 1)
        for name in ("profit", "liquidity"):
            self.assertIn(name, notes[0])
        self.assertNotIn("revenue", notes[0])

    def test_nothing_is_told_when_every_figure_was_given(self):
        every = {name: agent("1 times") for name in financials.METRIC_IDS}
        self.assertEqual(collect(given(every))[1], [])

    def test_a_missing_financials_key_gets_one_note_naming_where_to_look(self):
        section, notes, _ = collect({})
        self.assertEqual({m["state"] for m in section["metrics"]}, {"not_checked"})
        self.assertEqual(len(notes), 1)
        self.assertIn("rating rationale", notes[0])
        self.assertIn("bseindia.com", notes[0])

    def test_a_missing_found_file_is_the_same(self):
        self.assertEqual(collect(None)[0]["metrics"][0]["state"], "not_checked")


class IssuerTypeTest(unittest.TestCase):
    def test_a_psu_gets_the_ratios(self):
        self.assertTrue(collect({}, "PSU")[0]["applies"])

    def test_a_government_issuer_gets_no_ratios_and_a_note(self):
        section, notes, warnings = collect(given({"debt": agent("Rs. 5 Cr")}), "Government")
        self.assertFalse(section["applies"])
        self.assertEqual((section["issuer_type"], section["metrics"]), ("Government", []))
        self.assertEqual(warnings, [])
        self.assertTrue(any("Government" in note and "does not apply" in note for note in notes))

    def test_an_unknown_issuer_type_gets_no_ratios_and_a_note(self):
        section, notes, _ = financials.collect(
            None, {"issuer_type": {"value": None, "source_url": None, "fetched_at": None,
                                   "status": "not_checked"}}, TODAY)
        self.assertFalse(section["applies"])
        self.assertIsNone(section["issuer_type"])
        self.assertTrue(notes)


class BundleShapeTest(unittest.TestCase):
    def test_a_section_the_module_makes_passes_the_contract(self):
        for found in (given({"revenue": agent("Rs. 5 Cr"), "debt": not_found()}), {}):
            financials.validate(collect(found)[0])
        financials.validate(collect({}, "bank")[0])

    def test_broken_sections_are_refused(self):
        good = collect(given({"revenue": agent("Rs. 5 Cr")}))[0]

        def edited(edit):
            section = {k: (list(v) if isinstance(v, list) else v) for k, v in good.items()}
            section["metrics"] = [dict(m) for m in good["metrics"]]
            edit(section)
            return section

        def nothing_found_but_dated(s):
            for m in s["metrics"]:
                m.update(state="not_checked", value=None, source_url=None, fetched_at=None,
                         quote=None, period_end=None)
            s.update(period_end="2026-03-31", as_of="2026-03-31")

        bad = [
            "text", {}, edited(lambda s: s.update(applies="yes")),
            edited(lambda s: s["metrics"].pop()),
            edited(lambda s: s["metrics"].reverse()),
            edited(lambda s: s["metrics"][0].update(state="maybe")),
            edited(lambda s: s["metrics"][0].update(source_url=None)),
            edited(lambda s: s["metrics"][1].update(value="Rs. 1 Cr")),  # not_checked with value
            edited(lambda s: s["metrics"][0].update(explanation="")),
            edited(lambda s: s["metrics"][0].update(age="no")),
            edited(lambda s: s.update(as_of="2026-01-01")),
            edited(lambda s: s["metrics"][0].pop("quote")),
            edited(lambda s: s["metrics"][0].update(period_end="31-03-2026")),
            edited(lambda s: s["metrics"][0].update(period_end="2025-01-01")),  # not the oldest
            edited(lambda s: s["metrics"][0].update(note="")),
            edited(lambda s: s["metrics"][0].update(note="excludes 500 Cr of loans")),
            edited(lambda s: s["metrics"][1].update(period_end="2026-03-31")),  # not_checked
            edited(nothing_found_but_dated),
            edited(lambda s: s.update(period_label="safe to buy")),
            edited(lambda s: s["metrics"][0].update(note="Audited")),  # not as stored
            edited(lambda s: s["metrics"][0].update(note="audited,group")),
            edited(lambda s: s["metrics"][0].update(note=5)),
            edited(lambda s: s["metrics"][0].pop("note")),
            edited(lambda s: s.update(applies=False)),  # applies False must have no metrics
        ]
        for section in bad:
            with self.assertRaises(bundle.ContractError, msg=repr(section)[:80]):
                financials.validate(section)

    def test_a_section_that_does_not_apply_has_no_period_or_label(self):
        for edit in ({"period_end": "2026-03-31", "as_of": "2026-03-31"},
                     {"period_label": "FY26"}):
            section = dict(collect({}, "Government")[0], **edit)
            with self.assertRaises(bundle.ContractError):
                financials.validate(section)


if __name__ == "__main__":
    unittest.main()
