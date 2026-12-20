"""Rating history: every Rating action of each agency on one timeline, with the change."""

import datetime
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
from analyze import history, resolve  # noqa: E402
from tests.fakepdf import pdf  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402
from tests.test_ratings import ISIN, PAGE_URL, name_field, read_fixture  # noqa: E402

TODAY = datetime.date(2026, 12, 17)  # the run day, pinned
NEWEST = read_fixture("icl_fincorp_2026-03-09.html")  # ACUITE BBB- | Stable | Reaffirmed
CRISIL_URL = "https://www.crisilratings.com/en/rationale/x.html"
ICRA_URL = "https://www.icra.in/Rationale/ShowRationaleReport/?Id=1"


def acuite_page(day, cell):
    """(url, html) of an Acuite press release of the fixture's layout, on another day."""
    date = datetime.date.fromisoformat(day)
    suffix = "th" if 10 <= date.day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(
        date.day % 10, "th")
    url = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/{}{}_{}_{}".format(
        date.day, suffix, date.strftime("%b"), date.strftime("%y"))
    html = NEWEST.replace(b"March 09, 2026", date.strftime("%B %d, %Y").encode()).replace(
        b"ACUITE BBB- | Stable | Reaffirmed", cell.encode())
    return url, html


def agent(value, quote="SYNTHETIC: quote", url=CRISIL_URL, status="agent_found"):
    return {"value": value, "source_url": url, "fetched_at": "2026-12-15", "status": status,
            "quote": quote}


def action_row(rating=None, date="2025-01-10", action="Assigned", instrument="NCD", url=CRISIL_URL):
    row = {"rating_date": agent(date, url=url), "action": agent(action, url=url)}
    if rating:
        row["rating"] = agent(rating, url=url)
    if instrument:
        row["instrument"] = agent(instrument, url=url)
    return row


class HistoryCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = temp.name

    def collect(self, pages=None, given=None, name=None):
        fetcher, self.web = make_fetcher(pages or {}, self.cache)
        ratings, timeline, notes, self.warnings = history.collect(
            ISIN, name or name_field(), given, fetcher, TODAY)
        result = (ratings, timeline, notes)
        for agency, fields in ratings.items():
            for field_name, field in fields.items():
                bundle.validate_field("{}.{}".format(agency, field_name), field)
        for agency, entries in timeline.items():
            for entry in entries:
                for field_name, field in entry["fields"].items():
                    bundle.validate_field("{}.{}".format(agency, field_name), field)
        return result

    def values(self, timeline, agency, name="rating"):
        return [e["fields"][name]["value"] if name in e["fields"] else None
                for e in timeline[agency]]


