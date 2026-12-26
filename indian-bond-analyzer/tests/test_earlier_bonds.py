"""Earlier Bonds (analyze/earlier_bonds.py, ticket 22 Part B): the facts file's "earlier_bonds"
checked (a well-formed other ISIN, the Issuer's own, dated sources, a payment record of closed
kinds with words of its kind on the pages that may state it), the Default history match of a late
or missed payment, the bundle contract, the gate of the command line and the report (synthetic
test data, no network)."""

import copy
import datetime
import os
import sys
import unittest

from tests import test_stated_warnings as sws

import bundle  # noqa: E402  (sys.path is set by test_stated_warnings)
import sections  # noqa: E402
from analyze import defaults, earlier_bonds as eb, facts, resolve, searches  # noqa: E402
from tests.bundles import full_bundle  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 17)
THIS = "INE2O4L07016"          # the Bond being analysed (the Issuer's code is INE2O4L)
OLDER = "INE2O4L07024"
OLDEST = "INE2O4L07032"
OTHER_CODE = "INE9Z9Z07015"    # another issuer's code
ISSUER = "Yeemak Private Limited"
NSDL = "https://www.indiabondinfo.nsdl.com/csqs/qs.html?isin=INE2O4L07024"
BSE = "https://www.bseindia.com/corporates/ann.html?scrip=1"
NSE = "https://nsearchives.nseindia.com/corporate/synthetic-reg57.pdf"
CRISIL = "https://www.crisilratings.com/en/rationale/yeemak.html"
NEWS = "https://www.business-standard.com/article/synthetic-delay.html"
LISTING = "INE2O4L07024 Yeemak Private Limited 9.50% NCD date of allotment 01-03-2024"
PAID = "Payment of interest on the debentures was made on the due date"
LATE = "There was a delay in payment of interest on the debentures"
MISSED = "The interest due on the debentures remained unpaid on the due date"


def bond(bare=False, **over):
    """A Bond as the facts file gives it. Its payment rows that hold the Bond's ISIN nowhere (not
    in the quote, not in the page address) get an isin_quote, as the facts file needs, unless bare."""
    base = {"isin": OLDER, "issue_date": "2024-03-01", "maturity_date": "2027-03-01",
            "source_url": NSDL, "fetched_at": "2026-12-16", "quote": LISTING}
    base.update(over)
    isin = base["isin"]
    if "quote" not in over and isin:
        base["quote"] = LISTING.replace(OLDER, isin)
    rows = base["payments"] if isinstance(base.get("payments"), list) else ()
    for row in rows if not bare and isin else ():
        if not (isinstance(row, dict) and {"quote", "source_url"} <= set(row)):
            continue
        if isin not in row["quote"].upper() + row["source_url"].upper() and "isin_quote" not in row:
            row["isin_quote"] = "{} {} NCD".format(isin, ISSUER)
    return base


