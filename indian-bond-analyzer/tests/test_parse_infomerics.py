"""Read a Rating, and the agency's reasons, from an Infomerics press release PDF."""

import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
from parse import infomerics  # noqa: E402
from tests.fakepdf import pdf  # noqa: E402
from tests import infomerics_pdfs

ISIN = "INE180C07072"
URL = "https://infomerics.com/admin/uploads/rev-pr-capri-global-capital-28feb2025.pdf"
FETCHED = "2026-12-16T10:00:00+00:00"


CAPRI = infomerics_pdfs.read("capri_global_2025-05-09.pdf")
TRUST = infomerics_pdfs.read("trust_investment_2025-09-24.pdf")


class ParseCase(unittest.TestCase):
    def parse(self, data, isin=ISIN, url=URL):
        fields = infomerics.parse_press_release(data, isin, url, FETCHED)
        for name, field in fields.items():
            bundle.validate_field(name, field)
        return fields


@infomerics_pdfs.needed
class RealPressReleaseTest(ParseCase):
    def test_the_rating_of_an_isin_split_across_lines_in_annexure_1_is_read(self):
        fields = self.parse(CAPRI)
        expected = {"rating": "IVR AA", "as_published": "IVR AA/ Positive",
                    "outlook": "Positive", "instrument": "Non-Convertible Debentures (NCD)",
                    # A revised release: the date of the original rating action.
                    "rating_date": "2025-02-28", "rationale_url": URL}
        for name, value in expected.items():
            with self.subTest(name=name):
                self.assertEqual((fields[name]["value"], fields[name]["status"]), (value, "ok"))
                self.assertEqual(fields[name]["source_url"], URL)
                self.assertEqual(fields[name]["fetched_at"], FETCHED)
        self.assertEqual(fields["watch"]["status"], "not_found")


    def test_the_row_of_a_second_press_release_is_read_across_its_page_break(self):
        for isin in ("INE723X07141", "INE723X07216", "INE723X07257"):
            with self.subTest(isin=isin):
                fields = self.parse(TRUST, isin)
                self.assertEqual(fields["rating"]["value"], "IVR AA")
                self.assertEqual(fields["as_published"]["value"], "IVR AA / Stable")
                self.assertEqual(fields["outlook"]["value"], "Stable")
                self.assertEqual(fields["rating_date"]["value"], "2025-09-24")
                self.assertEqual(fields["instrument"]["value"],
                                 "Non-Convertible Debentures (NCD)")

    def test_an_isin_that_is_not_in_annexure_1_is_not_found_everywhere(self):
        fields = self.parse(CAPRI, "INE723X07141")
        for name, field in fields.items():
            self.assertEqual((field["status"], field["source_url"]), ("not_found", URL), name)

    def test_the_company_is_the_name_above_the_date_without_its_short_form(self):
        self.assertEqual(infomerics.page_company(CAPRI), "Capri Global Capital Limited")
        self.assertEqual(infomerics.page_company(TRUST),
                         "Trust Investment Advisors Private Limited")


HEAD = [[("SYNTHETIC Example Finance Limited (SEFL)", True)], "Press Release", "March 05, 2026", ""]
ROW = ["Non-Convertible", "Debentures (NCD)", "INE180C070", "72",
       "9-Aug-2019 10.23% 9-Aug-2029 Listed 150.00 {}"]


def release(cell="IVR A/ Stable", head=HEAD, extra=(), row=None, end=True):
    """A SYNTHETIC press release with one annexure row."""
    lines = list(head) + list(extra)
    lines += ["Annexure 1: Details of Facilities",
              "Name of Facility ISIN Date of Issuance Size Rating Assigned/ Outlook"]
    lines += row or [part.format(cell) for part in ROW]
    if end:
        lines += ["Annexure 2: Facility wise lender details", "ISIN INE180C07072 IVR D"]
    return pdf(lines)


