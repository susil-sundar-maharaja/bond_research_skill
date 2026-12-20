"""Ratings of one Bond from each agency: what the scripts read and what the agent gives."""

import datetime
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
from analyze import ratings, resolve  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402
from tests.fakepdf import pdf  # noqa: E402
from tests import infomerics_pdfs

ISIN = "INE01CY077R3"
RUN_DAY = datetime.date(2026, 12, 17)  # pinned
PAGE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"
SEARCH_URL = "https://connect.acuite.in/company-search?query=icl%20fincorp"


def read_fixture(name):
    with open(os.path.join(TESTS, "fixtures", "acuite", name), "rb") as f:
        return f.read()


def name_field(value="ICL Fincorp Limited", status="agent_found"):
    if status == "agent_found":
        return {"value": value, "source_url": "https://www.indiabondinfo.nsdl.com/x",
                "fetched_at": "2026-12-01", "status": status, "quote": "SYNTHETIC: " + value}
    return {"value": None, "source_url": None, "fetched_at": None, "status": status}


class RatingsCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = temp.name

    def collect(self, pages, given=None, name=None):
        fetcher, self.web = make_fetcher(pages, self.cache)
        result, notes = ratings.collect(ISIN, name or name_field(), given, fetcher, RUN_DAY)
        for agency, fields in result.items():
            for field_name, field in fields.items():
                bundle.validate_field("{}.{}".format(agency, field_name), field)
        return result, notes

    def assertAll(self, fields, status, source_url=None):
        self.assertEqual(set(fields), set(ratings.RATING_FIELDS))
        for name, field in fields.items():
            self.assertEqual(field["status"], status, name)
            self.assertEqual(field["source_url"], source_url, name)


