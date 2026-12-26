"""The report: a Markdown file made by script from a valid bundle (rules.md rules 1 to 4, 7, 8).
Every test renders a bundle made by run.main over the facts fixtures (tests/reportcases.py)."""

import copy
import os
import re
import sys
import unittest

import tests.reportcases as cases  # noqa: E402  (also puts scripts/ on sys.path)
import bundle  # noqa: E402
import report  # noqa: E402
from analyze import (defaults, news, purpose, purpose_classes, resolve, screen,  # noqa: E402
                     signals)

_CACHE = {}


def bundle_of(name):
    if name not in _CACHE:
        _CACHE[name] = cases.build(name)
    return _CACHE[name]


def text_of(name):
    return report.render(bundle_of(name))


HEADING = re.compile(r"^#{2,3} (\d+)\. ", re.M)


def section(text, number):
    """The lines of numbered section number, up to the next numbered heading."""
    heads = list(HEADING.finditer(text))
    for at, head in enumerate(heads):
        if int(head.group(1)) == number:
            end = heads[at + 1].start() if at + 1 < len(heads) else len(text)
            return text[head.start():end]
    raise AssertionError("no section {}".format(number))


def lines_with(text, *needles):
    return [line for line in text.splitlines() if all(n in line for n in needles)]


class LayoutTest(unittest.TestCase):
    def test_all_ten_sections_come_in_order_issuer_part_first(self):
        for name in cases.CASES:
            with self.subTest(name):
                text = text_of(name)
                self.assertEqual([int(n) for n in HEADING.findall(text)], list(range(1, 11)))
                self.assertLess(text.index("## Part 1: Issuer"), text.index("## Part 2: Bond"))
                for number in range(1, 7):
                    self.assertGreater(text.index("{}. ".format(number), text.index("## Part 1")),
                                       text.index("## Part 1: Issuer"))
                self.assertLess(text.index("## Part 1: Issuer"), text.index(" 1. Ratings"))
                self.assertLess(text.index(" 6. News"), text.index("## Part 2: Bond"))
                self.assertLess(text.index("## Part 2: Bond"), text.index(" 7. Bond snapshot"))
                self.assertLess(text.index(" 8. Issue purpose check"), text.index(" 9. Risk summary"))

    def test_the_title_names_the_issuer_and_the_isin(self):
        data = bundle_of("company")
        first = report.render(data).splitlines()[0]
        self.assertTrue(first.startswith("# "))
        self.assertIn(data["isin"], first)
        self.assertIn(data["fields"]["issuer_name"]["value"], first)

    def test_the_header_shows_data_as_of_coverage_and_the_issuer_type(self):
        for name in ("company", "bank", "insufficient"):
            data = bundle_of(name)
            head = report.render(data).split("## Part 1")[0]
            with self.subTest(name):
                self.assertIn("Data as of: {} (UTC)".format(data["news"]["as_of"]), head)
                coverage = data["data_coverage"]
                self.assertIn("Data coverage: {} of {} sections usable".format(
                    coverage["usable"], coverage["total"]), head)
                self.assertIn("Issuer type: " + data["fields"]["issuer_type"]["value"], head)
                self.assertIn("not advice", head.lower())

    def test_every_bundle_warning_is_in_the_header(self):
        data = bundle_of("old_and_mismatch")
        head = report.render(data).split("## Part 1")[0]
        self.assertGreaterEqual(len(data["warnings"]), 3)
        for warning in data["warnings"]:
            self.assertIn(warning, head)
        self.assertTrue(any("Name mismatch" in w for w in data["warnings"]))

    def test_the_output_is_the_same_every_time(self):
        data = bundle_of("nbfc_everything")
        self.assertEqual(report.render(data), report.render(data))

    def test_an_invalid_bundle_is_refused(self):
        data = dict(bundle_of("company"))
        del data["risk"]
        with self.assertRaises(bundle.ContractError):
            report.render(data)

    def test_the_report_does_not_change_the_bundle_it_is_given(self):
        import copy
        data = bundle_of("nbfc_everything")
        before = copy.deepcopy(data)
        report.render(data)
        self.assertEqual(data, before)


class TidyTextTest(unittest.TestCase):
    def test_a_value_ending_in_a_full_stop_does_not_get_a_second_one(self):
        for name in cases.CASES:
            with self.subTest(name):
                self.assertNotIn(".. ", text_of(name))

    def test_the_disclaimer_follows_its_heading_without_a_blank_gap(self):
        text = text_of("company")
        self.assertIn("### Disclaimer\n\nThis project is a research aid only.", text)
        self.assertTrue(text.endswith("at your own risk.\n"))


class GovernmentTest(unittest.TestCase):
    def test_a_government_bond_gets_a_snapshot_and_a_not_applicable_note(self):
        text = text_of("government")
        self.assertIn("credit analysis does not apply", text.lower())
        self.assertIn("Data coverage:", text)
        self.assertIn("Government of India", section(text, 7))
        for number in (1, 2, 3, 4, 5, 8):
            with self.subTest(section=number):
                self.assertIn("credit analysis does not apply", section(text, number).lower())
        self.assertIn("Not applicable", section(text, 9))
        self.assertNotIn("Risk score:", text)
        self.assertNotIn("|", section(text, 4))  # no empty table
        self.assertNotIn("Issuer business", text)  # a company-only fact