class SyntheticLayoutTest(ParseCase):
    def assertAllError(self, data, isin=ISIN):
        fields = self.parse(data, isin)
        for name, field in fields.items():
            self.assertEqual((field["status"], field["source_url"]), ("error", URL), name)

    def test_the_synthetic_release_itself_is_read(self):
        fields = self.parse(release())
        self.assertEqual(fields["rating"]["value"], "IVR A")
        self.assertEqual(fields["as_published"]["value"], "IVR A/ Stable")
        self.assertEqual(fields["rating_date"]["value"], "2026-03-05")

    def test_credit_watch_wording_is_the_watch(self):
        for cell, watch in (("IVR AA/ CWDI", "CWDI"), ("IVR A1+/CWNI", "CWNI"),
                            ("IVR A/ Stable CWPI", "CWPI"),
                            ("IVR BB (CE)/ Credit Watch with Developing Implications",
                             "Credit Watch with Developing Implications")):
            with self.subTest(cell=cell):
                fields = self.parse(release(cell))
                self.assertEqual((fields["watch"]["value"], fields["watch"]["status"]),
                                 (watch, "ok"))

    def test_a_cell_that_is_not_a_current_recognised_rating_is_an_error(self):
        for cell in ("Withdrawn", "Suspended", "IVR AA/ Stable Withdrawn",
                     "IVR AA/ Stable (Suspended)", "IVR AA; Issuer Not Cooperating",
                     "IVR BB/ Stable ISSUER NOT COOPERATING*", "IVR E/ Stable", "IVR XYZ", "-", "",
                     "IVR AA/ Rating Watch Developing"):
            with self.subTest(cell=cell):
                self.assertAllError(release(cell))

    def test_the_rating_of_the_next_row_is_never_taken_for_an_empty_cell(self):
        rows = [part.format("-") for part in ROW]
        rows += ["Proposed NCD - - - - 150.00 IVR AA/ Stable"]
        self.assertAllError(release(row=rows))

    def test_the_cell_text_of_a_withdrawn_row_is_available_for_a_note(self):
        self.assertIn("Withdrawn", infomerics.rating_cell(release("Withdrawn"), ISIN))
        self.assertIsNone(infomerics.rating_cell(release(), "INE000000005"))
        self.assertIsNone(infomerics.rating_cell(b"junk", ISIN))

    def test_two_rows_of_the_isin_with_different_ratings_are_an_error(self):
        rows = [part.format("IVR AA/ Stable") for part in ROW]
        rows += [part.format("IVR D") for part in ROW]
        self.assertAllError(release(row=rows))

    def test_an_unrecognised_layout_is_an_error_not_not_found(self):
        cases = {"no date": release(head=HEAD[:2]),
                 "impossible date": release(head=HEAD[:2] + ["February 30, 2026"]),
                 "no annexure": pdf(HEAD + ["IVR AA/ Stable INE180C07072"]),
                 "annexure does not end": release(end=False),
                 "revised with no original date": release(
                     head=[HEAD[0], "Revised Press Release", "March 05, 2026"])}
        for why, data in cases.items():
            with self.subTest(why=why):
                self.assertAllError(data, "INE000000005")

    def test_bad_bytes_are_an_error_never_a_crash(self):
        for data in (b"", b"not a pdf", b"%PDF-1.4\n junk", CAPRI[:4000], "text", None):
            with self.subTest(data=str(data)[:20]):
                self.assertAllError(data)
                self.assertIsNone(infomerics.page_company(data))

def bold(text):
    return [(text, True)]


def drivers(strengths, weaknesses):
    """SYNTHETIC rationale lines holding the given lines under the two section headings."""
    return ([bold("Key Rating Strengths"), ""] + strengths
            + ["", bold("Key Rating Weaknesses"), ""] + weaknesses
            + ["", bold("Analytical Approach: Consolidated")])


