"""Warnings stated by the agencies (analyze/stated_warnings.py): the facts file's
"stated_warnings" checked (closed categories with required words, no hypotheticals, only from the
rationale of the agency's current Rating), the bundle's "stated_warnings" contract, the Risk
factor and the report subsection (synthetic test data, no network)."""

import contextlib
import copy
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from analyze import facts, risk, screen, searches, stated_warnings as sw  # noqa: E402
from tests import reportcases  # noqa: E402
from tests.bundles import empty_sections, full_bundle  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 17)
ICRA_PAGE = "https://www.icra.in/Rationale/ShowRationaleReport?Id=1"
ICRA_RATIONALE = "https://www.icra.in/Rationale/ShowRationaleReport?Id=2"
CRISIL_PAGE = "https://www.crisilratings.com/en/rationale/now.html"
KINARA = ("ICRA notes that the company was in breach of financial covenants for ~91% of its "
          "total debt")
# One quote that passes the required words of each category.
GOOD = {
    "covenant_breach": KINARA,
    "refinancing_risk": "The company faces high refinancing risk on its market borrowings.",
    "liquidity_stress": "The liquidity profile of the company remains stretched.",
    "asset_quality_stress": "Asset quality deteriorated sharply in FY2025.",
    "capital_weakness": "The capital adequacy ratio fell below the regulatory level.",
}


def stated(value, url, status="agent_found"):
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15", "status": status,
            "quote": "SYNTHETIC: " + str(value)[:40]}


