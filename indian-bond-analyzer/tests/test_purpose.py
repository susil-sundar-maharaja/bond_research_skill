"""The issue purpose check: the Stated purpose against the financials and earlier issues
(synthetic test data throughout)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
from analyze import facts, purpose  # noqa: E402

BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/offer.pdf"
TODAY = datetime.date(2026, 12, 17)


def issuer(kind):
    return {"issuer_type": {"value": kind, "source_url": "https://x", "fetched_at": "2026-12-15",
                            "status": "agent_found", "quote": "q"}}


def obj(quote, share=None):
    item = {"quote": quote}
    if share is not None:
        item["share"] = share
    return item


def issue(date="2026-06-10", objects=None, size=None, url=BSE, **more):
    found = {"status": "agent_found", "source_url": url, "fetched_at": "2026-12-15",
             "issue_date": date,
             "objects": [obj("General corporate purposes")] if objects is None else list(objects)}
    if size:
        found["issue_size"] = {"value": size, "quote": "Base issue of {} in total".format(size)}
    found.update(more)
    return found


def not_found(url=BSE):
    return {"status": "not_found", "source_url": url, "fetched_at": "2026-12-15"}


def earlier(*issues):
    return {"status": "agent_found", "source_url": BSE, "fetched_at": "2026-12-15",
            "issues": list(issues)}


def fig(value, period_end, url=BSE):
    return {"status": "agent_found", "value": value, "source_url": url,
            "fetched_at": "2026-12-15", "period_end": period_end,
            "quote": "The amount for the year was {}".format(value)}


def given(this=None, earlier_issues=None, figures=None):
    section = {}
    if this is not None:
        section["this_issue"] = this
    if earlier_issues is not None:
        section["earlier_issues"] = earlier_issues
    if figures is not None:
        section["figures"] = figures
    return {"issue_purpose": section}


def collect(found, kind="normal company", **more):
    return purpose.collect(found, issuer(kind), TODAY, **more)


def check(section, name):
    return next(item for item in section["checks"] if item["id"] == name)


class ClassifyTest(unittest.TestCase):
    def test_each_class_is_found_from_its_words(self):
        cases = {
            "Capital expenditure for the new plant": ["growth_capex"],
            "Repayment of existing borrowings": ["refinancing"],
            "Funding working capital requirements": ["working_capital"],
            "Onward lending to our customers": ["onward_lending"],
            "General corporate purposes": ["general_corporate"],
        }
        for text, classes in cases.items():
            self.assertEqual(purpose.classify(text), classes, text)

    def test_an_object_can_have_several_classes_in_the_fixed_order(self):
        self.assertEqual(
            purpose.classify("General corporate purposes and prepayment of loans, and expansion"),
            ["growth_capex", "refinancing", "general_corporate"])

    def test_a_word_after_a_negation_in_the_same_clause_is_skipped(self):
        self.assertEqual(purpose.classify("Proceeds shall not be used for repayment of loans"), [])
        self.assertEqual(purpose.classify("No part is for capex, but for working capital"),
                         ["working_capital"])

    def test_a_negation_in_an_earlier_clause_does_not_skip_it(self):
        self.assertEqual(purpose.classify("Not for lending; repayment of loans"), ["refinancing"])

    def test_a_quantity_phrase_is_not_a_negation(self):
        for text, classes in {
            "Not exceeding 25% of the issue size for general corporate purposes":
                ["general_corporate"],
            "Not more than 30% for working capital": ["working_capital"],
            "Not less than 75% for onward lending": ["onward_lending"],
            "Up to 25% for general corporate purposes": ["general_corporate"],
            "Plant No 3 expansion": ["growth_capex"],
        }.items():
            self.assertEqual(purpose.classify(text), classes, text)

    def test_a_negation_before_a_use_skips_it(self):
        for text in ("Proceeds will not be used for working capital",
                     "No part of the proceeds shall be used for capex",
                     "Other than for repayment of loans", "Except repayment of loans",
                     "Neither repayment of loans nor capex",
                     "The issue shall not be utilised for onward lending"):
            self.assertEqual(purpose.classify(text), [], text)

    def test_more_forms_of_negation_before_a_use_skip_it(self):
        for text in ("shall not be directly or indirectly utilised for capital expenditure",
                     "cannot be used for capital expenditure",
                     "are not to be used for capital expenditure",
                     "does not intend to use the proceeds for capital expenditure",
                     "should not be utilised for capital expenditure",
                     "not utilised for capex",
                     "nothing for repayment of existing borrowings"):
            self.assertEqual(purpose.classify(text), [], text)
        self.assertEqual(purpose.classify("Working capital, and none towards refinancing"),
                         ["working_capital"])

    def test_a_colon_ends_a_clause_like_a_comma(self):
        self.assertEqual(purpose.classify("other than working capital: general corporate "
                                          "purposes"), ["general_corporate"])

    def test_growth_of_a_lenders_loans_is_onward_lending_not_growth_capex(self):
        for text in ("Growth of the loan book of the Company",
                     "Loan book growth of the Company",
                     "To support growth in AUM of the Company",
                     "Funding growth in assets under management",
                     "Growth in the loan portfolio",
                     "Growth in disbursements of the Company"):
            self.assertEqual(purpose.classify(text), ["onward_lending"], text)

    def test_business_growth_stays_growth_capex(self):
        for text in ("Business growth of the Company", "Growth and expansion of the Company",
                     "For growth of the business of the Company",
                     "Growth of the loan book and capital expenditure on branches"):
            self.assertIn("growth_capex", purpose.classify(text), text)

    def test_negated_lending_growth_is_skipped(self):
        self.assertEqual(purpose.classify("Not for growth of the loan book"), [])

    def test_financing_activities_alone_is_unclassified_but_with_lending_it_counts(self):
        self.assertEqual(purpose.classify("Financing activities of the Company"), [])
        self.assertEqual(purpose.classify("Lending and financing activities of the Company"),
                         ["onward_lending"])
        self.assertEqual(purpose.classify("Financing and lending activities of the Company"),
                         ["onward_lending"])

    def test_common_kid_wordings_are_classified(self):
        cases = {
            "Meeting the funding needs of the lending operations of the Company":
                ["onward_lending"],
            "Funding the lending business of the Company": ["onward_lending"],
            "On-lending to sub-borrowers of the Company": ["onward_lending"],
            "On lending to our customers": ["onward_lending"],
            "General business purposes": ["general_corporate"],
            "General purposes of the Company": ["general_corporate"],
            "To augment the long-term resources of the Company": [],
            "Augmenting long term resources of the Company": [],
        }
        for text, classes in cases.items():
            self.assertEqual(purpose.classify(text), classes, text)

    def test_more_quantity_phrasings_are_not_negations(self):
        cases = {
            "Not to exceed 25% for general corporate purposes": ["general_corporate"],
            "Not in excess of 25% towards general corporate purposes": ["general_corporate"],
            "Not at least 10% for capex": ["growth_capex"],
            "Up to 25% (not being more than) for general corporate purposes":
                ["general_corporate"],
            "Not later than 6 months, for working capital": ["working_capital"],
            "Amount not exceeded 25% for working capital": ["working_capital"],
        }
        for text, classes in cases.items():
            self.assertEqual(purpose.classify(text), classes, text)

    def test_a_negation_covers_every_use_listed_after_it_in_the_clause(self):
        for text in ("The proceeds shall not be used for capital expenditure or working capital",
                     "Other than repayment and working capital",
                     "No part of the proceeds will be utilised for repayment of loans or "
                     "general corporate purposes",
                     "Not for capex and repayment of loans",
                     "Nothing for repayment of existing borrowings"):
            self.assertEqual(purpose.classify(text), [], text)

    def test_a_negation_ends_at_a_new_positive_use_in_the_same_clause(self):
        self.assertEqual(
            purpose.classify("Funds not required for capex will be used for working capital"),
            ["working_capital"])
        self.assertEqual(
            purpose.classify("Amounts not needed for repayment shall be utilised for capex"),
            ["growth_capex"])
        self.assertEqual(
            purpose.classify("Not for lending, to be applied for working capital"),
            ["working_capital"])
        self.assertEqual(
            purpose.classify("Not required for capex but will be deployed towards "
                             "general corporate purposes and working capital"),
            ["working_capital", "general_corporate"])

    def test_words_inside_other_words_do_not_count(self):
        self.assertEqual(purpose.classify("Outgrowth of the regrowth programme"), [])

    def test_text_with_no_known_words_is_unclassified(self):
        self.assertEqual(purpose.classify("Payment of issue expenses"), [])


class NotGivenTest(unittest.TestCase):
    def test_no_issue_purpose_is_not_checked_and_every_check_cannot_verify(self):
        section, notes, warnings = collect({"isin": "X"})
        self.assertTrue(section["applies"])
        self.assertEqual(section["stated"]["state"], "not_checked")
        self.assertEqual(section["earlier_issues"]["state"], "not_checked")
        self.assertEqual([c["id"] for c in section["checks"]],
                         ["purpose_missing", "growth_not_seen", "refinancing_pattern",
                          "vague_purpose", "issues_with_negative_cash_flow"])
        self.assertEqual({c["state"] for c in section["checks"]}, {"cannot_verify"})
        self.assertEqual(warnings, [])
        self.assertEqual(len(notes), 1)
        for words in ("objects of the issue", "BSE", "CAPTCHA", "earlier issues", "capex",
                      "never estimated"):
            self.assertIn(words, notes[0])

    def test_a_government_issuer_does_not_apply_and_its_data_is_not_used(self):
        found = {"issue_purpose": {"this_issue": {"status": "not_checked"}}}
        section, notes, _ = collect(found, kind="Government")
        self.assertFalse(section["applies"])
        self.assertEqual(section["checks"], [])
        self.assertIn("credit analysis does not apply", notes[0])


class RefusedTest(unittest.TestCase):
    def refused(self, found, pattern):
        with self.assertRaisesRegex(facts.FactsError, pattern):
            collect(found)

    def test_unknown_keys_are_refused_at_every_level(self):
        self.refused({"issue_purpose": {"this_issue": not_found(), "extra": 1}}, "extra")
        self.refused(given(this=dict(issue(), mystery=1)), "mystery")
        self.refused(given(this=issue(objects=[dict(obj("Capex"), mystery=1)])), "mystery")
        self.refused(given(figures={"revenue": []}), "revenue")

    def test_a_source_off_the_allowed_sites_is_refused(self):
        self.refused(given(this=issue(url="https://example.com/offer.pdf")), "source_url")
        self.refused(given(this=not_found("https://example.com/offer.pdf")), "source_url")
        self.refused(given(figures={"capex": [fig("Rs 5 Cr", "2026-03-31",
                                                   url="https://example.com/x")]}), "source_url")

    def test_the_agencies_nse_and_sebi_are_allowed_sources(self):
        for url in ("https://www.nseindia.com/a.pdf", "https://www.sebi.gov.in/a.pdf",
                    "https://www.crisilratings.com/a.pdf"):
            collect(given(this=issue(url=url)))

    def test_an_issue_needs_a_date_that_is_not_after_tomorrow(self):
        self.refused(given(this=issue(date=None)), "issue_date")
        self.refused(given(this=issue(date="31-03-2026")), "issue_date")
        self.refused(given(this=issue(date="2999-01-01")), "after today")

    def test_dates_are_checked_against_the_run_day_not_the_clock(self):
        found = given(this=issue(date="2026-06-10", fetched_at="2026-06-01"))
        purpose.collect(found, issuer("normal company"), datetime.date(2026, 6, 9))  # tomorrow
        with self.assertRaisesRegex(facts.FactsError, "after today"):
            purpose.collect(found, issuer("normal company"), datetime.date(2026, 6, 8))

    def test_an_issue_size_must_be_above_zero(self):
        self.refused(given(this=issue(size="Rs 0 Cr")), "above zero")
        self.refused(given(this=issue(size="-Rs 5 Cr")), "above zero")

    def test_an_issue_needs_objects(self):
        self.refused(given(this=issue(objects=[])), "objects")

    def test_an_object_quote_must_be_short_text_without_advice(self):
        self.refused(given(this=issue(objects=[obj("x" * (bundle.MAX_QUOTE + 1))])), "quote")
        self.refused(given(this=issue(objects=[obj("  ")])), "quote")
        self.refused(given(this=issue(objects=[obj("You should buy this bond")])), "advice|buy")

    def test_a_share_must_be_a_percentage_or_a_money_figure_stated_in_its_quote(self):
        collect(given(this=issue(objects=[obj("Capex, 60% of the issue", "60%")])))
        collect(given(this=issue(objects=[obj("Capex, Rs 300 Cr of the issue", "Rs 300 Cr")])))
        self.refused(given(this=issue(objects=[obj("Capex, 60% of the issue", "70%")])),
                     "stated in the quote")
        self.refused(given(this=issue(objects=[obj("Capex, 60 times", "60 times")])),
                     "percentage|money")
        self.refused(given(this=issue(objects=[obj("Capex, Rs 300", "Rs 300")])), "unit")

    def test_an_issue_size_needs_a_unit_and_must_be_stated_in_its_quote(self):
        self.refused(given(this=issue(size="Rs 500")), "unit")
        bad = issue(size="Rs 500 Cr")
        bad["issue_size"]["quote"] = "Issue of Rs 600 Cr"
        self.refused(given(this=bad), "stated in the quote")

    def test_a_figure_needs_a_period_end_a_unit_and_its_value_in_its_quote(self):
        self.refused(given(figures={"capex": [dict(fig("Rs 5 Cr", "2026-03-31"),
                                                   period_end=None)]}), "period_end")
        self.refused(given(figures={"capex": [fig("5", "2026-03-31")]}), "unit")
        bad = fig("Rs 5 Cr", "2026-03-31")
        bad["quote"] = "Capex was Rs 6 Cr"
        self.refused(given(figures={"capex": [bad]}), "stated in the quote")
        self.refused(given(figures={"capex": [fig("Rs 5 Cr", "2999-03-31")]}), "after today")

    def test_a_figure_that_is_an_estimate_or_a_second_figure_for_a_period_is_refused(self):
        self.refused(given(figures={"capex": [fig("~Rs 5 Cr", "2026-03-31")]}), "estimate|plain")
        self.refused(given(figures={"capex": [fig("Rs 5 Cr", "2026-03-31"),
                                              fig("Rs 6 Cr", "2026-03-31")]}), "one figure")

    def test_earlier_issues_not_found_needs_a_source_and_no_issues(self):
        self.refused(given(earlier_issues={"status": "not_found", "source_url": None,
                                           "fetched_at": None}), "source_url")
        self.refused(given(earlier_issues=dict(not_found(), issues=[issue()])), "issues")
        self.refused(given(earlier_issues=earlier()), "issues")

    def test_a_not_checked_part_has_nothing_in_it(self):
        self.refused(given(this={"status": "not_checked", "issue_date": "2026-01-01"}),
                     "not_checked")
        self.refused(given(this={"status": "not_checked", "source_url": BSE}), "not_checked")

    def test_an_unknown_status_is_refused(self):
        self.refused(given(this=dict(issue(), status="ok")), "status")

    def test_words_that_accuse_in_an_object_value_are_refused(self):
        self.refused(given(this=issue(objects=[obj("Capex", "fraud%")])), "figure")


class StatedPurposeTest(unittest.TestCase):
    def test_the_stated_purpose_is_shown_with_its_source_objects_and_classes(self):
        found = given(this=issue(objects=[obj("Setting up a new unit, 60% of the issue", "60%"),
                                          obj("Repayment of existing borrowings"),
                                          obj("General corporate purposes")],
                                 size="Rs 500 Cr"))
        section, _, _ = collect(found)
        stated = section["stated"]
        self.assertEqual(stated["state"], "found")
        self.assertEqual((stated["source_url"], stated["fetched_at"], stated["issue_date"]),
                         (BSE, "2026-12-15", "2026-06-10"))
        self.assertEqual(stated["issue_size"]["value"], "Rs 500 Cr")
        self.assertEqual([o["classes"] for o in stated["objects"]],
                         [["growth_capex"], ["refinancing"], ["general_corporate"]])
        self.assertEqual(stated["objects"][0]["share"], "60%")
        self.assertEqual(stated["classes"], ["growth_capex", "refinancing", "general_corporate"])

    def test_an_object_with_no_known_words_is_shown_with_no_class(self):
        section, _, _ = collect(given(this=issue(objects=[obj("Payment of issue expenses")])))
        self.assertEqual(section["stated"]["objects"][0]["classes"], [])
        self.assertEqual(section["stated"]["classes"], [])

    def test_earlier_issues_are_listed_with_their_classes(self):
        found = given(this=issue(), earlier_issues=earlier(
            issue(date="2025-01-10", objects=[obj("Repayment of loans")], url=BSE)))
        section, _, _ = collect(found)
        old = section["earlier_issues"]
        self.assertEqual(old["state"], "found")
        self.assertEqual(old["issues"][0]["issue_date"], "2025-01-10")
        self.assertEqual(old["issues"][0]["classes"], ["refinancing"])
        self.assertEqual(old["issues"][0]["source_url"], BSE)

    def test_earlier_issues_not_found_means_there_are_none(self):
        section, _, _ = collect(given(this=issue(), earlier_issues=not_found()))
        self.assertEqual(section["earlier_issues"]["state"], "not_found")
        self.assertEqual(section["earlier_issues"]["issues"], [])


class OldFiguresWarningTest(unittest.TestCase):
    def test_a_newest_figure_older_than_twelve_months_is_warned(self):
        _, _, warnings = collect(growth())  # newest 2026-03-31: within 12 months of TODAY
        self.assertEqual(warnings, [])
        old = given(this=issue(), figures={"capex": [fig("Rs 5 Cr", "2025-06-30")],
                                           "debt": [fig("Rs 5 Cr", "2025-12-18")]})
        _, _, warnings = collect(old)
        self.assertEqual(warnings, [])  # 2025-12-18 is the newest and inside 12 months
        old["issue_purpose"]["figures"]["debt"] = [fig("Rs 5 Cr", "2025-03-31")]
        _, _, warnings = collect(old)
        self.assertEqual(len(warnings), 1)
        self.assertIn("2025-06-30", warnings[0])
        self.assertIn("older than 12 months", warnings[0])

    def test_no_figures_gives_no_warning(self):
        self.assertEqual(collect(given(this=issue()))[2], [])


class NotesTest(unittest.TestCase):
    def test_the_agent_is_asked_only_for_what_is_missing(self):
        _, notes, _ = collect(given(this=issue(), figures={"capex": [fig("Rs 5 Cr", "2025-03-31")]}))
        text = " ".join(notes)
        self.assertIn("earlier_issues", text)
        self.assertIn("debt, operating_cash_flow", text)
        self.assertNotIn("this_issue", text)

    def test_a_lender_is_not_asked_for_capex_or_cash_flow(self):
        _, notes, _ = collect(given(this=issue(), earlier_issues=not_found()), kind="NBFC")
        self.assertEqual(notes, [])


class PurposeMissingTest(unittest.TestCase):
    def test_an_offer_document_with_no_objects_is_flagged_with_the_document_as_evidence(self):
        section, _, _ = collect(given(this=not_found()))
        found = check(section, "purpose_missing")
        self.assertEqual(found["state"], "flagged")
        self.assertIn("does not state the purpose of the issue", found["fact"])
        self.assertEqual(found["evidence"][0]["source_url"], BSE)
        self.assertEqual(section["stated"]["state"], "not_found")

    def test_stated_objects_are_not_flagged(self):
        section, _, _ = collect(given(this=issue()))
        self.assertEqual(check(section, "purpose_missing")["state"], "not_flagged")

    def test_an_unread_offer_document_cannot_be_verified(self):
        section, notes, _ = collect(given(this={"status": "not_checked"}))
        self.assertEqual(check(section, "purpose_missing")["state"], "cannot_verify")
        self.assertTrue(check(section, "purpose_missing")["reason"])
        self.assertTrue(any("offer document" in note for note in notes))


class IssuerTypeTest(unittest.TestCase):
    def test_a_lender_has_no_capex_or_cash_flow_check(self):
        for kind in ("NBFC", "HFC", "bank"):
            section, _, _ = collect(given(this=issue()), kind=kind)
            for name in ("growth_not_seen", "issues_with_negative_cash_flow"):
                one = check(section, name)
                self.assertEqual(one["state"], "not_applicable", (kind, name))
                self.assertIn("lending is its business", one["reason"])
            self.assertEqual(check(section, "purpose_missing")["state"], "not_flagged")

    def test_an_unknown_issuer_type_cannot_verify_the_capex_and_cash_flow_checks(self):
        unknown = {"issuer_type": {"value": None, "source_url": None, "fetched_at": None,
                                   "status": "not_checked"}}
        section, _, _ = purpose.collect(given(this=issue(objects=[obj(CAPEX)])), unknown, TODAY)
        for name in ("growth_not_seen", "issues_with_negative_cash_flow"):
            one = check(section, name)
            self.assertEqual(one["state"], "cannot_verify")
            self.assertIn("Issuer type not known", one["reason"])
        self.assertEqual(check(section, "vague_purpose")["state"], "not_flagged")


GROWTH = "Capital expenditure for the new plant"


def growth(capex=("Rs 100 Cr", "Rs 105 Cr"), debt=("Rs 2,000 Cr", "Rs 1,900 Cr"),
           size="Rs 500 Cr", before="2025-03-31", after="2026-03-31", **more):
    figures = {}
    if capex:
        figures["capex"] = [fig(capex[0], before), fig(capex[1], after)]
    if debt:
        figures["debt"] = [fig(debt[0], before), fig(debt[1], after)]
    return given(this=issue(date="2025-06-10", objects=[obj(GROWTH)], size=size),
                 figures=figures, **more)


class GrowthNotSeenTest(unittest.TestCase):
    def run_check(self, found, **more):
        section, _, _ = collect(found, **more)
        return check(section, "growth_not_seen")

    def test_flagged_when_capex_stays_flat_and_old_debt_falls(self):
        one = self.run_check(growth())
        self.assertEqual(one["state"], "flagged")
        for stated in ("Rs 100 Cr", "Rs 105 Cr", "Rs 2,000 Cr", "Rs 1,900 Cr", "Rs 500 Cr"):
            self.assertIn(stated, one["fact"])
        self.assertIn("do not match", one["fact"])
        self.assertEqual(len(one["evidence"]), 5)
        self.assertTrue(all(item["source_url"] for item in one["evidence"]))
        self.assertIn(GROWTH, [item.get("quote") for item in one["evidence"]])
        self.assertEqual({item.get("period_end") for item in one["evidence"]} - {None},
                         {"2025-03-31", "2026-03-31"})

    def test_not_flagged_and_a_match_when_capex_rises_enough(self):
        one = self.run_check(growth(capex=("Rs 100 Cr", "Rs 130 Cr")))
        self.assertEqual(one["state"], "not_flagged")
        self.assertNotIn("do not match", one["fact"])

    def test_not_flagged_when_capex_is_flat_but_other_debt_did_not_fall(self):
        one = self.run_check(growth(debt=("Rs 2,000 Cr", "Rs 2,400 Cr")))
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("not seen", one["fact"])

    def test_a_threshold_can_be_overridden(self):
        one = self.run_check(growth(), thresholds={"capex_rise": 0.02})
        self.assertEqual(one["state"], "not_flagged")

    def test_amounts_in_different_units_are_compared_in_one_unit(self):
        one = self.run_check(growth(capex=("Rs 10,000 lakh", "Rs 105 Cr")))
        self.assertEqual(one["state"], "flagged")
        self.assertIn("Rs 10,000 lakh", one["fact"])

    def test_a_period_must_end_six_months_after_the_issue_to_count_as_after(self):
        for day in ("2025-06-10", "2025-06-20", "2025-12-09"):
            one = self.run_check(growth(after=day))
            self.assertEqual(one["state"], "cannot_verify", day)
            self.assertIn("too coarse", one["reason"])
        self.assertEqual(self.run_check(growth(after="2025-12-10"))["state"], "flagged")
        self.assertEqual(self.run_check(growth(after="2025-06-20"),
                                        thresholds={"after_min_months": 0})["state"], "flagged")

    def test_capex_that_is_zero_or_negative_before_the_issue_cannot_be_judged(self):
        for capex in (("Rs 0 Cr", "Rs 0 Cr"), ("-Rs 5 Cr", "Rs 10 Cr")):
            one = self.run_check(growth(capex=capex))
            self.assertEqual(one["state"], "cannot_verify", capex)
            self.assertIn("too coarse", one["reason"])

    def test_a_rise_exactly_at_the_threshold_is_not_a_rise(self):
        one = self.run_check(growth(capex=("Rs 100 Cr", "Rs 150 Cr")),
                             thresholds={"capex_rise": 0.5})
        self.assertEqual(one["state"], "flagged")

    def test_the_fact_has_no_agent_quote_and_no_bare_match(self):
        for found in (growth(), growth(capex=("Rs 100 Cr", "Rs 130 Cr")),
                      growth(debt=("Rs 2,000 Cr", "Rs 2,400 Cr"))):
            fact = self.run_check(found)["fact"]
            self.assertNotIn(GROWTH, fact)
            self.assertNotIn("'", fact)
            self.assertNotIn('"', fact)
            self.assertNotIn("financials match", fact)

    def test_a_rise_is_stated_with_what_the_check_does_not_show(self):
        fact = self.run_check(growth(capex=("Rs 100 Cr", "Rs 130 Cr")))["fact"]
        self.assertIn("Capex rose from Rs 100 Cr to Rs 130 Cr after the issue", fact)
        self.assertIn("does not trace where the money went", fact)

    def test_not_applicable_when_no_object_is_growth_or_capex(self):
        found = given(this=issue(objects=[obj("Repayment of existing borrowings")]))
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_applicable")
        self.assertIn("growth or capex", one["reason"])

    def test_cannot_verify_when_the_financials_are_too_coarse(self):
        cases = {
            "no issue size": growth(size=None),
            "no capex": growth(capex=None),
            "no debt": growth(debt=None),
            "no period after": growth(after="2024-03-31"),
            "periods too far apart": growth(before="2023-03-31", after="2026-03-31"),
        }
        for label, found in cases.items():
            one = self.run_check(found)
            self.assertEqual(one["state"], "cannot_verify", label)
            self.assertIn("too coarse", one["reason"], label)

    def test_capex_and_debt_periods_must_be_the_same(self):
        found = growth()
        found["issue_purpose"]["figures"]["debt"] = [fig("Rs 2,000 Cr", "2025-03-31"),
                                                    fig("Rs 1,900 Cr", "2026-09-30")]
        self.assertEqual(self.run_check(found)["state"], "cannot_verify")

    def test_the_nearest_periods_around_the_issue_date_are_used(self):
        found = growth()
        figures = found["issue_purpose"]["figures"]
        figures["capex"] += [fig("Rs 999 Cr", "2024-03-31"), fig("Rs 999 Cr", "2026-09-30")]
        figures["debt"] += [fig("Rs 1 Cr", "2024-03-31"), fig("Rs 1 Cr", "2026-09-30")]
        self.assertEqual(self.run_check(found)["state"], "flagged")


REPAY = "Repayment of existing borrowings"
CAPEX = "Capital expenditure for the new plant"


def history(this_date, *old, this_object=REPAY):
    """This issue and earlier issues, each (date, object quote)."""
    return given(this=issue(date=this_date, objects=[obj(this_object)]),
                 earlier_issues=earlier(*[issue(date=day, objects=[obj(text)])
                                          for day, text in old]))


class RefinancingPatternTest(unittest.TestCase):
    def run_check(self, found, kind="normal company", **more):
        section, _, _ = collect(found, kind=kind, **more)
        return check(section, "refinancing_pattern")

    def test_flagged_when_most_issues_over_several_years_repay_borrowing(self):
        found = history("2025-06-10", ("2023-01-10", REPAY), ("2024-03-10", "Refinancing of debt"))
        one = self.run_check(found)
        self.assertEqual(one["state"], "flagged")
        self.assertIn("3 of 3 issues", one["fact"])
        self.assertEqual(len(one["evidence"]), 3)
        self.assertEqual({item["issue_date"] for item in one["evidence"]},
                         {"2023-01-10", "2024-03-10", "2025-06-10"})
        self.assertIn(REPAY, [item["quote"] for item in one["evidence"]])

    def test_it_applies_to_a_lender_too(self):
        found = history("2025-06-10", ("2023-01-10", REPAY), ("2024-03-10", REPAY))
        self.assertEqual(self.run_check(found, kind="NBFC")["state"], "flagged")

    def test_not_flagged_when_only_a_minority_of_issues_repay_borrowing(self):
        found = history("2025-06-10", ("2023-01-10", CAPEX), ("2024-03-10", CAPEX),
                        this_object=REPAY)
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("1 of 3 issues", one["fact"])

    def test_exactly_half_is_not_most(self):
        found = history("2025-06-10", ("2024-06-10", REPAY), ("2023-06-10", CAPEX),
                        ("2022-06-10", CAPEX))
        self.assertEqual(self.run_check(found)["state"], "not_flagged")

    def test_too_few_issues_show_no_pattern(self):
        found = history("2025-06-10", ("2023-01-10", REPAY))
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("Only 2 issues found", one["fact"])
        self.assertIn("too few to show a pattern", one["fact"])

    def test_issues_within_less_than_the_pattern_years_show_no_pattern(self):
        found = history("2025-06-10", ("2025-01-10", REPAY), ("2024-09-10", REPAY))
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("too few to show a pattern", one["fact"])

    def test_thresholds_can_be_overridden(self):
        found = history("2025-06-10", ("2023-01-10", REPAY))
        self.assertEqual(self.run_check(found, thresholds={"min_issues": 2})["state"], "flagged")

    def test_earlier_issues_not_checked_cannot_be_verified(self):
        one = self.run_check(given(this=issue()))
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("earlier issues", one["reason"])

    def test_an_issue_with_no_recognised_class_cannot_be_verified(self):
        found = history("2025-06-10", ("2023-01-10", REPAY), ("2024-03-10",
                                                               "Payment of issue expenses"))
        one = self.run_check(found)
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("2024-03-10", one["reason"])

    def test_this_issue_listed_again_among_the_earlier_issues_counts_once(self):
        found = history("2025-06-10", ("2025-06-10", REPAY), ("2023-01-10", REPAY))
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("Only 2 issues found", one["fact"])

    def test_two_documents_on_the_same_day_are_two_issues(self):
        other = issue(date="2025-06-10", objects=[obj(REPAY)],
                      url="https://www.bseindia.com/xml-data/corpfiling/AttachHis/other.pdf")
        found = given(this=issue(date="2025-06-10", objects=[obj(REPAY)]),
                      earlier_issues=earlier(other, issue(date="2023-01-10",
                                                          objects=[obj(REPAY)])))
        one = self.run_check(found)
        self.assertEqual(one["state"], "flagged")
        self.assertIn("3 of 3 issues", one["fact"])

    def test_the_fact_counts_issues_and_gives_no_bare_verdict(self):
        found = history("2025-06-10", ("2023-01-10", REPAY), ("2024-03-10", REPAY))
        fact = self.run_check(found)["fact"]
        self.assertIn("Refinancing (repaying existing borrowings) is among the stated objects "
                      "of 3 of 3 issues between 2023-01-10 and 2025-06-10", fact)
        self.assertNotIn("most of the issues", fact)

    def test_no_earlier_issues_found_means_too_few_to_show_a_pattern(self):
        found = given(this=issue(), earlier_issues=not_found())
        one = self.run_check(found)
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("Only 1 issue found", one["fact"])


GCP = "General corporate purposes"


class VaguePurposeTest(unittest.TestCase):
    def run_check(self, objects, size=None, **more):
        section, _, _ = collect(given(this=issue(objects=objects, size=size)), **more)
        return check(section, "vague_purpose")

    def test_flagged_when_general_corporate_purposes_take_a_large_share(self):
        one = self.run_check([obj(CAPEX + ", 60%", "60%"), obj(GCP + ", up to 40%", "40%")])
        self.assertEqual(one["state"], "flagged")
        self.assertIn("40%", one["fact"])
        self.assertIn(GCP + ", up to 40%", [item["quote"] for item in one["evidence"]])
        self.assertTrue(all(item["source_url"] for item in one["evidence"]))

    def test_exactly_the_threshold_is_not_flagged(self):
        one = self.run_check([obj(CAPEX + ", 75%", "75%"), obj(GCP + ", up to 25%", "25%")])
        self.assertEqual(one["state"], "not_flagged")

    def test_general_corporate_purposes_as_the_only_object_count_as_the_whole_issue(self):
        one = self.run_check([obj(GCP)])
        self.assertEqual(one["state"], "flagged")
        self.assertIn("only object", one["fact"])

    def test_a_share_with_a_quantity_phrase_is_read_as_general_corporate(self):
        objects = [obj(CAPEX + ", 70%", "70%"),
                   obj("Not exceeding 30% of the issue size for general corporate purposes",
                       "30%")]
        self.assertEqual(self.run_check(objects)["state"], "flagged")

    def test_no_general_corporate_object_is_not_flagged(self):
        self.assertEqual(self.run_check([obj(CAPEX)])["state"], "not_flagged")

    def test_a_money_share_is_compared_with_the_issue_size(self):
        objects = [obj(CAPEX), obj(GCP + ", Rs 150 Cr", "Rs 150 Cr")]
        self.assertEqual(self.run_check(objects, size="Rs 500 Cr")["state"], "flagged")
        small = [obj(CAPEX), obj(GCP + ", Rs 50 Cr", "Rs 50 Cr")]
        self.assertEqual(self.run_check(small, size="Rs 500 Cr")["state"], "not_flagged")
        one = self.run_check(objects)
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("issue size", one["reason"])

    def test_a_share_that_is_not_stated_cannot_be_verified(self):
        one = self.run_check([obj(CAPEX), obj(GCP)])
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("share", one["reason"])

    def test_a_mixed_object_counts_its_whole_share_as_an_upper_bound(self):
        mixed = "Repayment of loans and general corporate purposes, "
        small = self.run_check([obj(CAPEX), obj(mixed + "20%", "20%")])
        self.assertEqual(small["state"], "not_flagged")
        large = self.run_check([obj(CAPEX), obj(mixed + "60%", "60%")])
        self.assertEqual(large["state"], "cannot_verify")
        pure_and_mixed = self.run_check([obj(GCP + " 30%", "30%"), obj(mixed + "20%", "20%")])
        self.assertEqual(pure_and_mixed["state"], "flagged")

    def test_the_stated_purpose_not_read_cannot_be_verified(self):
        section, _, _ = collect(given(this=not_found()))
        self.assertEqual(check(section, "vague_purpose")["state"], "cannot_verify")
        section, _, _ = collect({"isin": "X"})
        self.assertEqual(check(section, "vague_purpose")["state"], "cannot_verify")

    def test_the_threshold_can_be_overridden(self):
        objects = [obj(CAPEX + ", 60%", "60%"), obj(GCP + ", 40%", "40%")]
        self.assertEqual(self.run_check(objects, thresholds={"vague_share": 0.5})["state"],
                         "not_flagged")


def frequent(dates, flows, this_date=None):
    """Issues on the given dates (the last one is this issue) and operating cash flow figures
    [(value, period_end)]."""
    *old, this_date = dates
    return given(this=issue(date=this_date, objects=[obj(REPAY)]),
                 earlier_issues=earlier(*[issue(date=day, objects=[obj(REPAY)]) for day in old]),
                 figures={"operating_cash_flow": [fig(value, day) for value, day in flows]})


QUICK = ["2025-01-10", "2025-08-10", "2026-02-10"]


class NegativeCashFlowTest(unittest.TestCase):
    def run_check(self, found, kind="normal company", **more):
        section, _, _ = collect(found, kind=kind, **more)
        return check(section, "issues_with_negative_cash_flow")

    def test_flagged_when_issues_are_frequent_and_operating_cash_flow_is_negative(self):
        one = self.run_check(frequent(QUICK, [("-Rs 40 Cr", "2025-09-30"),
                                              ("(Rs 25 Cr)", "2026-09-30")]))
        self.assertEqual(one["state"], "flagged")
        self.assertIn("-Rs 40 Cr", one["fact"])
        self.assertIn("(Rs 25 Cr)", one["fact"])
        self.assertIn("3 issues", one["fact"])
        self.assertEqual({item["value"] for item in one["evidence"]},
                         {"-Rs 40 Cr", "(Rs 25 Cr)"})
        self.assertTrue(all(item["source_url"] and item["period_end"] for item in one["evidence"]))

    def test_not_flagged_when_any_period_has_positive_cash_flow(self):
        one = self.run_check(frequent(QUICK, [("-Rs 40 Cr", "2025-09-30"),
                                              ("Rs 25 Cr", "2026-09-30")]))
        self.assertEqual(one["state"], "not_flagged")

    def test_not_flagged_when_issues_are_spread_over_a_long_time(self):
        one = self.run_check(frequent(["2023-01-10", "2025-08-10", "2026-02-10"],
                                      [("-Rs 40 Cr", "2025-09-30")]))
        self.assertEqual(one["state"], "not_flagged")
        self.assertIn("not frequent", one["fact"])

    def test_not_flagged_when_fewer_issues_than_a_frequent_run(self):
        one = self.run_check(frequent(QUICK[1:], [("-Rs 40 Cr", "2025-03-31")]))
        self.assertEqual(one["state"], "not_flagged")

    def test_only_the_most_recent_issues_decide_whether_they_are_frequent(self):
        found = frequent(["2019-01-10"] + QUICK, [("-Rs 40 Cr", "2025-09-30"),
                                                  ("-Rs 40 Cr", "2026-09-30")])
        self.assertEqual(self.run_check(found)["state"], "flagged")

    def test_cannot_verify_with_no_cash_flow_figure_in_the_window(self):
        one = self.run_check(frequent(QUICK, [("-Rs 40 Cr", "2023-03-31"),
                                              ("-Rs 40 Cr", "2025-03-31")]))
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("cash flow", one["reason"])
        self.assertEqual(self.run_check(frequent(QUICK, []))["state"], "cannot_verify")

    def test_the_window_runs_from_six_months_after_the_first_issue_to_a_year_after_the_last(self):
        dates = ["2024-01-10", "2024-08-10", "2025-02-10"]
        outside = frequent(dates, [("-Rs 40 Cr", "2024-07-09"), ("-Rs 40 Cr", "2026-02-11"),
                                   ("-Rs 40 Cr", "2024-01-10")])
        self.assertEqual(self.run_check(outside)["state"], "cannot_verify")
        edges = frequent(dates, [("-Rs 40 Cr", "2024-07-10"), ("-Rs 40 Cr", "2026-02-10")])
        self.assertEqual(self.run_check(edges)["state"], "flagged")

    def test_one_period_is_not_enough_to_flag(self):
        one = self.run_check(frequent(QUICK, [("-Rs 40 Cr", "2025-09-30")]))
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("cash flow", one["reason"])

    def test_periods_less_than_nine_months_apart_count_as_one_and_the_latest_is_kept(self):
        dates = ["2024-01-10", "2024-08-10", "2025-02-10"]
        year_to_date = frequent(dates, [("-Rs 40 Cr", "2024-09-30"), ("-Rs 40 Cr", "2025-03-31")])
        one = self.run_check(year_to_date)
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("cash flow", one["reason"])
        found = frequent(dates, [("Rs 10 Cr", "2024-09-30"), ("-Rs 5 Cr", "2024-12-31"),
                                 ("-Rs 20 Cr", "2025-09-30")])
        one = self.run_check(found)
        self.assertEqual(one["state"], "flagged")
        self.assertEqual({item["value"] for item in one["evidence"]}, {"-Rs 5 Cr", "-Rs 20 Cr"})

    def test_issues_listed_twice_do_not_make_issues_frequent(self):
        found = frequent(QUICK[1:] + [QUICK[2]], [("-Rs 40 Cr", "2025-09-30"),
                                                  ("-Rs 40 Cr", "2026-09-30")])
        self.assertEqual(self.run_check(found)["state"], "not_flagged")

    def test_cannot_verify_when_earlier_issues_were_not_checked(self):
        one = self.run_check(given(this=issue()))
        self.assertEqual(one["state"], "cannot_verify")
        self.assertIn("earlier issues", one["reason"])

    def test_not_applicable_for_a_lender(self):
        one = self.run_check(frequent(QUICK, [("-Rs 40 Cr", "2025-09-30")]), kind="HFC")
        self.assertEqual(one["state"], "not_applicable")

    def test_thresholds_can_be_overridden(self):
        found = frequent(["2023-01-10", "2025-08-10", "2026-02-10"],
                         [("-Rs 40 Cr", "2025-09-30"), ("-Rs 40 Cr", "2026-09-30")])
        one = self.run_check(found, thresholds={"frequent_window_months": 40})
        self.assertEqual(one["state"], "flagged")


class EverySectionValidatesTest(unittest.TestCase):
    def test_every_section_collect_builds_is_a_valid_bundle_section(self):
        founds = [({"isin": "X"}, "normal company"), ({"isin": "X"}, "NBFC"),
                  ({"isin": "X"}, None), (given(this=not_found()), "normal company"),
                  (given(this={"status": "not_checked"}), "PSU"),
                  (growth(), "normal company"), (growth(), "bank"), (growth(), None),
                  (growth(size=None), "PSU"),
                  (given(this=issue(), earlier_issues=not_found()), "HFC"),
                  (history("2025-06-10", ("2023-01-10", REPAY), ("2024-03-10", REPAY)), "NBFC"),
                  (history("2025-06-10", ("2023-01-10", REPAY)), "normal company"),
                  (frequent(QUICK, [("-Rs 40 Cr", "2025-09-30"), ("-Rs 40 Cr", "2026-09-30")]),
                   "normal company"),
                  (given(this=issue(objects=[obj(CAPEX + ", 60%", "60%"),
                                             obj(GCP + ", 40%", "40%")])), "PSU"),
                  (given(this=issue(objects=[obj("Payment of issue expenses")])), "PSU")]
        for found, kind in founds:
            section, _, _ = purpose.collect(found, issuer(kind), TODAY)
            purpose.validate(section)
        gov, _, _ = collect({"isin": "X"}, kind="Government")
        purpose.validate(gov)


if __name__ == "__main__":
    unittest.main()