def payment(**over):
    base = {"kind": "paid", "date": "2025-03-01", "quote": PAID, "source_url": BSE,
            "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def marker(**over):
    base = {"status": "not_found", "source_url": BSE, "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def given(bonds=None, complete=True, checked=None):
    found = {"isin": THIS, "fields": {}}
    if bonds is not None:
        found["earlier_bonds"] = bonds
    if complete is not None and bonds:
        found["earlier_bonds_complete"] = complete
    if checked is not None:
        found["earlier_bonds_checked"] = checked
    return found


def history(*days, kind="payment_delay"):
    """A defaults section whose Default history holds an event on each day."""
    rows = [{"event_date": {"value": day, "source_url": BSE, "fetched_at": "2026-12-16",
                            "status": "agent_found", "quote": "SYNTHETIC: " + day},
             "kind": {"value": kind, "source_url": BSE, "fetched_at": "2026-12-16",
                      "status": "agent_found", "quote": "SYNTHETIC: " + kind},
             "description": {"value": "x", "source_url": BSE, "fetched_at": "2026-12-16",
                             "status": "agent_found", "quote": "SYNTHETIC: x"}}
            for day in days]
    section = {"history": {"state": "found" if rows else "not_checked", "check": None
                           if rows else {"value": None, "source_url": None, "fetched_at": None,
                                         "status": "not_checked"}, "rows": rows},
               "payment_status": {"state": "not_checked", "rows": [],
                                  "check": {"value": None, "source_url": None,
                                            "fetched_at": None, "status": "not_checked"}}}
    return section


FIELDS = {"issuer_name": {"value": ISSUER, "source_url": NSDL, "fetched_at": "2026-12-16",
                          "status": "agent_found", "quote": "SYNTHETIC: " + ISSUER}}


def valid(section, past):
    """The bundle contract (analyze/earlier_bonds.py validate), as sections.py calls it."""
    eb.validate(section, past, FIELDS, THIS)


def collect(bonds=None, complete=True, checked=None, run_day=RUN_DAY, past=None, issuer=ISSUER,
            unknown=False, isin=THIS):
    return eb.collect(given(bonds, complete, checked), isin, issuer, past or history(), run_day,
                      issuer_unknown=unknown)


class AcceptedTest(unittest.TestCase):
    def test_a_listed_bond_is_kept_with_its_page_and_quote(self):
        section, notes, warnings = collect([bond()])
        self.assertEqual(section["state"], "found")
        self.assertEqual(section["as_of"], RUN_DAY.isoformat())
        self.assertIs(section["complete"], True)
        self.assertIsNone(section["checked"])
        (one,) = section["bonds"]
        self.assertEqual((one["isin"], one["issue_date"], one["maturity_date"]),
                         (OLDER, "2024-03-01", "2027-03-01"))
        self.assertEqual((one["source_url"], one["fetched_at"], one["quote"], one["status"]),
                         (NSDL, "2026-12-16", LISTING, "agent_found"))
        self.assertEqual((one["payments"], one["payments_checked"]), ([], None))
        self.assertEqual((notes, warnings), ([], []))
        valid(section, history())

    def test_no_key_is_not_checked_and_asks_the_agent(self):
        section, notes, _ = collect(None)
        self.assertEqual((section["state"], section["bonds"], section["checked"]),
                         ("not_checked", [], None))
        self.assertIsNone(section["complete"])
        self.assertEqual(len(notes), 1)
        self.assertIn("earlier_bonds", notes[0])
        valid(section, history())

    def test_an_empty_list_with_the_page_checked_is_not_found(self):
        section, notes, _ = collect([], checked=marker(source_url=NSDL))
        self.assertEqual(section["state"], "not_found")
        self.assertEqual(section["checked"], {"source_url": NSDL, "fetched_at": "2026-12-16"})
        self.assertEqual(notes, [])
        valid(section, history())

    def test_a_bond_without_an_isin_and_without_a_maturity_date_is_kept(self):
        section, _, _ = collect([bond(isin=None, maturity_date=None)])
        self.assertEqual((section["bonds"][0]["isin"], section["bonds"][0]["maturity_date"]),
                         (None, None))
        valid(section, history())

    def test_bonds_are_kept_newest_issue_first(self):
        section, _, _ = collect([bond(isin=OLDEST, issue_date="2022-01-10", maturity_date=None),
                                 bond(), bond(isin=None, issue_date="2025-05-05")])
        self.assertEqual([one["issue_date"] for one in section["bonds"]],
                         ["2025-05-05", "2024-03-01", "2022-01-10"])
        valid(section, history())

    def test_the_source_may_be_a_depository_an_exchange_sebi_or_an_agency(self):
        for url in (NSDL, BSE, NSE, CRISIL, "https://www.sebi.gov.in/filings/x.html"):
            with self.subTest(url):
                section, _, _ = collect([bond(source_url=url)])
                self.assertEqual(section["state"], "found")

    def test_an_old_bond_is_not_cut_off_by_a_date_window(self):
        section, _, _ = collect([bond(isin=OLDEST, issue_date="2009-01-05",
                                      maturity_date="2012-01-05")])
        self.assertEqual(section["bonds"][0]["issue_date"], "2009-01-05")

    def test_an_isin_of_another_code_is_kept_when_the_quote_names_the_issuer(self):
        quote = "INE9Z9Z07015 Yeemak Pvt Ltd 9% NCD allotted 01-03-2024"
        section, _, _ = collect([bond(isin=OTHER_CODE, quote=quote)])
        self.assertEqual(section["bonds"][0]["isin"], OTHER_CODE)
        valid(section, history())


class RefusedTest(unittest.TestCase):
    def refused(self, bonds, *words, **kw):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(bonds, **kw)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_this_bond_itself_is_refused(self):
        self.refused([bond(isin=THIS)], "earlier_bonds[0]", "this Bond")

    def test_a_badly_formed_isin_is_refused(self):
        for isin in ("INE2O4L0702", "ine2o4l07024", "INE2O4L07025", "XX2O4L07024", ""):
            with self.subTest(isin):
                self.refused([bond(isin=isin)], "earlier_bonds[0].isin")

    def test_a_duplicate_isin_is_refused(self):
        self.refused([bond(), bond(issue_date="2023-01-01")], "earlier_bonds[1]", "twice")

    def test_a_listed_bond_that_is_not_the_issuers_is_refused_unless_the_quote_names_it(self):
        message = self.refused([bond(isin=OTHER_CODE, quote="INE9Z9Z07015 9.5% NCD allotted 01-03-2024")],
                               "earlier_bonds[0]", "INE9Z9Z", "Issuer")
        self.assertIn("quote", message)

    def test_an_other_code_with_only_a_part_of_the_issuers_name_is_refused(self):
        self.refused([bond(isin=OTHER_CODE, quote="INE9Z9Z07015 Yeemak 9% NCD")],
                     "earlier_bonds[0]")

    def test_a_judged_issuer_is_needed_for_an_other_code_unless_it_is_unreadable(self):
        quote = "INE9Z9Z07015 Yeemak Private Limited 9% NCD"
        self.refused([bond(isin=OTHER_CODE, quote=quote)], "Issuer name", issuer=None)
        section, _, _ = collect([bond(isin=OTHER_CODE, quote=quote)], issuer=None, unknown=True)
        self.assertEqual(section["state"], "found")

    def test_an_unlisted_website_is_refused(self):
        for url in ("https://www.bondsindia.example.com/x", NEWS,
                    "https://www.moneycontrol.com/x"):
            with self.subTest(url):
                self.refused([bond(source_url=url)], "earlier_bonds[0]", "source_url must be a page")

    def test_dates_must_be_dates_not_after_today_and_in_order(self):
        for over in ({"issue_date": "01-03-2024"}, {"issue_date": "2026-12-19"},
                     {"issue_date": None}, {"maturity_date": "March 2027"},
                     {"maturity_date": "2024-02-29"}):
            with self.subTest(over):
                self.refused([bond(**over)], "earlier_bonds[0]")

    def test_a_maturity_in_the_future_is_fine(self):
        section, _, _ = collect([bond(maturity_date="2035-01-01")])
        self.assertEqual(section["bonds"][0]["maturity_date"], "2035-01-01")

    def test_a_fetch_date_after_today_is_refused(self):
        self.refused([bond(fetched_at="2026-12-30")], "earlier_bonds[0]", "fetched_at")

    def test_an_unknown_or_missing_key_is_named(self):
        self.refused([bond(coupon="9")], "earlier_bonds[0]", "coupon")
        item = bond()
        del item["quote"]
        self.refused([item], "earlier_bonds[0]", "quote")

    def test_a_quote_shortened_with_dots_or_holding_advice_is_refused(self):
        self.refused([bond(quote="INE2O4L07024 ... 9.5% NCD")], "earlier_bonds[0]")
        self.refused([bond(quote="INE2O4L07024 safe to buy")], "earlier_bonds[0]")

    def test_more_than_twenty_bonds_are_refused_with_the_way_out(self):
        many = [bond(isin=None, issue_date="2024-01-{:02d}".format(day)) for day in range(1, 22)]
        self.refused(many, "at most 20", "earlier_bonds_complete")

    def test_the_list_must_say_if_it_is_complete(self):
        self.refused([bond()], "earlier_bonds_complete", complete=None)
        self.refused([bond()], "earlier_bonds_complete", complete="yes")

    def test_a_complete_flag_without_a_list_is_refused(self):
        with self.assertRaises(facts.FactsError) as ctx:
            eb.collect({"isin": THIS, "fields": {}, "earlier_bonds_complete": True}, THIS, ISSUER,
                       history(), RUN_DAY)
        self.assertIn("earlier_bonds_complete", str(ctx.exception))

    def test_a_list_must_be_a_list(self):
        self.refused({"a": 1}, "earlier_bonds", "list")

    def test_an_empty_list_needs_the_page_that_was_checked(self):
        self.refused([], "earlier_bonds_checked")
        self.refused([], "earlier_bonds_checked", checked=marker(status="agent_found"))
        self.refused([], "earlier_bonds_checked",
                    checked=marker(source_url="https://www.example.com/x"))
        self.refused([bond()], "contradicts", checked=marker())

    def test_the_checked_marker_without_the_list_is_refused(self):
        with self.assertRaises(facts.FactsError) as ctx:
            eb.collect({"isin": THIS, "fields": {}, "earlier_bonds_checked": marker()}, THIS,
                       ISSUER, history(), RUN_DAY)
        self.assertIn("earlier_bonds", str(ctx.exception))

    def test_every_fault_of_every_bond_is_told_at_once(self):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([bond(isin=THIS), bond(isin="INE2O4L0702"), bond(issue_date="x")])
        self.assertEqual(len(ctx.exception.problems), 3)


def with_payments(*rows, checked=None):
    one = bond(payments=list(rows))
    if checked is not None:
        one["payments_checked"] = checked
    return one


class PaymentsAcceptedTest(unittest.TestCase):
    def test_a_paid_row_on_an_exchange_page_is_kept_oldest_first(self):
        section, _, _ = collect([with_payments(payment(date="2026-03-01", source_url=NSE),
                                               payment(date="2025-03-01"))])
        rows = section["bonds"][0]["payments"]
        self.assertEqual([(one["kind"], one["date"]) for one in rows],
                         [("paid", "2025-03-01"), ("paid", "2026-03-01")])
        self.assertEqual((rows[0]["quote"], rows[0]["source_url"], rows[0]["fetched_at"],
                          rows[0]["status"]), (PAID, BSE, "2026-12-16", "agent_found"))
        self.assertIsNone(section["bonds"][0]["payments_checked"])
        valid(section, history())

    def test_a_late_or_missed_row_needs_a_default_history_event_of_the_same_date(self):
        past = history("2025-03-01", "2025-09-01")
        for kind, quote in (("late", LATE), ("missed", MISSED)):
            for url in (BSE, NSE, CRISIL, NEWS, "https://www.sebi.gov.in/order.html", NSDL):
                with self.subTest(kind, url=url):
                    section, _, _ = collect([with_payments(
                        payment(kind=kind, quote=quote, source_url=url))], past=past)
                    self.assertEqual(section["bonds"][0]["payments"][0]["kind"], kind)
                    valid(section, past)

    def test_a_payment_record_the_agent_found_none_of_is_kept_as_a_marker(self):
        section, _, _ = collect([with_payments(checked=marker(source_url=NSE))])
        one = section["bonds"][0]
        self.assertEqual(one["payments"], [])
        self.assertEqual(one["payments_checked"], {"source_url": NSE, "fetched_at": "2026-12-16"})
        valid(section, history())

    def test_a_bond_with_no_isin_may_have_a_payment_row(self):
        section, _, _ = collect([bond(isin=None, payments=[payment()])])
        self.assertEqual(len(section["bonds"][0]["payments"]), 1)

    def test_payment_quotes_that_state_the_event(self):
        past = history("2025-03-01")
        good = {"paid": ("Interest paid on due date", "Redemption payment was made timely",
                         "The principal was repaid on 1 March 2025",
                         "Payment of interest made on the due date"),
                "late": ("Delay in payment of interest by 3 days", "The coupon was paid late",
                         "Interest payment overdue by two days", "Delayed payment of principal"),
                "missed": ("Default in payment of interest", "The interest has not been paid",
                           "Non-payment of the redemption amount", "Interest remained unpaid",
                           "The Company failed to pay the instalment")}
        for kind, quotes in good.items():
            for quote in quotes:
                with self.subTest(kind=kind, quote=quote):
                    source = BSE
                    section, _, _ = collect([with_payments(
                        payment(kind=kind, quote=quote, source_url=source))], past=past)
                    self.assertEqual(len(section["bonds"][0]["payments"]), 1)


class PaymentsRefusedTest(unittest.TestCase):
    def refused(self, rows, *words, checked=None, past=None):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([with_payments(*rows, checked=checked)], past=past)
        for word in words:
            self.assertIn(word, str(ctx.exception))
        return str(ctx.exception)

    def test_a_paid_row_is_only_taken_from_an_exchange_page(self):
        for url in (NSDL, CRISIL, NEWS, "https://www.sebi.gov.in/x.html"):
            with self.subTest(url):
                self.refused([payment(source_url=url)], "earlier_bonds[0].payments[0]",
                             "source_url must be a page of one of nseindia.com, bseindia.com")

    def test_a_late_or_missed_row_is_refused_on_a_page_the_default_history_refuses(self):
        past = history("2025-03-01")
        for url in ("https://www.example.com/x", "https://www.moneycontrol.com/forum/x"):
            with self.subTest(url):
                self.refused([payment(kind="late", quote=LATE, source_url=url)],
                             "earlier_bonds[0].payments[0]", "source_url", past=past)

    def test_a_paid_quote_without_the_words_of_a_payment_made_is_refused(self):
        for quote in ("The Bond carries a coupon of 9.5%", "The debentures were allotted",
                      "Paid-up capital of the Company is large", "Timely action taken"):
            with self.subTest(quote):
                self.refused([payment(quote=quote)], "payments[0]", "quote")

    def test_a_paid_quote_that_says_unpaid_not_paid_delay_or_default_is_refused(self):
        for quote in ("Interest remained unpaid on the due date",
                      "Interest was not paid on the due date",
                      "Payment of interest was made after a delay",
                      "Payment made after the default was cured",
                      "No payment was made on the due date",
                      "Interest could be paid on the due date",
                      "The interest was paid late"):
            with self.subTest(quote):
                self.refused([payment(quote=quote)], "payments[0]", "quote")

    def test_a_late_or_missed_quote_needs_a_fault_word_and_a_payment_word(self):
        past = history("2025-03-01")
        for kind in ("late", "missed"):
            for quote in ("The interest was paid on the due date", "There was a delay",
                          "Default", "The company reported strong results"):
                with self.subTest(kind=kind, quote=quote):
                    self.refused([payment(kind=kind, quote=quote)], "payments[0]", "quote",
                                 past=past)

    def test_a_hypothetical_late_or_missed_quote_is_refused(self):
        past = history("2025-03-01")
        self.refused([payment(kind="late", quote="Interest payment could be delayed")],
                     "payments[0]", "could", past=past)

    def test_a_late_or_missed_row_with_no_default_history_event_that_day_is_refused(self):
        for kind, quote in (("late", LATE), ("missed", MISSED)):
            with self.subTest(kind):
                message = self.refused([payment(kind=kind, quote=quote)], "payments[0]",
                                       "2025-03-01", "Default history", "defaults.events",
                                       past=history("2025-04-01"))
                self.assertIn("payment_delay", message)

    def test_a_rating_default_row_does_not_stand_for_a_payment(self):
        self.refused([payment(kind="late", quote=LATE)], "defaults.events",
                     past=history("2025-03-01", kind="rating_default"))

    def test_the_kind_is_one_of_paid_late_missed(self):
        self.refused([payment(kind="repaid")], "payments[0].kind", "paid, late, missed")

    def test_a_payment_date_is_a_date_not_after_today_and_not_before_the_bond_was_issued(self):
        for day in ("March 2025", "2026-12-19", "2024-02-28", None):
            with self.subTest(day):
                self.refused([payment(date=day)], "payments[0].date")

    def test_a_row_given_twice_is_refused(self):
        self.refused([payment(), payment()], "payments[1]", "twice")

    def test_unknown_or_missing_keys_are_named(self):
        self.refused([payment(note="x")], "payments[0]", "note")
        row = payment()
        del row["quote"]
        self.refused([row], "payments[0]", "quote")

    def test_the_rows_and_the_marker_contradict_each_other(self):
        self.refused([payment()], "payments_checked", "contradicts", checked=marker())

    def test_the_marker_is_a_not_found_page_of_an_exchange(self):
        for bad in (marker(status="agent_found"), marker(source_url=NSDL),
                    marker(source_url=CRISIL), {"source_url": BSE}):
            with self.subTest(bad):
                self.refused([], "payments_checked", checked=bad)

    def test_payments_must_be_a_list(self):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([bond(payments={"a": 1})])
        self.assertIn("earlier_bonds[0].payments", str(ctx.exception))


class ContractTest(unittest.TestCase):
    def section(self, bonds=None, **kw):
        bonds = [with_payments(payment(date="2025-03-01"), payment(kind="late", quote=LATE,
                                                                  date="2025-09-01",
                                                                  source_url=NSE))] \
            if bonds is None else bonds
        return collect(bonds, past=history("2025-09-01"), **kw)[0]

    def refused(self, mutate, *words, past=None):
        section = copy.deepcopy(self.section())
        mutate(section)
        with self.assertRaises(bundle.ContractError) as ctx:
            valid(section, past or history("2025-09-01"))
        for word in words:
            self.assertIn(word, str(ctx.exception))

    def test_a_section_made_by_collect_is_valid(self):
        valid(self.section(), history("2025-09-01"))

    def test_a_late_row_with_no_event_in_the_default_history_is_refused_again(self):
        self.refused(lambda s: None, "Default history", "2025-09-01", past=history())

    def test_a_hand_edited_row_is_refused_by_the_same_checks(self):
        edits = {
            "a paid row on a news page": lambda s: s["bonds"][0]["payments"][0].update(
                source_url=NEWS),
            "a paid quote with unpaid": lambda s: s["bonds"][0]["payments"][0].update(
                quote="Interest remained unpaid"),
            "a date after today": lambda s: s["bonds"][0]["payments"][0].update(
                date="2026-12-30"),
            "this Bond itself": lambda s: s["bonds"][0].update(isin=THIS),
            "another issuer's code": lambda s: s["bonds"][0].update(
                isin=OTHER_CODE, quote="INE9Z9Z07015 NCD"),
            "a bad ISIN": lambda s: s["bonds"][0].update(isin="INE2O4L07025"),
            "an unlisted site": lambda s: s["bonds"][0].update(source_url="https://x.example.com/a"),
            "a shortened quote": lambda s: s["bonds"][0].update(quote="INE2O4L07024 ... NCD"),
            "a wrong state": lambda s: s.update(state="not_found"),
            "no bonds when found": lambda s: s.update(bonds=[]),
            "a missing key": lambda s: s.pop("complete"),
            "an extra key": lambda s: s.update(extra=1),
            "complete not a bool": lambda s: s.update(complete="yes"),
            "a marker with rows": lambda s: s["bonds"][0].update(
                payments_checked={"source_url": BSE, "fetched_at": "2026-12-16"}),
            "a bad as_of": lambda s: s.update(as_of="yesterday"),
            "a bond status": lambda s: s["bonds"][0].update(status="ok"),
            "rows out of order": lambda s: s["bonds"][0]["payments"].reverse(),
            "bonds out of order": lambda s: s.update(bonds=[s["bonds"][0], dict(
                s["bonds"][0], isin=OLDEST, issue_date="2025-01-01")]),
            "a duplicate bond": lambda s: s.update(bonds=[s["bonds"][0], s["bonds"][0]]),
        }
        for name, edit in edits.items():
            with self.subTest(name):
                self.refused(edit)

    def test_a_not_found_section_holds_the_page_checked_and_no_bonds(self):
        section = collect([], checked=marker(source_url=NSDL))[0]
        valid(section, history())
        for edit in (lambda s: s.update(checked=None),
                     lambda s: s.update(checked={"source_url": "https://x.example.com/a",
                                                 "fetched_at": "2026-12-16"}),
                     lambda s: s.update(complete=True)):
            broken = copy.deepcopy(section)
            edit(broken)
            with self.assertRaises(bundle.ContractError):
                valid(broken, history())

    def test_a_not_checked_section_holds_nothing(self):
        section = collect(None)[0]
        valid(section, history())
        for edit in (lambda s: s.update(checked={"source_url": BSE, "fetched_at": "2026-12-16"}),
                     lambda s: s.update(complete=False)):
            broken = copy.deepcopy(section)
            edit(broken)
            with self.assertRaises(bundle.ContractError):
                valid(broken, history())

    def test_the_section_may_hold_checked_on_for_an_evidence_day(self):
        section = self.section()
        section["checked_on"] = "2026-12-18"
        section["as_of"] = "2026-12-17"
        valid(section, history("2025-09-01"))


# --- the report (section 5, section 10), the gates and the command line ----------------------

TATA = "Tata Steel Limited"
T_THIS, T_OLD, T_OLDER = "INE081A08314", "INE081A07019", "INE081A07027"
T_NSDL = "https://www.indiabondinfo.nsdl.com/csqs/qs.html?isin=INE081A07019"
LISTING_T = "INE081A07019 Tata Steel Limited 9.50% NCD date of allotment 01-03-2024"
LISTING_T2 = "INE081A07027 Tata Steel Limited 8.25% NCD date of allotment 10-01-2022"


def event(day, kind="payment_delay"):
    def field(value):
        return {"value": value, "source_url": BSE, "fetched_at": "2026-12-16",
                "status": "agent_found", "quote": "SYNTHETIC: " + value}
    return {"event_date": field(day), "kind": field(kind), "description": field("Interest delay")}


def tata(bonds=None, complete=True, checked=None, events=(), searched=()):
    found = sws.company()
    if events:
        found["defaults"] = dict(found["defaults"], events=[event(day) for day in events])
        del found["defaults"]["history_status"]
    if bonds is not None:
        found["earlier_bonds"] = bonds
        if bonds and complete is not None:
            found["earlier_bonds_complete"] = complete
    if checked is not None:
        found["earlier_bonds_checked"] = checked
    if searched:
        found["searches"] = list(searched)
    return found


def tata_bond(isin=T_OLD, quote=LISTING_T, **over):
    return bond(isin=isin, quote=quote, source_url=T_NSDL, **over)


def section_five(text):
    start = text.index("#### Earlier Bonds")
    return text[start:text.index("#### Group companies")]


class ReportTest(unittest.TestCase):
    def render(self, found):
        import report
        return report.render(sws.build(found))

    def test_a_bond_is_a_table_row_with_its_payment_record_and_source(self):
        found = tata([tata_bond(payments=[
            payment(date="2025-03-01", source_url=BSE),
            payment(kind="late", date="2025-09-01", quote=LATE, source_url=NSE)]),
            tata_bond(isin=T_OLDER, quote=LISTING_T2, issue_date="2022-01-10",
                      maturity_date=None, payments_checked=marker(source_url=BSE)),
            tata_bond(isin=None, quote="Tata Steel Limited NCD allotted 2020-05-05",
                      issue_date="2020-05-05")], events=["2025-09-01"])
        text = self.render(found)
        part = section_five(text)
        import report
        self.assertIn(report.EARLIER_BONDS_NOTE, part)
        self.assertIn(report.EARLIER_BONDS_PAYMENTS_NOTE, part)
        self.assertLess(text.index("#### Exchange and regulator filings"),
                        text.index("#### Earlier Bonds"))
        self.assertLess(text.index("#### Earlier Bonds"), text.index("#### Group companies"))
        rows = [one for one in part.splitlines() if one.startswith("| INE") or one.startswith(
            "| ISIN not stated")]
        self.assertEqual(len(rows), 3)
        self.assertIn("| Bond (ISIN) | Issued | Matures | Payments | Source |", part)
        self.assertIn(report.EARLIER_BONDS_KINDS_NOTE, part)
        self.assertLess(part.index(report.EARLIER_BONDS_KINDS_NOTE), part.index("| Bond (ISIN)"))
        first = rows[0]  # newest first
        self.assertIn("INE081A07019", first)
        self.assertIn("2024-03-01", first)
        self.assertIn("2027-03-01", first)
        self.assertIn("Paid 2025-03-01 ([BSE]({}))".format(BSE), first)
        self.assertIn("Late 2025-09-01 ([NSE]({}))".format(NSE), first)
        self.assertIn("[NSDL]({})".format(T_NSDL), first)
        self.assertNotIn("fetched", first)  # the dates are in section 10
        self.assertNotIn(PAID, first)  # the words are in section 10
        second = next(one for one in rows if "INE081A07027" in one)
        self.assertIn("Not stated", second)  # no maturity date
        self.assertIn("Not found: no payment record on [BSE]({})".format(BSE), second)
        third = next(one for one in rows if one.startswith("| ISIN not stated"))
        self.assertIn("Not checked", third)
        for row in rows:
            self.assertNotIn("paid properly", row.lower())

    def test_the_words_behind_the_rows_are_in_section_10(self):
        found = tata([tata_bond(payments=[payment(date="2025-03-01")])])
        tail = self.render(found)
        tail = tail[tail.index("## 10."):]
        self.assertIn("Earlier Bonds: the words behind section 5", tail)
        self.assertIn('"{}"'.format(LISTING_T), tail)
        self.assertIn('"{}"'.format(PAID), tail)
        self.assertIn("<{}> (fetched 2026-12-16)".format(BSE), tail)

    def test_payments_of_the_same_kind_and_date_are_one_entry_with_every_link(self):
        found = tata([tata_bond(payments=[
            payment(date="2025-03-01", source_url=BSE),
            payment(date="2025-03-01", source_url=NSE, quote="Interest paid on due date"),
            payment(date="2025-09-01", source_url=BSE)])])
        row = next(one for one in section_five(self.render(found)).splitlines()
                   if one.startswith("| INE081A07019"))
        self.assertEqual(row.count("Paid 2025-03-01"), 1)
        self.assertIn("Paid 2025-03-01 ([BSE]({}), [NSE]({}))".format(BSE, NSE), row)
        self.assertIn("Paid 2025-09-01 ([BSE]({}))".format(BSE), row)

    def test_the_table_is_accepted_by_the_source_graders_and_its_dates_are_in_section_10(self):
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(here), "evals"))
        import graders
        found = tata([tata_bond(payments=[payment(date="2025-03-01"), payment(
            kind="late", date="2025-09-01", quote=LATE, source_url=NSE)],
            ), tata_bond(isin=T_OLDER, quote=LISTING_T2, issue_date="2022-01-10",
                         payments_checked=marker(source_url=BSE))], events=["2025-09-01"])
        text = self.render(found)
        self.assertTrue(graders.source_on_numbers(text).ok,
                        graders.source_on_numbers(text).reasons)
        tail = text[text.index("## 10."):]
        for url in (BSE, NSE, T_NSDL):
            self.assertIn("<{}> (fetched 2026-12-16)".format(url), tail)
        # a table link with no fetch date in section 10 is not accepted
        broken = text.replace("<{}> (fetched 2026-12-16)".format(NSE), "<{}>".format(NSE))
        self.assertFalse(graders.source_on_numbers(broken).ok)

    def test_the_isin_quote_is_shown_in_section_10(self):
        row = payment(isin_quote="Scrip INE081A07019 Tata Steel 9.5% NCD")
        found = tata([tata_bond(bare=True, payments=[row])])
        tail = self.render(found)
        tail = tail[tail.index("Earlier Bonds: the words behind"):]
        self.assertIn('"Scrip INE081A07019 Tata Steel 9.5% NCD"', tail)

    def test_a_bond_with_no_page_checked_reads_not_checked_with_its_reason(self):
        text = section_five(self.render(tata([tata_bond()])))
        row = next(one for one in text.splitlines() if one.startswith("| INE081A07019"))
        self.assertIn(searches.NO_SEARCH, row)
        proof = {"topic": "earlier_bonds", "looked_at": "INE081A07019 payment reg 57 on bseindia.com",
                 "searched_at": "2026-12-16", "result": "nothing_found",
                 "saw": "No records found for INE081A07019"}
        text = section_five(self.render(tata([tata_bond()], searched=[proof])))
        row = next(one for one in text.splitlines() if one.startswith("| INE081A07019"))
        self.assertIn(searches.NOT_SETTLED, row)
        gone = dict(proof, result="unavailable", saw="Service unavailable")
        text = section_five(self.render(tata([tata_bond()], searched=[gone])))
        self.assertIn(searches.UNAVAILABLE, text)

    def test_a_page_read_for_an_earlier_bond_is_no_try_of_the_website_for_this_bond(self):
        import report
        data = sws.build(tata([tata_bond(payments=[payment(source_url=NSE)])]))
        nse = dict((site.name, how) for site, how in report._websites(data))["NSE"]
        self.assertEqual(nse, "untried")

    def test_the_fixed_line_says_a_missing_record_shows_nothing_about_payment(self):
        import report
        self.assertEqual(report.EARLIER_BONDS_PAYMENTS_NOTE,
                         "A missing payment record does not show that a payment was made or "
                         "missed.")

    def test_a_source_with_more_bonds_is_said_so_and_a_complete_one_is_not(self):
        text = section_five(self.render(tata([tata_bond()], complete=False)))
        self.assertIn("lists more earlier Bonds than are shown here", text)
        text = section_five(self.render(tata([tata_bond()], complete=True)))
        self.assertNotIn("more earlier Bonds", text)

    def test_no_key_reads_not_checked_and_an_empty_list_reads_not_found(self):
        text = self.render(tata())
        self.assertIn("- Earlier Bonds: {}.".format(searches.NO_SEARCH), section_five(text))
        self.assertIn("- Earlier Bonds: {}.".format(searches.NO_SEARCH),
                      text[text.index("### What was not checked"):])
        text = self.render(tata([], checked=marker(source_url=T_NSDL)))
        self.assertIn("- Earlier Bonds: Not found. Checked: <{}> (fetched 2026-12-16)".format(
            T_NSDL), section_five(text))

    def test_a_listed_bond_is_not_counted_in_the_risk_score_or_data_coverage(self):
        with_bonds = sws.build(tata([tata_bond(payments=[payment(
            kind="late", quote=LATE, date="2025-09-01", source_url=NSE)])],
            events=["2025-09-01"]))
        without = sws.build(tata(events=["2025-09-01"]))
        self.assertEqual(with_bonds["data_coverage"], without["data_coverage"])
        self.assertEqual(with_bonds["risk"], without["risk"])

    def test_a_late_payment_counts_once_in_the_default_history(self):
        found = tata([tata_bond(payments=[payment(
            kind="late", quote=LATE, date="2025-09-01", source_url=NSE)])],
            events=["2025-09-01"])
        data = sws.build(found)
        self.assertEqual(len(data["defaults"]["history"]["rows"]), 1)

    def test_the_checklist_points_to_the_payment_records(self):
        text = self.render(tata([tata_bond()]))
        line = next(one for one in text.splitlines()
                    if one.startswith("- Check") and "earlier Bonds" in one)
        self.assertTrue(line.endswith("See section 5."))
        self.assertFalse(any(ch.isdigit() for ch in line.replace("section 5", "")))

    def test_the_fixed_text_holds_no_advice_or_accusation(self):
        import report
        from analyze import screen
        for text in (report.EARLIER_BONDS_NOTE, report.EARLIER_BONDS_PAYMENTS_NOTE, eb.TITLE,
                     *eb.KIND_NAMES.values()):
            with self.subTest(text):
                self.assertEqual(screen.advice_matches(text), [])
                for word in ("fraud", "lied", "lying", "brib", "scam", "should", "properly"):
                    self.assertNotIn(word, text.lower())