class ReasonHeadingTest(ParseCase):
    def assertReasons(self, fields, name, value):
        self.assertEqual((fields[name]["value"], fields[name]["status"],
                          fields[name]["source_url"]), (value, "ok", URL), name)

    @infomerics_pdfs.needed
    def test_the_bold_sub_headings_of_a_real_release_are_the_strengths_and_weaknesses(self):
        fields = self.parse(CAPRI)
        self.assertReasons(fields, "strengths", [
            "Sustained growth in AUM and earnings profile", "Healthy capitalization",
            "Average asset quality", "Broad network coupled with strong risk management systems",
            "Diversified product profile",
            "Experienced Board of Directors and Management Team"])
        self.assertReasons(fields, "weaknesses", ["Geographical concentration of operations"])

    @infomerics_pdfs.needed
    def test_bulleted_headings_lose_the_bullet_and_the_trailing_colon(self):
        fields = self.parse(TRUST, "INE723X07141")
        self.assertReasons(fields, "strengths", [
            "Strong earnings profile", "Diversified revenue streams",
            "Established relationships with strong institutional clients and investors",
            "Experienced Promoters"])
        self.assertReasons(fields, "weaknesses", [
            "Moderate capital structure despite strong net worth",
            "Interest rate risk and volatility in demand in the debt capital market",
            "Competition"])

    def test_a_wrapped_heading_is_one_heading_and_bold_words_in_a_paragraph_are_none(self):
        lines = drivers([bold("SYNTHETIC very long strength that"), bold("wraps onto a line:"),
                         [("The text has ", False), ("bold words", True), (" inside.", False)]],
                        [bold("SYNTHETIC weakness"), "Text."])
        fields = self.parse(release(extra=lines))
        self.assertReasons(fields, "strengths", ["SYNTHETIC very long strength that wraps onto a "
                                                 "line"])
        self.assertReasons(fields, "weaknesses", ["SYNTHETIC weakness"])

    def test_a_section_the_release_does_not_have_is_not_found(self):
        fields = self.parse(release())
        for name in ("strengths", "weaknesses"):
            self.assertEqual((fields[name]["status"], fields[name]["source_url"]),
                             ("not_found", URL), name)

    def test_headings_that_cannot_be_read_reliably_are_an_error_not_garbage(self):
        good = [bold("SYNTHETIC fine"), "Text."]
        cases = {
            "no bold heading at all": ["Text with no heading."],
            "heading run into its paragraph": good + [
                [("\u2022 ", False), ("Liquidity: ", True), ("adequate for now.", False)]],
            "a bold paragraph": [bold("SYNTHETIC " + "word " * 25), bold("word " * 25), "Text."],
            "a heading split by a page number": [bold("continues from before"), "Text."],
        }
        for why, lines in cases.items():
            with self.subTest(why=why):
                fields = self.parse(release(extra=drivers(lines, good)))
                self.assertEqual((fields["strengths"]["value"], fields["strengths"]["status"]),
                                 (None, "error"))
                self.assertEqual(fields["weaknesses"]["value"], ["SYNTHETIC fine"])
                self.assertEqual(fields["rating"]["status"], "ok")

def table(*rows, **head):
    """SYNTHETIC financials table lines."""
    return [head.get("title", "Financials (Consolidated)*: SEFL"), "Rs in Crores",
            "For the year ended/As on* 31-03-2023 31-03-2024",
            head.get("audit", " (Audited) (Audited)")] + list(rows) + [
                "*Classification as per Infomerics' standards", "Other words 1 2"]