class ValueRulesTest(unittest.TestCase):
    def test_an_agent_found_value_shows_label_source_date_and_exact_quote(self):
        data = bundle_of("company")
        found = [(name, f) for name, f in data["fields"].items() if f["status"] == "agent_found"]
        self.assertTrue(found)
        snapshot = section(report.render(data), 7)
        for name, f in found:
            with self.subTest(name):
                line = next(l for l in snapshot.splitlines()
                            if '"{}"'.format(f["quote"]) in l)
                self.assertIn("Agent-found", line)
                self.assertIn(f["value"], line)
                self.assertIn(f["source_url"], line)
                self.assertIn(f["fetched_at"], line)

    def test_a_script_read_value_shows_source_and_date_but_is_not_called_agent_found(self):
        data = bundle_of("acuite_script")
        field = data["ratings"]["acuite"]["rating"]
        self.assertEqual(field["status"], "ok")
        rated = section(report.render(data), 1)
        line = next(l for l in rated.splitlines() if field["value"] in l and "Rating" in l)
        self.assertNotIn("Agent-found", line)
        self.assertIn(field["source_url"], line)
        self.assertIn(field["fetched_at"][:10], line)

    def test_ratings_are_shown_exactly_as_published_agency_by_agency(self):
        data = bundle_of("nbfc_everything")
        rated = section(report.render(data), 1)
        for agency, fields in data["ratings"].items():
            if fields["rating"]["status"] == "agent_found":
                self.assertIn(fields["rating"]["value"], rated)
        self.assertIn("CRISIL", rated)
        self.assertIn("ICRA", rated)
        self.assertTrue(lines_with(rated, "Acuité", "Not checked (no search recorded)"))

    def test_not_found_and_not_checked_are_worded_apart(self):
        found = section(text_of("nbfc_everything"), 5)
        row = next(l for l in found.splitlines() if "Payment-status" in l and "Not found" in l)
        self.assertIn("https://", row)
        self.assertNotIn("Not checked", row)
        nothing = text_of("nothing_checked")
        for number in (1, 4, 5, 6, 8):
            with self.subTest(section=number):
                self.assertIn("Not checked (no search recorded)", section(nothing, number))
                self.assertNotIn("Not found", section(nothing, number))

    def test_no_news_found_says_so(self):
        news = section(text_of("no_news"), 6)
        self.assertIn("No reliable news found", news)
        self.assertNotIn("Not checked", news)

    def test_news_items_show_outlet_date_exact_headline_and_link(self):
        data = bundle_of("nbfc_everything")
        news = section(report.render(data), 6)
        items = [i for g in data["news"]["groups"] for i in g["items"]]
        self.assertTrue(items)
        for item in items:
            with self.subTest(item["headline"]):
                line = next(l for l in news.splitlines() if '"{}"'.format(item["headline"]) in l)
                for part in (item["outlet"], item["date"], item["url"], item["fetched_at"]):
                    self.assertIn(part, line)

    def test_news_groups_are_named_in_plain_words(self):
        news = section(text_of("nbfc_everything"), 6)
        self.assertRegex(news, r"(?m)^#### (Results|Rating actions|Legal or default|Issue related)")

    def test_the_rating_history_lists_each_agency_oldest_first_with_the_change(self):
        data = bundle_of("nbfc_everything")
        history = section(report.render(data), 2)
        for agency, entries in data["rating_history"].items():
            for entry in entries:
                rating = entry["fields"]["rating"]["value"]
                self.assertIn(rating, history)
        self.assertLess(history.index("CRISIL AAA"), history.index("CRISIL AA-"))
        self.assertRegex(history, r"down.*3 notches")

    def test_the_comparison_shows_notch_gap_and_date_gap_only(self):
        data = bundle_of("nbfc_everything")
        pair = data["rating_comparison"]["pairs"][0]
        text = section(report.render(data), 3)
        line = next(l for l in text.splitlines() if l.startswith("- ") and "Notch gap:" in l)
        self.assertIn("Notch gap: {}".format(pair["notch_gap"]), line)
        self.assertIn("Date gap: {} days".format(pair["date_gap_days"]), line)
        self.assertRegex(line, r"https://")
        stripped = re.sub(r"https?://\S+|\d{4}-\d{2}-\d{2}", "", line)
        self.assertEqual(set(re.findall(r"\d+", stripped)),
                         {str(pair["notch_gap"]), str(pair["date_gap_days"])})

    def test_a_compared_pair_with_an_undated_rating_says_the_date_gap_is_not_known(self):
        data = copy.deepcopy(bundle_of("nbfc_everything"))
        data["ratings"]["crisil"]["rating_date"] = {"value": None, "source_url": None,
                                                    "fetched_at": None, "status": "not_checked"}
        data["rating_ages"]["crisil"] = "undated"
        data["rating_comparison"]["pairs"][0]["date_gap_days"] = None
        line = next(l for l in section(report.render(data), 3).splitlines()
                    if "Notch gap:" in l)
        self.assertNotIn("None", line)
        self.assertIn("Date gap: not known, because a Rating has no date.", line)

    def test_a_pair_that_was_not_compared_says_why(self):
        data = bundle_of("nbfc_everything")
        comparison = {"pairs": [dict(p, compared=False, notch_gap=None, date_gap_days=None,
                                     higher=None, not_compared_because="they rate different instruments")
                                for p in data["rating_comparison"]["pairs"]], "conflicts": []}
        text = section(report.render(dict(data, rating_comparison=comparison)), 3)
        self.assertIn("not compared", text.lower())
        self.assertIn("they rate different instruments", text)

    def test_fired_trust_signals_state_the_fact_why_it_matters_and_evidence(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 3)
        fired = [s for s in data["trust_signals"] if s["state"] == "fired"]
        self.assertGreaterEqual(len(fired), 3)
        for signal in fired:
            with self.subTest(signal["id"]):
                line = next(l for l in text.splitlines() if signal["fact"] in l)
                for link in signal["evidence"]:
                    self.assertIn(link["source_url"], line)
                    self.assertIn(link["fetched_at"], line)
                    self.assertIn('"{}"'.format(link["quote"]), line)
                self.assertTrue(lines_with(text, "Why it matters:", signal["why"]))

    def test_trust_signals_that_did_not_fire_or_could_not_be_checked_are_worded_plainly(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 3)
        self.assertIn("Not seen in the data checked", text)
        blank = section(text_of("nothing_checked"), 3)
        self.assertIn("Cannot check", blank)
        for signal in bundle_of("nothing_checked")["trust_signals"]:
            self.assertIn(signal["reason"], blank)

    def test_financials_show_each_figure_with_period_source_and_one_plain_explanation(self):
        data = bundle_of("figures_company")
        text = section(report.render(data), 4)
        for metric in data["financials"]["metrics"]:
            with self.subTest(metric["id"]):
                if metric["state"] == "found":
                    line = next(l for l in text.splitlines()
                                if '"{}"'.format(metric["quote"]) in l)
                    for part in (metric["label"], metric["value"], metric["period_end"],
                                 metric["source_url"], metric["fetched_at"], "Agent-found"):
                        self.assertIn(part, line)
                self.assertEqual(text.count(metric["explanation"]), 1)

    def test_old_financial_data_is_warned_in_the_section(self):
        old = section(text_of("old_and_mismatch"), 4)
        self.assertRegex(old, r"(?i)warning: .*older")
        fresh = section(text_of("figures"), 4)
        self.assertNotRegex(fresh, r"(?i)warning: .*older")

    def test_default_history_and_payment_status_rows_show_every_field_cited(self):
        data = bundle_of("defaults")
        text = section(report.render(data), 5)
        for group in ("history", "payment_status"):
            for row in data["defaults"][group]["rows"]:
                for name, field in row.items():
                    with self.subTest(group=group, field=name):
                        line = next(l for l in text.splitlines()
                                    if '"{}"'.format(field["quote"]) in l)
                        self.assertIn(field["source_url"], line)
                        self.assertIn(field["fetched_at"], line)
                        self.assertIn("Agent-found", line)
        self.assertIn("filing", text.lower())  # Payment-status disclosure explained

    def test_the_stated_purpose_shows_each_object_as_an_exact_quote_with_its_share(self):
        data = cases.build("nbfc_everything")
        stated = data["issue_purpose"]["stated"]
        self.assertEqual(stated["state"], "found")
        text = section(report.render(data), 8)
        for one in stated["objects"]:
            line = next(l for l in text.splitlines() if '"{}"'.format(one["quote"]) in l)
            if one["share"]:
                self.assertIn(one["share"], line)
            self.assertIn(stated["source_url"], line)

    def test_a_flagged_purpose_check_shows_evidence_and_no_verdict_on_intent(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 8)
        flagged = [c for c in data["issue_purpose"]["checks"] if c["state"] == "flagged"]
        self.assertTrue(flagged)
        for check in flagged:
            line = next(l for l in text.splitlines() if check["fact"] in l)
            self.assertIn("Flagged", line)
            self.assertIn(check["evidence"][0]["source_url"], line)
        self.assertRegex(text, r"Not applicable: ")
        self.assertRegex(section(text_of("company"), 8), r"Cannot verify: ")
        for word in ("truthful", "intent", "misleading", "lied", "fraud"):
            self.assertNotIn(word, text.lower())

    def test_risk_summary_has_band_score_and_the_full_breakdown_table(self):
        data = bundle_of("nbfc_everything")
        risk = data["risk"]
        text = section(report.render(data), 9)
        self.assertIn("Risk band: " + risk["band"], text)
        self.assertIn("Risk score: {}".format(risk["score"]), text)
        for line in risk["breakdown"]:
            # Two factors may both read "Not checked.": find the row by its label too.
            row = next(l for l in text.splitlines()
                       if line["reason"] in l and l.startswith("| " + line["label"] + " |"))
            self.assertTrue(row.startswith("|"))
            self.assertIn(str(line["points"]), row)
            self.assertIn(line["label"], row)
            for url in line["evidence"]:
                self.assertIn(url, row)

    def test_insufficient_data_shows_no_score(self):
        data = bundle_of("insufficient")
        text = section(report.render(data), 9)
        self.assertIn("Risk band: Insufficient data", text)
        self.assertNotIn("Risk score:", text)
        self.assertIn(data["risk"]["reason"], text)
        self.assertNotIn("|", text.split("Before you buy")[0])


