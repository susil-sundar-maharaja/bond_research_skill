"""One issue size (ticket 22 Part C): when the Bond fact issue_size is not given and the Stated
purpose gives this issue's size on a website Bond facts may come from, the Bond fact takes that
value, source, date and quote, so section 7 shows the size section 8 states. A Bond fact the agent
gave always wins. Synthetic test data except the Yeemak wording (read 2026-12-26), no network."""

import contextlib
import copy
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import bundle  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

TODAY = datetime.date(2026, 12, 17)
COMPANY = "INE081A08314"
YEEMAK_URL = ("https://www.bseindia.com/corporates/download/380584/"
              "PPDIDisclosureDocuments_20261202165955.zip")
YEEMAK_QUOTE = ("for an amount aggregating up to INR 400,00,00,000/- (Indian Rupees Four Hundred "
                "Crores Only)")
SIZE = {"value": "INR 400,00,00,000", "quote": YEEMAK_QUOTE}


def facts():
    with open(os.path.join(TESTS, "fixtures", "purpose", COMPANY + ".json")) as f:
        found = json.load(f)
    # The Bond fact is not given: only the Stated purpose states the size.
    del found["fields"]["issue_size"]
    return found


def run_with(found):
    """(exit code, stderr, the bundle or None)."""
    with tempfile.TemporaryDirectory() as tmp:
        out, req = os.path.join(tmp, "bundle.json"), os.path.join(tmp, "requirements.txt")
        path = os.path.join(tmp, "found.json")
        open(req, "w").close()
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(tmp, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([found["isin"], "--out", out, "--found", path,
                             "--report-dir", os.path.join(tmp, "reports")],
                            requirements_path=req, fetcher=fetcher, today=TODAY)
        data = None
        if code == 0:
            with open(out) as f:
                data = json.load(f)
        return code, err.getvalue(), data


def purpose_of(found):
    return found["issue_purpose"]["this_issue"]


class FallbackTest(unittest.TestCase):
    def test_the_purposes_size_becomes_the_bond_fact_with_its_source_date_and_quote(self):
        found = facts()
        this = purpose_of(found)
        this.update(source_url=YEEMAK_URL, issue_date="2026-11-30", issue_size=dict(SIZE))
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"],
                         {"value": "INR 400,00,00,000", "source_url": YEEMAK_URL,
                          "fetched_at": this["fetched_at"], "status": "agent_found",
                          "quote": YEEMAK_QUOTE})
        sections.validate(data)

    def test_section_7_shows_the_size_section_8_states(self):
        code, err, data = run_with(facts())
        self.assertEqual(code, 0, err)
        text = report.render(data)
        seven = text[text.index("### 7. Bond snapshot"):text.index("### 8.")]
        eight = text[text.index("### 8."):text.index("## 9.")]
        size = purpose_of(facts())["issue_size"]
        line = next(one for one in seven.splitlines() if one.startswith("- **Issue size:**"))
        self.assertIn(size["value"], line)
        self.assertIn('"{}"'.format(size["quote"]), line)
        self.assertIn("<{}> (fetched 2026-12-15)".format(purpose_of(facts())["source_url"]), line)
        self.assertIn("Agent-found", line)
        self.assertIn("Issue size: {}.".format(size["value"]), eight)
        self.assertNotIn("Issue size:** Not", seven)

    def test_the_size_counts_as_a_stated_bond_fact_in_data_coverage(self):
        _, _, without = run_with(dict(facts(), issue_purpose={
            "this_issue": {"status": "not_checked"}}))
        _, _, with_size = run_with(facts())
        stated = lambda data: next(one for one in data["data_coverage"]["sections"]
                                   if one["id"] == "bond_facts")["reason"]
        self.assertNotEqual(stated(without), stated(with_size))


class WinsTest(unittest.TestCase):
    def given(self, field):
        found = facts()
        found["fields"]["issue_size"] = field
        return run_with(found)

    def test_a_bond_fact_the_agent_gave_always_wins(self):
        nsdl = {"value": "Rs 900 Cr", "source_url": "https://www.indiabondinfo.nsdl.com/x",
                "fetched_at": "2026-12-15", "status": "agent_found",
                "quote": "SYNTHETIC: Rs 900 Cr"}
        code, err, data = self.given(nsdl)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"], nsdl)

    def test_a_not_found_bond_fact_gives_way_to_the_size_the_purpose_states(self):
        nsdl = {"value": None, "source_url": "https://www.indiabondinfo.nsdl.com/x",
                "fetched_at": "2026-12-15", "status": "not_found"}
        code, err, data = self.given(nsdl)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"]["status"], "agent_found")
        self.assertEqual(data["fields"]["issue_size"]["value"],
                         purpose_of(facts())["issue_size"]["value"])
        sections.validate(data)

    def test_a_not_found_bond_fact_stays_when_the_purpose_has_no_size(self):
        found = facts()
        found["fields"]["issue_size"] = {"value": None, "status": "not_found",
                                         "source_url": "https://www.indiabondinfo.nsdl.com/x",
                                         "fetched_at": "2026-12-15"}
        del purpose_of(found)["issue_size"]
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"]["status"], "not_found")

    def test_a_faulty_bond_fact_is_told_once_and_the_purpose_does_not_replace_it(self):
        bad = {"value": "Rs 900 Cr", "source_url": "https://www.example.com/x",
               "fetched_at": "2026-12-15", "status": "agent_found", "quote": "SYNTHETIC: x"}
        code, err, data = self.given(bad)
        self.assertEqual(code, 1)
        self.assertEqual(err.count("issue_size"), 1, err)