class KeyFiguresTest(ParseCase):
    def figures(self, lines):
        field = self.parse(release(extra=lines))["key_figures"]
        return field["value"], field["status"]

    @infomerics_pdfs.needed
    def test_the_first_table_of_a_real_release_as_published(self):
        field = self.parse(CAPRI)["key_figures"]
        self.assertEqual((field["status"], field["source_url"]), ("ok", URL))
        self.assertEqual(field["value"], [
            "Financials (Consolidated), Rs in Crores, as on 31-03-2023 | 31-03-2024",
            "Total Income | 1,465.00 | 2,314.20",
            "PAT | 204.65 | 279.41",
            "Assets Under Management | 10,319.97 | 15,652.94",
            "Tangible Networth | 3,543.69 | 3,788.98",
            "Total debt | 7,518.85 | 10,406.91",
            "Overall Gearing (Times) | 2.11 | 2.71",
            "Interest coverage (times) | 1.50 | 1.44",
            "ROTA (%) | 2.29 | 2.21",
            "NIM (%) | 8.08 | 8.62",
            "PAT Margin (%) | 13.97 | 12.07"])

    @infomerics_pdfs.needed
    def test_footnote_marks_are_kept_on_the_figures(self):
        value = self.parse(TRUST, "INE723X07141")["key_figures"]["value"]
        self.assertIn("Book Tangible Net Worth | 983.45# | 1040.61", value)
        self.assertEqual(value[-1], "Interest Coverage (x) | 2.01 | 1.45")

    def test_columns_that_are_not_all_audited_say_so(self):
        value, status = self.figures(table("PAT (1.50) -", audit="Audited Unaudited"))
        self.assertEqual((value, status), ([
            "Financials (Consolidated), Rs in Crores, as on 31-03-2023 | 31-03-2024, "
            "Audited Unaudited", "PAT | (1.50) | -"], "ok"))

    def test_no_financials_table_is_not_found(self):
        self.assertEqual(self.figures([]), (None, "not_found"))

    def test_a_table_that_cannot_be_read_reliably_is_an_error(self):
        cases = {"a row with a figure missing": table("PAT 1.00 2.00", "Total debt 5.00"),
                 "a row with a figure too many": table("PAT 1.00 2.00 3.00"),
                 "no rows": table(),
                 "no unit": [line for line in table("PAT 1 2") if line != "Rs in Crores"],
                 "no dates": [line for line in table("PAT 1 2") if "31-03" not in line]}
        for why, lines in cases.items():
            with self.subTest(why=why):
                self.assertEqual(self.figures(lines), (None, "error"))

class FollowingTheCellTest(ParseCase):
    """What may follow a Rating cell is a whitelist: anything else is an error."""

    def assertAllError(self, data):
        for name, field in self.parse(data).items():
            self.assertEqual(field["status"], "error", name)

    def test_words_after_the_cell_that_are_not_the_next_row_are_an_error(self):
        for cell in ("IVR BB/ Stable Issuer Non-Cooperating",
                     "IVR BB/ Stable Issuer Non Cooperating",
                     "IVR BB/ Stable - ISSUER NON-COOPERATING",
                     "IVR AA/ Stable Facility Withdrawn",
                     "IVR AA/ Stable Bonds since withdrawn",
                     "IVR AA/ Stable Term Loan withdrawn",
                     "IVR AA/ Stable Reassigned from IVR AA",
                     "IVR AA/ Stable (IVR Double A, withdrawn)",
                     "IVR A-/ Stable#", "IVR A-/ Stable^", "IVR A-/ Stable$", "IVR A-/ Stable@",
                     "IVR A-/ Stable*"):
            with self.subTest(cell=cell):
                self.assertAllError(release(cell))

    def test_an_outlook_written_another_way_is_an_error_not_a_missing_outlook(self):
        for cell in ("IVR AA with Negative Outlook", "IVR AA Negative"):
            with self.subTest(cell=cell):
                self.assertAllError(release(cell))

    def test_rating_watch_wording_is_the_watch(self):
        for direction in ("Developing", "Negative", "Positive"):
            words = "Rating Watch with {} Implications".format(direction)
            with self.subTest(words=words):
                fields = self.parse(release("IVR A-/ " + words))
                self.assertEqual(fields["watch"]["value"], words)

    def test_the_symbol_spelt_out_and_a_next_row_are_accepted(self):
        rows = [part.format("IVR AA/ Positive (IVR Double A with Positive outlook)")
                for part in ROW]
        rows += ["Commercial Paper Issue - - - - - - Withdrawn"]
        self.assertEqual(self.parse(release(row=rows))["rating"]["value"], "IVR AA")

