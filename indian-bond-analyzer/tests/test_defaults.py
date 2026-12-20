"""Defaults and servicing history: the Issuer's recorded defaults, payment delays and
Payment-status disclosures, as the agent found them (synthetic test data throughout)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import defaults, facts, ratings  # noqa: E402

BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachHis/x.pdf"
TODAY = datetime.date(2026, 12, 17)  # the run day, pinned


def agent(value, url=BSE, quote="SYNTHETIC: quote"):
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": quote}


def event(day="2024-03-01", kind="default", text="SYNTHETIC: missed an interest payment",
          url=BSE):
    return {"event_date": agent(day, url), "kind": agent(kind, url),
            "description": agent(text, url)}


def stated(field):
    return field["value"]


class QuotedSourceTest(unittest.TestCase):
    SAID = "SEBI alleges fraud by the promoter"

    def test_an_event_may_quote_a_source_that_says_fraud_but_only_on_the_sources_own_page(self):
        row = event()
        for name in row:
            row[name] = dict(row[name], quote=self.SAID)
        kept = defaults.check_defaults({"defaults": {"events": [row]}}, TODAY)
        self.assertEqual(kept["history"][0][0]["kind"]["quote"], self.SAID)
        for name in row:
            row[name] = dict(row[name], source_url="https://example.com/x")
        with self.assertRaises(facts.FactsError):
            defaults.check_defaults({"defaults": {"events": [row]}}, TODAY)

    def test_a_rating_field_may_quote_it_too_but_not_from_another_site(self):
        field = {"value": "CRISIL AA", "source_url": "https://www.crisilratings.com/x",
                 "fetched_at": "2026-12-15", "status": "agent_found", "quote": self.SAID}
        ratings.check_ratings({"ratings": {"crisil": {"rating": field}}}, TODAY)
        with self.assertRaises(facts.FactsError):
            ratings.check_ratings({"ratings": {"crisil": {
                "rating": dict(field, source_url="https://example.com/x")}}}, TODAY)


class FoundEventsTest(unittest.TestCase):
    def test_events_the_agent_found_come_back_oldest_first_with_one_row_per_date_and_kind(self):
        given = {"events": [event("2024-06-01", "payment_delay"), event("2024-03-01"),
                            event("2024-03-01", text="SYNTHETIC: the same default again")]}
        section, notes, _ = defaults.collect({"defaults": given}, {}, {}, TODAY)
        rows = section["history"]["rows"]
        self.assertEqual([(stated(r["event_date"]), stated(r["kind"])) for r in rows],
                         [("2024-03-01", "default"), ("2024-06-01", "payment_delay")])
        self.assertEqual(stated(rows[0]["description"]), "SYNTHETIC: missed an interest payment")
        self.assertEqual(section["history"]["state"], "found")
        self.assertIsNone(section["history"]["check"])
        # the payment status group was not mentioned, so it is not checked, not "not found"
        self.assertEqual(section["payment_status"]["state"], "not_checked")
        self.assertEqual(len(notes), 1)


def marker(status, url=BSE):
    if status == "not_checked":
        return {"value": None, "source_url": None, "fetched_at": None, "status": status}
    return {"value": None, "source_url": url, "fetched_at": "2026-12-15", "status": status}


def disclosure(due="2024-03-31", status="paid on time", url=BSE):
    return {"due_date": agent(due, url), "status": agent(status, url)}


CRISIL = "https://www.crisilratings.com/en/rationale/x.html"


def rating_field(value, status="agent_found", url=CRISIL):
    field = {"value": value, "source_url": url, "fetched_at": "2026-12-15", "status": status}
    if status == "agent_found":
        field["quote"] = "SYNTHETIC: rating quote"
    return field


def fields(rating, day="2025-02-10", instrument="NCD", status="agent_found", url=CRISIL):
    row = {"rating": rating_field(rating, status, url)}
    if day:
        row["rating_date"] = rating_field(day, status, url)
    if instrument:
        row["instrument"] = rating_field(instrument, status, url)
    return row


def derived(ratings=None, history=None, given=None):
    history = {agency: [{"fields": f, "change": None} for f in rows]
               for agency, rows in (history or {}).items()}
    section, notes, warnings = defaults.collect(given, ratings or {}, history, TODAY)
    return section["history"], notes, warnings


class DerivedFromRatingsTest(unittest.TestCase):
    def test_a_default_grade_rating_becomes_a_rating_default_event_with_its_own_source(self):
        state, _, _ = derived({"crisil": fields("CRISIL D")})
        self.assertEqual(state["state"], "found")
        (row,) = state["rows"]
        self.assertEqual(stated(row["event_date"]), "2025-02-10")
        self.assertEqual(stated(row["kind"]), "rating_default")
        self.assertIn("CRISIL D", stated(row["description"]))
        self.assertIn("CRISIL", stated(row["description"]))
        for name in ("event_date", "kind", "description"):
            self.assertEqual(row[name]["source_url"], CRISIL)
            self.assertEqual(row[name]["status"], "agent_found")
            self.assertEqual(row[name]["quote"], "SYNTHETIC: rating quote")

    def test_a_script_read_rating_keeps_status_ok_and_has_no_quote(self):
        acuite = "https://connect.acuite.in/fcompany-details/X/9th_Mar_26"
        state, _, _ = derived({"acuite": fields("ACUITE D", status="ok", url=acuite)})
        (row,) = state["rows"]
        self.assertEqual(row["kind"]["status"], "ok")
        self.assertNotIn("quote", row["kind"])

    def test_a_short_term_d_and_a_bare_d_with_no_instrument_are_default_grades(self):
        state, _, _ = derived({"icra": fields("[ICRA]D", "2025-03-01", "Commercial Paper"),
                               "care": fields("CARE D", "2025-04-01", None)})
        self.assertEqual([stated(r["event_date"]) for r in state["rows"]],
                         ["2025-03-01", "2025-04-01"])

    def test_issuer_not_cooperating_after_a_d_is_still_a_default_grade(self):
        state, _, _ = derived({"care": fields("CARE D (Issuer Not Cooperating)")})
        self.assertEqual(len(state["rows"]), 1)

    def test_the_published_forms_of_a_default_with_issuer_not_cooperating_are_found(self):
        for text in ("[ICRA]D; ISSUER NOT COOPERATING", "CARE D; ISSUER NOT COOPERATING*",
                     "CRISIL D/Issuer Not Cooperating", "[ICRA]D*", "CRISIL D - Issuer Not Cooperating",
                     "CRISIL D- Issuer Not Cooperating", "CRISIL D-Issuer Not Cooperating"):
            with self.subTest(text=text):
                state, _, _ = derived({"care": fields(text)})
                self.assertEqual(len(state["rows"]), 1)

    def test_a_standalone_d_that_is_not_read_as_a_default_grade_warns(self):
        state, _, warnings = derived({"care": fields("CARE A1+ / D (pending)")})
        self.assertEqual(state["rows"], [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("CARE A1+ / D (pending)", warnings[0])

    def test_a_huge_rating_text_is_not_graded_and_does_not_hang(self):
        import time
        for text in ("[-" * 50000, "CRISIL D" + " " * 100000, "D" + "*" * 100000):
            start = time.monotonic()
            state, _, warnings = derived({"crisil": fields(text)})
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(state["rows"], [])
            self.assertTrue(all(len(w) < 1000 for w in warnings))

    def test_the_instrument_is_in_the_description_when_stated(self):
        state, _, _ = derived({"crisil": fields("CRISIL D", instrument="NCD")})
        self.assertIn("NCD", stated(state["rows"][0]["description"]))

    def test_other_grades_and_unstated_ratings_are_not_default_events(self):
        state, notes, warnings = derived({
            "crisil": fields("CRISIL BBB-"), "icra": fields("[ICRA]A4+", instrument="CP"),
            "care": fields("CARE D", status="not_found"), "indiaratings": fields("IND DD")})
        self.assertEqual(state["rows"], [])
        self.assertEqual(state["state"], "not_checked")
        self.assertEqual(warnings, [])

    def test_older_actions_in_the_rating_history_count_too(self):
        state, _, _ = derived(history={"crisil": [fields("CRISIL A"),
                                                  fields("CRISIL D", "2024-01-05")]})
        self.assertEqual([stated(r["event_date"]) for r in state["rows"]], ["2024-01-05"])

    def test_the_same_action_in_the_current_rating_and_the_history_is_one_row(self):
        state, _, _ = derived({"crisil": fields("CRISIL D")},
                              {"crisil": [fields("CRISIL D")]})
        self.assertEqual(len(state["rows"]), 1)

    def test_a_default_grade_with_no_stated_date_is_not_listed_and_the_reader_is_warned(self):
        state, _, warnings = derived({"crisil": fields("CRISIL D", day=None)})
        self.assertEqual(state["rows"], [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("CRISIL", warnings[0])
        self.assertIn("no date", warnings[0])

    def test_a_rating_default_alone_does_not_say_the_agent_searched_for_defaults(self):
        state, notes, _ = derived({"crisil": fields("CRISIL D")})
        self.assertEqual(state["state"], "found")
        self.assertTrue(any("history_status" in note for note in notes), notes)

    def test_derived_rows_sit_in_date_order_with_the_agents_rows(self):
        given = {"defaults": {"events": [event("2025-06-01"), event("2024-01-01")]}}
        state, _, _ = derived({"crisil": fields("CRISIL D", "2025-02-10")}, given=given)
        self.assertEqual([(stated(r["event_date"]), stated(r["kind"])) for r in state["rows"]],
                         [("2024-01-01", "default"), ("2025-02-10", "rating_default"),
                          ("2025-06-01", "default")])

    def test_a_not_found_claim_next_to_a_rating_default_is_not_a_contradiction(self):
        given = {"defaults": {"history_status": marker("not_found")}}
        state, _, _ = derived({"crisil": fields("CRISIL D")}, given=given)
        self.assertEqual(state["state"], "found")
        self.assertIsNone(state["check"])


class KeepingRowsTest(unittest.TestCase):
    def collect(self, given, ratings=None):
        return defaults.collect({"defaults": given}, ratings or {}, {}, TODAY)

    def test_two_agencies_with_a_d_on_the_same_day_are_two_rows(self):
        icra = "https://www.icra.in/Rationale/x"
        state, _, _ = derived({"crisil": fields("CRISIL D"),
                               "icra": fields("[ICRA]D", url=icra)})
        self.assertEqual(len(state["rows"]), 2)

    def test_same_date_and_kind_from_different_sources_keep_both_rows(self):
        other = "https://www.reuters.com/x"
        section, _, _ = self.collect({"events": [
            event(), event(url=other, text="SYNTHETIC: reported by an outlet")]})
        self.assertEqual(len(section["history"]["rows"]), 2)

    def test_the_order_does_not_depend_on_the_order_given(self):
        a, b = event(), event()
        a["kind"] = dict(a["kind"], quote="SYNTHETIC: a")
        b["kind"] = dict(b["kind"], quote="SYNTHETIC: b")
        self.assertEqual(defaults._tidy([a, b], "history"), defaults._tidy([b, a], "history"))

    def test_the_same_source_and_quote_twice_is_one_row(self):
        section, _, _ = self.collect({"events": [event(), event()]})
        self.assertEqual(len(section["history"]["rows"]), 1)

    def test_one_due_date_with_two_different_statuses_keeps_both_and_warns(self):
        section, _, warnings = self.collect({"payment_status": [
            disclosure(status="paid on time"),
            disclosure(status="delayed", url=BSE + "?2")]})
        self.assertEqual(len(section["payment_status"]["rows"]), 2)
        self.assertEqual(len(warnings), 1)
        self.assertIn("2024-03-31", warnings[0])
        self.assertIn("differ", warnings[0])

    def test_a_not_found_claim_next_to_a_rating_default_warns(self):
        _, _, warnings = defaults.collect(
            {"defaults": {"history_status": marker("not_found")}},
            {"crisil": fields("CRISIL D")}, {}, TODAY)
        self.assertEqual(len(warnings), 1)
        self.assertIn("no defaults", warnings[0])
        self.assertIn("Rating of D", warnings[0])


class SpoofedHostTest(unittest.TestCase):
    def test_lookalike_hosts_are_not_the_exchange(self):
        for url in ("https://evilbseindia.com/x", "https://www.bseindia.com@evil.com/x",
                    "https://bseindia.com.evil.com/x"):
            with self.subTest(url=url):
                with self.assertRaises(facts.FactsError):
                    defaults.collect({"defaults": {"payment_status": [disclosure(url=url)]}},
                                     {}, {}, TODAY)
                with self.assertRaises(facts.FactsError):
                    defaults.collect({"defaults": {"events": [event(url=url)]}}, {}, {}, TODAY)


class StatesTest(unittest.TestCase):
    def collect(self, given):
        return defaults.collect({"defaults": given}, {}, {}, TODAY)

    def test_a_not_found_marker_on_an_exchange_page_is_nothing_found(self):
        section, notes, _ = self.collect({"history_status": marker("not_found"),
                                          "payment_status_status": marker("not_found")})
        for group in ("history", "payment_status"):
            self.assertEqual(section[group]["state"], "not_found")
            self.assertEqual(section[group]["check"]["source_url"], BSE)
            self.assertEqual(section[group]["rows"], [])
        self.assertEqual(notes, [])

    def test_a_not_checked_marker_is_not_checked_with_no_source(self):
        section, notes, _ = self.collect({"history_status": marker("not_checked"),
                                          "payment_status_status": marker("not_checked")})
        self.assertEqual(section["history"]["state"], "not_checked")
        self.assertIsNone(section["history"]["check"]["source_url"])
        self.assertEqual(notes, [])

    def test_a_group_with_no_rows_and_no_marker_is_not_checked_never_not_found(self):
        section, notes, _ = self.collect({"payment_status_status": marker("not_found")})
        self.assertEqual(section["history"]["state"], "not_checked")
        self.assertEqual(section["payment_status"]["state"], "not_found")
        self.assertEqual(len(notes), 1)
        self.assertIn("history_status", notes[0])

    def test_payment_status_rows_come_back_oldest_first_one_per_due_date(self):
        rows = [disclosure("2024-09-30", "not paid"), disclosure("2024-03-31"),
                disclosure("2024-03-31", "delayed")]
        section, _, _ = self.collect({"payment_status": rows,
                                      "history_status": marker("not_found")})
        got = section["payment_status"]
        self.assertEqual(got["state"], "found")
        self.assertEqual([(stated(r["due_date"]), stated(r["status"])) for r in got["rows"]],
                         [("2024-03-31", "paid on time"), ("2024-09-30", "not paid")])
        self.assertEqual(section["history"]["state"], "not_found")

    def test_payment_status_from_nseindia_archives_is_accepted(self):
        url = "https://nsearchives.nseindia.com/corporate/x.pdf"
        section, _, _ = self.collect({"payment_status": [disclosure(url=url)]})
        self.assertEqual(section["payment_status"]["state"], "found")

    def test_an_agency_press_release_and_a_credible_outlet_are_accepted_for_an_event(self):
        for url in ("https://www.icra.in/Rationale/x", "https://www.reuters.com/x",
                    "https://www.crisilratings.com/x"):
            section, _, _ = self.collect({"events": [event(url=url)]})
            self.assertEqual(section["history"]["state"], "found", url)


class RefusedTest(unittest.TestCase):
    def refused(self, given, *words):
        with self.assertRaises(facts.FactsError) as caught:
            defaults.collect({"defaults": given}, {}, {}, TODAY)
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_a_kind_other_than_default_or_payment_delay_is_refused(self):
        row = event(kind="fraud")
        self.refused({"events": [row]}, "defaults.events[0].kind", "default", "payment_delay")

    def test_a_derived_kind_cannot_be_given_by_the_agent(self):
        self.refused({"events": [event(kind="rating_default")]}, "events[0].kind")

    def test_a_date_that_is_not_a_date_is_refused(self):
        self.refused({"events": [event(day="March 2024")]}, "events[0].event_date", "YYYY-MM-DD")

    def test_a_date_after_tomorrow_is_refused(self):
        self.refused({"events": [event(day="2999-01-01")]}, "events[0].event_date", "after today")

    def test_a_page_on_an_unlisted_site_is_refused(self):
        row = event(url="https://some-blog.example.com/post")
        self.refused({"events": [row]}, "events[0].event_date", "some-blog.example.com")

    def test_a_row_missing_a_field_is_refused(self):
        row = event()
        del row["description"]
        self.refused({"events": [row]}, "events[0]", "description")

    def test_a_field_a_row_may_not_have_is_refused(self):
        row = event()
        row["blame"] = agent("x")
        self.refused({"events": [row]}, "events[0].blame")

    def test_a_row_field_must_be_agent_found(self):
        row = event()
        row["description"] = marker("not_found")
        self.refused({"events": [row]}, "events[0].description", "agent_found")

    def test_a_long_description_is_refused(self):
        self.refused({"events": [event(text="x" * 300)]}, "events[0].description", "200")

    def test_events_must_be_a_list(self):
        self.refused({"events": event()}, "defaults.events", "list")

    def test_defaults_must_be_an_object(self):
        with self.assertRaises(facts.FactsError):
            defaults.collect({"defaults": []}, {}, {}, TODAY)

    def test_an_unknown_key_is_refused(self):
        self.refused({"evnts": []}, "evnts")

    def test_not_found_with_rows_contradicts(self):
        self.refused({"events": [event()], "history_status": marker("not_found")},
                     "history_status", "events", "contradict")

    def test_not_checked_with_rows_contradicts(self):
        self.refused({"events": [event()], "history_status": marker("not_checked")},
                     "history_status", "events", "contradict")

    def test_a_not_checked_marker_with_a_source_is_refused(self):
        self.refused({"history_status": dict(marker("not_checked"), source_url=BSE)},
                     "history_status", "not_checked")

    def test_a_marker_may_not_be_agent_found(self):
        self.refused({"history_status": agent(None)}, "history_status")
        self.refused({"history_status": agent("none")}, "history_status", "not_found")

    def test_a_not_found_marker_needs_a_page_on_an_accepted_site(self):
        self.refused({"history_status": marker("not_found", "https://blog.example.com/x")},
                     "history_status", "blog.example.com")

    def test_a_payment_status_page_must_be_on_bse_or_nse(self):
        row = disclosure(url="https://www.business-standard.com/x")
        self.refused({"payment_status": [row]}, "payment_status[0].due_date",
                     "bseindia.com", "nseindia.com")

    def test_a_disclosure_needs_a_due_date_and_a_status_text(self):
        self.refused({"payment_status": [{"due_date": agent("2024-03-31")}]},
                     "payment_status[0]", "status")

    def test_a_payment_status_not_found_marker_must_be_on_an_exchange_page(self):
        self.refused({"payment_status_status": marker("not_found",
                                                      "https://www.business-standard.com/x")},
                     "payment_status_status")


class NothingGivenTest(unittest.TestCase):
    def test_no_defaults_key_means_both_groups_were_not_checked_and_the_agent_is_told(self):
        section, notes, warnings = defaults.collect(None, {}, {}, TODAY)
        for group in ("history", "payment_status"):
            self.assertEqual(section[group]["state"], "not_checked")
            self.assertEqual(section[group]["rows"], [])
            self.assertEqual(section[group]["check"]["status"], "not_checked")
            self.assertIsNone(section[group]["check"]["source_url"])
            self.assertIsNone(section[group]["check"]["fetched_at"])
        self.assertTrue(any('"defaults"' in note for note in notes), notes)
        self.assertEqual(warnings, [])


if __name__ == "__main__":
    unittest.main()