class AcuiteManyPagesTest(HistoryCase):
    def setUp(self):
        super().setUp()
        self.old_url, old = acuite_page("2025-09-01", "ACUITE BB+ | Stable | Assigned")
        self.pages = {PAGE_URL: page(NEWEST), self.old_url: page(old)}

    def test_every_page_is_an_action_oldest_first_and_the_newest_is_the_current_rating(self):
        given = {"rating_pages": {"acuite": [PAGE_URL, self.old_url]}}
        ratings, timeline, _ = self.collect(self.pages, given)
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(ratings["acuite"]["rating"]["source_url"], PAGE_URL)
        self.assertEqual(self.values(timeline, "acuite"), ["ACUITE BB+", "ACUITE BBB-"])
        self.assertEqual(self.values(timeline, "acuite", "rating_date"),
                         ["2025-09-01", "2026-03-09"])
        self.assertEqual(self.values(timeline, "acuite", "action"), ["Assigned", "Reaffirmed"])

    def test_a_single_url_as_text_still_works_and_has_one_action(self):
        ratings, timeline, _ = self.collect(self.pages, {"rating_pages": {"acuite": PAGE_URL}})
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(self.values(timeline, "acuite"), ["ACUITE BBB-"])
        self.assertIsNone(timeline["acuite"][0]["change"])

    def test_the_order_the_pages_are_given_in_does_not_choose_the_current_rating(self):
        for urls in ([PAGE_URL, self.old_url], [self.old_url, PAGE_URL]):
            with self.subTest(urls=urls):
                ratings, _, _ = self.collect(self.pages, {"rating_pages": {"acuite": urls}})
                self.assertEqual(ratings["acuite"]["rating"]["source_url"], PAGE_URL)

    def test_two_pages_on_the_same_day_make_the_first_given_the_current_rating(self):
        other_url, other = acuite_page("2026-03-09", "ACUITE BBB | Stable | Upgraded")
        pages = {PAGE_URL: page(NEWEST), other_url: page(other)}
        ratings, _, _ = self.collect(pages, {"rating_pages": {"acuite": [other_url, PAGE_URL]}})
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB")

    def test_the_change_is_computed_against_the_earlier_action_and_the_action_word_is_kept(self):
        _, timeline, _ = self.collect(self.pages, {"rating_pages": {"acuite": [PAGE_URL,
                                                                           self.old_url]}})
        first, second = timeline["acuite"]
        self.assertIsNone(first["change"])
        self.assertEqual(second["change"], {"from": "ACUITE BB+", "to": "ACUITE BBB-",
                                            "direction": "up", "notches": 1})
        self.assertEqual(second["fields"]["action"]["value"], "Reaffirmed")  # as published

    def test_a_downgrade_and_an_unchanged_rating_are_told_apart(self):
        cases = (("ACUITE A | Stable | Assigned", "down", 4), ("ACUITE BBB- | Stable | Assigned",
                                                              "same", 0))
        for cell, direction, notches in cases:
            with self.subTest(cell=cell):
                url, html = acuite_page("2025-09-01", cell)
                _, timeline, _ = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                              {"rating_pages": {"acuite": [url, PAGE_URL]}})
                change = timeline["acuite"][1]["change"]
                self.assertEqual((change["direction"], change["notches"]), (direction, notches))

    def test_different_instruments_get_no_change(self):
        url, html = acuite_page("2025-09-01", "ACUITE BB+ | Stable | Assigned")
        html = html.replace(b"Non-Convertible Debentures (NCD)", b"Commercial Paper")
        _, timeline, _ = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                      {"rating_pages": {"acuite": [url, PAGE_URL]}})
        self.assertIsNone(timeline["acuite"][1]["change"])

    def test_a_page_that_cannot_be_read_has_its_note_and_makes_no_action(self):
        down = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/1st_Jan_25"
        pages = dict(self.pages, **{down: (503, {}, b"x")})
        ratings, timeline, notes = self.collect(
            pages, {"rating_pages": {"acuite": [down, PAGE_URL]}})
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(self.values(timeline, "acuite"), ["ACUITE BBB-"])
        self.assertTrue(any(down in n for n in notes), notes)

    def test_when_no_page_can_be_read_the_first_page_decides_as_before(self):
        a = "https://connect.acuite.in/fcompany-details/X/1st_Jan_25"
        b = "https://connect.acuite.in/fcompany-details/X/2nd_Jan_25"
        ratings, timeline, notes = self.collect({a: (503, {}, b"x"), b: (503, {}, b"x")},
                                                {"rating_pages": {"acuite": [a, b]}})
        self.assertEqual(ratings["acuite"]["rating"]["status"], "not_checked")
        self.assertNotIn("acuite", timeline)
        self.assertTrue(any(a in n for n in notes) and any(b in n for n in notes), notes)

    def test_a_page_with_no_action_word_has_an_action_less_entry(self):
        html = NEWEST.replace(b"ACUITE BBB- | Stable | Reaffirmed", b"ACUITE BBB- | Stable")
        _, timeline, _ = self.collect({PAGE_URL: page(html)},
                                      {"rating_pages": {"acuite": PAGE_URL}})
        self.assertNotIn("action", timeline["acuite"][0]["fields"])

    def test_a_page_cell_with_two_action_words_gives_no_action(self):
        html = NEWEST.replace(b"ACUITE BBB- | Stable | Reaffirmed",
                              b"ACUITE BBB- | Stable | Upgraded and Reaffirmed")
        _, timeline, _ = self.collect({PAGE_URL: page(html)},
                                      {"rating_pages": {"acuite": PAGE_URL}})
        self.assertNotIn("action", timeline["acuite"][0]["fields"])

    def test_the_same_page_given_twice_is_one_action(self):
        _, timeline, _ = self.collect(self.pages,
                                      {"rating_pages": {"acuite": [PAGE_URL, PAGE_URL]}})
        self.assertEqual(len(timeline["acuite"]), 1)
        self.assertEqual(self.web.calls.count(PAGE_URL), 1)