class OwnCellTest(ParseCase):
    @infomerics_pdfs.needed
    def test_a_blank_own_cell_never_takes_the_rating_of_a_later_row(self):
        for nxt in ("Overdraft - - - - 10.00 IVR D", "Letter of Credit - - - - 10.00 IVR D",
                    "Loan - - - - 10.00 IVR AAA/ Stable", "Guarantee 10.00 IVR A/ Stable"):
            for blank in ("-", ""):
                with self.subTest(next_row=nxt, blank=blank):
                    rows = [part.format(blank) for part in ROW] + [nxt]
                    fields = self.parse(release(row=rows))
                    self.assertEqual((fields["rating"]["value"], fields["rating"]["status"]),
                                     (None, "error"))

EMBASSY = infomerics_pdfs.read("embassy_developments_2025-09-09.pdf")


class HeaderTest(ParseCase):
    def header(self, *lines):
        return release(head=[HEAD[0]] + list(lines))

    def date_of(self, data):
        field = self.parse(data)["rating_date"]
        return field["value"], field["status"]

    def test_a_day_first_header_date_is_read_and_a_later_body_date_is_not(self):
        data = self.header("Press Release", "05 March 2026", "Capital figures as on",
                           "March 31, 2025")
        self.assertEqual(self.date_of(data), ("2026-03-05", "ok"))
        self.assertEqual(infomerics.page_company(data), "SYNTHETIC Example Finance Limited")

    def test_a_header_date_that_is_not_read_is_an_error_never_a_body_date(self):
        for written in ("05.03.2026", "2026-03-05", "5th March 2026", ""):
            with self.subTest(written=written):
                data = self.header("Press Release", written, "Capital figures as on",
                                   "March 31, 2025")
                self.assertEqual(self.date_of(data), (None, "error"))

    def test_a_revised_title_below_the_date_still_means_the_original_date(self):
        data = self.header("March 05, 2026", "Revised Press Release",
                           "with reference to the press release dated 1 February 2026")
        self.assertEqual(self.date_of(data), ("2026-02-01", "ok"))

    @infomerics_pdfs.needed
    def test_a_former_name_line_is_not_the_company(self):
        self.assertEqual(infomerics.page_company(EMBASSY), "Embassy Developments Limited")

RATING_NAMES = ("rating", "as_published", "outlook", "watch", "rating_date", "instrument",
                "rationale_url")


class EndedInstrumentTest(ParseCase):
    """A release may rate an instrument its own footnote says has been repaid."""

    def assertNotStated(self, fields):
        for name in RATING_NAMES:
            self.assertEqual((fields[name]["value"], fields[name]["status"]), (None, "error"),
                             name)

    def footnoted(self, *note):
        return release(extra=["NCDs 150.00#"] + list(note) + ["", "Detailed Rationale"])

    @infomerics_pdfs.needed
    def test_the_repaid_ncds_of_a_real_release_are_not_a_current_rating(self):
        fields = self.parse(EMBASSY, "INE069I07454")
        self.assertNotStated(fields)
        self.assertTrue(infomerics.reports_ended(EMBASSY, "INE069I07454"))
        # The row itself is read: the term sheet under the table is not a second row.
        self.assertEqual(infomerics.rating_cell(EMBASSY, "INE069I07454"), "IVR A-/ Stable")

    def test_a_term_sheet_under_the_table_that_repeats_the_isin_is_not_a_row(self):
        rows = [part.format("IVR A/ Stable") for part in ROW]
        rows += ["Synopsis of Term Sheet", "ISIN Number INE180C07072", "IVR D"]
        self.assertEqual(self.parse(release(row=rows))["rating"]["value"], "IVR A")

    def test_a_footnote_on_this_size_or_isin_or_with_no_amount_is_an_error(self):
        for note in ("#The NCDs of Rs. 150 crore were repaid on 4th March 2026.",
                     "* The rating of the NCDs of INR 150.00 crores is being withdrawn.",
                     "^ISIN INE180C07072 has been redeemed.",
                     "$These debentures have been fully repaid."):
            with self.subTest(note=note):
                data = self.footnoted(note)
                self.assertNotStated(self.parse(data))
                self.assertTrue(infomerics.reports_ended(data, ISIN))

    def test_a_footnote_about_another_amount_or_another_matter_changes_nothing(self):
        for note in ("*The rating of commercial paper of Rs 350.00 crore is being withdrawn.",
                     "*For the above issuance the company keeps Rs. 150 crore of bank lines."):
            with self.subTest(note=note):
                data = self.footnoted(note)
                self.assertEqual(self.parse(data)["rating"]["value"], "IVR A")
                self.assertFalse(infomerics.reports_ended(data, ISIN))

    def test_a_footnote_mark_on_the_size_is_an_error(self):
        for mark in "#^$@*":
            with self.subTest(mark=mark):
                rows = ROW[:-1] + ["Listed 150.00" + mark + " IVR A/ Stable"]
                self.assertNotStated(self.parse(release(row=rows)))