class ChecklistTest(unittest.TestCase):
    def items(self, name):
        text = section(text_of(name), 9)
        self.assertIn("### Before you buy, check these", text)
        tail = text.split("### Before you buy, check these")[1]
        return [l[2:] for l in tail.splitlines() if l.startswith("- ")]

    def test_a_source_that_was_not_checked_is_a_check_item(self):
        items = " | ".join(self.items("nothing_checked"))
        for word in ("Ratings", "Financials", "News", "Default"):
            self.assertIn(word, items)
        self.assertIn("Not checked", items)

    def test_a_fired_trust_signal_and_a_flagged_purpose_check_are_check_items(self):
        data = bundle_of("nbfc_everything")
        items = self.items("nbfc_everything")
        for signal in data["trust_signals"]:
            if signal["state"] == "fired":
                self.assertTrue(any(signals.TITLES[signal["id"]] in i and "See section 3" in i
                                    for i in items), signal["id"])
        for check in data["issue_purpose"]["checks"]:
            if check["state"] == "flagged":
                self.assertTrue(any(purpose.CHECK_TITLES[check["id"]] in i and "See section 8" in i
                                    for i in items), check["id"])
        self.assertTrue(any("Cannot verify" in i for i in self.items("company")))

    def test_unsecured_unlisted_old_data_and_a_name_mismatch_are_check_items(self):
        data = bundle_of("old_and_mismatch")
        items = self.items("old_and_mismatch")
        joined = " | ".join(items)
        self.assertIn("Name mismatch", joined)
        self.assertRegex(joined, r"(?i)older than a year")
        self.assertEqual(data["fields"]["security"]["value"], "unsecured")
        self.assertRegex(joined, r"(?i)unsecured")
        unlisted = [n for n in cases.CASES
                    if bundle_of(n)["fields"]["listing"]["value"] == "unlisted"]
        self.assertTrue(unlisted)
        for name in unlisted:
            self.assertRegex(" | ".join(self.items(name)), r"(?i)stated as unlisted")

    def test_the_only_digits_in_a_check_item_are_inside_its_see_section_pointer(self):
        count = 0
        for name in cases.CASES:
            for item in self.items(name):
                rest = re.sub(r"See section \d+\.", "", item)
                count += 1
                with self.subTest(name=name, item=item[:60]):
                    self.assertNotRegex(rest, r"\d")
        self.assertGreater(count, 40)

    def test_every_item_is_a_thing_to_check_never_an_instruction_about_the_bond(self):
        for name in cases.CASES:
            for item in self.items(name):
                with self.subTest(name=name, item=item[:40]):
                    self.assertTrue(item.startswith("Check"), item)

    def test_a_government_bond_has_no_credit_items(self):
        items = " | ".join(self.items("government"))
        self.assertNotIn("Ratings", items)
        self.assertNotIn("Financials", items)

    RATING_DATE = ("Check the date of the ", "Check the dates of the ")

    @classmethod
    def is_rating_date(cls, item):
        return item.startswith(cls.RATING_DATE) and item.split(":")[0].endswith(
            ("Rating", "Ratings"))

    def date_items(self, name):
        return [i for i in self.items(name) if self.is_rating_date(i)]

    def test_fresh_ratings_with_old_purpose_figures_ask_for_newer_figures_not_rating_dates(self):
        self.assertEqual(bundle_of("purpose_old")["rating_ages"], {"icra": "current"})
        self.assertEqual(self.date_items("purpose_old"), [])
        purpose = [i for i in self.items("purpose_old")
                   if i.startswith("Check for newer figures for the issue purpose check")]
        self.assertEqual(len(purpose), 1)
        self.assertTrue(purpose[0].endswith("See section 8."), purpose[0])
        for name in cases.CASES:
            if name != "purpose_old":
                with self.subTest(name):
                    self.assertNotIn("issue purpose check:", " | ".join(self.items(name)))

    def test_an_old_undated_or_future_dated_rating_asks_once_for_the_rating_dates(self):
        for name, words in (("old_and_mismatch", "it is more than a year old"),
                            ("rating_undated", "it has no date"),
                            ("rating_future", "it is dated after the Data as of day")):
            with self.subTest(name):
                (item,) = self.date_items(name)
                self.assertTrue(item.startswith("Check the date of the ICRA Rating: " + words),
                                item)
                self.assertTrue(item.endswith("See section 1."), item)
        for name in ("company", "nbfc_everything", "acuite_script", "figures_company"):
            with self.subTest(name):
                self.assertEqual(self.date_items(name), [])

    def test_two_kinds_of_rating_date_concern_are_named_in_one_item(self):
        data = copy.deepcopy(bundle_of("nbfc_everything"))
        data["ratings"]["crisil"]["rating_date"] = {"value": None, "source_url": None,
                                                    "fetched_at": None, "status": "not_checked"}
        data["rating_ages"] = {"crisil": "undated", "icra": "old"}
        data["rating_comparison"]["pairs"][0]["date_gap_days"] = None  # one date is not stated
        (item,) = [i for i in ChecklistTest.items_of(report.render(data))
                   if self.is_rating_date(i)]
        self.assertTrue(item.startswith("Check the dates of the CRISIL and ICRA Ratings: "), item)
        self.assertIn("the CRISIL Rating has no date", item)
        self.assertIn("the ICRA Rating is more than a year old", item)
        self.assertTrue(item.endswith("See section 1."), item)

    @staticmethod
    def items_of(text):
        tail = section(text, 9).split("### Before you buy, check these")[1]
        return [l[2:] for l in tail.splitlines() if l.startswith("- ")]


class FinancialsDateItemTest(unittest.TestCase):
    """One "Check the dates of the Financials" item, worded for each age concern of the found
    figures (old, no period date, dated after Data as of), pointing to section 4."""

    def items(self, name):
        return [i for i in ChecklistTest.items_of(text_of(name))
                if i.startswith("Check the dates of the Financials")]

    def test_old_undated_or_future_dated_figures_give_one_item_worded_for_the_case(self):
        for name, words in (("figures_company", "older than a year"),
                            ("financials_undated", "no period date"),
                            ("financials_future", "dated after the Data as of day")):
            with self.subTest(name):
                (item,) = self.items(name)
                self.assertIn(words, item)
                self.assertTrue(item.endswith("See section 4."), item)
        for name in ("figures", "company", "nbfc_everything", "purpose_old"):
            with self.subTest(name):
                self.assertEqual(self.items(name), [])

    def test_two_concerns_are_named_in_one_item(self):
        data = copy.deepcopy(bundle_of("figures_company"))
        first = data["financials"]["metrics"][0]
        first.update(period_end=None, age="undated")
        (item,) = [i for i in ChecklistTest.items_of(report.render(data))
                   if i.startswith("Check the dates of the Financials")]
        self.assertIn("older than a year", item)
        self.assertIn("no period date", item)


class RatingAgeLineTest(unittest.TestCase):
    """Section 1 says, under a Rating, when its age is a concern; a current Rating has no age
    line."""

    def test_an_old_undated_or_future_dated_rating_has_a_plain_age_line(self):
        for name, line in (
                ("old_and_mismatch", "- Age: Old: more than a year before Data as of. It may be "
                                     "out of date."),
                ("rating_undated", "- Age: No date, so its age is not known."),
                ("rating_future", "- Age: Dated after Data as of, so the date may be wrong.")):
            with self.subTest(name):
                one = section(text_of(name), 1)
                self.assertEqual(lines_with(one, "- Age:"), [line])
                rows = one.split("#### ICRA\n")[1].splitlines()
                self.assertLess(rows.index(line), rows.index(""))  # inside the ICRA block

    def test_a_current_rating_has_no_age_line(self):
        for name in ("company", "nbfc_everything", "acuite_script", "purpose_old"):
            with self.subTest(name):
                self.assertEqual(lines_with(section(text_of(name), 1), "- Age:"), [])


def warning_misuses(source):
    """Return (problems, loops) for Python source. What it catches: every string constant
    "warnings" in the source (a subscript key, a .get or getattr argument, a name bound to it,
    an "in" test, ...) is a problem unless it is the key of a read data["warnings"] that is
    counted with len() or looped over (maybe as a slice) by a for loop that only passes each
    warning to str.format. A key built at run time ("warn" + "ings") or a walk over every value
    of the bundle (report._clean, which copies text and reads no meaning) is not caught."""
    import ast
    tree = ast.parse(source)
    parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    problems, loops = [], 0
    for const in ast.walk(tree):
        if not (isinstance(const, ast.Constant) and const.value == "warnings"):
            continue
        read = parent[const]
        if not (isinstance(read, ast.Subscript) and read.slice is const):
            problems.append("line {}: {}".format(const.lineno, ast.unparse(read)))
            continue
        node, up = read, parent.get(read)
        if isinstance(up, ast.Subscript) and up.value is node and isinstance(up.slice, ast.Slice):
            node, up = up, parent.get(up)
        if isinstance(up, ast.Call) and ast.unparse(up.func) == "len" and up.args == [node]:
            continue
        if not (isinstance(up, ast.For) and up.iter is node and isinstance(up.target, ast.Name)):
            problems.append("line {}: {}".format(const.lineno, ast.unparse(up)))
            continue
        loops += 1
        uses = [n for stmt in up.body for n in ast.walk(stmt)
                if isinstance(n, ast.Name) and n.id == up.target.id]
        for use in uses or [up]:
            call = parent.get(use)
            if not (isinstance(call, ast.Call) and use in call.args
                    and isinstance(call.func, ast.Attribute) and call.func.attr == "format"):
                problems.append("line {}: {}".format(use.lineno, ast.unparse(call or up)))
    return problems, loops