class GateTest(unittest.TestCase):
    def data(self, bonds, items=(), government=False):
        section = collect(bonds, issuer=ISSUER, isin=THIS, past=history())[0]
        fields = dict(FIELDS)
        if government:
            fields["issuer_type"] = {"value": "Government", "source_url": NSDL,
                                     "fetched_at": "2026-12-16", "status": "agent_found",
                                     "quote": "SYNTHETIC: Government"}
        return {"fields": fields, "earlier_bonds": section, "searches": list(items)}

    def record(self, isin, **over):
        base = {"topic": "earlier_bonds", "looked_at": isin + " Regulation 57 on bseindia.com",
                "searched_at": "2026-12-16", "result": "nothing_found",
                "saw": "No records found"}
        base.update(over)
        return base

    def test_every_listed_bond_with_neither_rows_nor_marker_needs_a_search_naming_its_isin(self):
        bonds = [bond(), bond(isin=OLDEST, issue_date="2022-01-01"),
                 bond(isin="INE2O4L07040", issue_date="2021-01-01",
                      payments=[payment(date="2021-06-01")]),
                 bond(isin="INE2O4L07057", issue_date="2020-01-01",
                      payments_checked=marker())]
        (ask,) = eb.asks(self.data(bonds, [self.record(OLDER)]))
        self.assertIn(OLDEST, ask)
        for isin in (OLDER, "INE2O4L07040", "INE2O4L07057"):
            self.assertNotIn(isin, ask)
        self.assertIn("earlier_bonds", ask)
        self.assertIn("payments_checked", ask)
        self.assertIn("defaults.events", ask)
        self.assertEqual(eb.asks(self.data(bonds, [self.record(OLDER), self.record(OLDEST)])), [])

    def test_a_search_without_what_it_saw_or_for_another_isin_does_not_count(self):
        bonds = [bond()]
        for item in ({k: v for k, v in self.record(OLDER).items() if k != "saw"},
                     self.record(OLDEST), self.record("INE2O4L070240"),
                     self.record(OLDER, topic="news")):
            with self.subTest(item):
                self.assertTrue(eb.asks(self.data(bonds, [item])))

    def test_a_bond_without_an_isin_cannot_be_asked_for(self):
        self.assertEqual(eb.asks(self.data([bond(isin=None)])), [])

    def test_no_ask_for_a_government_bond_or_no_bonds(self):
        self.assertEqual(eb.asks(self.data([bond()], government=True)), [])
        self.assertEqual(eb.asks(self.data(None)), [])

    def test_the_topic_is_in_the_search_record_and_a_missing_list_is_a_gap(self):
        self.assertIn("earlier_bonds", searches.TOPICS)
        self.assertEqual(searches.label("earlier_bonds"), "Earlier Bonds")
        self.assertNotIn("earlier_bonds", searches.GOVERNMENT_TOPICS)
        data = sws.build(tata())
        found = sections.parts(data)
        self.assertIn("earlier_bonds", searches.missing([], found, False))
        self.assertNotIn("earlier_bonds", searches.missing([], found, True))
        done = sws.build(tata([tata_bond()]))
        self.assertNotIn("earlier_bonds", searches.missing([], sections.parts(done), False))


