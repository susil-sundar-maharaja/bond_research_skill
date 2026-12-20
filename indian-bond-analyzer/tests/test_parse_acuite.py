"""Acuite press release parser, against a real saved excerpt and edited (SYNTHETIC) variants."""

import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
from parse.acuite import page_company, parse_press_release, rating_cell  # noqa: E402

PAGE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"
FETCHED = "2026-12-16T10:00:00+00:00"
ISIN = "INE01CY077R3"


def fixture():
    with open(os.path.join(TESTS, "fixtures", "acuite", "icl_fincorp_2026-03-09.html"),
              encoding="utf-8") as f:
        return f.read()


def parse(html, isin=ISIN):
    return parse_press_release(html, isin, PAGE_URL, FETCHED)


class FoundRowTest(unittest.TestCase):
    def test_the_row_of_the_isin_gives_the_rating_fields(self):
        fields = parse(fixture())
        expected = {
            "rating": "ACUITE BBB-",
            "as_published": "ACUITE BBB- | Stable | Reaffirmed",
            "outlook": "Stable",
            "rating_date": "2026-03-09",
            "instrument": "Non-Convertible Debentures (NCD)",
            "rationale_url": PAGE_URL,
        }
        for name, value in expected.items():
            self.assertEqual(fields[name]["value"], value, name)
            self.assertEqual(fields[name]["status"], "ok", name)
        self.assertEqual(fields["watch"]["status"], "not_found")
        self.assertIsNone(fields["watch"]["value"])
        for name, field in fields.items():
            bundle.validate_field(name, field)
            self.assertEqual(field["source_url"], PAGE_URL, name)
            self.assertEqual(field["fetched_at"], FETCHED, name)


STRENGTHS = ["Experienced promotors and established track record of operations",
             "Stable Business growth aided by continuous expansion",
             "Geographical concentration"]  # published under Strength
WEAKNESSES = ["Timely infusion of capital in order to maintain CRAR as per regulatory "
              "requirements", "Competitive nature of the Industry"]
KEY_FIGURES = [
    "Key Financials - Standalone / Originator, Particulars | Unit | FY25 (Actual) | FY24(Actual)",
    "Total Assets | Rs. Cr. | 830.49 | 613.34", "Total Income* | Rs. Cr. | 118.30 | 86.28",
    "PAT | Rs. Cr. | 7.18 | 1.90", "Net Worth | Rs. Cr. | 118.84 | 91.11",
    "Return on Average Assets (RoAA) | (%) | 0.99 | 0.33",
    "Return on Average Net Worth (RoNW) | (%) | 6.84 | 2.18",
    "Debt/Equity | Times | 5.43 | 5.11", "Gross NPA | (%) | 1.03 | 1.51",
    "Net NPA | (%) | 0.88 | 1.33"]


class ReasonsTest(unittest.TestCase):
    def read(self, html, name):
        field = parse(html)[name]
        bundle.validate_field(name, field)
        return field["value"], field["status"]

    def changed(self, old, new, count=1):
        html = fixture()
        self.assertIn(old, html)
        return html.replace(old, new, count)

    def test_the_bold_sub_headings_and_the_financials_of_a_real_release(self):
        fields = parse(fixture())
        for name, value in (("strengths", STRENGTHS), ("weaknesses", WEAKNESSES),
                            ("key_figures", KEY_FIGURES)):
            self.assertEqual((fields[name]["value"], fields[name]["status"],
                              fields[name]["source_url"]), (value, "ok", PAGE_URL), name)

    def test_bold_words_inside_a_paragraph_are_not_a_heading(self):
        html = self.changed("paragraph 1 replaced.", "the outlook is <strong>Stable</strong>.")
        self.assertEqual(self.read(html, "strengths"), (STRENGTHS, "ok"))

    def test_sections_the_page_does_not_have_are_not_found(self):
        html = fixture()
        start = html.index('<table width="80%" align="center" cellspacing="0"')
        html = html[:start] + html[html.index('<h3 class="iaap-pr-heading"><br><label'):]
        for name in ("strengths", "weaknesses", "key_figures"):
            self.assertEqual(self.read(html, name), (None, "not_found"), name)

    def test_headings_that_cannot_be_read_reliably_are_an_error(self):
        first = "<strong>Experienced promotors and established track record of operations</strong>"
        cases = {"run into its paragraph": (first + "<br>\n<br>\n", first + " "),
                 "starts in lower case": ("<strong>Experienced", "<strong>experienced"),
                 "too long": ("<strong>Experienced", "<strong>Experienced " + "x" * 200),
                 "too many": (first, "<br>".join([first] * 14))}
        for why, (old, new) in cases.items():
            with self.subTest(why=why):
                html = self.changed(old, new)
                self.assertEqual(self.read(html, "strengths"), (None, "error"))
                self.assertEqual(self.read(html, "weaknesses"), (WEAKNESSES, "ok"))
                self.assertEqual(self.read(html, "rating"), ("ACUITE BBB-", "ok"))

    def test_no_sub_heading_or_no_strength_row_under_the_drivers_is_an_error(self):
        html = fixture().replace("<strong>", "").replace("</strong>", "")
        self.assertEqual(self.read(html, "strengths"), (None, "error"))
        html = self.changed("> Strength</td>", "> Positives</td>")
        self.assertEqual(self.read(html, "strengths"), (None, "error"))

    def test_a_financials_table_that_cannot_be_read_reliably_is_an_error(self):
        cases = {"an empty figure": (">830.49<", "><"),
                 "words for a figure": (">830.49<", ">see note<"),
                 "a cell lost": ('<td headers="iaap-table-2-column-1 iaap-table-2-row-0">'
                                 "Rs. Cr.</td>", ""),
                 "another first column": ("<strong>Particulars</strong>", "<strong>X</strong>"),
                 "no table": ('<table border="1" role="table" class="iaap-pr-data-table">',
                              "<div>")}
        for why, (old, new) in cases.items():
            with self.subTest(why=why):
                self.assertEqual(self.read(self.changed(old, new), "key_figures"), (None, "error"))

    def test_more_than_30_figure_items_are_an_error(self):
        row = ('<tr><th>Row</th><td>(%)</td><td>1.00</td><td>2.00</td></tr></tbody>\n</table>'
               "\n<em>")
        start = fixture().index("</tbody>\n</table>\n<em>")
        for added, status in ((20, "ok"), (21, "error")):
            html = fixture()
            html = html[:start] + "<tr><th>Row</th><td>(%)</td><td>1.00</td><td>2.00</td></tr>" \
                * added + html[start:]
            with self.subTest(added=added):
                self.assertEqual(self.read(html, "key_figures")[1], status)