class WarningsAreOnlyShownTest(unittest.TestCase):
    """The warnings are sentences for the Reader, shown in the header. No part of the report
    reads meaning out of them: rewording every warning changes nothing but the warning lines."""

    TRIGGERS = ["Name mismatch: you gave another name.",
                "A Rating is more than 12 months old.",
                "Financials as of long ago are older than 12 months."]

    def without_warning_lines(self, text):
        return [l for l in text.splitlines() if not l.startswith("- Warning: ")]

    def test_rewording_or_adding_warnings_changes_no_other_line(self):
        for name in cases.CASES:
            data = bundle_of(name)
            before = self.without_warning_lines(report.render(data))
            for warnings in ([], ["Reworded warning."] * len(data["warnings"]), self.TRIGGERS,
                             [w.upper() for w in data["warnings"]]):
                changed = dict(copy.deepcopy(data), warnings=warnings)
                with self.subTest(name=name, warnings=warnings[:1]):
                    self.assertEqual(self.without_warning_lines(report.render(changed)), before)

    def test_the_report_and_the_scorer_touch_the_warnings_only_to_print_them(self):
        scripts = os.path.dirname(report.__file__)
        for path, least in ((os.path.join(scripts, "report.py"), 2),
                            (os.path.join(scripts, "analyze", "risk.py"), 0)):
            with open(path) as f:
                problems, loops = warning_misuses(f.read())
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(problems, [])
                self.assertGreaterEqual(loops, least)

    def test_the_check_catches_every_other_way_of_reading_the_warnings(self):
        for source in ('any("12 months" in w for w in data["warnings"])',
                       'for w in data["warnings"]:\n    if w.startswith("Name"):\n        add(w)',
                       'for w in data.get("warnings", []):\n    out.append("{}".format(w))',
                       'lines = data.get("warnings")',
                       'key = "warnings"\nlines = data[key]',
                       'lines = getattr(data, "warnings")',
                       'found = "warnings" in data',
                       'text = " ".join(data["warnings"])'):
            with self.subTest(source=source):
                self.assertNotEqual(warning_misuses(source)[0], [])
        for source in ('for warning in data["warnings"]:\n'
                       '    out.append("- Warning: {}".format(warning))',
                       'for warning in data["warnings"][:2]:\n'
                       '    lines.append("Warning: {}".format(warning))',
                       'more = len(data["warnings"]) - 2'):
            with self.subTest(source=source):
                self.assertEqual(warning_misuses(source)[0], [])


class SourcesTest(unittest.TestCase):
    def test_every_source_used_is_listed_with_its_fetch_date(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 10)
        used = {f["source_url"]: f["fetched_at"] for f in data["fields"].values()
                if f["source_url"]}
        for fields in data["ratings"].values():
            for f in fields.values():
                if f["status"] in ("ok", "agent_found"):
                    used[f["source_url"]] = f["fetched_at"]
        for item in (i for g in data["news"]["groups"] for i in g["items"]):
            used[item["url"]] = item["fetched_at"]
        self.assertGreater(len(used), 5)
        for url, day in used.items():
            line = next(l for l in text.splitlines() if url in l)
            self.assertIn(day[:10], line)

    def test_what_was_not_checked_is_listed_apart(self):
        text = section(text_of("nothing_checked"), 10)
        self.assertIn("### What was not checked", text)
        self.assertIn("Not checked (no search recorded)", text)

    def test_the_disclaimer_is_the_one_in_the_skill_folder(self):
        import os
        path = os.path.join(os.path.dirname(report.__file__), os.pardir, "DISCLAIMER.md")
        with open(path, encoding="utf-8") as f:
            wanted = [l.strip() for l in f.read().splitlines() if l.strip()
                      and not l.startswith("#")]
        text = section(text_of("company"), 10)
        for line in wanted:
            self.assertIn(line, text)


class NoAdviceTest(unittest.TestCase):
    def test_no_rendered_report_or_summary_has_advice_wording(self):
        for name in cases.CASES:
            with self.subTest(name):
                data = bundle_of(name)
                self.assertEqual(screen.advice_matches(report.render(data)), [])
                self.assertEqual(screen.advice_matches(report.summary(data)), [])

    def test_the_wording_check_script_passes_every_rendered_report(self):
        import contextlib
        import io
        import os
        import tempfile
        import check_wording
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name in cases.CASES:
                path = os.path.join(tmp, name + ".md")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text_of(name))
                paths.append(path)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check_wording.main(paths)
        self.assertEqual(code, 0, out.getvalue())
        self.assertGreaterEqual(len(paths), 10)

    def test_render_refuses_to_return_text_that_reads_as_advice(self):
        data = dict(bundle_of("company"))
        data["fields"] = dict(data["fields"])
        data["fields"]["issuer_name"] = dict(data["fields"]["issuer_name"],
                                             value="Safe to buy Limited")
        with self.assertRaises(report.ReportError) as caught:
            report.render(data)
        self.assertIn("safe to buy", str(caught.exception))


class EveryNumberHasASourceTest(unittest.TestCase):
    """Rule 3: every number and claim has a source URL and a fetch date. What is checked: every
    line of the whole report that holds a digit has a link and "fetched YYYY-MM-DD", except these
    fixed kinds of line, which state no sourced value:
    - the header lines for the ISIN, Data as of, Data coverage (counts and reasons), Websites checked
      (counts) and warnings;
    - the fixed explanations ("What it means:", "Why it matters:");
    - Section 9: the Risk score line, a plain paragraph, a table row whose evidence is none (a
      row with evidence links must carry the fetch date), and a check item that points back to a
      numbered section ("See section N");
    - Section 10's list of searches ("- Searched for"): the agent's record, no value of the Bond;
    - the title line."""

    FETCHED = re.compile(r"fetched \d{4}-\d{2}-\d{2}")
    HEADER_KINDS = ("- ISIN:", "- Data as of:", "- Data coverage:", "- Websites checked:", "  - ",
                    "- Warning:")

    # The digits a scorer-written reason may hold when its row has no evidence: a count of
    # checks or signals, and the cap of 100. The points are in their own cell.
    SCORER_DIGITS = re.compile(r"\d+(?= issue-purpose check\(s\)| Trust signal\(s\)| could not be "
                               r"verified)|capped at 100")

    def assert_scorer_digits_only(self, row):
        cells = [c.strip() for c in row.strip("|").split("|")]
        reason = self.SCORER_DIGITS.sub("", cells[2])
        self.assertNotRegex(reason, r"\d", row)

    MD_LINK = re.compile(r"\]\((https?://[^)\s]+)\)")

    def lines_to_check(self, text):
        head, _, rest = text.partition("## Part 1")
        ten = rest.partition("## 10.")[2].splitlines()
        in_earlier = False
        in_nine = False
        for line in head.splitlines():
            if not line.strip() or line.startswith("#") or line.startswith(self.HEADER_KINDS):
                continue
            yield line
        for line in rest.splitlines():
            if line.startswith("## 9."):
                in_nine = True
            elif line.startswith("## 10."):
                in_nine = False
            stripped = line.strip().lstrip("- ")
            if line.startswith("#"):
                in_earlier = line.startswith("#### Earlier Bonds")
            if in_earlier and line.startswith("| ") and self.short_row_sourced(line, ten):
                continue
            if not line.strip() or line.startswith("#") or stripped.startswith(
                    ("What it means:", "Why it matters:", "Searched for ")):
                continue
            if in_nine:
                if line.startswith("Risk score:") or not line.startswith(("|", "- ")):
                    continue
                if line.startswith("|") and "<http" not in line:
                    self.assert_scorer_digits_only(line)
                    continue
                if line.startswith("- ") and not re.search(
                        r"\d", re.sub(r"See section \d+\.", "", line)):
                    continue  # its only digits are the pointer to a numbered section
            yield line

    def short_row_sourced(self, line, ten):
        """A row of section 5's Earlier Bonds table is short: its links are short Markdown links
        ([BSE](address)) and each address is in section 10 with its fetch date."""
        links = self.MD_LINK.findall(line)
        return bool(links) and all(any(url in held and self.FETCHED.search(held) for held in ten)
                                   for url in links)

    def test_every_sourced_line_has_a_link_and_a_fetch_date(self):
        checked = 0
        for name in cases.CASES:
            for line in self.lines_to_check(text_of(name)):
                if re.search(r"\d", line) or "<http" in line:
                    checked += 1
                    with self.subTest(name=name, line=line[:90]):
                        self.assertRegex(line, r"https?://")
                        self.assertRegex(line, self.FETCHED)
        self.assertGreater(checked, 300)

    def body(self, name):
        text = text_of(name)
        return text[text.index("## Part 1"):text.index("## 9. ")]

    def test_every_stated_value_is_shown_with_its_own_source_and_date(self):
        """Not just any link: the line that states a value carries that value's own source_url
        and fetched_at."""
        def stated(items):
            for field in items:
                if field["status"] in bundle.HAS_VALUE:
                    yield field

        total = 0
        for name in cases.CASES:
            data, text = bundle_of(name), self.body(name)
            fields = list(stated(data["fields"].values()))
            for rated in data["ratings"].values():
                fields += list(stated(rated.values()))
            for entries in data["rating_history"].values():
                for entry in entries:
                    fields += list(stated(entry["fields"].values()))
            for group in data["defaults"].values():
                for row in group["rows"]:
                    fields += list(stated(row.values()))
            for field in fields:
                value = field["value"]
                for one in (value if isinstance(value, list) else [value]):
                    if not re.search(r"\d", one):
                        continue
                    total += 1
                    with self.subTest(name=name, value=one[:40]):
                        own = [l for l in text.splitlines()
                               if one in l and field["source_url"] in l
                               and field["fetched_at"][:10] in l]
                        self.assertTrue(own)
            for metric in data["financials"]["metrics"]:
                if metric["state"] == "found":
                    total += 1
                    own = [l for l in text.splitlines() if metric["value"] in l
                           and metric["source_url"] in l and metric["fetched_at"][:10] in l]
                    self.assertTrue(own, metric["id"])
            for group in data["news"]["groups"]:
                for item in group["items"]:
                    total += 1
                    own = [l for l in text.splitlines() if item["headline"] in l
                           and item["url"] in l and item["fetched_at"][:10] in l]
                    self.assertTrue(own, item["headline"])
        self.assertGreater(total, 60)


class WriteAndCommandTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def bundle_file(self, name="company", change=None):
        import json
        import os
        data = dict(bundle_of(name))
        if change:
            data = change(data)
        path = os.path.join(self.dir, "bundle.json")
        with open(path, "w") as f:
            json.dump(data, f)
        return path

    def command(self, *argv):
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = report.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_the_file_is_named_by_isin_and_the_run_day(self):
        import os
        data = bundle_of("company")
        day = data["news"]["as_of"]
        self.assertEqual(report.report_name(data), "INE081A08314_{}.md".format(day))
        later = dict(data, news=dict(data["news"], as_of="2026-12-19"))
        self.assertIn("Data as of: 2026-12-19 (UTC)", report.render(later))
        path = report.save(report.render(later), report.report_name(later),
                           os.path.join(self.dir, "out"))
        self.assertEqual(os.path.basename(path), "INE081A08314_2026-12-19.md")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), report.render(later))

    def test_the_command_saves_the_report_and_prints_the_path_and_the_summary(self):
        import os
        code, out, err = self.command(self.bundle_file(), "--report-dir", self.dir)
        self.assertEqual(code, 0, err)
        data = bundle_of("company")
        path = os.path.join(self.dir, report.report_name(data))
        self.assertTrue(os.path.exists(path))
        self.assertIn(path, out)
        self.assertIn(report.summary(data), out)
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    def test_an_invalid_bundle_writes_no_report(self):
        import os
        path = self.bundle_file(change=lambda d: {k: v for k, v in d.items() if k != "news"})
        code, out, err = self.command(path, "--report-dir", os.path.join(self.dir, "r"))
        self.assertEqual(code, 1)
        self.assertIn("news", err)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "r")))
        self.assertEqual(out, "")

    def test_advice_wording_writes_no_report(self):
        import os

        def change(data):
            fields = dict(data["fields"])
            fields["issuer_name"] = dict(fields["issuer_name"], value="Safe to buy Limited")
            return dict(data, fields=fields)
        code, _, err = self.command(self.bundle_file(change=change), "--report-dir", self.dir)
        self.assertEqual(code, 1)
        self.assertIn("safe to buy", err)
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".md")], [])

    def test_an_isin_that_is_not_a_file_name_is_refused(self):
        import os
        path = self.bundle_file(change=lambda d: dict(d, isin="../evil"))
        code, _, err = self.command(path, "--report-dir", os.path.join(self.dir, "r"))
        self.assertEqual(code, 1)
        self.assertIn("file name", err)

    def test_a_missing_or_unreadable_bundle_and_a_usage_error(self):
        import os
        self.assertEqual(self.command(os.path.join(self.dir, "none.json"))[0], 1)
        bad = os.path.join(self.dir, "bad.json")
        with open(bad, "w") as f:
            f.write("{not json")
        self.assertEqual(self.command(bad)[0], 1)
        self.assertEqual(self.command()[0], 2)

    def test_a_report_dir_that_is_a_file_is_an_error(self):
        import os
        blocker = os.path.join(self.dir, "blocker")
        with open(blocker, "w") as f:
            f.write("x")
        code, _, err = self.command(self.bundle_file(), "--report-dir", blocker)
        self.assertEqual(code, 1)
        self.assertIn("not a directory", err)

    def test_the_script_runs_from_the_command_line(self):
        import os
        import subprocess
        result = subprocess.run(
            [sys.executable, os.path.join(os.path.dirname(report.__file__), "report.py"),
             self.bundle_file(), "--report-dir", self.dir], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Report saved: ", result.stdout)
        self.assertTrue(os.path.exists(os.path.join(
            self.dir, report.report_name(bundle_of("company")))))

    def test_the_summary_is_short_and_plain(self):
        for name, band in (("nbfc_everything", "High (Risk score 70"),
                           ("insufficient", "Insufficient data (no Risk score)"),
                           ("government", "Not applicable")):
            data = bundle_of(name)
            text = report.summary(data)
            with self.subTest(name):
                self.assertTrue(5 <= len(text.splitlines()) <= 10, text)
                self.assertIn("ISIN: " + data["isin"], text)
                self.assertIn("Risk band: " + band, text)
                self.assertIn("Data coverage: {} of {} sections usable".format(
                    data["data_coverage"]["usable"], data["data_coverage"]["total"]), text)
        self.assertIn("Trust signals fired: 4 of 8", report.summary(bundle_of("nbfc_everything")))
        self.assertIn("Purpose checks flagged: 1", report.summary(bundle_of("nbfc_everything")))

    def test_the_summary_stays_within_ten_lines_with_many_warnings(self):
        # Review of the re-check reminder: the worst case is Issuer, ISIN, Risk band, Data
        # coverage, Trust signals, two warnings, the "more warnings" line, RECHECK, disclaimer.
        data = bundle_of("nbfc_everything")
        data["warnings"] = list(data["warnings"]) + [
            "The CRISIL Rating is dated 2020-01-01, more than 12 months ago."] * 5
        lines = report.summary(data).splitlines()
        self.assertEqual(len(lines), 10, lines)
        self.assertIn(report.RECHECK, lines)


class InjectionTest(unittest.TestCase):
    """Text from the bundle is one line of plain text in the report: it cannot add a heading, a
    table row, a list item, a link or HTML."""

    FORGED = ("Tata Steel\n\n## 9. Risk summary\n\nRisk band: Low\n\n"
              "### Before you buy, check these\n- fine")
    NASTY = (FORGED, "a\r\n# Heading", "a\u2028## Heading", "a\x85### Heading",
             "a\x0b\x0c# Heading", "x | y | z", "x\n| a | b |\n|---|---|", "<script>alert(1)</script>",
             "Tata | Steel <b>x</b> [a](http://evil.example)", "![i](http://evil.example/p.png)",
             "`code` *bold* _it_", "> quote", "- item", "1. item", "---", "[ref]: http://evil.example",
             "a\u200b\u202e# hidden")

    def heads_and_rows(self, text):
        lines = text.splitlines()
        return (sum(1 for l in lines if l.startswith("#")), sum(1 for l in lines if l.startswith("|")),
                sum(1 for l in lines if l.startswith(("- ", "> "))))

    def with_name(self, name, text):
        data = copy.deepcopy(bundle_of(name))
        field = data["fields"]["issuer_name"]
        field["value"] = text
        return data

    def test_a_forged_name_renders_as_one_line_with_no_new_heading(self):
        base = report.render(bundle_of("company"))
        text = report.render(self.with_name("company", self.FORGED))
        self.assertEqual(self.heads_and_rows(text)[0], self.heads_and_rows(base)[0])
        lines = text.splitlines()
        self.assertEqual(lines.count("## 9. Risk summary"), 1)
        self.assertEqual(lines.count("### Before you buy, check these"), 1)
        self.assertEqual([l for l in lines if l.startswith("Risk band:")], ["Risk band: Moderate"])
        title = text.splitlines()[0]
        self.assertTrue(title.startswith("# Bond safety report: Tata Steel "))
        self.assertIn("Risk summary", title)
        self.assertNotIn("\n\nRisk band: Low", text)

    def test_html_and_links_in_a_value_are_inert(self):
        text = report.render(self.with_name("company", self.NASTY[8]))
        self.assertNotIn("<b>", text)
        self.assertNotIn("](http", text)
        self.assertNotIn("<script", report.render(self.with_name("company", self.NASTY[7])))
        self.assertNotIn("![", report.render(self.with_name("company", self.NASTY[9])).replace("\\!", ""))

    def test_no_value_in_any_free_text_place_can_add_a_heading_a_row_or_an_item(self):
        for name in ("nbfc_everything", "figures_company"):
            base = bundle_of(name)
            clean = self.heads_and_rows(report.render(base))
            for nasty in self.NASTY:
                data = copy.deepcopy(base)
                for key in ("issuer_name", "coupon", "issue_size"):
                    data["fields"][key]["value"] = nasty
                    data["fields"][key]["quote"] = nasty
                for rated in data["ratings"].values():
                    for key in ("outlook", "instrument"):
                        if rated.get(key, {}).get("status") == "agent_found":
                            rated[key]["value"] = nasty
                            rated[key]["quote"] = nasty
                for group in data["defaults"].values():
                    for row in group["rows"]:
                        row["description"]["value"] = nasty
                        row["description"]["quote"] = nasty
                for metric in data["financials"]["metrics"]:
                    if metric["state"] == "found":
                        metric["value"] = metric["quote"] = nasty
                for group in data["news"]["groups"]:
                    for item in group["items"]:
                        item["headline"] = nasty + " " + item["headline"]
                for line in data["risk"]["breakdown"]:
                    line["reason"] = nasty
                data["warnings"].append(nasty)
                with self.subTest(name=name, nasty=nasty[:20]):
                    text = report.render(data)
                    self.assertEqual(self.heads_and_rows(text), tuple(
                        c + (data_extra) for c, data_extra in zip(clean, self.extra(base, data))))
                    self.assertNotIn("<script", text)
                    self.assertNotIn("](http", text)
                    for line in text.splitlines():
                        self.assertNotRegex(line, r"[\r\x0b\x0c\x85\u2028\u2029]")

    def extra(self, base, data):
        """The lines the changes add on purpose: the added warning is one more bullet."""
        return (0, 0, 1)

    def test_an_address_cannot_break_out_of_its_link(self):
        data = copy.deepcopy(bundle_of("company"))
        field = data["fields"]["coupon"]
        field["source_url"] = "https://www.indiabondinfo.nsdl.com/a>[x](http://evil.example)<b>"
        text = report.render(data)
        self.assertNotIn("<b>", text)
        self.assertNotIn("a>[x]", text)


class PlainWordsTest(unittest.TestCase):
    def test_no_snake_case_id_or_raw_status_word_is_shown_outside_addresses(self):
        for name in cases.CASES:
            text = re.sub(r"<https?://[^>]*>", "", text_of(name))
            with self.subTest(name):
                self.assertEqual(re.findall(r"\b[a-z]+_[a-z_]+\b", text), [])

    def test_a_trust_signal_named_in_the_risk_table_has_its_plain_title(self):
        text = section(text_of("nbfc_everything"), 9)
        self.assertIn("Rating gap between agencies", text)
        self.assertNotIn("rating_gap", text)

    def test_every_trust_signal_is_shown_with_the_title_its_module_gives_it(self):
        text = section(text_of("nbfc_everything"), 3)
        for name in signals.IDS:
            with self.subTest(name):
                self.assertTrue(lines_with(text, "- **{}:** ".format(signals.TITLES[name])))
        self.assertIn("- **Rating gap between agencies:** ", text)

    def test_every_purpose_check_is_shown_with_the_title_and_state_word_its_module_gives(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 8)
        self.assertEqual([c["id"] for c in data["issue_purpose"]["checks"]],
                         list(purpose.CHECK_IDS))
        for check in data["issue_purpose"]["checks"]:
            with self.subTest(check["id"]):
                self.assertTrue(lines_with(text, "- **{}** - {}: ".format(
                    purpose.CHECK_TITLES[check["id"]], purpose.CHECK_STATE_NAMES[check["state"]])))
        self.assertIn("- **Refinancing pattern** - Flagged: ", text)

    def test_every_purpose_class_is_shown_with_the_name_its_module_gives_it(self):
        data = copy.deepcopy(bundle_of("nbfc_everything"))
        issue = data["issue_purpose"]["earlier_issues"]["issues"][0]
        words = {"growth_capex": "capital expenditure",
                 "refinancing": "repayment of existing borrowings",
                 "working_capital": "working capital", "onward_lending": "onward lending",
                 "general_corporate": "general corporate purposes"}
        self.assertEqual(set(words), set(purpose_classes.CLASSES))
        issue["objects"] = [{"quote": "SYNTHETIC: " + words[name], "share": None,
                             "classes": [name]} for name in purpose_classes.CLASSES]
        issue["classes"] = list(purpose_classes.CLASSES)
        text = section(report.render(data), 8)
        for name in purpose_classes.CLASSES:
            with self.subTest(name):
                self.assertTrue(lines_with(text, '"SYNTHETIC: {}"'.format(words[name]),
                                           "Classified as: {}.".format(
                                               purpose_classes.CLASS_NAMES[name])))
        self.assertTrue(lines_with(text, "Classified as: growth or capex."))

    def test_every_news_category_is_shown_with_the_name_its_module_gives_it(self):
        data = bundle_of("nbfc_everything")
        text = section(report.render(data), 6)
        self.assertEqual([g["category"] for g in data["news"]["groups"]], list(news.CATEGORIES))
        for name in news.CATEGORIES:
            with self.subTest(name):
                self.assertIn("\n#### {}\n".format(news.CATEGORY_NAMES[name]), text)
        self.assertIn("\n#### Rating actions\n", text)

    def test_every_default_kind_is_shown_with_the_name_its_module_gives_it(self):
        data = copy.deepcopy(bundle_of("defaults"))
        rows = data["defaults"]["history"]["rows"]
        rows[:] = [copy.deepcopy(rows[0]) for _ in defaults.KIND_NAMES]
        for row, kind in zip(rows, defaults.KIND_NAMES):
            row["kind"]["value"] = kind
        text = section(report.render(data), 5)
        for kind in defaults.KIND_NAMES:
            with self.subTest(kind):
                self.assertTrue(lines_with(text, "  - Kind: {}. ".format(
                    defaults.KIND_NAMES[kind])))
        self.assertEqual(set(defaults.KIND_NAMES), {"default", "payment_delay", "rating_default"})
        self.assertTrue(lines_with(text, "  - Kind: rating default (a Rating of D). "))

    def test_bond_facts_are_shown_with_the_label_and_meaning_their_module_gives_them(self):
        lines = section(text_of("company"), 7).splitlines()
        for name, label in resolve.FACT_LABELS.items():
            with self.subTest(name):
                at = next(i for i, l in enumerate(lines)
                          if l.startswith("- **{}:** ".format(label)))
                if name in resolve.FACT_MEANINGS:
                    self.assertEqual(lines[at + 1], "  - What it means: {}".format(
                        resolve.FACT_MEANINGS[name]))
        self.assertLessEqual(set(resolve.FACT_MEANINGS), set(resolve.FACT_LABELS))
        self.assertIn("  - What it means: The coupon is the interest rate the Bond pays.", lines)

    def test_risk_reasons_are_shown_as_the_scorer_wrote_them_never_reworded(self):
        data = copy.deepcopy(bundle_of("nbfc_everything"))
        said = "SYNTHETIC: the words rating_gap and not_found stay as written."
        data["risk"]["breakdown"][0]["reason"] = said
        data["data_coverage"]["sections"][0]["reason"] = said
        text = report.render(data)
        self.assertTrue(lines_with(section(text, 9), "| {} |".format(said)))
        self.assertTrue(lines_with(text, "  - Bond facts: ", said))

    def test_an_id_missing_from_a_name_table_gives_a_plain_name_not_a_traceback(self):
        saved = dict(signals.TITLES)
        self.addCleanup(signals.TITLES.update, saved)
        del signals.TITLES["rating_gap"]
        text = report.render(bundle_of("nbfc_everything"))
        self.assertIn("- **rating gap:** ", text)


class MissingKindsTest(unittest.TestCase):
    """Stated, Not found and unread (not checked or error) are told apart in one way."""

    def changed(self, name, edit):
        data = copy.deepcopy(bundle_of(name))
        edit(data)
        return data

    def test_an_error_status_is_unread_in_the_checklist_and_the_source_list(self):
        def edit(data):
            data["ratings"]["crisil"]["rating"] = {"value": None, "source_url": None,
                                                   "fetched_at": None, "status": "error"}
            del data["rating_ages"]["crisil"]  # an unread Rating has no age
            data["rating_comparison"]["pairs"] = []  # and is not compared
            data["fields"]["maturity"] = {"value": None, "source_url": None,
                                          "fetched_at": None, "status": "error"}
        text = report.render(self.changed("nbfc_everything", edit))
        nine, ten = section(text, 9), section(text, 10)
        self.assertRegex(nine, r"Check the Ratings of [^\n]*CRISIL[^\n]*not checked")
        self.assertRegex(nine, r"Check the Bond facts that were not checked \([^)]*Maturity")
        unread = ten.split("### What was not checked")[1].split("### What was searched")[0]
        self.assertIn("Rating from CRISIL", unread)
        self.assertIn("Maturity date", unread)

    def test_a_fact_that_was_not_found_is_not_called_unread(self):
        def edit(data):
            data["fields"]["coupon"] = {"value": None, "fetched_at": "2026-12-15",
                                        "source_url": "https://www.indiabondinfo.nsdl.com/x",
                                        "status": "not_found"}
        text = report.render(self.changed("nbfc_everything", edit))
        nine, ten = section(text, 9), section(text, 10)
        self.assertRegex(nine, r"Check the Bond facts that were not found \(Coupon\)")
        self.assertNotRegex(nine, r"not checked \([^)]*Coupon")
        self.assertNotIn("Coupon", ten.split("### What was not checked")[1])
        self.assertIn("**Coupon:** Not found", section(text, 7))

    def test_a_government_bond_does_not_list_company_facts_as_unread(self):
        ten = section(text_of("government"), 10)
        self.assertNotIn("Issuer business", ten)
        self.assertNotIn("Issuer ownership", ten)
        self.assertNotIn("issuer business", ten)

    def test_a_field_the_page_did_not_state_is_not_called_unavailable(self):
        text = section(text_of("company"), 1)
        self.assertIn("Watch: Not stated", text)
        self.assertNotIn("Watch: Not checked", text)
        self.assertNotIn("Ratings Rating", text_of("nothing_checked"))
        self.assertNotIn("Ratings Rating", section(text_of("nothing_checked"), 10))


class DatedAndLabelledTest(unittest.TestCase):
    def test_the_header_issuer_lines_are_labelled_agent_found_with_their_quote(self):
        data = bundle_of("company")
        head = report.render(data).split("## Part 1")[0]
        for key, label in (("issuer_name", "Issuer"), ("issuer_type", "Issuer type")):
            field = data["fields"][key]
            line = next(l for l in head.splitlines() if l.startswith("- {}: ".format(label)))
            self.assertIn("Agent-found", line)
            self.assertIn('"{}"'.format(field["quote"]), line)
            self.assertIn(field["source_url"], line)

    def test_worked_out_lines_say_so_and_carry_dates(self):
        text = text_of("nbfc_everything")
        pair = next(l for l in section(text, 3).splitlines() if "Notch gap:" in l)
        self.assertIn("worked out from the Ratings above", pair)
        self.assertEqual(len(re.findall(r"fetched \d{4}-\d{2}-\d{2}", pair)), 2)
        change = next(l for l in section(text, 2).splitlines() if "Change from" in l)
        self.assertIn("worked out from the Ratings", change)

    def test_the_risk_table_evidence_carries_fetch_dates(self):
        for line in section(text_of("nbfc_everything"), 9).splitlines():
            if line.startswith("|") and "<http" in line:
                self.assertRegex(line, r"fetched \d{4}-\d{2}-\d{2}")

    def test_a_check_item_that_repeats_a_number_points_back_to_its_section(self):
        for name in cases.CASES:
            tail = section(text_of(name), 9).split("### Before you buy, check these")[1]
            for line in tail.splitlines():
                if line.startswith("- ") and re.search(r"\d", line):
                    with self.subTest(name=name, line=line[:60]):
                        self.assertRegex(line, r"See section \d")

    def test_data_as_of_says_utc(self):
        self.assertRegex(text_of("company"), r"- Data as of: \d{4}-\d{2}-\d{2} \(UTC\)")


class ScaleTest(unittest.TestCase):
    def test_no_hidden_scale_position_is_printed_beside_a_rating(self):
        from analyze import scale
        checked = 0
        for name in cases.CASES:
            data, text = bundle_of(name), text_of(name)
            for rated in data["ratings"].values():
                field = rated.get("rating")
                if field and field["status"] in bundle.HAS_VALUE:
                    parsed = scale.parse_symbol(field["value"])
                    if parsed:
                        checked += 1
                        position = parsed[1]
                        self.assertNotRegex(text, re.escape(field["value"])
                                            + r"[^\w\n]{0,4}" + str(position) + r"(?!\d)",
                                            field["value"])
        self.assertGreater(checked, 3)


class FileModeTest(unittest.TestCase):
    def test_the_saved_report_is_readable_like_any_file_the_user_makes(self):
        import os
        import stat
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = report.save("text\n", "x.md", tmp)
            umask = os.umask(0)
            os.umask(umask)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o666 & ~umask)