class AcuiteGivenPageTest(RatingsCase):
    def test_the_press_release_page_the_agent_found_is_fetched_and_read(self):
        given = {"rating_pages": {"acuite": PAGE_URL}}
        result, notes = self.collect({PAGE_URL: page(read_fixture("icl_fincorp_2026-03-09.html"))},
                                     given)
        fields = result["acuite"]
        self.assertEqual(fields["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(fields["rating"]["status"], "ok")
        self.assertEqual(fields["rating"]["source_url"], PAGE_URL)
        self.assertEqual(fields["rating_date"]["value"], "2026-03-09")
        self.assertEqual(fields["rating"]["fetched_at"], "2025-06-15T15:06:42+00:00")

    def test_a_page_with_no_row_for_the_isin_is_not_found_and_the_agent_is_told_to_check(self):
        html = read_fixture("icl_fincorp_2026-03-09.html").replace(ISIN.encode(), b"INE000000005")
        result, notes = self.collect({PAGE_URL: page(html)},
                                     {"rating_pages": {"acuite": PAGE_URL}})
        self.assertAll(result["acuite"], "not_found", PAGE_URL)
        self.assertTrue(any("latest" in note and ISIN in note for note in notes), notes)

    def test_a_page_of_another_company_with_no_row_is_not_checked_and_names_the_company(self):
        html = read_fixture("icl_fincorp_2026-03-09.html").replace(
            ISIN.encode(), b"INE000000005").replace(b"ICL FINCORP LIMITED", b"OTHER LIMITED")
        result, notes = self.collect({PAGE_URL: page(html)},
                                     {"rating_pages": {"acuite": PAGE_URL}})
        self.assertAll(result["acuite"], "not_checked")
        self.assertTrue(any("OTHER LIMITED" in n and "ICL Fincorp Limited" in n for n in notes),
                        notes)

    def test_a_page_with_no_row_is_not_checked_while_the_issuer_is_not_known(self):
        html = read_fixture("icl_fincorp_2026-03-09.html").replace(ISIN.encode(), b"INE000000005")
        result, notes = self.collect({PAGE_URL: page(html)},
                                     {"rating_pages": {"acuite": PAGE_URL}},
                                     name_field(status="not_checked"))
        self.assertAll(result["acuite"], "not_checked")
        self.assertTrue(any("Issuer" in n and "not" in n for n in notes), notes)

    def test_a_page_with_the_isin_row_is_ok_whatever_the_company_or_issuer_name(self):
        result, _ = self.collect({PAGE_URL: page(read_fixture("icl_fincorp_2026-03-09.html"))},
                                 {"rating_pages": {"acuite": PAGE_URL}},
                                 name_field(status="not_checked"))
        self.assertEqual(result["acuite"]["rating"]["status"], "ok")

    def test_a_page_that_cannot_be_read_is_not_checked_with_no_source_and_a_reason(self):
        for reply in ((503, {}, b"x"), OSError("down")):
            with self.subTest(reply=reply):
                result, notes = self.collect({PAGE_URL: reply},
                                             {"rating_pages": {"acuite": PAGE_URL}})
                self.assertAll(result["acuite"], "not_checked")
                self.assertTrue(any("acuite" in note.lower() and PAGE_URL in note
                                    for note in notes), notes)
                self.assertEqual(result["acuite"]["rating"]["fetched_at"], None)

    def test_a_page_in_a_layout_not_recognised_is_error_with_a_note(self):
        result, notes = self.collect({PAGE_URL: page(b"<html><body>Nothing here</body></html>")},
                                     {"rating_pages": {"acuite": PAGE_URL}})
        self.assertEqual(result["acuite"]["rating"]["status"], "error")
        self.assertIn("The Acuite page {} could not be read for {} (layout or rating text not "
                      "recognised); the Acuite Rating is not stated.".format(PAGE_URL, ISIN),
                      notes)

    def test_a_long_rating_cell_is_cut_to_120_characters_in_the_note(self):
        cell = b"ACUITE BBB- | Withdrawn | " + b"x" * 500
        html = read_fixture("icl_fincorp_2026-03-09.html").replace(
            b"ACUITE BBB- | Stable | Reaffirmed", cell)
        _, notes = self.collect({PAGE_URL: page(html)}, {"rating_pages": {"acuite": PAGE_URL}})
        note = next(n for n in notes if "not a current Rating" in n)
        shown = cell.decode()[:120] + "..."
        self.assertIn(" as " + shown + ";", note)
        self.assertNotIn("x" * 200, note)

    def test_a_withdrawn_rating_is_error_and_the_note_quotes_the_cell(self):
        html = read_fixture("icl_fincorp_2026-03-09.html").replace(
            b"ACUITE BBB- | Stable | Reaffirmed", b"ACUITE  BBB- | Stable | Withdrawn")
        result, notes = self.collect({PAGE_URL: page(html)},
                                     {"rating_pages": {"acuite": PAGE_URL}})
        self.assertEqual(result["acuite"]["rating"]["status"], "error")
        self.assertIn("The Acuite page {} shows the Rating for {} as ACUITE BBB- | Stable | "
                      "Withdrawn; it is not a current Rating, so it is not stated.".format(
                          PAGE_URL, ISIN), notes)

    def test_a_page_that_is_not_utf8_does_not_stop_the_run(self):
        result, _ = self.collect({PAGE_URL: page(b"\xff\xfe<html>")},
                                 {"rating_pages": {"acuite": PAGE_URL}})
        self.assertEqual(result["acuite"]["rating"]["status"], "error")

    def test_a_page_on_another_website_is_never_requested(self):
        result, _ = self.collect({}, {"rating_pages": {"acuite": "https://evil.example/x"}})
        self.assertAll(result["acuite"], "not_checked")
        self.assertEqual(self.web.calls, [])


class AcuiteCompanySearchTest(RatingsCase):
    def search(self, reply, name=None):
        return self.collect({SEARCH_URL: reply}, None, name)

    def test_without_an_issuer_name_nothing_is_fetched(self):
        for status in ("not_checked", "not_found"):
            result, _ = self.collect({}, None, name_field(status=status))
            self.assertAll(result["acuite"], "not_checked")
        self.assertEqual(self.web.calls, [])

    def test_an_empty_search_is_not_checked_because_name_forms_differ_and_the_agent_checks(self):
        result, notes = self.search(page(read_fixture("company_search_empty.json")))
        self.assertAll(result["acuite"], "not_checked")
        note = next(n for n in notes if "found no company named" in n)
        for word in ("ICL Fincorp Limited", "rating_pages.acuite", "ratings.acuite", "not_found"):
            self.assertIn(word, note)

    def test_a_pvt_ltd_issuer_with_an_empty_search_is_not_checked_never_not_found(self):
        url = "https://connect.acuite.in/company-search?query=xyz%20private"
        result, notes = self.collect({url: page(b"[]")}, None, name_field("XYZ Pvt Ltd"))
        self.assertAll(result["acuite"], "not_checked")
        self.assertIn(url, self.web.calls)
        self.assertTrue(any("XYZ Pvt Ltd" in n for n in notes), notes)

    def assertIsinSearchStep(self, note):
        # Acuite's own search finds names only; its press releases list ISINs, so a web
        # search for the ISIN can find a page the name search missed.
        self.assertIn("web search for {} Acuite".format(ISIN), note)
        self.assertIn("A web search that finds nothing is not evidence of no Rating: leave "
                      "Acuite not_checked. Use not_found only after reading an Acuite page that "
                      "lists the Issuer's ratings and the Bond is absent.", note)

    def test_an_empty_search_tells_the_agent_to_web_search_the_isin(self):
        _, notes = self.search(page(read_fixture("company_search_empty.json")))
        self.assertIsinSearchStep(next(n for n in notes if "found no company named" in n))

    def test_other_names_tell_the_agent_to_web_search_the_isin(self):
        body = json.dumps([{"Company_Name": "ICL HOLDINGS", "Company_Code": 2}]).encode()
        _, notes = self.search(page(body))
        self.assertIsinSearchStep(next(n for n in notes if "ICL HOLDINGS" in n))

    def test_a_name_with_no_distinctive_word_tells_the_agent_to_web_search_the_isin(self):
        _, notes = self.collect({}, None, name_field("Limited"))
        self.assertIsinSearchStep(next(n for n in notes if "Acuite" in n and ISIN in n))

    def test_a_name_with_no_distinctive_word_is_not_searched(self):
        result, _ = self.collect({}, None, name_field("Limited"))
        self.assertAll(result["acuite"], "not_checked")
        self.assertEqual(self.web.calls, [])

    def test_every_note_asking_for_a_press_release_asks_for_all_of_them_as_a_list(self):
        # Acuite keeps old press releases online and has no "latest page" address, so the
        # agent passes all it finds: the script takes the newest as current, the older ones make
        # the rating history (ticket 09).
        replies = (read_fixture("company_search_empty.json"),
                   read_fixture("company_search_icl_fincorp.json"),
                   json.dumps([{"Company_Name": "ICL HOLDINGS", "Company_Code": 2}]).encode())
        for body in replies:
            with self.subTest(body=body):
                _, notes = self.search(page(body))
                asking = [n for n in notes if "rating_pages.acuite" in n]
                self.assertTrue(asking, notes)
                for note in asking:
                    self.assertIn("pass ALL the press releases you find for this Bond as a list "
                                  "in rating_pages.acuite", note)
                    self.assertIn("newest as the current Rating", note)

    def test_a_listed_company_is_not_checked_and_the_agent_is_told_how_to_pass_its_press_release(self):
        result, notes = self.search(page(read_fixture("company_search_icl_fincorp.json")))
        self.assertAll(result["acuite"], "not_checked")
        note = next(n for n in notes if "ICL FINCORP LIMITED" in n)
        for word in ("connect.acuite.in/fcompany-details", "rating_pages.acuite", "facts file"):
            self.assertIn(word, note)

    def test_the_name_match_ignores_case_punctuation_and_legal_form(self):
        body = json.dumps([{"Company_Name": "ICL FINCORP LTD.", "Company_Code": 1}]).encode()
        _, notes = self.search(page(body))
        self.assertTrue(any("rating_pages.acuite" in n for n in notes), notes)

    def test_other_names_are_listed_for_the_agent_to_judge(self):
        body = json.dumps([{"Company_Name": "ICL FINCORP SERVICES", "Company_Code": 1},
                           {"Company_Name": "ICL HOLDINGS", "Company_Code": 2}]).encode()
        result, notes = self.search(page(body))
        self.assertAll(result["acuite"], "not_checked")
        note = next(n for n in notes if "ICL HOLDINGS" in n)
        self.assertIn("ICL FINCORP SERVICES", note)
        self.assertIn("ICL Fincorp Limited", note)

    def test_the_search_that_fails_is_not_checked_with_no_source_and_a_note(self):
        for reply in ((503, {}, b"x"), OSError("down")):
            with self.subTest(reply=reply):
                result, notes = self.search(reply)
                self.assertAll(result["acuite"], "not_checked")
                self.assertIsinSearchStep(next(n for n in notes if "company search" in n))

    def test_a_reply_that_is_not_a_list_of_company_names_is_error_with_the_search_as_source(self):
        for body in (b"not json", b"{}", b"[1]", b'[{"Company_Name": 5}]', b'[{"x": "y"}]',
                     b'"text"', b"\xff"):
            with self.subTest(body=body):
                result, notes = self.search(page(body))
                self.assertAll(result["acuite"], "error", SEARCH_URL)
                note = next(n for n in notes if "unexpected reply" in n)
                self.assertIn("Acuite's company search gave an unexpected reply; the Acuite "
                              "Rating is not stated.", note)
                self.assertIsinSearchStep(note)

    def test_the_search_uses_the_distinctive_words_of_the_name_percent_encoded(self):
        _, _ = self.collect({}, None, name_field("A&B Finance/Ltd #1"))
        self.assertIn("https://connect.acuite.in/company-search?query=a%20and%20b%20finance%201",
                      self.web.calls)


AGENTS = ("crisil", "icra", "care", "indiaratings")
CRISIL_URL = "https://www.crisilratings.com/en/home/our-business/ratings/rationale.html"


def agent_field(value, url=CRISIL_URL, status="agent_found"):
    if status == "not_checked":
        return {"value": None, "source_url": None, "fetched_at": None, "status": status}
    field = {"value": value, "source_url": url, "fetched_at": "2026-12-15", "status": status}
    if status == "agent_found":
        field["quote"] = ("SYNTHETIC: " + str(value))[:300]
    return field


class AgentOnlyAgenciesTest(RatingsCase):
    def given(self, agency="crisil", **fields):
        return {"ratings": {agency: fields}}

    def refused(self, given, *words):
        with self.assertRaises(resolve.FactsError) as ctx:
            self.collect({}, given)
        for word in words:
            self.assertIn(word, str(ctx.exception))

    def test_without_the_agent_every_agent_only_agency_is_not_checked_with_all_fields(self):
        result, _ = self.collect({}, None)
        for agency in AGENTS:
            self.assertAll(result[agency], "not_checked")
        for url in self.web.calls:  # only Acuite is ever requested
            self.assertIn("connect.acuite.in", url)

    def test_the_agent_found_fields_are_kept_with_their_source_and_quote(self):
        given = self.given(rating=agent_field("CRISIL AA+"), outlook=agent_field("Stable"),
                           rating_date=agent_field("2026-11-03"),
                           rationale_url=agent_field(CRISIL_URL))
        result, _ = self.collect({}, given)
        self.assertEqual(result["crisil"]["rating"], given["ratings"]["crisil"]["rating"])
        self.assertEqual(result["crisil"]["watch"]["status"], "not_checked")
        self.assertAll(result["icra"], "not_checked")

    def test_not_found_is_allowed_with_an_agency_source(self):
        result, _ = self.collect({}, self.given(rating=agent_field(None, status="not_found")))
        self.assertEqual(result["crisil"]["rating"]["status"], "not_found")

    def test_every_agency_accepts_pages_of_its_own_domains_and_subdomains(self):
        pages = {"crisil": ("crisilratings.com", "crisil.com", "www.crisil.com"),
                 "icra": ("icra.in", "www.icra.in"),
                 "care": ("careratings.com", "www.careedge.in", "careedge.in"),
                 "indiaratings": ("indiaratings.co.in", "www.indiaratings.co.in")}
        for agency, hosts in pages.items():
            for host in hosts:
                with self.subTest(agency=agency, host=host):
                    url = "https://{}/x".format(host)
                    result, _ = self.collect({}, self.given(agency, rating=agent_field("AA", url)))
                    self.assertEqual(result[agency]["rating"]["status"], "agent_found")

    def test_a_page_of_another_website_or_agency_is_refused(self):
        for url in ("https://example.com/x", "https://www.icra.in/x", "https://crisil.com.evil.example/x",
                    "https://evilcrisil.com/x", "https://crisil.com@evil.example/x",
                    "https://evil.example\\@crisil.com/x", "ftp://crisil.com/x"):
            with self.subTest(url=url):
                self.refused(self.given(rating=agent_field("AA", url)), "crisil", "source_url")

    def test_a_not_found_field_also_needs_the_agency_source(self):
        self.refused(self.given(rating=agent_field(None, "https://example.com/x", "not_found")),
                     "source_url")

    def test_only_the_agent_statuses_are_allowed(self):
        for status in ("ok", "error"):
            with self.subTest(status=status):
                self.refused(self.given(rating=agent_field("AA", status=status)), "status")

    def test_a_field_that_breaks_the_bundle_contract_is_refused(self):
        bad = agent_field("AA")
        del bad["quote"]
        self.refused(self.given(rating=bad), "rating", "quote")

    def test_rating_date_must_be_a_real_date_and_rationale_url_a_page_of_the_agency(self):
        self.refused(self.given(rating_date=agent_field("03 Nov 2026")), "rating_date")
        self.refused(self.given(rating_date=agent_field("2026-02-30")), "rating_date")
        self.refused(self.given(rationale_url=agent_field("https://example.com/r")),
                     "rationale_url")
        self.refused(self.given(rationale_url=agent_field("not a url")), "rationale_url")

    def test_an_agency_or_field_the_agent_may_not_give_is_refused(self):
        self.refused(self.given("moodys", rating=agent_field("Aa")), "moodys")
        self.refused(self.given(grade=agent_field("AA")), "grade")

    def test_acuite_cannot_be_given_by_the_agent_as_a_rating(self):
        for field in (agent_field("ACUITE A", "https://www.acuite.in/x"),
                      agent_field(None, status="not_checked")):
            self.refused(self.given("acuite", rating=field), "acuite", "rating_pages")

    def test_acuite_may_be_given_only_as_not_found_on_an_acuite_page(self):
        self.refused(self.given("acuite", rating=agent_field(None, "https://example.com/x",
                                                             "not_found")), "source_url")
        self.refused(self.given("acuite", rating=agent_field(None, "https://acuite.in.evil.example/x",
                                                             "not_found")), "source_url")

    def test_acuite_not_found_must_be_on_connect_acuite_in_not_other_acuite_hosts(self):
        for host in ("www.acuite.in", "acuite.in", "other.acuite.in"):
            with self.subTest(host=host):
                field = agent_field(None, "https://{}/x".format(host), "not_found")
                self.refused(self.given("acuite", **{n: field for n in ratings.RATING_FIELDS}),
                             "connect.acuite.in")

    def test_acuite_not_found_on_every_field_is_used_and_the_search_is_skipped(self):
        url = "https://connect.acuite.in/company-search?query=icl%20fincorp"
        field = agent_field(None, url, "not_found")
        result, _ = self.collect({}, self.given("acuite", **{n: field for n in ratings.RATING_FIELDS}))
        self.assertAll(result["acuite"], "not_found", url)
        self.assertEqual(self.web.calls, [])

    def test_acuite_not_found_must_name_every_field(self):
        field = agent_field(None, "https://connect.acuite.in/x", "not_found")
        self.refused(self.given("acuite", rating=field, outlook=field), "watch", "rationale_url")

    def test_acuite_not_found_and_a_press_release_page_together_are_a_contradiction(self):
        field = agent_field(None, "https://connect.acuite.in/x", "not_found")
        self.refused({"ratings": {"acuite": {"rating": field}},
                      "rating_pages": {"acuite": PAGE_URL}}, "acuite", "rating_pages")

    def test_a_not_checked_agent_field_carries_no_source_or_date(self):
        field = agent_field(None, status="not_checked")
        field["source_url"] = CRISIL_URL
        self.refused(self.given(rating=field), "not_checked", "source_url")

    def test_the_shapes_of_ratings_and_rating_pages_are_checked(self):
        for given in ({"ratings": []}, {"ratings": {"crisil": []}}, {"rating_pages": []},
                      {"rating_pages": {"acuite": 5}}, {"rating_pages": {"crisil": CRISIL_URL}},
                      {"rating_pages": {"icra": "https://www.icra.in/x"}}):
            with self.subTest(given=given):
                self.refused(given)

    def test_one_note_tells_the_agent_how_to_find_the_ratings_still_not_checked(self):
        _, notes = self.collect({}, self.given(rating=agent_field("AA")))
        note = next(n for n in notes if "Ratings still not checked for" in n)
        self.assertNotIn("crisil", note.split(".")[0])  # already given
        for word in ("icra", "care", "indiaratings", "agent_found",
                     "quote", "CAPTCHA", "not_checked", "not_found", "rating_date", "YYYY-MM-DD",
                     ISIN):
            self.assertIn(word, note)
        self.assertEqual(sum("Ratings still not checked for" in n for n in notes), 1)

    def test_no_note_when_every_agency_has_been_given(self):
        done = {a: {"rating": agent_field("AA", "https://{}/x".format(host))}
                for a, host in (("crisil", "crisil.com"), ("icra", "icra.in"),
                                ("care", "careratings.com"), ("indiaratings", "indiaratings.co.in"))}
        _, notes = self.collect({}, {"ratings": done})
        self.assertFalse(any("Ratings still not checked for" in n for n in notes), notes)


REASONS = ("strengths", "weaknesses", "key_figures")


class AgentReasonsTest(RatingsCase):
    def given(self, agency="crisil", **fields):
        return {"ratings": {agency: fields}}

    def test_each_agencys_reasons_are_kept_apart_under_its_own_name(self):
        crisil = agent_field(["SYNTHETIC strong capital"])
        icra = agent_field(["SYNTHETIC thin liquidity"], "https://www.icra.in/x")
        result, _ = self.collect({}, {"ratings": {"crisil": {"strengths": crisil},
                                                  "icra": {"strengths": icra}}})
        self.assertEqual(result["crisil"]["strengths"], crisil)
        self.assertEqual(result["icra"]["strengths"], icra)
        self.assertEqual(result["care"]["strengths"]["status"], "not_checked")

    def test_1_to_15_short_strings_are_accepted_for_every_reason_field(self):
        for name in REASONS:
            for value in (["x"], ["y" * 200] * 15):
                with self.subTest(name=name, count=len(value)):
                    result, _ = self.collect({}, self.given(**{name: agent_field(value)}))
                    self.assertEqual(result["crisil"][name]["value"], value)

    def test_anything_but_a_list_of_1_to_15_short_strings_is_refused(self):
        for name in REASONS:
            for value in ("Strong capital", ["x"] * 16, ["y" * 201], ["ok", "  "], [""],
                          ["ok", 5], [["x"]], {"a": "b"}, 7):
                with self.subTest(name=name, value=str(value)[:30]):
                    with self.assertRaises(resolve.FactsError) as ctx:
                        self.collect({}, self.given(**{name: agent_field(value)}))
                    self.assertIn(name, str(ctx.exception))
                    self.assertIn("1 to 15", str(ctx.exception))

    def test_a_reason_still_needs_a_quote(self):
        field = agent_field(["x"])
        del field["quote"]
        with self.assertRaises(resolve.FactsError) as ctx:
            self.collect({}, self.given(strengths=field))
        self.assertIn("quote", str(ctx.exception))

    def test_the_note_tells_the_agent_what_the_reason_fields_hold(self):
        _, notes = self.collect({}, None)
        note = next(n for n in notes if "Ratings still not checked for" in n)
        for word in REASONS + ("list of 1 to 15", "200 characters", "never paragraphs",
                               "never merge"):
            self.assertIn(word, note)


INFOMERICS_URL = "https://infomerics.com/admin/uploads/x.pdf"
STORED_URL = "https://infomericstorage.blob.core.windows.net/x.pdf"
INFOMERICS_ROBOTS = "https://infomerics.com/robots.txt"
STORAGE_ROBOTS = "https://infomericstorage.blob.core.windows.net/robots.txt"


def release(company="ICL Fincorp Limited", isin=ISIN, cell="IVR A/ Stable"):
    """A SYNTHETIC Infomerics press release."""
    return pdf([[(company + " (SYN)", True)], "Press Release", "March 05, 2026", "",
                "Annexure 1: Details of Facilities", "ISIN Size Rating Assigned/ Outlook",
                "Debentures", isin, "Listed 1.00 " + cell,
                "Annexure 2: Lenders"])


class InfomericsTest(RatingsCase):
    GIVEN = {"rating_pages": {"infomerics": INFOMERICS_URL}}

    def read(self, data, name=None):
        pages = {INFOMERICS_URL: (307, {"location": STORED_URL}, b""),
                 STORED_URL: (200, {}, data)}
        result, notes = self.collect(pages, self.GIVEN, name)
        return result["infomerics"], notes

    def test_the_press_release_the_agent_found_is_fetched_through_the_redirect_and_read(self):
        fields, _ = self.read(release())
        self.assertEqual((fields["rating"]["value"], fields["rating"]["status"],
                          fields["rating"]["source_url"]), ("IVR A", "ok", STORED_URL))
        self.assertEqual(fields["rating_date"]["value"], "2026-03-05")

    def test_without_a_page_it_is_not_checked_and_the_agent_is_told_what_to_search(self):
        result, notes = self.collect({}, None)
        self.assertAll(result["infomerics"], "not_checked")
        note = next(n for n in notes if "Infomerics" in n)
        for words in ("{} Infomerics".format(ISIN), "rating_pages.infomerics", "newest",
                      "is not evidence of no Rating",
                      "pass ALL the press releases you find for this Bond as a list"):
            self.assertIn(words, note)
        self.assertFalse(any("infomerics" in url for url in self.web.calls))

    def test_a_page_that_cannot_be_read_is_not_checked_with_a_reason(self):
        result, notes = self.collect({INFOMERICS_URL: (503, {}, b"x")}, self.GIVEN)
        self.assertAll(result["infomerics"], "not_checked")
        self.assertTrue(any("Infomerics page " + INFOMERICS_URL in n for n in notes), notes)

    def test_no_row_for_the_isin_on_the_issuers_own_release_is_not_found_with_a_note(self):
        fields, notes = self.read(release(isin="INE000000005"))
        self.assertEqual(fields["rating"]["status"], "not_found")
        self.assertTrue(any("latest" in n and "Infomerics" in n and ISIN in n for n in notes),
                        notes)

    def test_another_companys_release_with_no_row_is_not_checked(self):
        for name in (name_field(), name_field(status="not_checked")):
            fields, notes = self.read(release("Other Limited", "INE000000005"), name)
            self.assertAll(fields, "not_checked")
            self.assertTrue(any("Other Limited" in n for n in notes), notes)

    def test_a_withdrawn_rating_is_error_and_the_note_says_it_is_not_current(self):
        fields, notes = self.read(release(cell="Withdrawn"))
        self.assertAll(fields, "error", STORED_URL)
        self.assertTrue(any("Infomerics" in n and "as Withdrawn; it is not a current Rating" in n
                            for n in notes), notes)

    def test_a_repaid_instrument_is_error_and_the_note_says_the_release_reports_it(self):
        data = pdf([[("ICL Fincorp Limited", True)], "Press Release", "March 05, 2026",
                    "#The NCDs of Rs. 1 crore were repaid on 4th March 2026.", "",
                    "Annexure 1: Details of Facilities", "ISIN Size Rating Assigned/ Outlook",
                    "Debentures", ISIN, "Listed 1.00 IVR A/ Stable", "Annexure 2: Lenders"])
        fields, notes = self.read(data)
        self.assertEqual(fields["rating"]["status"], "error")
        self.assertTrue(any("Infomerics page " + STORED_URL in n and ISIN in n
                            and "repaid or its Rating is being withdrawn" in n for n in notes),
                        notes)
        self.assertFalse(any("could not be read" in n for n in notes), notes)

    @infomerics_pdfs.needed
    def test_the_issuers_name_matches_a_release_that_also_gives_a_former_name(self):
        with open(os.path.join(TESTS, "fixtures", "infomerics",
                               "embassy_developments_2025-09-09.pdf"), "rb") as f:
            data = f.read()
        fields, notes = self.read(data, name_field("Embassy Developments Ltd"))
        self.assertEqual(fields["rating"]["status"], "not_found")
        self.assertTrue(any("latest" in n for n in notes), notes)

    def test_an_unreadable_release_is_error_with_a_note(self):
        fields, notes = self.read(b"not a pdf")
        self.assertAll(fields, "error", STORED_URL)
        self.assertTrue(any("Infomerics page {} could not be read".format(STORED_URL) in n
                            for n in notes), notes)

    def test_not_found_from_the_agent_must_cover_every_field_and_cite_infomerics(self):
        url = "https://www.infomerics.com/x"
        field = agent_field(None, url, "not_found")
        result, _ = self.collect(
            {}, {"ratings": {"infomerics": {n: field for n in ratings.RATING_FIELDS}}})
        self.assertAll(result["infomerics"], "not_found", url)
        for given in ({"rating": field},
                      {n: agent_field(None, STORED_URL, "not_found")
                       for n in ratings.RATING_FIELDS},
                      {n: agent_field(None, "https://evil.example/x", "not_found")
                       for n in ratings.RATING_FIELDS},
                      {"rating": agent_field("IVR A", url)}):
            with self.assertRaises(resolve.FactsError):
                self.collect({}, {"ratings": {"infomerics": given}})

    def test_a_not_found_and_a_press_release_page_together_are_refused(self):
        field = agent_field(None, "https://infomerics.com/x", "not_found")
        with self.assertRaises(resolve.FactsError):
            self.collect({}, {"ratings": {"infomerics": {"rating": field}},
                              "rating_pages": {"infomerics": INFOMERICS_URL}})

    def test_a_page_on_another_website_is_never_requested(self):
        result, _ = self.collect({}, {"rating_pages": {"infomerics": "https://evil.example/x"}})
        self.assertAll(result["infomerics"], "not_checked")
        self.assertFalse(any("evil" in url for url in self.web.calls))

    def test_an_old_infomerics_rating_is_warned_under_the_agencys_name(self):
        (warning,) = ratings.old_rating_warnings(
            {"infomerics": dated("2024-01-01")["acuite"]}, OldRatingWarningTest.TODAY)
        self.assertIn("The Infomerics Rating", warning)


def dated(rating_date, status="ok"):
    """A ratings result where only rating_date matters."""
    field = {"value": rating_date, "source_url": PAGE_URL, "fetched_at": "2026-12-16",
             "status": status}
    if status == "agent_found":
        field["quote"] = "SYNTHETIC: rated on " + rating_date
    if status not in ("ok", "agent_found"):
        field["value"] = None
    # The Rating itself has the same status: stated with a stated date, or not stated at all.
    rating = dict(field, value="ACUITE BBB-" if field["value"] else None)
    if "quote" in rating:
        rating["quote"] = "SYNTHETIC: ACUITE BBB-"
    return {"acuite": {"rating": rating, "rating_date": field}}


class OldRatingWarningTest(unittest.TestCase):
    """rules.md rule 8: warn on a Rating older than 12 months."""

    TODAY = __import__("datetime").date(2026, 12, 17)

    def warnings(self, result):
        return ratings.old_rating_warnings(result, self.TODAY)

    def test_a_rating_older_than_12_months_gets_a_warning_for_the_reader(self):
        (warning,) = self.warnings(dated("2025-11-16"))
        for word in ("Acuit\u00e9", "2025-11-16", "more than 12 months", "out of date"):
            self.assertIn(word, warning)

    def test_a_rating_within_12_months_gets_no_warning(self):
        for date in ("2026-01-17", "2026-12-17", "2026-03-09"):
            with self.subTest(date=date):
                self.assertEqual(self.warnings(dated(date)), [])

    def test_exactly_12_months_is_not_older_but_one_day_more_is(self):
        self.assertEqual(self.warnings(dated("2025-12-17")), [])
        self.assertEqual(len(self.warnings(dated("2025-12-16"))), 1)

    def test_an_agent_found_rating_is_checked_too(self):
        result = dated("2024-05-01", "agent_found")
        result["crisil"] = result.pop("acuite")
        (warning,) = self.warnings(result)
        self.assertIn("CRISIL", warning)

    def test_no_warning_when_no_rating_is_stated(self):
        for status in ("not_found", "not_checked", "error"):
            with self.subTest(status=status):
                self.assertEqual(self.warnings(dated("2020-01-01", status)), [])

    def test_a_stated_rating_with_no_stated_date_gets_a_warning(self):
        # Fourth review S1: an undated Rating cannot be shown as fresh.
        for status in ("not_found", "not_checked"):
            with self.subTest(status=status):
                result = dated("2020-01-01", status)
                result["acuite"]["rating"] = dated("2026-03-09")["acuite"]["rating"]
                (warning,) = self.warnings(result)
                self.assertIn("has no date", warning)

    def test_a_rating_dated_after_the_run_day_gets_a_warning(self):
        # Fourth review S2: a typo such as 2062 for 2026 must not look fresh.
        (warning,) = self.warnings(dated("2026-12-19"))
        self.assertIn("after today", warning)
        self.assertEqual(self.warnings(dated("2026-12-17")), [])

    def test_a_rating_dated_tomorrow_in_utc_is_today_in_india_and_gets_no_warning(self):
        # Fifth review N1: the run day is UTC; India is up to a day ahead.
        self.assertEqual(self.warnings(dated("2026-12-18")), [])

    def test_29_february_is_compared_with_28_february_a_year_later(self):
        date = __import__("datetime").date
        self.assertEqual(ratings.old_rating_warnings(dated("2024-02-29"), date(2025, 2, 28)), [])
        self.assertEqual(len(ratings.old_rating_warnings(dated("2024-02-29"), date(2025, 3, 1))), 1)


if __name__ == "__main__":
    unittest.main()