class KeyFigureLabelTest(ParseCase):
    def figures(self, *rows):
        field = self.parse(release(extra=table(*rows)))["key_figures"]
        return field["value"][1:] if field["value"] else None, field["status"]

    def test_a_label_wrapped_over_two_lines_is_joined(self):
        for first, second, name in (
                ("Total Debt /", "Tangible Net Worth", "Total Debt / Tangible Net Worth"),
                ("Overall Gearing (based on", "Adjusted Net Worth)",
                 "Overall Gearing (based on Adjusted Net Worth)")):
            with self.subTest(name=name):
                self.assertEqual(self.figures(first, second + " 2.11 2.71"),
                                 ([name + " | 2.11 | 2.71"], "ok"))

    def test_a_known_sub_heading_is_left_out(self):
        for heading in ("Ratio’s", "Ratios", "Key Ratios:", "Profitability"):
            with self.subTest(heading=heading):
                self.assertEqual(self.figures(heading, "PAT 1.00 2.00"),
                                 (["PAT | 1.00 | 2.00"], "ok"))

    def test_a_row_that_could_be_mislabelled_is_an_error(self):
        cases = {"label ends in a number, one figure": ("CRAR Tier 1 15.20",),
                 "label ends in a number": ("Gross Stage 3 2.10",),
                 "unknown line above a row": ("Adjusted", "Assets 1.00 2.00"),
                 "unbalanced bracket": ("Adjusted Net Worth) 2.66 2.89",),
                 "rest of the label below": ("Total Debt / 2.11 2.71", "Tangible Net Worth"),
                 "unit in brackets": ("PAT 1.00 2.00", "(Rs. crore) 3.00 4.00"),
                 "trailing part of a label": ("Gearing 2.11 2.71", "(Times)")}
        for why, rows in cases.items():
            with self.subTest(why=why):
                self.assertEqual(self.figures(*rows), (None, "error"))

class WhichTableTest(ParseCase):
    @infomerics_pdfs.needed
    def test_a_unit_on_the_title_line_and_a_not_comparable_note_of_a_real_release(self):
        # The release's reasons are still read though its repaid instrument has no Rating.
        value = self.parse(EMBASSY, "INE069I07454")["key_figures"]["value"]
        self.assertEqual(value[:4], [
            "Financials (Consolidated), Rs. crore, as on 31-03-2024 | 31-03-2025, the release "
            "says the columns are not comparable", "Total Operating Income | 1,188.11 | 2,179.93",
            "EBITDA | 37.53 | 300.95", "PAT | -517.40 | 193.64"])
        self.assertEqual(value[-1], "Interest Coverage (x) | 0.07 | 0.65")
        rows = [part.format("IVR A/ Stable") for part in ROW]
        lines = ["Financials (Consolidated):     (Rs. crore)",
                 "For the year ended/ As on* 31-03-2024 31-03-2025", " Audited Audited",
                 "PAT -517.40 193.64", "* Classification as per Infomerics' standards.",
                 "Note: The previous year results are not comparable with the current period.",
                 "Status of non-cooperation: Nil"]
        value = self.parse(release(extra=lines, row=rows))["key_figures"]["value"]
        self.assertEqual(value, [
            "Financials (Consolidated), Rs. crore, as on 31-03-2024 | 31-03-2025, the release "
            "says the columns are not comparable", "PAT | -517.40 | 193.64"])

    @infomerics_pdfs.needed
    def test_the_consolidated_table_is_used_when_the_approach_is_consolidated(self):
        value = self.parse(TRUST, "INE723X07141")["key_figures"]["value"]
        self.assertEqual(value[0], "Financials (Consolidated), Rs. crore, as on 31-03-2023 | "
                                   "31-03-2024")
        self.assertIn("PAT | 168.00# | 70.54", value)
        self.assertIn("Overall Gearing Ratio (x) (based on adjusted tangible net worth) | 3.31 "
                      "| 2.90", value)

    def test_the_first_table_is_used_for_any_other_approach(self):
        lines = [bold("Analytical Approach: Standalone")]
        lines += table("PAT 1.00 2.00", title="Financials (Standalone)")
        lines += table("PAT 3.00 4.00")
        value = self.parse(release(extra=lines))["key_figures"]["value"]
        self.assertIn("PAT | 1.00 | 2.00", value)