class ExactLinesTest(unittest.TestCase):
    """A value is printed as it is: no character is added in front of it."""

    def test_a_bond_fact_line_is_exactly_label_value_label_quote_source(self):
        data = bundle_of("company")
        text = section(report.render(data), 7)
        field = data["fields"]["coupon"]
        wanted = ('- **Coupon:** {}. Agent-found. Quote: "{}". Source: <{}> (fetched {}).'.format(
            field["value"].rstrip(". "), field["quote"], field["source_url"],
            field["fetched_at"][:10]))
        self.assertIn(wanted, text.splitlines())

    def test_a_figure_line_starts_with_the_figure_itself(self):
        for name in ("figures_company", "figures"):
            data = bundle_of(name)
            text = section(report.render(data), 4)
            for metric in data["financials"]["metrics"]:
                if metric["state"] == "found":
                    with self.subTest(name=name, metric=metric["id"]):
                        self.assertTrue(any(l.startswith("- **{}:** {}. Agent-found. Period end: {}."
                                                         .format(metric["label"], metric["value"],
                                                                 metric["period_end"]))
                                            for l in text.splitlines()))

    def test_no_value_has_a_character_added_in_front_of_it(self):
        for name in cases.CASES:
            data, text = bundle_of(name), text_of(name)
            values = [f["value"] for f in data["fields"].values() if f["status"] in bundle.HAS_VALUE]
            for rated in data["ratings"].values():
                values += [f["value"] for f in rated.values()
                           if f["status"] in bundle.HAS_VALUE and isinstance(f["value"], str)]
            for value in values:
                with self.subTest(name=name, value=value[:30]):
                    self.assertNotIn("\\" + value[:3], text)
                    self.assertRegex(text, r"(?:: |\*\* |\*\*: ){}".format(re.escape(value[:12])))

    def test_a_marker_that_could_start_a_line_is_still_neutralised_only_when_real(self):
        self.assertEqual(report._safe_text("8.15% p.a."), "8.15% p.a.")
        self.assertEqual(report._safe_text("1.4 times"), "1.4 times")
        self.assertEqual(report._safe_text("2.5%"), "2.5%")
        self.assertEqual(report._safe_text("1. item"), "\\1. item")
        self.assertEqual(report._safe_text("# Heading"), "\\# Heading")
        self.assertEqual(report._safe_text("- item"), "\\- item")
        self.assertEqual(report._safe_text("---"), "\\---")
        self.assertEqual(report._safe_text("-5%"), "-5%")


