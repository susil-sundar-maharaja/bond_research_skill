"""One reading of each section's parts: what is stated, not found, could not be read or does not
apply, and which sources were used. The report (sources, the list of sources that could not be
read, the checklist, the "Not found. Checked:" lines) and Data coverage read the same parts, so
they agree. Every test goes through render, summary or risk.collect (tests/reportcases.py)."""

import copy
import re
import unittest

import tests.reportcases as cases  # noqa: E402  (also puts scripts/ on sys.path)
import report  # noqa: E402
import sections  # noqa: E402
from analyze import purpose, risk, signals  # noqa: E402
from tests.bundles import empty_sections  # noqa: E402

_CACHE = {}
NOT_CHECKED = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}
NEWS_ITEM = ("Check recent News about the Issuer yourself: the items found were not from a "
             "Credible outlet or were older than a year. See section 6.")


def bundle_of(name):
    if name not in _CACHE:
        _CACHE[name] = cases.build(name)
    return copy.deepcopy(_CACHE[name])


def section(text, number):
    heads = list(re.finditer(r"^#{2,3} (\d+)\. ", text, re.M))
    for at, head in enumerate(heads):
        if int(head.group(1)) == number:
            end = heads[at + 1].start() if at + 1 < len(heads) else len(text)
            return text[head.start():end]
    raise AssertionError("no section {}".format(number))


def checklist(text):
    tail = section(text, 9).split("### Before you buy, check these")[1]
    return [line[2:] for line in tail.splitlines() if line.startswith("- ")]


def unread_list(text):
    tail = section(text, 10).split("### Sources that could not be read")[1]
    return [line[2:].split(":")[0] for line in tail.split("### Disclaimer")[0].splitlines()
            if line.startswith("- ") and line != "- None."]


def bond_fact_items(items, words):
    """The labels named in the checklist item for Bond facts that could not be read or were not
    found."""
    for item in items:
        found = re.match(r"Check the Bond facts {} \(([^)]*)\)".format(words), item)
        if found:
            return found.group(1).split(", ")
    return []


def coverage_of(data, name):
    return next(one for one in data["data_coverage"]["sections"] if one["id"] == name)


class NewsAllDroppedTest(unittest.TestCase):
    """The agent gave News items, but none was from a Credible outlet within the last year."""

    def test_the_checklist_asks_to_check_news_and_coverage_counts_it_not_usable(self):
        data = bundle_of("no_news")
        self.assertEqual((data["news"]["state"], data["news"]["checked"]), ("not_found", None))
        text = report.render(data)
        self.assertIn(NEWS_ITEM, checklist(text))
        self.assertFalse(coverage_of(data, "news")["usable"])
        self.assertNotIn("News", unread_list(text))  # the items were read: none could be used

    def test_news_not_found_on_a_page_that_was_checked_needs_no_check_item(self):
        data = bundle_of("no_news")
        data["news"]["checked"] = {"source_url": "https://www.bseindia.com/x",
                                   "fetched_at": "2026-12-15"}
        text = report.render(data)
        self.assertFalse(any("News" in item for item in checklist(text)))
        self.assertIn("No reliable news found. Checked: <https://www.bseindia.com/x> (fetched "
                      "2026-12-15).", section(text, 6))

    def test_the_news_item_has_no_digit_outside_its_pointer(self):
        self.assertEqual(re.findall(r"\d", NEWS_ITEM.replace("See section 6.", "")), [])


class GovernmentCompanyFactsTest(unittest.TestCase):
    """issuer_business and issuer_ownership are never asked for a Government bond."""

    def test_coverage_does_not_count_the_company_only_facts(self):
        data = bundle_of("government")
        stated = sum(1 for name, f in data["fields"].items()
                     if f["status"] in ("ok", "agent_found")
                     and name not in ("issuer_business", "issuer_ownership"))
        self.assertEqual(coverage_of(data, "bond_facts")["reason"],
                         "{} of 7 Bond facts are stated.".format(stated))
        self.assertIn("Bond facts: usable. {} of 7 Bond facts are stated.".format(stated),
                      report.render(data))

    def test_risk_collect_counts_seven_bond_facts_for_a_government_issuer(self):
        fields = {name: {"value": "x", "source_url": "https://www.indiabondinfo.nsdl.com/x",
                         "fetched_at": "2026-12-16", "status": "agent_found", "quote": "q"}
                  for name in ("issuer_name", "coupon", "maturity", "security", "listing",
                               "issue_size")}
        fields["issuer_type"] = dict(fields["issuer_name"], value="Government")
        fields["issuer_business"] = dict(NOT_CHECKED)
        fields["issuer_ownership"] = dict(NOT_CHECKED)
        made = dict(empty_sections(), fields=fields)
        coverage, result = risk.collect(made, fields, sections.parts(made))
        self.assertEqual(coverage["sections"][0]["reason"], "7 of 7 Bond facts are stated.")
        self.assertEqual(result["band"], "Not applicable")

    def test_neither_the_unread_list_nor_the_checklist_names_them(self):
        text = report.render(bundle_of("government"))
        for words in ("Issuer business", "Issuer ownership"):
            self.assertNotIn(words, unread_list(text))
            self.assertFalse(any(words in item for item in checklist(text)), words)