class AgentHistoryTest(HistoryCase):
    def crisil_now(self, rating="CRISIL AA", as_published=None, date="2026-06-01"):
        fields = {"rating": agent(rating), "rating_date": agent(date),
                  "instrument": agent("Non-Convertible Debentures")}
        if as_published:
            fields["as_published"] = agent(as_published)
        return {"crisil": fields}

    def test_older_actions_come_before_the_current_rating_oldest_first(self):
        given = {"ratings": self.crisil_now("CRISIL AA", "CRISIL AA/Stable; Upgraded"),
                 "rating_history": {"crisil": [
                     action_row("CRISIL AA-", "2025-06-01", "Reaffirmed"),
                     action_row("CRISIL A+", "2024-06-01", "Assigned")]}}
        ratings, timeline, _ = self.collect({}, given)
        self.assertEqual(self.values(timeline, "crisil"), ["CRISIL A+", "CRISIL AA-", "CRISIL AA"])
        self.assertEqual(self.values(timeline, "crisil", "action"),
                         ["Assigned", "Reaffirmed", "Upgraded"])
        self.assertEqual([e["change"] and (e["change"]["direction"], e["change"]["notches"])
                          for e in timeline["crisil"]], [None, ("up", 1), ("up", 1)])
        self.assertEqual(timeline["crisil"][0]["fields"]["rating"]["quote"], "SYNTHETIC: quote")

    def test_the_current_rating_has_an_action_only_when_its_text_says_one(self):
        _, timeline, _ = self.collect({}, {"ratings": self.crisil_now("CRISIL AA")})
        self.assertNotIn("action", timeline["crisil"][0]["fields"])

    def test_a_withdrawn_action_with_no_rating_is_on_the_timeline_with_no_change(self):
        given = {"rating_history": {"icra": [
            action_row("[ICRA]AA", "2024-01-01", "Assigned", url=ICRA_URL),
            action_row(None, "2025-01-01", "Withdrawn", url=ICRA_URL)]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual(self.values(timeline, "icra", "action"), ["Assigned", "Withdrawn"])
        self.assertIsNone(timeline["icra"][1]["change"])

    def test_issuer_not_cooperating_is_kept_as_published_apart_from_the_change(self):
        given = {"rating_history": {"icra": [
            action_row("[ICRA]BBB", "2024-01-01", "Assigned", "Long Term NCD", url=ICRA_URL),
            action_row("[ICRA]D", "2025-01-01", "Issuer Not Cooperating", "Long Term NCD",
                       url=ICRA_URL)]}}
        _, timeline, _ = self.collect({}, given)
        entry = timeline["icra"][1]
        self.assertEqual(entry["fields"]["action"]["value"], "Issuer Not Cooperating")
        self.assertEqual(entry["change"]["direction"], "down")

    def test_an_action_the_current_rating_already_has_is_not_listed_twice(self):
        given = {"ratings": self.crisil_now("CRISIL AA", "CRISIL AA; Reaffirmed", "2026-06-01"),
                 "rating_history": {"crisil": [action_row("CRISIL AA", "2026-06-01",
                                                          "Reaffirmed")]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual(len(timeline["crisil"]), 1)
        self.assertEqual(timeline["crisil"][0]["fields"]["instrument"]["value"],
                         "Non-Convertible Debentures")  # the one from ratings is kept

    def test_a_different_instrument_between_actions_gives_no_change(self):
        given = {"rating_history": {"crisil": [
            action_row("CRISIL AA", "2025-01-01", "Assigned", "Commercial Paper"),
            action_row("CRISIL A", "2026-01-01", "Downgraded", "NCD")]}}
        _, timeline, _ = self.collect({}, given)
        self.assertIsNone(timeline["crisil"][1]["change"])

    def test_the_change_looks_back_to_the_last_action_on_the_same_instrument(self):
        given = {"rating_history": {"crisil": [
            action_row("CRISIL AA", "2025-01-01", "Assigned", "NCD"),
            action_row("CRISIL A1+", "2025-06-01", "Assigned", "Commercial Paper"),
            action_row("CRISIL A", "2026-01-01", "Downgraded", "NCD")]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual(timeline["crisil"][2]["change"], {
            "from": "CRISIL AA", "to": "CRISIL A", "direction": "down", "notches": 3})

    def test_an_agency_with_no_older_actions_is_told_to_give_them(self):
        _, _, notes = self.collect({}, {"rating_history": {"crisil": []}})
        note = next(n for n in notes if "Rating history not given" in n)
        self.assertNotIn("crisil", note.split("for: ")[1].split(".")[0])
        for word in ("icra", "care", "indiaratings", "rating_history", "rating_date", "action",
                     "short"):
            self.assertIn(word, note)

    def test_the_note_says_rating_history_table_rows_count_and_need_no_action_word(self):
        _, _, notes = self.collect({}, {"rating_history": {"crisil": []}})
        note = next(n for n in notes if "Rating history not given" in n)
        self.assertIn("A row of the agency's rating history table counts: give each dated row. "
                      "Leave action out when the source states no action word; the row then "
                      "needs rating as agent_found (the symbol only, the outlook or watch words "
                      "stay in the quote).", note)
        self.assertNotIn("Each action needs rating_date and action", note)

    def test_no_note_when_every_agent_agency_has_its_history(self):
        given = {"rating_history": {a: [] for a in ("crisil", "icra", "care", "indiaratings")}}
        _, _, notes = self.collect({}, given)
        self.assertFalse(any("Rating history not given" in n for n in notes), notes)


class AgentHistoryRefusedTest(HistoryCase):
    def refused(self, history_given, *words):
        with self.assertRaises(resolve.FactsError) as caught:
            self.collect({}, {"rating_history": history_given})
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_a_script_agency_is_refused_and_pointed_to_rating_pages(self):
        for agency in ("acuite", "infomerics"):
            with self.subTest(agency=agency):
                self.refused({agency: []}, "rating_pages." + agency)

    def test_an_unknown_agency_is_refused(self):
        self.refused({"moodys": []}, "moodys", "crisil")

    def test_wrong_shapes_are_refused_with_a_clear_message(self):
        self.refused([], "rating_history", "object")
        self.refused({"crisil": {}}, "rating_history.crisil", "list")
        self.refused({"crisil": ["x"]}, "rating_history.crisil[0]", "object")

    def test_an_action_with_no_stated_date_is_refused(self):
        row = action_row("CRISIL AA")
        del row["rating_date"]
        self.refused({"crisil": [row]}, "rating_history.crisil[0].rating_date", "agent_found")
        row = action_row("CRISIL AA")
        row["rating_date"] = {"value": None, "source_url": None, "fetched_at": None,
                              "status": "not_checked"}
        self.refused({"crisil": [row]}, "rating_date")

    def test_an_action_with_no_action_word_and_no_rating_is_refused(self):
        # Approved 2026-12-19: the action word may be left out, but then the Rating is needed.
        row = action_row(None)
        del row["action"]
        self.refused({"crisil": [row]}, "rating_history.crisil[0] states neither")

    def test_a_field_that_is_not_a_history_field_is_refused(self):
        row = action_row("CRISIL AA")
        row["strengths"] = agent(["Adequate liquidity"])
        self.refused({"crisil": [row]}, "strengths", "Allowed")

    def test_a_source_on_another_website_is_refused(self):
        self.refused({"crisil": [action_row("CRISIL AA", url="https://example.com/x")]},
                     "source_url")

    def test_a_bad_date_is_refused(self):
        self.refused({"crisil": [action_row("CRISIL AA", date="June 2025")]}, "not a date")

    def test_an_agent_found_field_without_a_quote_is_refused(self):
        row = action_row("CRISIL AA")
        del row["rating"]["quote"]
        self.refused({"crisil": [row]}, "quote")


class InfomericsManyPagesTest(HistoryCase):
    def release(self, day, cell):
        return pdf([[("ICL Fincorp Limited (SYN)", True)], "Press Release", day, "",
                    "Annexure 1: Details of Facilities", "ISIN Size Rating Assigned/ Outlook",
                    "Debentures", ISIN, "Listed 1.00 " + cell, "Annexure 2: Lenders"])

    def test_a_list_of_infomerics_pages_makes_actions_and_the_newest_is_current(self):
        old = "https://infomerics.com/admin/uploads/old.pdf"
        new = "https://infomerics.com/admin/uploads/new.pdf"
        pages = {old: (200, {}, self.release("March 05, 2025", "IVR A+/ Stable")),
                 new: (200, {}, self.release("March 05, 2026", "IVR A/ Stable"))}
        ratings, timeline, _ = self.collect(pages, {"rating_pages": {"infomerics": [old, new]}})
        self.assertEqual(ratings["infomerics"]["rating"]["value"], "IVR A")
        self.assertEqual(self.values(timeline, "infomerics"), ["IVR A+", "IVR A"])
        self.assertNotIn("action", timeline["infomerics"][0]["fields"])  # no word in the text
        self.assertEqual(timeline["infomerics"][1]["change"],
                         {"from": "IVR A+", "to": "IVR A", "direction": "down", "notches": 1})

    def test_an_infomerics_page_list_with_a_non_text_item_or_nothing_is_refused(self):
        for bad in ([], [5], ["https://infomerics.com/x.pdf", None], 5):
            with self.subTest(bad=bad):
                with self.assertRaises(resolve.FactsError) as caught:
                    self.collect({}, {"rating_pages": {"infomerics": bad}})
                self.assertIn("rating_pages.infomerics", str(caught.exception))


class BareDChangeTest(HistoryCase):
    def test_a_plain_d_is_read_on_the_one_scale_of_the_agencys_other_ratings(self):
        given = {"rating_history": {"icra": [
            action_row("[ICRA]BBB", "2024-01-01", "Assigned", "NCD", url=ICRA_URL),
            action_row("[ICRA]D", "2025-01-01", "Downgraded", "NCD", url=ICRA_URL)]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual(timeline["icra"][1]["change"], {
            "from": "[ICRA]BBB", "to": "[ICRA]D", "direction": "down", "notches": 13})

    def test_a_plain_d_with_nothing_else_on_its_instrument_gives_no_change(self):
        given = {"rating_history": {"icra": [
            action_row("[ICRA]A1", "2024-01-01", "Assigned", "Commercial Paper", url=ICRA_URL),
            action_row("[ICRA]D", "2025-01-01", "Downgraded", "NCD", url=ICRA_URL),
            action_row("[ICRA]D", "2025-06-01", "Reaffirmed", "NCD", url=ICRA_URL)]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual([entry["change"] for entry in timeline["icra"]], [None, None, None])


class IssuerNotCooperatingChangeTest(HistoryCase):
    def test_a_rating_with_the_issuer_not_cooperating_note_still_gets_its_change(self):
        given = {"rating_history": {"crisil": [
            action_row("CRISIL A", "2024-01-01", "Assigned", "NCD"),
            action_row("CRISIL BBB; Issuer Not Cooperating", "2025-01-01",
                       "Issuer Not Cooperating", "NCD")]}}
        _, timeline, _ = self.collect({}, given)
        self.assertEqual(timeline["crisil"][1]["change"], {
            "from": "CRISIL A", "to": "CRISIL BBB; Issuer Not Cooperating", "direction": "down",
            "notches": 3})
        self.assertEqual(timeline["crisil"][1]["fields"]["rating"]["value"],
                         "CRISIL BBB; Issuer Not Cooperating")  # shown as published


class WithdrawnPagesTest(HistoryCase):
    def test_a_newer_withdrawn_page_means_the_older_rating_is_not_stated_as_current(self):
        url, html = acuite_page("2026-06-01", "ACUITE BBB- | Stable | Withdrawn")
        given = {"rating_pages": {"acuite": [PAGE_URL, url]}}
        ratings, timeline, notes = self.collect({PAGE_URL: page(NEWEST), url: page(html)}, given)
        self.assertEqual(ratings["acuite"]["rating"]["status"], "error")
        self.assertTrue(any(url in n and "withdrawn" in n.lower() and PAGE_URL in n
                            for n in notes), notes)
        self.assertEqual(self.values(timeline, "acuite", "rating_date"),
                         ["2026-03-09", "2026-06-01"])
        last = timeline["acuite"][1]
        self.assertEqual(last["fields"]["action"]["value"], "Withdrawn")
        self.assertNotIn("rating", last["fields"])
        self.assertEqual(last["fields"]["action"]["source_url"], url)
        self.assertIsNone(last["change"])

    def test_a_withdrawn_page_older_than_the_newest_ok_page_keeps_that_page_current(self):
        url, html = acuite_page("2025-06-01", "ACUITE BBB- | Stable | Withdrawn")
        ratings, timeline, _ = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                            {"rating_pages": {"acuite": [PAGE_URL, url]}})
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(self.values(timeline, "acuite", "action"), ["Withdrawn", "Reaffirmed"])

    def test_a_withdrawn_page_whose_date_cannot_be_read_is_a_note_only(self):
        url, html = acuite_page("2026-06-01", "ACUITE BBB- | Stable | Withdrawn")
        html = html.replace(b"June 01, 2026", b"sometime")
        ratings, timeline, notes = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                                {"rating_pages": {"acuite": [PAGE_URL, url]}})
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(len(timeline["acuite"]), 1)
        self.assertTrue(any(url in n and "date" in n for n in notes), notes)

    def test_a_single_withdrawn_page_is_error_and_a_withdrawn_action(self):
        url, html = acuite_page("2026-06-01", "ACUITE BBB- | Stable | Withdrawn")
        ratings, timeline, _ = self.collect({url: page(html)}, {"rating_pages": {"acuite": url}})
        self.assertEqual(ratings["acuite"]["rating"]["status"], "error")
        self.assertEqual(self.values(timeline, "acuite", "action"), ["Withdrawn"])

    def test_a_newer_infomerics_release_that_reports_the_bond_repaid_is_not_current(self):
        old = "https://infomerics.com/admin/uploads/old.pdf"
        new = "https://infomerics.com/admin/uploads/new.pdf"
        head = [[("ICL Fincorp Limited (SYN)", True)], "Press Release"]
        table = ["", "Annexure 1: Details of Facilities", "ISIN Size Rating Assigned/ Outlook",
                 "Debentures", ISIN, "Listed 1.00 IVR A/ Stable", "Annexure 2: Lenders"]
        pages = {
            old: (200, {}, pdf(head + ["March 05, 2025"] + table)),
            new: (200, {}, pdf(head + ["June 05, 2026", "#The NCDs of Rs. 1 crore were repaid "
                                       "on 4th June 2026."] + table))}
        ratings, timeline, notes = self.collect(
            pages, {"rating_pages": {"infomerics": [old, new]}})
        self.assertEqual(ratings["infomerics"]["rating"]["status"], "error")
        self.assertEqual(self.values(timeline, "infomerics", "rating_date"),
                         ["2025-03-05", "2026-06-05"])
        self.assertNotIn("rating", timeline["infomerics"][1]["fields"])
        self.assertTrue(any(new in n for n in notes), notes)


class TextSafetyTest(HistoryCase):
    BAD = (5, ["CRISIL AA"], {"a": 1}, True, "   ")

    def test_text_fields_that_are_not_text_are_refused_in_ratings_and_history(self):
        for name in ("rating", "as_published", "outlook", "watch", "instrument"):
            for bad in self.BAD:
                with self.subTest(name=name, bad=bad):
                    field = agent(bad)
                    if bad == "   ":
                        continue  # the contract itself refuses empty text
                    with self.assertRaises(resolve.FactsError):
                        self.collect({}, {"ratings": {"crisil": {name: field}}})
                    if name in ("rating", "instrument"):
                        row = action_row("CRISIL AA")
                        row[name] = field
                        with self.assertRaises(resolve.FactsError):
                            self.collect({}, {"rating_history": {"crisil": [row]}})


class ActionAndDateRulesTest(HistoryCase):
    def refused(self, row, *words):
        with self.assertRaises(resolve.FactsError) as caught:
            self.collect({}, {"rating_history": {"crisil": [row]}})
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_an_action_that_is_not_a_known_word_is_refused(self):
        for text in ("Revised", "Assigned and Reaffirmed", "n/a"):
            with self.subTest(text=text):
                self.refused(action_row("CRISIL AA", action=text), "action")

    def test_an_action_with_a_known_word_is_stored_as_the_matched_word(self):
        row = action_row("CRISIL AA", action="Rating Reaffirmed with Stable outlook")
        _, timeline, _ = self.collect({}, {"rating_history": {"crisil": [row]}})
        action = timeline["crisil"][0]["fields"]["action"]
        self.assertEqual(action["value"], "Reaffirmed")
        self.assertEqual(action["quote"], "SYNTHETIC: quote")

    def test_a_date_after_tomorrow_is_refused(self):
        future = (TODAY + datetime.timedelta(days=3)).isoformat()
        self.refused(action_row("CRISIL AA", date=future), "rating_date", "after")

    def test_tomorrow_is_allowed_because_india_is_ahead_of_utc(self):
        soon = (TODAY + datetime.timedelta(days=1)).isoformat()
        self.collect({}, {"rating_history": {"crisil": [action_row("CRISIL AA", date=soon)]}})


class DedupeTest(HistoryCase):
    def test_the_same_date_and_rating_with_another_action_or_instrument_is_kept(self):
        rows = [action_row("CRISIL AA", "2025-01-01", "Assigned", "NCD"),
                action_row("CRISIL AA", "2025-01-01", "Reaffirmed", "NCD"),
                action_row("CRISIL AA", "2025-01-01", "Assigned", "Commercial Paper"),
                action_row("CRISIL AA", "2025-01-01", "Assigned", "NCD")]
        _, timeline, _ = self.collect({}, {"rating_history": {"crisil": rows}})
        self.assertEqual(self.values(timeline, "crisil", "action"),
                         ["Assigned", "Reaffirmed", "Assigned"])


class HistoryNoteTest(HistoryCase):
    def test_no_history_note_for_an_agency_that_has_no_rating_for_the_bond(self):
        nothing = {name: {"value": None, "source_url": CRISIL_URL, "fetched_at": "2026-12-15",
                          "status": "not_found"}
                   for name in ("rating", "as_published", "outlook", "watch", "rating_date",
                                "instrument", "rationale_url", "strengths", "weaknesses",
                                "key_figures")}
        _, _, notes = self.collect({}, {"ratings": {"crisil": nothing}})
        note = next(n for n in notes if "Rating history not given" in n)
        self.assertNotIn("crisil", note.split("for: ")[1].split(".")[0])


def days_from_today(days):
    return (TODAY + datetime.timedelta(days=days)).isoformat()


class UnreadPagesWarningTest(HistoryCase):
    def given(self, *urls):
        return {"rating_pages": {"acuite": list(urls)}}

    def test_a_page_that_could_not_be_read_warns_that_the_rating_may_not_be_current(self):
        down = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/1st_Jun_26"
        ratings, _, _ = self.collect({PAGE_URL: page(NEWEST), down: (503, {}, b"x")},
                                     self.given(PAGE_URL, down))
        self.assertEqual(ratings["acuite"]["rating"]["status"], "ok")
        self.assertEqual(len(self.warnings), 1, self.warnings)
        for text in ("Acuit", down, "may not be the current"):
            self.assertIn(text, self.warnings[0])

    def test_pages_that_are_all_read_give_no_warning(self):
        old_url, old = acuite_page("2025-09-01", "ACUITE BB+ | Stable | Assigned")
        self.collect({PAGE_URL: page(NEWEST), old_url: page(old)}, self.given(PAGE_URL, old_url))
        self.assertEqual(self.warnings, [])

    def test_a_single_page_that_fails_gives_no_such_warning(self):
        self.collect({PAGE_URL: (503, {}, b"x")}, self.given(PAGE_URL))
        self.assertEqual(self.warnings, [])

    def test_a_page_with_no_row_or_an_unrecognised_layout_warns(self):
        for body in (b"<html><body>Nothing here</body></html>",
                     NEWEST.replace(ISIN.encode(), b"INE000000005")):
            with self.subTest(body=body[:20]):
                other = "https://connect.acuite.in/fcompany-details/X/1st_Jun_26"
                self.collect({PAGE_URL: page(NEWEST), other: page(body)},
                             self.given(PAGE_URL, other))
                self.assertEqual(len(self.warnings), 1, self.warnings)

    def test_an_older_withdrawn_page_with_a_readable_date_gives_no_warning(self):
        url, html = acuite_page("2025-06-01", "ACUITE BBB- | Stable | Withdrawn")
        self.collect({PAGE_URL: page(NEWEST), url: page(html)}, self.given(PAGE_URL, url))
        self.assertEqual(self.warnings, [])

    def test_a_withdrawn_page_with_an_unreadable_date_warns(self):
        url, html = acuite_page("2026-06-01", "ACUITE BBB- | Stable | Withdrawn")
        html = html.replace(b"June 01, 2026", b"sometime")
        self.collect({PAGE_URL: page(NEWEST), url: page(html)}, self.given(PAGE_URL, url))
        self.assertEqual(len(self.warnings), 1, self.warnings)

    def test_a_page_dated_after_tomorrow_is_unreadable_and_never_current(self):
        url, html = acuite_page(days_from_today(10), "ACUITE AAA | Stable | Upgraded")
        ratings, timeline, notes = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                                self.given(PAGE_URL, url))
        self.assertEqual(ratings["acuite"]["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(self.values(timeline, "acuite"), ["ACUITE BBB-"])
        self.assertTrue(any(url in n and "after today" in n for n in notes), notes)
        self.assertEqual(len(self.warnings), 1, self.warnings)

    def test_a_withdrawn_page_dated_after_tomorrow_does_not_supersede(self):
        url, html = acuite_page(days_from_today(10), "ACUITE BBB- | Stable | Withdrawn")
        ratings, timeline, _ = self.collect({PAGE_URL: page(NEWEST), url: page(html)},
                                            self.given(PAGE_URL, url))
        self.assertEqual(ratings["acuite"]["rating"]["status"], "ok")
        self.assertEqual(len(timeline["acuite"]), 1)
        self.assertEqual(len(self.warnings), 1, self.warnings)


if __name__ == "__main__":
    unittest.main()