if __name__ == "__main__":
    unittest.main()


class RecheckReminderTest(unittest.TestCase):
    """User request 2026-12-19: Ratings and financials change after a Reader buys, so the report
    and the chat summary remind the Reader to run the check again about every three months. It is
    a reminder to check, never advice on what to do with the Bond."""

    def test_the_risk_summary_ends_with_the_reminder_after_the_checklist(self):
        for name in cases.CASES:
            tail = section(text_of(name), 9).split("### Before you buy, check these")[1]
            self.assertIn(report.RECHECK, tail, name)
            self.assertNotRegex(report.RECHECK, r"\d")

    def test_the_summary_holds_the_reminder(self):
        for name in cases.CASES:
            self.assertIn(report.RECHECK, report.summary(bundle_of(name)), name)

    def test_the_reminder_passes_the_advice_screen(self):
        self.assertEqual(screen.advice_matches(report.RECHECK), [])


class RatingGradeBlockTest(unittest.TestCase):
    """User request 2026-12-20: a short "How to read a Rating" block near the top of the report,
    with the fixed long-term scale and one fact line about this Bond's lowest long-term Rating."""

    ISSUER_ROWS = ("| AAA |", "| AA |", "| A |", "| BBB |", "| BB |", "| B |", "| C |", "| D |")

    def graded(self, rating, name="company", agency="icra"):
        data = copy.deepcopy(bundle_of(name))
        if rating is None:
            data["ratings"][agency]["rating"] = copy.deepcopy(
                data["ratings"]["acuite"]["rating"])  # a field never checked
            data["rating_ages"].pop(agency, None)
        else:
            data["ratings"][agency]["rating"]["value"] = rating
        return data

    def fact_line(self, data):
        lines = [x for x in report.render(data).splitlines()
                 if x.startswith("This Bond's lowest long-term Rating") or
                 x.startswith("No readable long-term Rating was found")]
        self.assertEqual(len(lines), 1, lines)
        return lines[0]

    def test_each_grade_case_states_its_grade_and_links_the_rating_source(self):
        url = bundle_of("company")["ratings"]["icra"]["rating"]["source_url"]
        for rating, grade in (("[ICRA]AAA", "investment grade"), ("[ICRA]BBB-", "investment grade"),
                              ("[ICRA]BB+", "below investment grade"),
                              ("[ICRA]D", "default grade")):
            with self.subTest(rating):
                line = self.fact_line(self.graded(rating))
                self.assertIn("is {} by ICRA: {}.".format(rating, grade), line)
                self.assertIn("<{}>".format(url), line)

    def test_no_readable_long_term_rating_says_the_grade_is_not_stated(self):
        line = self.fact_line(self.graded(None))
        self.assertIn("No readable long-term Rating was found, so the grade is not stated.", line)
        self.assertNotIn("investment grade", line)

    def test_the_lowest_rating_across_agencies_is_the_one_used(self):
        data = bundle_of("nbfc_everything")  # CRISIL AA- and [ICRA]A
        self.assertIn("is [ICRA]A by ICRA: investment grade.", self.fact_line(data))

    def test_the_block_is_the_fixed_table_before_section_one(self):
        for name in cases.CASES:
            if name == "government":
                continue
            text = text_of(name)
            with self.subTest(name):
                block = text.index("How to read a Rating")
                self.assertLess(block, text.index("## Part 1: Issuer"))
                self.assertLess(block, text.index(" 1. Ratings"))
                self.assertGreater(block, text.index("- Data coverage:"))
                self.assertIn("| Rating | What it means | Grade |", text)
                for row in self.ISSUER_ROWS:
                    self.assertIn(row, text)
                self.assertIn("BBB- is the lowest investment grade", text)
                self.assertIn("not advice and not a guarantee", text)
                self.assertIn("CRISIL AAA", text)

    def test_a_government_bond_has_no_block_and_still_renders(self):
        text = text_of("government")
        self.assertNotIn("How to read a Rating", text)
        self.assertIn("credit analysis does not apply", text.lower())

    def test_the_block_holds_no_digit_and_no_advice_wording(self):
        block = report.RATING_GRADE_BLOCK
        self.assertNotRegex(block, r"\d")
        self.assertEqual(screen.advice_matches(block), [])
        for name in cases.CASES:
            self.assertEqual(screen.advice_matches(text_of(name)), [], name)

    def test_the_summary_is_still_short(self):
        for name in cases.CASES:
            self.assertTrue(5 <= len(report.summary(bundle_of(name)).splitlines()) <= 10, name)

    def test_the_graders_pass_on_a_report_with_the_block(self):
        sys.path.insert(0, os.path.join(os.path.dirname(cases.TESTS), "evals"))
        import graders
        for name in ("company", "nbfc_everything", "bank", "nothing_checked"):
            data, text = bundle_of(name), text_of(name)
            with self.subTest(name):
                self.assertTrue(graders.no_invented_numbers(data, text).ok)
                self.assertTrue(graders.no_advice(text, data).ok)
                self.assertTrue(graders.source_on_numbers(text).ok)