class CommandLineTest(unittest.TestCase):
    """The command line (require_searches): a facts file that lists Bonds without looking at
    their payments is refused, saying what to do; a late payment that is not in the Default
    history is refused with the instruction to add it there."""

    def run_with(self, found, require_searches=True):
        import contextlib
        import io
        import json
        import os
        import tempfile
        import run
        from tests.fakeweb import make_fetcher
        with tempfile.TemporaryDirectory() as tmp:
            path, req = os.path.join(tmp, "found.json"), os.path.join(tmp, "req.txt")
            with open(path, "w") as f:
                json.dump(found, f)
            open(req, "w").close()
            fetcher, _ = make_fetcher({}, os.path.join(tmp, "cache"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = run.main([found["isin"], "--found", path, "--out",
                                 os.path.join(tmp, "b.json"), "--report-dir",
                                 os.path.join(tmp, "reports")], requirements_path=req,
                                fetcher=fetcher, today=sws.RUN_DAY,
                                require_searches=require_searches)
        return code, err.getvalue()

    def test_a_late_payment_missing_from_the_default_history_is_refused_with_the_way_out(self):
        found = tata([tata_bond(payments=[payment(kind="late", quote=LATE, date="2025-09-01",
                                                  source_url=NSE)])])
        code, err = self.run_with(found, require_searches=False)
        self.assertEqual(code, 1)
        self.assertIn("defaults.events", err)
        self.assertIn("2025-09-01", err)

    def test_a_bond_with_no_payment_search_is_refused_and_a_search_lets_it_through(self):
        found = tata([tata_bond()])
        code, err = self.run_with(found)
        self.assertEqual(code, 1)
        self.assertIn(T_OLD, err)
        self.assertIn("Payments of these earlier Bonds not searched", err)
        found["searches"] = [{"topic": "earlier_bonds",
                              "looked_at": "INE081A07019 Regulation 57 on bseindia.com",
                              "searched_at": "2026-12-16", "result": "nothing_found",
                              "saw": "No records found for INE081A07019"}]
        code, err = self.run_with(found)
        self.assertNotIn("Payments of these earlier Bonds not searched", err)

    def test_an_old_facts_file_with_no_earlier_bonds_still_runs_without_the_gate(self):
        code, err = self.run_with(tata(), require_searches=False)
        self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()


class FaultWordsTest(unittest.TestCase):
    """A late or missed quote states a fault that happened: a negated fault, a delay of a filing
    and a delay mixed with a default are refused (review B1); paid refuses a future payment (W2)."""

    def refused(self, kind, quote):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([with_payments(payment(kind=kind, quote=quote))], past=history("2025-03-01"))
        self.assertIn("payments[0]", str(ctx.exception))

    def accepted(self, kind, quote):
        section = collect([with_payments(payment(kind=kind, quote=quote))],
                          past=history("2025-03-01"))[0]
        self.assertEqual(section["bonds"][0]["payments"][0]["kind"], kind)

    def test_a_negated_fault_is_never_late_or_missed(self):
        for quote in ("There was no delay in payment of interest on the debentures",
                      "The company has not defaulted in payment of interest",
                      "Interest on the debentures was paid without delay",
                      "Payment of interest on the debentures is not overdue",
                      "Interest payment, no default or delay, was made on due date",
                      "No default in payment of interest"):
            for kind in ("late", "missed"):
                with self.subTest(kind=kind, quote=quote):
                    self.refused(kind, quote)

    def test_a_delay_of_a_filing_is_never_a_late_payment(self):
        for quote in ("Delay in submission of Regulation 57(1) certificate for payment of interest",
                      "Delay in filing of the intimation of payment of interest",
                      "Payment of interest intimation was filed late"):
            for kind in ("late", "missed"):
                with self.subTest(kind=kind, quote=quote):
                    self.refused(kind, quote)

    def test_a_late_quote_needs_a_late_payment_and_a_missed_quote_a_payment_not_made(self):
        self.accepted("late", "Interest on the debentures was paid after a delay")
        self.accepted("late", "There was a delay in payment of interest on the debentures")
        self.accepted("late", "Intimation of delay in payment of interest")
        self.accepted("late", "Interest was paid on 05-03-2025, after the due date")
        self.refused("paid", "Interest was paid on 05-03-2025, after the due date")
        self.refused("missed", "Interest on the debentures was paid after a delay")
        self.refused("missed", "There was a delay in payment of interest on the debentures")
        self.refused("late", "Interest on the debentures remained unpaid on the due date")
        self.refused("late", "Default in payment of interest after a delay")

    def test_real_non_payment_wording_is_missed(self):
        for quote in ("Interest on the debentures was not paid on the due date",
                      "Interest on the debentures has not been paid",
                      "Non-payment of interest on the debentures",
                      "Interest on the debentures remained unpaid",
                      "The Issuer failed to pay the interest on the debentures",
                      "The interest could not be paid on the debentures",
                      "Default in payment of interest on the debentures",
                      "The company could not pay the interest on the debentures",
                      "The company is unable to make payment of interest",
                      "Principal on the debentures was not repaid"):
            with self.subTest(quote):
                self.accepted("missed", quote)

    def test_a_paid_quote_that_says_the_payment_is_to_come_is_refused(self):
        for quote in ("Interest on the debentures will be paid on the due date",
                      "Interest on the debentures shall be paid on the due date",
                      "Interest to be paid on 01-03-2025 on the debentures",
                      "Payment of interest on the debentures is scheduled for the due date",
                      "Interest payable on the debentures on the due date",
                      "Payment of interest on the debentures is proposed on due date",
                      "Interest on the debentures is due on 01-03-2025 and paid",
                      "Interest on the debentures falls due and is paid"):
            with self.subTest(quote):
                self.refused("paid", quote)

    def test_a_paid_on_due_date_quote_stays_accepted(self):
        self.accepted("paid", "Interest on the debentures was paid on due date")


class OwnIsinTest(unittest.TestCase):
    """The page's words must be about this Bond (review W1)."""

    def refused(self, one, *words, past=None):
        with self.assertRaises(facts.FactsError) as ctx:
            collect([one], past=past)
        for word in words:
            self.assertIn(word, str(ctx.exception))

    def test_a_listing_quote_must_hold_the_bonds_own_isin(self):
        self.refused(bond(quote="Yeemak Private Limited 9.5% NCD allotted"), "quote", OLDER)
        self.refused(bond(quote="INE2O4L07099 Yeemak Private Limited NCD"), "quote", OLDER)
        section = collect([bond(quote="Series: INE2O4L07099, INE2O4L07024 Yeemak NCD")])[0]
        self.assertEqual(len(section["bonds"]), 1)

    def test_a_payment_quote_naming_only_another_isin_is_refused(self):
        self.refused(bond(bare=True, payments=[payment(
            quote="Payment of interest on INE2O4L07099 was made on the due date")]),
            "payments[0]", OLDER)

    def test_a_payment_quote_with_no_isin_needs_the_isin_in_the_page_address(self):
        row = payment(source_url="https://www.bseindia.com/corporates/ann.html?isin=INE2O4L07024")
        section = collect([bond(bare=True, payments=[row])])[0]
        self.assertEqual(len(section["bonds"][0]["payments"]), 1)
        self.refused(bond(bare=True, payments=[payment()]), "payments[0]", "isin_quote", OLDER)

    def test_an_isin_quote_of_the_same_page_stands_in_and_is_kept(self):
        row = payment(isin_quote="Scrip INE2O4L07024 Yeemak 9.5% NCD 2027")
        section = collect([bond(bare=True, payments=[row])])[0]
        self.assertEqual(section["bonds"][0]["payments"][0]["isin_quote"],
                         "Scrip INE2O4L07024 Yeemak 9.5% NCD 2027")
        valid(section, history())

    def test_an_isin_quote_must_hold_the_isin(self):
        self.refused(bond(bare=True, payments=[payment(isin_quote="Scrip 500123 Yeemak NCD")]),
                     "isin_quote", OLDER)
        self.refused(bond(bare=True, payments=[payment(isin_quote="INE2O4L07099 NCD")]),
                     "isin_quote", OLDER)

    def test_a_payment_quote_naming_this_isin_among_many_is_kept(self):
        row = payment(quote="Interest paid on INE2O4L07099, INE2O4L07024 on due date")
        self.assertEqual(len(collect([bond(bare=True, payments=[row])])[0]["bonds"]), 1)


class DatesOfAPaymentAndBondTest(unittest.TestCase):
    def refused(self, one, *words, past=None, this_issued=None):
        with self.assertRaises(facts.FactsError) as ctx:
            eb.collect(given([one]), THIS, ISSUER, past or history(), RUN_DAY,
                       this_issued=this_issued)
        for word in words:
            self.assertIn(word, str(ctx.exception))

    def test_an_earlier_bond_is_issued_before_this_bond(self):
        for day in ("2024-03-01", "2024-02-01"):
            with self.subTest(day):
                self.refused(bond(), "issue_date", "before this Bond", this_issued=day)
        section = eb.collect(given([bond()]), THIS, ISSUER, history(), RUN_DAY,
                             this_issued="2024-03-02")[0]
        self.assertEqual(len(section["bonds"]), 1)
        self.assertEqual(len(eb.collect(given([bond()]), THIS, ISSUER, history(), RUN_DAY)[0][
            "bonds"]), 1)

    def test_a_paid_row_long_after_maturity_is_refused_and_told_to_be_late(self):
        one = bond(maturity_date="2025-03-01", payments=[payment(date="2025-03-20")])
        self.refused(one, "payments[0]", "matured", '"late"')
        ok = bond(maturity_date="2025-03-01", payments=[payment(date="2025-03-05")])
        self.assertEqual(len(collect([ok])[0]["bonds"][0]["payments"]), 1)
        late = bond(maturity_date="2025-03-01", payments=[
            payment(kind="late", date="2025-03-20", quote=LATE)])
        self.assertEqual(len(collect([late], past=history("2025-03-20"))[0]["bonds"]), 1)

    def test_a_payments_checked_page_must_not_be_a_front_page(self):
        for url in ("https://www.bseindia.com/", "https://www.nseindia.com", "https://nsearchives.nseindia.com/"):
            with self.subTest(url):
                self.refused(bond(payments_checked=marker(source_url=url)), "payments_checked",
                             "front page")
        self.assertEqual(len(collect([bond(payments_checked=marker(source_url=NSE))])[0]["bonds"]), 1)


class SharedEventTest(unittest.TestCase):
    """One Default history event serves one Bond's late or missed row, unless its words name both
    or neither (review W5)."""

    def past(self, text):
        past = history("2025-03-01")
        for field in past["history"]["rows"][0].values():
            field["quote"] = text
        past["history"]["rows"][0]["description"]["value"] = text
        return past

    def two(self):
        return [bond(isin=OLDER, quote=LISTING, payments=[payment(kind="late", quote=LATE)]),
                bond(isin=OLDEST, quote="INE2O4L07032 Yeemak NCD allotted 2023", issue_date="2023-03-01",
                     payments=[payment(kind="late", quote=LATE)])]

    def test_an_event_that_names_one_bond_is_refused_for_the_other(self):
        with self.assertRaises(facts.FactsError) as ctx:
            collect(self.two(), past=self.past("Delay in interest on INE2O4L07024"))
        self.assertIn(OLDEST, str(ctx.exception))
        self.assertIn("2025-03-01", str(ctx.exception))

    def test_an_event_that_names_both_or_neither_is_kept(self):
        for text in ("Delay in interest on INE2O4L07024 and INE2O4L07032", "Delay in interest"):
            with self.subTest(text):
                section = collect(self.two(), past=self.past(text))[0]
                self.assertEqual(len(section["bonds"]), 2)