class SizeLimitTest(ParseCase):
    def status_and_count(self, lines, name):
        field = self.parse(release(extra=lines))[name]
        return field["status"], len(field["value"] or [])

    def headings(self, count, length=10):
        return drivers([line for i in range(count) for line in
                        (bold("H" * length + str(i)), "Text.")], [bold("W")])

    def test_up_to_15_headings_of_up_to_200_characters(self):
        self.assertEqual(self.status_and_count(self.headings(15), "strengths"), ("ok", 15))
        self.assertEqual(self.status_and_count(self.headings(16), "strengths"), ("error", 0))
        self.assertEqual(self.status_and_count(self.headings(1, 200), "strengths"), ("error", 0))

    def test_up_to_30_key_figure_items(self):
        rows = ["Row{} 1.00 2.00".format("x" * i) for i in range(30)]
        self.assertEqual(self.status_and_count(table(*rows[:29]), "key_figures"), ("ok", 30))
        self.assertEqual(self.status_and_count(table(*rows), "key_figures"), ("error", 0))

class NoFallThroughDateTest(ParseCase):
    def test_a_header_date_in_an_unread_form_never_gives_a_later_body_date(self):
        for written in ("May 9th, 2025", "09-May-2025", "May 09 2025", ""):
            with self.subTest(written=written):
                head = [HEAD[0], "Press Release", written,
                        "The company has a term loan from HDFC Bank", "March 31, 2025"]
                data = release(head=head)
                field = self.parse(data)["rating_date"]
                self.assertEqual((field["value"], field["status"]), (None, "error"))
                self.assertIsNone(infomerics.page_company(data))

class RepaidNoteFormsTest(ParseCase):
    def noted(self, *note):
        return release(extra=["NCDs 150.00#"] + list(note) + ["", "Detailed Rationale"])

    def test_a_repayment_note_in_any_of_these_forms_is_not_a_current_rating(self):
        cases = (["#NCDs of Rs. 300 crore were repaid on 4 Sep 2025."],
                 ["#The above NCDs have been fully repaid.", "Total Rs. 500.00 Crore"],
                 ["Note: The NCDs of Rs. 150 crore have been fully repaid."],
                 ["1 The NCDs of Rs. 150 crore have been redeemed."],
                 ["(2) The NCDs have been redeemed."],
                 ["#150 crore NCDs repaid; limits of Rs. 20 crore remain."],
                 ["#Rs. 20 crore has been repaid."])
        for note in cases:
            with self.subTest(note=note):
                data = self.noted(*note)
                self.assertEqual(self.parse(data)["rating"]["status"], "error")
                self.assertTrue(infomerics.reports_ended(data, ISIN))

    def test_a_note_naming_another_instrument_type_changes_nothing(self):
        for note in ("Note: The Commercial Paper of Rs. 150 crore has been repaid.",
                     "#The term loan has been fully repaid."):
            with self.subTest(note=note):
                self.assertEqual(self.parse(self.noted(note))["rating"]["value"], "IVR A")

    def test_a_note_ends_at_the_total_line(self):
        data = self.noted("#For the NCDs the company keeps bank lines.",
                          "Total Rs. 500 crore, of which nothing is repaid")
        self.assertEqual(self.parse(data)["rating"]["value"], "IVR A")

    def test_non_cooperation_words_in_the_next_row_are_an_error(self):
        for cell in ("IVR AA/ Stable NCD 10.00 INC IVR D",
                     "IVR AA/ Stable Unsecured - INC* IVR BB",
                     "IVR BB/ Stable NCD 5 ISSUER NOT CO OPERATING IVR BB",
                     "IVR BB/ Stable NCD 5 Issuer non co-operating IVR BB"):
            with self.subTest(cell=cell):
                self.assertEqual(self.parse(release(cell))["rating"]["status"], "error")