class NotUsedTest(unittest.TestCase):
    def test_no_stated_purpose_leaves_the_fact_not_checked(self):
        found = facts()
        found["issue_purpose"] = {"this_issue": {"status": "not_checked"}}
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"]["status"], "not_checked")

    def test_a_purpose_with_no_size_leaves_the_fact_not_checked(self):
        found = facts()
        del purpose_of(found)["issue_size"]
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["fields"]["issue_size"]["status"], "not_checked")

    def test_a_purpose_on_a_website_bond_facts_may_not_come_from_is_not_used(self):
        found = facts()
        purpose_of(found)["source_url"] = "https://www.sebi.gov.in/filings/offer-document.html"
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)  # SEBI is a site the Stated purpose may be read on
        self.assertEqual(data["fields"]["issue_size"]["status"], "not_checked")
        self.assertEqual(data["issue_purpose"]["stated"]["issue_size"]["value"],
                         purpose_of(facts())["issue_size"]["value"])

    def test_a_faulty_size_in_the_purpose_is_told_once_and_never_crashes(self):
        found = facts()
        purpose_of(found)["issue_size"] = {"value": "a large sum", "quote": YEEMAK_QUOTE}
        code, err, _ = run_with(found)
        self.assertEqual(code, 1)
        self.assertEqual(err.count("issue_size"), 1, err)

    def test_a_purpose_that_does_not_apply_gives_no_size(self):
        from analyze import purpose
        section = {"applies": False, "stated": {"state": "not_checked", "source_url": None,
                                                 "issue_size": None}}
        self.assertIsNone(purpose.size_fact(section))


class ElsewhereTest(unittest.TestCase):
    """A purpose read on a website Bond facts may not come from: section 8 states the size, and
    section 7 and the checklist say so instead of "no search recorded" (review W3)."""

    def build(self):
        found = facts()
        purpose_of(found)["source_url"] = "https://www.sebi.gov.in/filings/offer-document.html"
        code, err, data = run_with(found)
        self.assertEqual(code, 0, err)
        return report.render(data)

    def test_section_7_points_to_section_8_and_names_the_website(self):
        text = self.build()
        seven = text[text.index("### 7. Bond snapshot"):text.index("### 8.")]
        line = next(one for one in seven.splitlines() if one.startswith("- **Issue size:**"))
        self.assertNotIn("no search recorded", line)
        for words in ("section 8", "sebi.gov.in", "not taken as a Bond fact"):
            self.assertIn(words, line)

    def test_the_checklist_and_the_not_checked_list_say_the_same(self):
        text = self.build()
        for one in text.splitlines():
            if "Issue size" in one and ("Check the" in one or one.startswith("- Not checked")):
                self.assertNotIn("no search recorded", one)
        checklist = [one for one in text.splitlines() if "Issue size" in one
                     and one.lstrip("- 0123456789.").startswith("Check")]
        self.assertTrue(checklist, text[-3000:])
        self.assertIn("section 8", checklist[0])


class TieTest(unittest.TestCase):
    """The bundle contract ties Part C (review W4)."""

    def data(self):
        code, err, data = run_with(facts())
        self.assertEqual(code, 0, err)
        sections.validate(data)
        return data

    def refused(self, edit):
        data = self.data()
        edit(data)
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        self.assertIn("issue_size", str(ctx.exception))

    def test_an_issue_size_that_is_not_stated_while_the_purpose_states_it_is_refused(self):
        blank = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}
        self.refused(lambda d: d["fields"].update(issue_size=blank))
        self.refused(lambda d: d["fields"].update(issue_size={
            "value": None, "source_url": "https://www.nseindia.com/x", "fetched_at": "2026-12-15",
            "status": "not_found"}))

    def test_the_purposes_source_and_quote_with_another_value_is_refused(self):
        self.refused(lambda d: d["fields"]["issue_size"].update(value="INR 999"))

    def test_another_source_with_its_own_value_is_a_given_fact_and_kept(self):
        data = self.data()
        data["fields"]["issue_size"] = {
            "value": "Rs 900 Cr", "source_url": "https://www.indiabondinfo.nsdl.com/x",
            "fetched_at": "2026-12-15", "status": "agent_found", "quote": "SYNTHETIC: Rs 900 Cr"}
        sections.validate(data)


class ContractTest(unittest.TestCase):
    def test_the_size_fact_is_made_only_from_a_found_purpose_on_a_bond_fact_website(self):
        from analyze import purpose
        stated = {"state": "found", "source_url": YEEMAK_URL, "fetched_at": "2026-12-15",
                  "issue_size": dict(SIZE)}
        section = {"applies": True, "stated": stated}
        made = purpose.size_fact(section)
        self.assertEqual(made["status"], "agent_found")
        bundle.validate_field("issue_size", made)
        for edit in ({"state": "not_found"}, {"issue_size": None},
                     {"source_url": "https://www.sebi.gov.in/x.html"}):
            with self.subTest(edit):
                self.assertIsNone(purpose.size_fact(
                    {"applies": True, "stated": dict(stated, **edit)}))
        self.assertIsNone(purpose.size_fact(dict(section, applies=False)))


if __name__ == "__main__":
    unittest.main()
