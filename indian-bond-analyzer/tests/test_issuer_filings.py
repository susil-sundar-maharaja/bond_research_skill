"""Issuer filings (analyze/issuer_filings.py): the facts file's "issuer_filings" checked (closed
categories with required words, only NSE, BSE, SEBI or RBI pages, the last 12 months, no
payment delay or default, no hypotheticals or negations), the bundle's "issuer_filings"
contract, the Risk factor (counted once with a stated warning of the same category) and the
report subsection in section 5 (synthetic test data, no network)."""

import copy
import datetime
import unittest

from tests import test_stated_warnings as sws

import bundle  # noqa: E402  (sys.path is set by test_stated_warnings)
import report  # noqa: E402
import sections  # noqa: E402
from analyze import facts, issuer_filings as filings, risk, screen  # noqa: E402
from tests.bundles import empty_sections, full_bundle  # noqa: E402

RUN_DAY = sws.RUN_DAY  # 2026-12-17
BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/synthetic-filing.pdf"
NSE = "https://nsearchives.nseindia.com/corporate/synthetic-filing.pdf"
SEBI = "https://www.sebi.gov.in/enforcement/orders/synthetic-order.html"
RBI = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=1"
KINARA = ("Intimation of Breach of Covenant in respect of Non-Convertible Debentures under "
          "Regulation 51")
# One quote that holds the required words of each category.
GOOD = {
    "covenant_breach": KINARA,
    "debt_terms_change": ("Board approval of proposed revisions to the terms of the debentures "
                          "maturing on 30 June 2026, including extension of the maturity"),
    "auditor_event": "Resignation of the statutory auditor of the Company",
    "insolvency": "Petition filed before the NCLT under Section 7 of the IBC",
    "regulatory_action": "RBI imposes a monetary penalty on the Company",
}
CHECKED = {"status": "not_found", "source_url": "https://www.bseindia.com/corporates/ann.html",
           "fetched_at": "2026-12-16"}