class CompanyFactsAgreeTest(unittest.TestCase):
    """For a company Issuer, the checklist and the unread list name the same Bond facts."""

    def test_issuer_business_and_ownership_that_could_not_be_read_are_check_items(self):
        data = bundle_of("company")
        data["fields"]["issuer_ownership"] = dict(NOT_CHECKED)
        text = report.render(data)
        self.assertIn("Issuer ownership", unread_list(text))
        self.assertIn("Issuer ownership", bond_fact_items(checklist(text),
                                                          "that could not be read"))

    def test_issuer_business_that_was_not_found_is_a_check_item(self):
        data = bundle_of("company")
        data["fields"]["issuer_business"] = {
            "value": None, "source_url": "https://www.indiabondinfo.nsdl.com/x",
            "fetched_at": "2026-12-15", "status": "not_found"}
        text = report.render(data)
        self.assertIn("Issuer business", bond_fact_items(checklist(text), "that were not found"))

    def test_in_every_case_the_two_lists_name_the_same_unread_bond_facts(self):
        labels = {"Issuer name", "Issuer type", "Issuer business", "Issuer ownership", "Coupon",
                  "Maturity date", "Security", "Listing", "Issue size"}
        for name in cases.CASES:
            with self.subTest(name):
                text = report.render(bundle_of(name))
                self.assertEqual(set(bond_fact_items(checklist(text), "that could not be read")),
                                 set(unread_list(text)) & labels)


def raw_sources(node, out=None):
    """Every (address, fetch date) in a bundle section, walked independently of the code: each
    dict with a source_url and fetched_at that is not a field marked not_checked or error, and
    each News item's url."""
    out = [] if out is None else out
    if isinstance(node, dict):
        if (node.get("source_url") and node.get("fetched_at")
                and node.get("status") not in ("not_checked", "error")):
            out.append((node["source_url"], node["fetched_at"]))
        if node.get("url") and node.get("fetched_at"):
            out.append((node["url"], node["fetched_at"]))
        for value in node.values():
            raw_sources(value, out)
    elif isinstance(node, list):
        for value in node:
            raw_sources(value, out)
    return out


class SourcesUsedTest(unittest.TestCase):
    def test_every_source_in_the_bundle_is_listed_with_its_fetch_day(self):
        for name in cases.CASES:
            data = bundle_of(name)
            listed = section(report.render(data), 10).split("### Sources used")[1].split(
                "### Sources that could not be read")[0].splitlines()
            found = []
            for key in ("fields", "ratings", "rating_history", "defaults", "trust_signals",
                        "financials", "issue_purpose", "news"):
                found += raw_sources(data[key])
            for url, fetched in found:
                with self.subTest(name=name, url=url):
                    (line,) = [one for one in listed if one.startswith("- <{}> ".format(url))]
                    self.assertIn(str(fetched)[:10], line)

    def test_a_source_listed_is_one_the_bundle_holds(self):
        for name in cases.CASES:
            data = bundle_of(name)
            urls = {url for key in ("fields", "ratings", "rating_history", "defaults",
                                    "trust_signals", "financials", "issue_purpose", "news")
                    for url, _ in raw_sources(data[key])}
            listed = section(report.render(data), 10).split("### Sources used")[1].split(
                "### Sources that could not be read")[0]
            with self.subTest(name=name):
                self.assertEqual(set(re.findall(r"^- <([^>]+)>", listed, re.M)), urls)


class CoverageCountsEveryPartTest(unittest.TestCase):
    def test_a_section_with_parts_that_coverage_does_not_count_is_refused(self):
        data = bundle_of("company")
        found = sections.parts(data)
        found["new_section"] = found["news"]
        with self.assertRaisesRegex(ValueError, "new_section"):
            risk.collect(data, data["fields"], found)

    def test_the_run_gives_coverage_the_parts_of_every_section(self):
        data = bundle_of("nbfc_everything")
        coverage, _ = risk.collect(data, data["fields"], sections.parts(data))
        self.assertEqual(coverage, data["data_coverage"])

    def test_a_government_bond_with_four_of_seven_facts_has_usable_bond_facts(self):
        fields = {name: {"value": "x", "source_url": "https://www.indiabondinfo.nsdl.com/x",
                         "fetched_at": "2026-12-16", "status": "agent_found", "quote": "q"}
                  for name in ("issuer_name", "coupon", "maturity")}
        fields["issuer_type"] = dict(fields["issuer_name"], value="Government")
        for name in ("issuer_business", "issuer_ownership", "security", "listing",
                     "issue_size"):
            fields[name] = dict(NOT_CHECKED)
        made = dict(empty_sections(), fields=fields)
        coverage, result = risk.collect(made, fields, sections.parts(made))
        self.assertEqual(coverage["sections"][0]["reason"], "4 of 7 Bond facts are stated.")
        self.assertTrue(coverage["sections"][0]["usable"])
        self.assertEqual(result["band"], "Not applicable")


if __name__ == "__main__":
    unittest.main()


class CheckPartLabelTest(unittest.TestCase):
    def test_a_check_part_is_labelled_with_the_reader_title_of_its_check(self):
        found = sections.parts(bundle_of("nbfc_everything"))
        self.assertEqual([(one.name, one.label) for one in found["trust_signals"]],
                         [(name, signals.TITLES[name]) for name in signals.IDS])
        checks = [one for one in found["issue_purpose"] if one.role == "check"]
        self.assertEqual([(one.name, one.label) for one in checks],
                         [(name, purpose.CHECK_TITLES[name]) for name in purpose.CHECK_IDS])
        self.assertEqual(checks[2].label, "Refinancing pattern")