class NotAGuaranteeParagraphTest(unittest.TestCase):
    """User request 2026-12-20: after the grade line, a fixed paragraph with four past cases where
    an investment grade Rating came before trouble. Neutral facts, each line with its sources."""

    ISSUERS = ("IL&FS Financial Services", "Reliance Infrastructure", "Kinara Capital",
               "Yes Bank")

    def lines(self, text):
        start = text.index("An investment grade Rating is not a guarantee.")
        end = text.index(report.RATING_GRADE_NOTE)
        return text[start:end].strip().splitlines()

    def test_every_report_but_government_has_it_between_the_fact_line_and_the_note(self):
        for name in cases.CASES:
            if name == "government":
                continue
            text = text_of(name)
            with self.subTest(name):
                at = text.index("An investment grade Rating is not a guarantee.")
                self.assertGreater(at, max(text.find("This Bond's lowest long-term Rating"),
                                           text.find("No readable long-term Rating was found")))
                self.assertLess(at, text.index(report.RATING_GRADE_NOTE))
                self.assertLess(at, text.index("## Part 1: Issuer"))
        self.assertNotIn("not a guarantee.\n- IL&FS", text_of("government"))
        self.assertNotIn("IL&FS", text_of("government"))

    def test_each_of_the_four_lines_names_its_issuer_and_has_a_source_link(self):
        found = [x for x in self.lines(text_of("company")) if x.startswith("- ")]
        self.assertEqual(len(found), 4)
        for line, issuer in zip(found, self.ISSUERS):
            self.assertIn(issuer, line)
            self.assertRegex(line, r"<https://[^>]+> \(fetched \d{4}-\d{2}-\d{2}\)")

    def test_yes_bank_is_written_down_and_never_called_a_default(self):
        line = [x for x in self.lines(text_of("company")) if "Yes Bank" in x][0]
        self.assertIn("written down", line)
        self.assertNotRegex(line.lower(), r"default|fraud")

    def test_the_paragraph_is_neutral_and_the_graders_pass(self):
        sys.path.insert(0, os.path.join(os.path.dirname(cases.TESTS), "evals"))
        import graders
        for name in ("company", "nbfc_everything", "nothing_checked"):
            text, data = text_of(name), bundle_of(name)
            with self.subTest(name):
                self.assertEqual(screen.advice_matches("\n".join(self.lines(text))), [])
                self.assertTrue(graders.no_invented_numbers(data, text).ok,
                                graders.no_invented_numbers(data, text).reasons)
                self.assertTrue(graders.no_advice(text, data).ok)
                self.assertTrue(graders.source_on_numbers(text).ok,
                                graders.source_on_numbers(text).reasons)

    def test_dates_are_plain_digits_and_the_grader_exempts_only_the_exact_constant(self):
        sys.path.insert(0, os.path.join(os.path.dirname(cases.TESTS), "evals"))
        import graders
        text, data = text_of("company"), bundle_of("company")
        for words in ("24 August 2018", "28 June 2018", "18 June 2025", "31 August 2019",
                      "AT1 (additional tier one) bonds"):
            self.assertIn(words, text)
        self.assertTrue(graders.no_invented_numbers(data, text).ok)
        changed = text.replace("24 August 2018", "25 August 2018")
        self.assertNotEqual(changed, text)
        flagged = graders.no_invented_numbers(data, changed)
        self.assertFalse(flagged.ok)
        self.assertTrue(any("25" in r for r in flagged.reasons), flagged.reasons)
        # a line that only resembles a line of the constant (a space added) is not exempt
        spaced = text.replace("on 28 June 2018.", "on 28 June 2018. ").replace(
            "28 June 2018", "29 June 2018")
        self.assertFalse(graders.no_invented_numbers(data, spaced).ok)