def item(**over):
    base = {"category": "covenant_breach", "quote": KINARA, "date": "2026-03-10",
            "source_url": BSE, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def given(items, checked=None):
    found = {"isin": "INE000000000", "fields": {}}
    if items is not None:
        found["issuer_filings"] = items
    if checked is not None:
        found["issuer_filings_checked"] = checked
    return found


def collect(items, checked=None, fields=None):
    return filings.collect(given(items, checked), fields or {}, RUN_DAY)


class AcceptedTest(unittest.TestCase):
    def test_a_filing_on_an_exchange_page_is_kept_as_agent_found(self):
        section, notes, warnings = collect([item()])
        self.assertEqual(section["state"], "found")
        self.assertEqual(section["as_of"], RUN_DAY.isoformat())
        self.assertEqual(section["items"], [dict(item(), status="agent_found")])
        self.assertIsNone(section["checked"])
        self.assertEqual((notes, warnings), ([], []))
        filings.validate(section)

    def test_each_category_accepts_a_quote_with_its_required_words(self):
        for category, quote in GOOD.items():
            with self.subTest(category):
                section, _, _ = collect([item(category=category, quote=quote)])
                self.assertEqual(section["items"][0]["category"], category)
                filings.validate(section)

    def test_every_listed_host_and_its_subdomains_are_accepted(self):
        for url in (BSE, NSE, SEBI, RBI, "https://www.nseindia.com/companies-listing/x"):
            with self.subTest(url):
                section, _, _ = collect([item(source_url=url)])
                self.assertEqual(section["state"], "found")

    def test_the_regulation_51_intimation_of_breach_is_not_a_negation(self):
        quote = "Intimation of breach of covenant under Regulation 51 of SEBI LODR"
        section, _, _ = collect([item(quote=quote)])
        self.assertEqual(section["state"], "found")

    def test_the_month_may_before_a_year_is_not_a_hypothetical(self):
        quote = "Intimation of breach of covenant for the quarter ended May 2026"
        section, _, _ = collect([item(quote=quote)])
        self.assertEqual(section["state"], "found")

    def test_a_filing_exactly_twelve_months_old_is_kept(self):
        section, _, _ = collect([item(date="2025-12-17")])
        self.assertEqual(section["state"], "found")

    def test_items_are_kept_newest_first_then_in_category_order(self):
        section, _, _ = collect([
            item(date="2026-01-05"),
            item(category="auditor_event", quote=GOOD["auditor_event"], date="2026-06-01"),
            item(category="insolvency", quote=GOOD["insolvency"], date="2026-06-01"),
            item(category="regulatory_action", quote=GOOD["regulatory_action"],
                 date="2026-01-05", source_url=RBI)])
        self.assertEqual([(one["date"], one["category"]) for one in section["items"]],
                         [("2026-06-01", "auditor_event"), ("2026-06-01", "insolvency"),
                          ("2026-01-05", "covenant_breach"), ("2026-01-05", "regulatory_action")])
        filings.validate(section)


class RefusedTest(unittest.TestCase):
    def refused(self, items, *words, checked=None):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(items, checked)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_each_category_refuses_a_quote_without_its_required_words(self):
        missing = {
            "covenant_breach": "Intimation of breach of the loan agreement",
            "debt_terms_change": "Board approval of revised remuneration of directors",
            "auditor_event": "Resignation of the Company Secretary",
            "insolvency": "Application filed before the High Court",
            "regulatory_action": "Order of the Income Tax department",
        }
        for category, quote in missing.items():
            with self.subTest(category):
                self.refused([item(category=category, quote=quote)], category)

    def test_a_required_word_counts_only_at_the_start_of_a_word(self):
        # "rbi" inside "turbine" and "order" inside "border" are not RBI or an order.
        self.refused([item(category="regulatory_action",
                           quote="Turbine supply at the border site is under penalty clause")],
                     "regulatory_action")

    def test_a_page_of_another_host_is_refused(self):
        for url in ("https://www.moneycontrol.com/news/x.html", "https://www.icra.in/x",
                    "https://bseindia.com.example.com/x", "https://example.com/bseindia.com"):
            with self.subTest(url):
                self.refused([item(source_url=url)], "nseindia.com", "bseindia.com",
                             "sebi.gov.in", "rbi.org.in")

    def test_a_filing_dated_after_the_run_day_is_refused(self):
        self.refused([item(date="2026-12-19")], "after today")

    def test_a_filing_older_than_twelve_months_is_refused_saying_so(self):
        message = self.refused([item(date="2025-12-16")], "12 months")
        self.assertIn("2025-12-17", message)

    def test_a_date_that_is_not_a_date_is_refused(self):
        self.refused([item(date="March 2026")], "YYYY-MM-DD")

    def test_a_payment_delay_or_default_is_refused_and_sent_to_the_default_history(self):
        for quote in ("Delay in payment of interest on Non-Convertible Debentures",
                      "Intimation of default in repayment of the debentures",
                      "The Company defaulted on redemption of the NCDs",
                      "Breach of covenant: payment was delayed"):
            with self.subTest(quote):
                message = self.refused([item(category="debt_terms_change", quote=quote)],
                                       "Default history")
                self.assertIn("payment status", message.lower())

    def test_review_wording_of_real_filings_is_read(self):
        # Review of change 3: rescheduling and CIRP subjects were refused; a non-payment named
        # without "delay" or "default" passed as a covenant breach.
        for category, quote in (("debt_terms_change", "Rescheduling of repayment of NCD"),
                                ("debt_terms_change", "Reschedule of redemption date"),
                                ("insolvency", "CIRP initiated against the Company"),
                                ("insolvency", "Corporate insolvency resolution process initiated")):
            with self.subTest(quote):
                section, _, _ = collect([item(category=category, quote=quote)])
                self.assertEqual(section["items"][0]["category"], category)
        for quote in ("Non-payment of interest, breach of covenant",
                      "Interest not paid on due date; breach of covenant",
                      "Interest overdue; breach of covenant",
                      "Failure to pay interest: breach of covenant"):
            with self.subTest(quote):
                self.refused([item(quote=quote)], "Default history")

    def test_a_hypothetical_is_refused(self):
        for quote in ("The Company could breach its covenant on the debentures",
                      "If the covenant breach continues, the debentures may be recalled",
                      "A breach of any covenant shall be intimated"):
            with self.subTest(quote):
                self.refused([item(quote=quote)], "hypothetical")

    def test_a_negation_is_refused(self):
        for quote in ("No breach of covenant has occurred",
                      "The Company has not breached any covenant".replace("any ", "a "),
                      "There wasn't a breach of covenant",
                      "Neither covenant breach nor waiver was noted",
                      "Nobody reported a covenant breach",
                      "Zero covenant breach was reported",
                      "A covenant breach cannot be ruled out"):
            with self.subTest(quote):
                self.refused([item(quote=quote)], "negation")

    def test_a_quote_that_is_not_plain_text_or_too_long_is_refused(self):
        self.refused([item(quote=KINARA + "\nsecond line")], "plain text")
        self.refused([item(quote=KINARA + " x" * 150)], "300")

    def test_advice_and_a_late_fetch_are_refused(self):
        self.refused([item(quote=KINARA + "; do not buy this bond")])
        self.refused([item(fetched_at="2026-12-20")], "after today")

    def test_a_duplicate_filing_is_refused(self):
        self.refused([item(), item()], "twice")
        # The same words on the same day under another category are the same filing.
        both = "SEBI order on a breach of covenant by the Company"
        self.refused([item(quote=both), item(category="regulatory_action", quote=both)],
                     "twice")

    def test_more_than_twenty_items_are_refused(self):
        many = [item(date="2026-0{}-{:02d}".format(1 + n // 28, 1 + n % 28)) for n in range(21)]
        self.refused(many, "20")

    def test_an_unknown_category_or_a_bad_shape_is_refused(self):
        self.refused([item(category="governance")], "governance", "covenant_breach")
        self.refused([dict(item(), note="x")], "note")
        no_date = item()
        del no_date["date"]
        self.refused([no_date], "date")
        self.refused({"items": []}, "list")

    def test_an_empty_list_needs_the_page_checked(self):
        self.refused([], "issuer_filings_checked")

    def test_the_page_checked_contradicts_items_and_is_refused_without_a_list(self):
        self.refused([item()], "contradicts", checked=CHECKED)
        self.refused(None, "issuer_filings", checked=CHECKED)

    def test_the_page_checked_must_be_not_found_on_a_listed_host(self):
        self.refused([], "not_found", checked=dict(CHECKED, status="agent_found"))
        self.refused([], "nseindia.com", checked=dict(
            CHECKED, source_url="https://www.moneycontrol.com/x"))
        self.refused([], "after today", checked=dict(CHECKED, fetched_at="2026-12-20"))
        self.refused([], "note", checked=dict(CHECKED, note="x"))


class NotFoundAndNotCheckedTest(unittest.TestCase):
    def test_an_empty_list_with_the_page_checked_is_not_found(self):
        section, notes, _ = collect([], CHECKED)
        self.assertEqual(section["state"], "not_found")
        self.assertEqual(section["items"], [])
        self.assertEqual(section["checked"], {"source_url": CHECKED["source_url"],
                                              "fetched_at": CHECKED["fetched_at"]})
        self.assertEqual(notes, [])
        filings.validate(section)

    def test_absent_is_not_checked_and_the_agent_is_told_what_to_search(self):
        section, notes, _ = collect(None)
        self.assertEqual(section["state"], "not_checked")
        self.assertEqual((section["items"], section["checked"]), ([], None))
        self.assertEqual(len(notes), 1)
        for words in ('"issuer_filings"', "NSE", "BSE", "SEBI", "RBI", "last 12 months",
                      "2025-12-17", "verbatim", "never summarise", "covenant_breach",
                      "regulatory_action", "issuer_filings_checked", "defaults"):
            self.assertIn(words, notes[0])
        filings.validate(section)

    def test_a_government_bond_gets_no_note(self):
        government = {"issuer_type": sws.stated("Government", "https://www.example.com/f")}
        _, notes, _ = collect(None, fields=government)
        self.assertEqual(notes, [])


class ContractTest(unittest.TestCase):
    def test_the_section_is_listed_after_the_stated_warnings(self):
        keys = [section.keys for section in sections.SECTIONS]
        at = keys.index(("issuer_filings",))
        self.assertEqual(keys[at - 1], ("stated_warnings",))
        self.assertIs(sections.SECTIONS[at].validate, filings.validate)
        self.assertIn("issuer_filings", risk.NOT_COUNTED)
        sections.validate(full_bundle())

    def test_a_tampered_section_is_refused(self):
        good, _, _ = collect([item(), item(category="auditor_event", quote=GOOD["auditor_event"],
                                           date="2026-01-01")])
        for change in (lambda s: s["items"][0].update(source_url="https://www.icra.in/x"),
                       lambda s: s["items"][0].update(category="governance"),
                       lambda s: s["items"][0].update(quote="It could breach a covenant."),
                       lambda s: s["items"][0].update(quote="Delay in covenant breach cure"),
                       lambda s: s["items"][0].update(status="ok"),
                       lambda s: s["items"][0].update(date="2025-01-01"),
                       lambda s: s["items"][0].update(date="2026-12-30"),
                       lambda s: s["items"].reverse(),
                       lambda s: s["items"].append(copy.deepcopy(s["items"][0])),
                       lambda s: s.update(state="not_found"),
                       lambda s: s.update(as_of="today"),
                       lambda s: s.update(checked={"source_url": BSE,
                                                   "fetched_at": "2026-12-16"})):
            data = copy.deepcopy(good)
            change(data)
            with self.subTest(data=data):
                with self.assertRaises(bundle.ContractError):
                    filings.validate(data)
        empty, _, _ = collect([], CHECKED)
        for change in (lambda s: s.update(checked=None),
                       lambda s: s.update(checked={"source_url": "https://www.icra.in/x",
                                                   "fetched_at": "2026-12-16"})):
            data = copy.deepcopy(empty)
            change(data)
            with self.subTest(data=data):
                with self.assertRaises(bundle.ContractError):
                    filings.validate(data)


def risk_lines(filing_section, warning_section=None, agencies=None):
    made = copy.deepcopy(empty_sections())
    made["ratings"] = agencies or sws.ratings(crisil=True)
    made["defaults"]["history"] = {"state": "not_found", "rows": [], "check": sws.stated(
        None, "https://www.bseindia.com/x", status="not_found")}
    del made["defaults"]["history"]["check"]["quote"]
    made["issuer_filings"] = filing_section
    if warning_section is not None:
        made["stated_warnings"] = warning_section
    fields = {name: sws.stated("x", "https://www.example.com/f") for name in (
        "issuer_name", "issuer_business", "issuer_ownership", "coupon", "maturity",
        "issue_size")}
    fields.update(issuer_type=sws.stated("NBFC", "https://www.example.com/f"),
                  security=sws.stated("secured", "https://www.example.com/f"),
                  listing=sws.stated("listed", "https://www.example.com/f"))
    result = risk.collect(made, fields, sections.parts(dict(made, fields=fields)))
    risk.validate(*result)
    return {line["factor"]: line for line in result[1]["breakdown"]}


class RiskTest(unittest.TestCase):
    def section(self, *categories, dates=None):
        return collect([item(category=c, quote=GOOD[c], date=(dates or {}).get(c, "2026-03-10"))
                        for c in categories])[0]

    def test_the_factor_is_listed_after_the_default_history(self):
        self.assertEqual(risk.FACTORS[risk.FACTORS.index("default_history") + 1],
                         "issuer_filings")
        self.assertEqual((risk.RUBRIC["issuer_filing_points"],
                          risk.RUBRIC["issuer_filing_max"]), (6, 18))

    def test_six_points_per_distinct_category_at_most_eighteen(self):
        cats = list(GOOD)
        for count, points in ((1, 6), (2, 12), (3, 18), (4, 18), (5, 18)):
            with self.subTest(count):
                line = risk_lines(self.section(*cats[:count]))["issuer_filings"]
                self.assertEqual(line["points"], points)

    def test_two_filings_of_one_category_count_once_and_the_reason_names_dates_and_links(self):
        section = collect([item(date="2026-03-10"),
                           item(date="2026-06-01", quote=KINARA + " for June", source_url=NSE)])[0]
        line = risk_lines(section)["issuer_filings"]
        self.assertEqual(line["points"], 6)
        self.assertIn("Covenant breach", line["reason"])
        self.assertIn("2026-03-10", line["reason"])
        self.assertIn("2026-06-01", line["reason"])
        self.assertEqual(sorted(line["evidence"]), sorted([BSE, NSE]))

    def test_a_covenant_breach_also_stated_by_an_agency_counts_once_under_the_warnings(self):
        warnings = sws.collect([sws.item()], sws.ratings(crisil=True))[0]
        lines = risk_lines(self.section("covenant_breach", "auditor_event"), warnings)
        self.assertEqual(lines["stated_warnings"]["points"], 6)
        self.assertEqual(lines["issuer_filings"]["points"], 6)  # the auditor event only
        reason = lines["issuer_filings"]["reason"]
        self.assertIn("Covenant breach", reason)
        self.assertIn("counted once", reason)
        self.assertIn("Warnings stated by the agencies", reason)
        only = risk_lines(self.section("covenant_breach"), warnings)["issuer_filings"]
        self.assertEqual(only["points"], 0)
        self.assertIn("counted once", only["reason"])

    def test_a_warning_the_agencies_factor_does_not_count_leaves_the_filing_counted(self):
        # A CRISIL short-term-only Rating: its covenant warning is shown, not counted there.
        found = sws.ratings(crisil=True)
        found["crisil"] = {"rating": sws.stated("CRISIL A1+", sws.CRISIL_PAGE),
                           "instrument": sws.stated("Commercial paper", sws.CRISIL_PAGE)}
        warnings = sws.collect([sws.item(agency="crisil", source_url=sws.CRISIL_PAGE)], found)[0]
        lines = risk_lines(self.section("covenant_breach"), warnings, found)
        self.assertEqual(lines["stated_warnings"]["points"], 0)
        self.assertEqual(lines["issuer_filings"]["points"], 6)

    def test_not_found_and_not_checked_give_no_points_and_say_which(self):
        found = risk_lines(collect([], CHECKED)[0])["issuer_filings"]
        self.assertEqual(found["points"], 0)
        self.assertIn("none", found["reason"].lower())
        self.assertEqual(found["evidence"], [CHECKED["source_url"]])
        unchecked = risk_lines(collect(None)[0])["issuer_filings"]
        self.assertEqual((unchecked["points"], unchecked["reason"]), (0, "Not checked."))


def company(items=None, checked=None):
    found = sws.company()
    if items is not None:
        found["issuer_filings"] = items
    if checked is not None:
        found["issuer_filings_checked"] = checked
    return found


def subsection(text):
    start = text.index("#### Exchange and regulator filings")
    return text[start:text.index("### 6. News")]


class ReportTest(unittest.TestCase):
    def test_a_filing_is_shown_with_category_date_quote_link_and_fetch_date(self):
        data = sws.build(company([item()]))
        text = report.render(data)
        part = subsection(text)
        self.assertLess(text.index("#### Payment-status disclosures"),
                        text.index("#### Exchange and regulator filings"))
        self.assertIn(report.ISSUER_FILINGS_NOTE, part)
        self.assertIn("as filed, not judged", report.ISSUER_FILINGS_NOTE)
        line = next(one for one in part.splitlines() if one.startswith("- **"))
        self.assertIn("Covenant breach", line)
        self.assertIn("2026-03-10", line)
        self.assertIn('"{}"'.format(KINARA), line)
        self.assertIn("Agent-found", line)
        self.assertIn("<{}> (fetched 2026-12-16)".format(BSE), line)
        table = [one for one in text.splitlines() if one.startswith("| Exchange and regulator")]
        self.assertEqual(len(table), 1)
        self.assertIn("| 6 |", table[0])
        check = next(one for one in text.splitlines() if "exchange and regulator filings" in one
                     and one.startswith("- Check"))
        self.assertIn("Covenant breach", check)
        self.assertIn("See section 5", check)

    def test_an_empty_list_reads_not_found_with_the_label_and_the_checked_link(self):
        part = subsection(report.render(sws.build(company([], CHECKED))))
        self.assertIn("- Exchange and regulator filings: Not found. Checked: <{}> "
                      "(fetched 2026-12-16)".format(CHECKED["source_url"]), part)

    def test_absent_reads_not_checked_and_is_listed_in_section_10(self):
        text = report.render(sws.build(company()))
        self.assertIn("- Exchange and regulator filings: {}.".format(report.NOT_CHECKED),
                      subsection(text))
        unread = text[text.index("### Sources that could not be read"):]
        self.assertIn("- Exchange and regulator filings: {}.".format(report.NOT_CHECKED), unread)
        self.assertNotIn("Check the exchange and regulator filings at", text)

    def test_the_fixed_text_holds_no_advice_or_accusation(self):
        texts = ([report.ISSUER_FILINGS_NOTE, filings.TITLE] + list(filings.CATEGORY_NAMES.values())
                 + list(filings.CATEGORY_MEANINGS.values()))
        for text in texts:
            with self.subTest(text):
                self.assertEqual(screen.advice_matches(text), [])
                self.assertIsNone(screen.screen_message("fixed", "value", text))
                for word in ("fraud", "lied", "lying", "brib", "scam", "should", "must"):
                    self.assertNotIn(word, text.lower())


if __name__ == "__main__":
    unittest.main()