def not_checked():
    return {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


def ratings(icra_rationale=True, crisil=False):
    """Bundle Ratings: ICRA stated (with a rationale_url unless told not to), CRISIL stated when
    asked, CARE not checked."""
    icra = {"rating": stated("[ICRA]BBB-", ICRA_PAGE),
            "instrument": stated("Non-convertible debentures", ICRA_PAGE)}
    if icra_rationale:
        icra["rationale_url"] = stated(ICRA_RATIONALE, ICRA_PAGE)
    found = {"icra": icra, "care": {"rating": not_checked()}}
    if crisil:
        found["crisil"] = {"rating": stated("CRISIL BBB", CRISIL_PAGE)}
    return found


def item(**over):
    base = {"agency": "icra", "category": "covenant_breach", "quote": KINARA,
            "source_url": ICRA_RATIONALE, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def collect(items, found_ratings=None):
    given = None if items is None else {"isin": "INE000000000", "fields": {},
                                        "stated_warnings": items}
    return sw.collect(given, found_ratings or ratings(), {}, RUN_DAY)


class AcceptedTest(unittest.TestCase):
    def test_a_quote_from_the_current_rationale_is_kept_as_agent_found(self):
        section, notes, warnings = collect([item()])
        self.assertEqual(section["state"], "found")
        self.assertEqual(section["items"], [dict(item(), status="agent_found")])
        self.assertEqual((notes, warnings), ([], []))
        sw.validate(section, ratings())

    def test_each_category_accepts_a_quote_with_its_required_words(self):
        for category, quote in GOOD.items():
            with self.subTest(category):
                section, _, _ = collect([item(category=category, quote=quote)])
                self.assertEqual(section["items"][0]["category"], category)

    def test_the_rating_page_counts_when_no_rationale_url_is_stated(self):
        section, _, _ = collect([item(source_url=ICRA_PAGE)], ratings(icra_rationale=False))
        self.assertEqual(section["state"], "found")

    def test_accented_letters_and_symbols_are_plain_text(self):
        quote = "Acuit\u00e9 notes the company\u2019s liquidity is stretched; \u20b9500 crore due."
        section, _, _ = collect([item(category="liquidity_stress", quote=quote)])
        self.assertEqual(section["items"][0]["quote"], quote)

    def test_items_are_kept_in_agency_then_category_order(self):
        given = [item(category="liquidity_stress", quote=GOOD["liquidity_stress"]),
                 item(agency="crisil", source_url=CRISIL_PAGE),
                 item()]
        section, _, _ = collect(given, ratings(crisil=True))
        self.assertEqual([(one["agency"], one["category"]) for one in section["items"]],
                         [("crisil", "covenant_breach"), ("icra", "covenant_breach"),
                          ("icra", "liquidity_stress")])
        sw.validate(section, ratings(crisil=True))


class RefusedTest(unittest.TestCase):
    def refused(self, items, found_ratings=None, *words):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(items, found_ratings)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_each_category_refuses_a_quote_without_its_required_words(self):
        missing = {
            "covenant_breach": "The company was in breach of its loan terms.",
            "refinancing_risk": "Repayments are large and the risk is high.",
            "liquidity_stress": "Liquidity is adequate with cash of Rs 200 crore.",
            "asset_quality_stress": "Asset quality remains healthy.",
            "capital_weakness": "Capital adequacy is comfortable at 22 per cent.",
        }
        for category, quote in missing.items():
            with self.subTest(category):
                self.refused([item(category=category, quote=quote)], None, category)

    def test_refinance_without_a_stress_word_is_refused(self):
        # Coordinator addendum: CRISIL on HDFC Bank, a strength that names refinance limits.
        quote = ("The bank has access to refinance limits from sources such as National Housing "
                 "Bank.")
        self.refused([item(category="refinancing_risk", quote=quote)], None, "refinancing_risk")

    def test_working_capital_alone_is_not_capital(self):
        quote = "Cash Credit & Working Capital Demand Loan limits decline in FY2025."
        self.refused([item(category="capital_weakness", quote=quote)], None, "capital_weakness")
        ok = "Working capital needs rose and capital erosion followed."
        section, _, _ = collect([item(category="capital_weakness", quote=ok)])
        self.assertEqual(section["state"], "found")

    def test_a_hypothetical_or_a_rating_sensitivity_is_refused(self):
        for quote in ("The company could breach its financial covenants.",
                      "Rating sensitivity: a covenant breach on its debt.",
                      "If the company is in breach of covenants, the rating will fall.",
                      "Downward factors: breach of financial covenants.",
                      "A breach of any covenant leads to a downgrade."):
            with self.subTest(quote):
                self.refused([item(quote=quote)], None, "hypothetical")

    def test_a_negated_quote_is_refused(self):
        # Review 2026-12-19: a negation turns a warning into a non-warning; fail closed.
        for quote in ("No covenant breach was reported in FY2025.",
                      "The company has not breached its covenants.",
                      "Nil covenant breach was noted.",
                      "Asset quality deteriorated without any relief.".replace("any ", ""),
                      "There was no impact on asset quality.",
                      "No decline in capital was seen.",
                      "Liquidity was never stretched.",
                      "None of the covenant breach cases remain.",
                      "The absence of a covenant breach was noted.",
                      "The company is free of covenant breach."):
            category = ("asset_quality_stress" if "asset quality" in quote.lower() else
                        "capital_weakness" if "capital" in quote.lower() else
                        "liquidity_stress" if "iquidity" in quote else "covenant_breach")
            with self.subTest(quote):
                message = self.refused([item(category=category, quote=quote)], None, "negat")
                self.assertIn("free of", message)

    def test_contractions_and_other_negations_are_refused(self):
        # Re-review 2026-12-19: contractions split into "didn t", and cannot / neither / nor /
        # zero / nobody were not listed.
        for quote in ("ICRA didn't see a covenant breach.",
                      "A covenant breach hasn\u2019t occurred.",
                      "A covenant breach cannot be seen.",
                      "Neither lender reported a covenant breach.",
                      "There was a covenant breach nor a waiver.",
                      "Zero covenant breach was noted.",
                      "Nobody reported a covenant breach."):
            with self.subTest(quote):
                self.refused([item(quote=quote)], None, "negat")

    def test_a_word_that_only_holds_a_negation_inside_is_not_refused(self):
        quote = "Nothing changed and the company knows its covenant breach of FY2025 is noted."
        section, _, _ = collect([item(quote=quote)])
        self.assertEqual(section["state"], "found")

    def test_may_the_modal_is_refused_but_the_month_is_not(self):
        section, _, _ = collect([item(quote="As of May 2025 the company was in breach of "
                                            "financial covenants.")])
        self.assertEqual(section["state"], "found")
        for quote in ("In May 2025 the company was in breach of financial covenants.",
                      "Since May, 2025 the company is in breach of financial covenants.",
                      "ICRA notes a breach of financial covenants in March and May 2025."):
            with self.subTest(quote):
                collect([item(quote=quote)])
        for quote in ("It may weaken after a breach of financial covenants.",
                      "The breach of financial covenants may be cured by May."):
            with self.subTest(quote):
                self.refused([item(quote=quote)], None, "hypothetical")

    def test_a_quote_from_another_rationale_than_the_current_one_is_refused(self):
        older = "https://www.icra.in/Rationale/ShowRationaleReport?Id=0"
        message = self.refused([item(source_url=older)], None, "current Rating", ICRA_RATIONALE)
        self.assertIn(older, message)
        # With a rationale_url stated, the rating page is not the rationale.
        self.refused([item(source_url=ICRA_PAGE)], None, ICRA_RATIONALE)

    def test_an_agency_with_no_stated_current_rating_is_refused(self):
        self.refused([item(agency="care", source_url="https://www.careratings.com/x.pdf")],
                     None, "care", "no stated current Rating")

    def test_an_unknown_agency_or_category_is_refused(self):
        self.refused([item(agency="brickwork")], None, "brickwork", "icra")
        self.refused([item(category="governance")], None, "governance", "covenant_breach")

    def test_a_bad_item_shape_is_refused(self):
        self.refused([dict(item(), note="x")], None, "note")
        no_quote = item()
        del no_quote["quote"]
        self.refused([no_quote], None, "quote")
        self.refused("none", None, "list")

    def test_a_quote_that_is_not_plain_text_is_refused(self):
        for quote in ("ICRA notes a breach of financial\ncovenants.",
                      "ICRA notes a breach of financial covenants\u200b.",
                      "ICRA notes a br\u0435ach of financial covenants."):  # Cyrillic e
            with self.subTest(repr(quote)):
                self.refused([item(quote=quote)], None, "plain text")

    def test_a_long_quote_a_late_fetch_or_advice_is_refused(self):
        self.refused([item(quote=KINARA + " x" * 120)], None, "300")
        self.refused([item(fetched_at="2026-12-20")], None, "after today")
        self.refused([item(quote=KINARA + "; do not buy this bond")], None)

    def test_a_duplicate_item_is_refused(self):
        self.refused([item(), item()], None, "twice")


class NotFoundAndNotCheckedTest(unittest.TestCase):
    def test_an_empty_list_is_not_found_with_the_rationales_checked(self):
        section, notes, _ = collect([], ratings(crisil=True))
        self.assertEqual(section["state"], "not_found")
        self.assertEqual(section["items"], [])
        # In the bundle's agency order (agencies.all_keys): CRISIL before ICRA.
        self.assertEqual(section["checked"], [
            {"agency": "crisil", "source_url": CRISIL_PAGE, "fetched_at": "2026-12-15"},
            {"agency": "icra", "source_url": ICRA_RATIONALE, "fetched_at": "2026-12-15"}])
        self.assertEqual(notes, [])
        sw.validate(section, ratings(crisil=True))

    def test_absent_is_not_checked_and_the_agent_is_told_what_to_read(self):
        section, notes, _ = collect(None)
        self.assertEqual(section, {"state": "not_checked", "items": [], "checked": []})
        self.assertEqual(len(notes), 1)
        for words in ("stated_warnings", "rationale", "Rating sensitivities", "never paraphrase",
                      "covenant_breach", "capital_weakness", "market context"):
            self.assertIn(words, notes[0])
        sw.validate(section, ratings())

    def test_an_empty_list_with_no_stated_rating_is_not_checked(self):
        section, _, _ = collect([], {"care": {"rating": not_checked()}})
        self.assertEqual(section["state"], "not_checked")


class ContractTest(unittest.TestCase):
    def test_the_section_is_listed_after_the_trust_signals_and_reads_the_ratings(self):
        keys = [section.keys for section in sections.SECTIONS]
        at = keys.index(("stated_warnings",))
        self.assertEqual(keys[at - 1], ("trust_signals",))
        entry = sections.SECTIONS[at]
        self.assertEqual(entry.reads, ("ratings",))
        self.assertIs(entry.validate, sw.validate)
        self.assertIn("stated_warnings", risk.NOT_COUNTED)
        sections.validate(full_bundle())

    def test_a_tampered_section_is_refused(self):
        good, _, _ = collect([item()])
        for change in (lambda s: s["items"][0].update(source_url=ICRA_PAGE),
                       lambda s: s["items"][0].update(category="governance"),
                       lambda s: s["items"][0].update(quote="It could breach its covenants."),
                       lambda s: s["items"][0].update(status="ok"),
                       lambda s: s.update(state="not_found"),
                       lambda s: s.update(checked=[{"agency": "icra", "source_url": ICRA_PAGE,
                                                    "fetched_at": "2026-12-15"}])):
            data = copy.deepcopy(good)
            change(data)
            with self.subTest(data=data):
                with self.assertRaises(bundle.ContractError):
                    sw.validate(data, ratings())


def risk_run(section, agencies=None):
    made = copy.deepcopy(empty_sections())
    made["ratings"] = agencies or ratings(crisil=True)
    made["defaults"]["history"] = {"state": "not_found", "rows": [], "check": stated(
        None, "https://www.bseindia.com/x", status="not_found")}
    del made["defaults"]["history"]["check"]["quote"]
    made["stated_warnings"] = section
    fields = {name: stated("x", "https://www.example.com/f") for name in (
        "issuer_name", "issuer_business", "issuer_ownership", "coupon", "maturity",
        "issue_size")}
    fields.update(issuer_type=stated("NBFC", "https://www.example.com/f"),
                  security=stated("secured", "https://www.example.com/f"),
                  listing=stated("listed", "https://www.example.com/f"))
    _, result = risk.collect(made, fields, sections.parts(dict(made, fields=fields)))
    risk.validate(*risk.collect(made, fields, sections.parts(dict(made, fields=fields))))
    return next(line for line in result["breakdown"] if line["factor"] == "stated_warnings")


class RiskTest(unittest.TestCase):
    def section(self, *pairs):
        given = [item(agency=agency, category=category, quote=GOOD[category],
                      source_url=ICRA_RATIONALE if agency == "icra" else CRISIL_PAGE)
                 for agency, category in pairs]
        return collect(given, ratings(crisil=True))[0]

    def test_the_factor_is_listed_after_the_outlook_and_watch(self):
        self.assertEqual(risk.FACTORS[risk.FACTORS.index("outlook_watch") + 1], "stated_warnings")
        self.assertEqual((risk.RUBRIC["stated_warning_points"],
                          risk.RUBRIC["stated_warning_max"]), (6, 18))

    def test_six_points_per_distinct_category_at_most_eighteen(self):
        cats = list(GOOD)
        for count, points in ((1, 6), (2, 12), (3, 18), (4, 18), (5, 18)):
            with self.subTest(count):
                line = risk_run(self.section(*[("icra", c) for c in cats[:count]]))
                self.assertEqual(line["points"], points)

    def test_two_agencies_stating_the_same_category_count_once(self):
        line = risk_run(self.section(("icra", "covenant_breach"), ("crisil", "covenant_breach")))
        self.assertEqual(line["points"], 6)
        self.assertIn("Covenant breach", line["reason"])
        self.assertIn("ICRA", line["reason"])
        self.assertIn("CRISIL", line["reason"])
        self.assertEqual(sorted(line["evidence"]), sorted([ICRA_RATIONALE, CRISIL_PAGE]))

    def test_a_short_term_only_agency_warning_adds_no_points_and_the_reason_says_so(self):
        found = ratings(crisil=True)
        found["crisil"] = {"rating": stated("CRISIL A1+", CRISIL_PAGE),
                           "instrument": stated("Commercial paper", CRISIL_PAGE)}
        given = [item(), item(agency="crisil", source_url=CRISIL_PAGE)]
        line = risk_run(collect(given, found)[0], found)
        self.assertEqual(line["points"], 6)  # ICRA's covenant warning only
        self.assertIn("CRISIL", line["reason"])
        self.assertIn("not counted", line["reason"])
        only = [item(agency="crisil", source_url=CRISIL_PAGE)]
        line = risk_run(collect(only, found)[0], found)
        self.assertEqual(line["points"], 0)
        self.assertIn("not counted", line["reason"])

    def test_not_found_and_not_checked_give_no_points_and_say_which(self):
        found = risk_run(collect([], ratings(crisil=True))[0])
        self.assertEqual(found["points"], 0)
        self.assertIn("none", found["reason"].lower())
        unchecked = risk_run(collect(None, ratings(crisil=True))[0])
        self.assertEqual((unchecked["points"], unchecked["reason"]), (0, "Not checked."))


def build(found, today=RUN_DAY):
    with tempfile.TemporaryDirectory() as tmp:
        out, req = os.path.join(tmp, "bundle.json"), os.path.join(tmp, "requirements.txt")
        with open(req, "w") as f:
            f.write("")
        path = os.path.join(tmp, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(tmp, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([found["isin"], "--out", out, "--found", path], requirements_path=req,
                            fetcher=fetcher, today=today)
        if code != 0:
            raise AssertionError(err.getvalue())
        with open(out) as f:
            return json.load(f)


ICRA_FIXTURE = "https://www.icra.in/Rationale/synthetic-risk"  # tests/fixtures/risk COMPANY


def company(items=None):
    found = reportcases.facts_for(reportcases.COMPANY, ["risk"])
    if items is not None:
        found["stated_warnings"] = items
    return found


def subsection(text):
    start = text.index("#### Warnings stated by the agencies")
    return text[start:text.index("### 4. Financials")]


class ReportTest(unittest.TestCase):
    def test_a_stated_warning_is_shown_with_category_agency_quote_link_and_date(self):
        data = build(company([item(source_url=ICRA_FIXTURE)]))
        text = report.render(data)
        part = subsection(text)
        self.assertLess(text.index("#### Trust signals"), text.index("#### Warnings stated"))
        self.assertIn(report.STATED_WARNINGS_NOTE, part)
        line = next(one for one in part.splitlines() if one.startswith("- **"))
        self.assertIn("Covenant breach", line)
        self.assertIn("ICRA", line)
        self.assertIn('"{}"'.format(KINARA), line)
        self.assertIn("Agent-found", line)
        self.assertIn("<{}> (fetched 2026-12-16)".format(ICRA_FIXTURE), line)
        table = [one for one in text.splitlines() if one.startswith("| Warnings stated")]
        self.assertEqual(len(table), 1)
        self.assertIn("| 6 |", table[0])
        self.assertIn("See section 3", next(one for one in text.splitlines()
                                            if "warnings the agencies state" in one))

    def test_an_empty_list_reads_not_found_with_the_checked_link(self):
        part = subsection(report.render(build(company([]))))
        self.assertIn("- Warnings stated by the agencies: Not found. Checked: <{}>".format(
            ICRA_FIXTURE), part)

    def test_absent_reads_not_checked(self):
        part = subsection(report.render(build(company())))
        self.assertIn("- {}.".format(searches.NO_SEARCH), part)

    def test_the_fixed_text_holds_no_advice_or_accusation(self):
        texts = [report.STATED_WARNINGS_NOTE] + list(sw.CATEGORY_NAMES.values()) + list(
            sw.CATEGORY_MEANINGS.values())
        for text in texts:
            with self.subTest(text):
                self.assertEqual(screen.advice_matches(text), [])
                self.assertIsNone(screen.screen_message("fixed", "value", text))


if __name__ == "__main__":
    unittest.main()