class OrdinaryRowTest(ParseCase):
    def rows(self, *tail, coupon=None):
        rows = [part.format("IVR A/ Stable") for part in ROW]
        if coupon:
            rows = [row.replace("10.23%", coupon) for row in rows]
        return release(row=rows + list(tail))

    def test_coupons_written_in_words_are_column_values(self):
        for coupon in ("Zero Coupon", "N.A.", "NA", "Repo linked", "Repo Rate Linked"):
            with self.subTest(coupon=coupon):
                self.assertEqual(self.parse(self.rows(coupon=coupon))["rating"]["value"],
                                 "IVR A")

    def test_a_total_or_a_note_line_may_follow_the_last_row(self):
        for tail in (["Total 150.00"], ["Total Rs. 150.00 crore"],
                     ["Note: rated amount unchanged."],
                     ["Total 150.00", "Note: rated amount unchanged."]):
            with self.subTest(tail=tail):
                self.assertEqual(self.parse(self.rows(*tail))["rating"]["value"], "IVR A")

    def test_a_note_under_the_table_that_ends_the_rating_is_an_error(self):
        for tail in (["Note: the rating has been withdrawn."], ["Total 150.00 withdrawn"],
                     ["Note: Issuer not cooperating."], ["*Rated amount unchanged."],
                     ["Total 150.00 IVR D"]):
            with self.subTest(tail=tail):
                self.assertEqual(self.parse(self.rows(*tail))["rating"]["status"], "error")

class MoreRepaidFormsTest(ParseCase):
    noted = RepaidNoteFormsTest.noted

    def test_more_ways_of_saying_an_instrument_is_over(self):
        cases = (["(#) The NCDs are repaid."], ["** The NCD was fully pre-paid"],
                 ["#The NCDs have been paid in full."],
                 ["#The company has fully paid off the NCDs."],
                 ["The NCDs of Rs. 150 crore have been fully repaid."],
                 ["The NCDs of Rs. 150 crore have been", "fully redeemed."],
                 ["The debentures have matured."])
        for note in cases:
            with self.subTest(note=note):
                data = self.noted(*note)
                self.assertEqual(self.parse(data)["rating"]["status"], "error")
                self.assertTrue(infomerics.reports_ended(data, ISIN))

    def test_an_unmarked_line_about_another_instrument_changes_nothing(self):
        for line in ("The Commercial Paper has been repaid.", "The loan was repaid."):
            with self.subTest(line=line):
                self.assertEqual(self.parse(self.noted(line))["rating"]["value"], "IVR A")

    def test_these_words_in_a_line_under_the_table_are_an_error_too(self):
        for tail in ("Note: NCD has matured.", "Note: the NCDs were pre-paid.",
                     "Note: the NCDs were paid off."):
            with self.subTest(tail=tail):
                rows = [part.format("IVR A/ Stable") for part in ROW] + [tail]
                self.assertEqual(self.parse(release(row=rows))["rating"]["status"], "error")

if __name__ == "__main__":
    unittest.main()