class DateTest(unittest.TestCase):
    def test_the_date_comes_from_the_press_release_heading(self):
        html = fixture().replace("March 09, 2026", "January 5, 2025")  # SYNTHETIC date
        fields = parse_press_release(html, ISIN, "https://connect.acuite.in/company-details/1",
                                     FETCHED)
        self.assertEqual(fields["rating_date"]["value"], "2025-01-05")


CELL = "ACUITE BBB- | Stable | Reaffirmed"


def with_rating_cell(text, isin_row=ISIN):
    """The fixture with the Rating cell of one row replaced (SYNTHETIC cell text)."""
    html = fixture()
    start = html.index(isin_row)
    at = html.index(CELL, start)
    return html[:at] + text + html[at + len(CELL):]


class RatingCellTest(unittest.TestCase):
    def test_an_issuer_not_cooperating_cell_keeps_the_whole_text_and_has_no_outlook(self):
        cell = "ACUITE BB | Downgraded | Issuer not co-operating*  ( from ACUITE  BBB-  )"
        fields = parse(with_rating_cell(cell))
        self.assertEqual(fields["rating"]["value"], "ACUITE BB")
        self.assertEqual(fields["as_published"]["value"],
                         "ACUITE BB | Downgraded | Issuer not co-operating* ( from ACUITE BBB- )")
        for name in ("outlook", "watch"):
            self.assertEqual(fields[name]["status"], "not_found", name)
            self.assertIsNone(fields[name]["value"], name)
            self.assertEqual(fields[name]["source_url"], PAGE_URL, name)

    def test_a_short_term_rating_with_no_outlook_is_read(self):
        fields = parse(with_rating_cell("ACUITE A4+ | Downgraded"))
        self.assertEqual(fields["rating"]["value"], "ACUITE A4+")
        self.assertEqual(fields["outlook"]["status"], "not_found")

    def test_outlook_and_watch_are_read_whatever_the_case_and_order(self):
        fields = parse(with_rating_cell("ACUITE A | Rating Watch with Developing Implications | NEGATIVE"))
        self.assertEqual(fields["outlook"]["value"], "NEGATIVE")
        self.assertEqual(fields["watch"]["value"], "Rating Watch with Developing Implications")
        self.assertEqual(fields["watch"]["status"], "ok")

    def test_the_isin_is_matched_exactly_after_trimming_and_upper_casing(self):
        self.assertEqual(parse(fixture(), " ine01cy077r3 ")["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(parse(fixture(), "INE01CY077R")["rating"]["status"], "not_found")


class NotRatedOnThisPageTest(unittest.TestCase):
    def test_an_isin_that_is_not_in_the_table_is_not_found_everywhere_with_the_source(self):
        fields = parse(fixture(), "INE000000005")
        self.assertEqual(set(fields), {"rating", "as_published", "outlook", "watch",
                                       "rating_date", "instrument", "rationale_url",
                                       "strengths", "weaknesses", "key_figures"})
        for name, field in fields.items():
            bundle.validate_field(name, field)
            self.assertEqual(field["status"], "not_found", name)
            self.assertIsNone(field["value"], name)
            self.assertEqual(field["source_url"], PAGE_URL, name)


class ParserCase(unittest.TestCase):
    def assertAllError(self, html, isin=ISIN):
        fields = parse(html, isin)
        self.assertEqual(len(fields), 10)
        for name, field in fields.items():
            bundle.validate_field(name, field)
            self.assertEqual(field["status"], "error", name)
            self.assertIsNone(field["value"], name)


class UnrecognisedLayoutTest(ParserCase):
    def test_no_annexure_table_is_an_error(self):
        html = fixture()
        self.assertAllError(html[:html.index("<table")])

    def test_a_table_without_a_rating_column_is_an_error(self):
        self.assertAllError(fixture().replace(">Rating<", ">Grade<"))

    def test_no_press_release_date_is_an_error(self):
        self.assertAllError(fixture().replace("March 09, 2026", "Spring"))

    def test_an_impossible_date_is_an_error(self):
        self.assertAllError(fixture().replace("March 09, 2026", "February 30, 2026"))

    def test_an_empty_rating_cell_is_an_error(self):
        self.assertAllError(with_rating_cell(""))

    def test_the_isin_in_two_rows_with_different_ratings_is_an_error(self):
        html = fixture().replace("INE01CY077T9", ISIN)
        html = html.replace(CELL, "ACUITE BB | Stable", 1)
        self.assertAllError(html)

    def test_the_isin_in_two_rows_with_the_same_rating_is_read(self):
        html = fixture().replace("INE01CY077T9", ISIN)
        self.assertEqual(parse(html)["rating"]["value"], "ACUITE BBB-")

    def test_text_that_is_not_html_is_an_error_not_a_crash(self):
        for text in ("", "<<<>>>", "\x00\x01", "<table><tr><th>ISIN</th><th>Rating"):
            with self.subTest(text=text):
                self.assertAllError(text)

    def test_extra_columns_are_found_by_header_text_not_position(self):
        html = fixture().replace("<th class=\"subhead classtd2\" scope=\"col\" "
                                 "id=\"iaap-table-4-column-1\">ISIN</th>",
                                 "<th>Listing Status</th><th>ISIN</th>")  # SYNTHETIC extra column
        html = html.replace("<td class=\"normalfont classanx2\" headers=\"iaap-table-4-column-1",
                            "<td>Listed</td><td class=\"normalfont classanx2\" "
                            "headers=\"iaap-table-4-column-1")
        fields = parse(html)
        self.assertEqual(fields["rating"]["value"], "ACUITE BBB-")
        self.assertEqual(fields["instrument"]["value"], "Non-Convertible Debentures (NCD)")

    def test_an_isin_row_that_does_not_line_up_with_the_header_is_an_error(self):
        html = fixture().replace("<td class=\"normalfont classanx2\" headers=\"iaap-table-4-column-7 "
                                 "iaap-table-4-row-1\">Simple</td>", "")  # SYNTHETIC: a cell lost
        self.assertAllError(html)


class SymbolTest(ParserCase):
    def test_only_an_acuite_symbol_is_a_rating(self):
        for symbol in ("ACUITE AAA", "ACUITE AA+", "ACUITE bbb-", "ACUITE D", "ACUITE A1+",
                       "ACUITE A4", "ACUITE A+ (CE)", "ACUITE AA (SO)"):
            with self.subTest(symbol=symbol):
                self.assertEqual(parse(with_rating_cell(symbol + " | Stable"))["rating"]["value"],
                                 symbol)
        for cell in ("Withdrawn", "Not Applicable | Withdrawn",
                     "Issuer not co-operating* | ACUITE BB", "ACUITE E | Stable", "ACUITE"):
            with self.subTest(cell=cell):
                self.assertAllError(with_rating_cell(cell))

    def test_a_withdrawn_or_suspended_rating_is_never_read_as_live(self):
        for cell in ("ACUITE BBB- | Stable | Withdrawn", "ACUITE BBB- | SUSPENDED",
                     "ACUITE BB | Rating Suspended | Stable"):
            with self.subTest(cell=cell):
                self.assertAllError(with_rating_cell(cell))

    def test_the_rating_cell_text_is_available_for_a_note(self):
        html = with_rating_cell("ACUITE BBB-  | Stable |  Withdrawn")
        self.assertEqual(rating_cell(html, ISIN), "ACUITE BBB- | Stable | Withdrawn")
        self.assertIsNone(rating_cell(html, "INE000000005"))
        self.assertIsNone(rating_cell("<<<", ISIN))

    def test_the_rating_cell_is_none_when_the_parser_finds_no_single_row(self):
        two = fixture().replace("INE01CY077T9", ISIN).replace(CELL, "ACUITE BB | Stable", 1)
        self.assertIsNone(rating_cell(two, ISIN))  # two rows, two ratings
        lost = fixture().replace("<td class=\"normalfont classanx2\" headers=\"iaap-table-4-"
                                 "column-7 iaap-table-4-row-1\">Simple</td>", "")
        self.assertIsNone(rating_cell(lost, ISIN))  # a row that does not line up
        self.assertEqual(rating_cell(fixture().replace("INE01CY077T9", ISIN), ISIN), CELL)

    def test_the_isin_in_two_rows_with_different_instruments_is_an_error(self):
        html = fixture().replace("INE01CY077T9", ISIN)
        html = html.replace("Non-Convertible Debentures (NCD)", "Commercial Paper", 1)
        self.assertAllError(html)


class HeadingDateTest(ParserCase):
    def test_a_date_before_the_press_release_heading_is_not_the_press_release_date(self):
        html = fixture().replace("<body>", "<body><p>Updated on January 01, 2020</p>")
        self.assertEqual(parse(html)["rating_date"]["value"], "2026-03-09")

    def test_a_date_inside_a_script_or_style_is_not_used(self):
        html = fixture().replace("<h1", "<script>var d = 'January 01, 2020';</script>"
                                 "<style>/* May 05, 2019 */</style><h1", 1)
        self.assertEqual(parse(html)["rating_date"]["value"], "2026-03-09")
        html = html.replace("March 09, 2026", "no date")
        self.assertAllError(html)

    def test_a_page_address_date_that_disagrees_with_the_heading_is_an_error(self):
        html = fixture()
        fields = parse_press_release(html, ISIN, PAGE_URL.replace("9th_Mar_26", "10th_Mar_26"),
                                     FETCHED)
        self.assertEqual({f["status"] for f in fields.values()}, {"error"})

    def test_page_address_date_tokens_in_every_ordinal_form_agree_with_the_heading(self):
        for token in ("9th_Mar_26", "09th_Mar_26"):
            fields = parse_press_release(fixture(), ISIN, PAGE_URL.replace("9th_Mar_26", token),
                                         FETCHED)
            self.assertEqual(fields["rating"]["status"], "ok", token)

    def test_a_page_address_without_a_date_token_uses_the_heading_date(self):
        url = "https://connect.acuite.in/company-details/26713"
        fields = parse_press_release(fixture(), ISIN, url, FETCHED)
        self.assertEqual(fields["rating_date"]["value"], "2026-03-09")


class PageCompanyTest(unittest.TestCase):
    def test_the_company_is_the_name_under_the_press_release_date(self):
        self.assertEqual(page_company(fixture()), "ICL FINCORP LIMITED")

    def test_no_heading_gives_no_company(self):
        self.assertIsNone(page_company("<html>nothing</html>"))
        self.assertIsNone(page_company(""))


class BoldLeftOpenTest(unittest.TestCase):
    read, changed = ReasonsTest.read, ReasonsTest.changed

    def test_bold_still_open_when_the_cell_ends_is_an_error(self):
        heading = "Competitive nature of the Industry</strong>"
        for why, html in (("closing tag lost", self.changed(heading, heading[:-9])),
                          ("closing tag lost on the first", self.changed(
                              "continuous expansion</strong>", "continuous expansion"))):
            with self.subTest(why=why):
                name = "weaknesses" if why == "closing tag lost" else "strengths"
                self.assertEqual(self.read(html, name), (None, "error"))

class SectionNamedButNotReadTest(unittest.TestCase):
    read, changed = ReasonsTest.read, ReasonsTest.changed

    def without_reasons(self, words):
        """SYNTHETIC: the page without its reason tables, with the words in another layout."""
        html = fixture()
        start = html.index('<table width="80%" align="center" cellspacing="0"')
        return (html[:start] + "<div>" + words + "</div>"
                + html[html.index('<h3 class="iaap-pr-heading"><br><label'):])

    def test_a_section_the_page_names_in_another_layout_is_an_error_not_not_found(self):
        for name, words in (("strengths", "Strengths of the company"),
                            ("weaknesses", "Weakness"), ("key_figures", "Key Financials")):
            with self.subTest(name=name):
                self.assertEqual(self.read(self.without_reasons(words), name), (None, "error"))

    def test_financials_columns_must_name_periods(self):
        html = self.changed("<strong>FY25 (Actual)</strong>", "<strong>Covenant</strong>")
        self.assertEqual(self.read(html, "key_figures"), (None, "error"))
        for period in ("31-03-2025", "Mar-25", "March 31, 2025", "H1FY26"):
            with self.subTest(period=period):
                html = self.changed("FY25 (Actual)", period)
                self.assertEqual(self.read(html, "key_figures")[1], "ok")

if __name__ == "__main__":
    unittest.main()
