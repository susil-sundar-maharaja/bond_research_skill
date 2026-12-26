"""SKILL.md and the reference files: the workflow the agent follows, the facts-file format it
must write (checked against what run.py accepts) and the no-advice wording (rules.md rule 1)."""

import contextlib
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(TESTS, os.pardir))
SCRIPTS = os.path.join(SKILL, "scripts")
REFERENCES = os.path.join(SKILL, "references")
sys.path.insert(0, SCRIPTS)

import check_wording  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from analyze import resolve  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

TODAY = datetime.date(2026, 12, 17)


def read(*path):
    with open(os.path.join(SKILL, *path), encoding="utf-8") as f:
        return f.read()


def text_files():
    names = ["SKILL.md"] + [os.path.join("references", n) for n in sorted(os.listdir(REFERENCES))]
    return [os.path.join(SKILL, n) for n in names]


class SkillMdTest(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")

    def test_it_has_agent_skills_frontmatter(self):
        match = re.match(r"---\n(.*?)\n---\n", self.text, re.S)
        self.assertIsNotNone(match)
        front = match.group(1)
        self.assertRegex(front, r"(?m)^name: indian-bond-analyzer$")
        description = re.search(r"(?m)^description: (.+)$", front).group(1)
        self.assertIn("ISIN", description)
        self.assertRegex(description.lower(), r"how safe")
        self.assertRegex(description.lower(), r"no (buy|advice)|not advice|without advice")
        self.assertLessEqual(len(description), 1024)

    def test_it_is_under_five_hundred_lines_and_not_a_stub(self):
        count = len(self.text.splitlines())
        self.assertLess(count, 500)
        self.assertGreater(count, 100)

    def test_every_reference_it_names_exists(self):
        names = set(re.findall(r"references/[A-Za-z0-9_.-]+", self.text))
        self.assertTrue(names)
        for name in names:
            with self.subTest(name):
                self.assertTrue(os.path.isfile(os.path.join(SKILL, name)), name)

    def test_every_reference_file_is_linked_from_it(self):
        for name in os.listdir(REFERENCES):
            with self.subTest(name):
                self.assertIn("references/" + name, self.text)

    def test_it_says_to_stop_on_a_failed_preflight_and_never_write_a_report_by_hand(self):
        lower = self.text.lower()
        self.assertIn("preflight", lower)
        self.assertIn("exit 3", lower)
        self.assertIn("no report", lower)
        self.assertRegex(lower, r"never write a report by hand")
        self.assertLess(lower.index("preflight"), lower.index("--found"))

    def test_it_forbids_guessing_advice_and_accusations(self):
        lower = self.text.lower()
        self.assertIn("never guess", lower)
        self.assertIn("never give buy, sell or hold advice", lower)
        self.assertRegex(lower, r"never (say|suggest|imply).{0,40}(fraud|lying|bribery)")

    def test_it_covers_translation_and_follow_up_questions(self):
        lower = self.text.lower()
        self.assertIn("translat", lower)
        for kept in ("rating symbols", "isins", "numbers", "urls", "exact quotes"):
            self.assertIn(kept, lower)
        self.assertRegex(lower, r"follow-up")
        self.assertIn("never edit", lower)

    def test_it_names_the_command_and_every_exit_code(self):
        self.assertIn("python3 <skill folder>/scripts/run.py", self.text)
        for code in range(0, 6):
            self.assertRegex(self.text, r"(?m)^\|? ?{} ?\|".format(code))

    def test_the_first_pass_is_not_a_result_and_the_notes_come_from_the_command(self):
        lower = self.text.lower()
        self.assertIn("first pass", lower)
        self.assertRegex(lower, r"first pass[^\n]*(not the result|never show)")
        self.assertIn("notes for the agent", lower)
        self.assertNotIn('prints "still to check"', lower)

    def test_commands_keep_files_in_the_reports_folder_of_the_readers_project(self):
        self.assertIn("--report-dir reports", self.text)
        self.assertIn("--out reports/bundle.json", self.text)
        self.assertIn("--found reports/facts.json", self.text)
        lower = self.text.lower()
        self.assertRegex(lower, r"run (it )?from the reader's project root")
        self.assertRegex(lower, r"never[^\n.]*(save|write)[^\n.]*skill folder")
        self.assertNotRegex(lower, r"run (it )?from the skill folder")

    def test_every_run_command_names_the_script_by_the_skill_folder(self):
        commands = re.findall(r"`(python3 [^`]*run\.py[^`]*)`", self.text)
        self.assertGreaterEqual(len(commands), 2)
        for command in commands:
            with self.subTest(command):
                self.assertTrue(command.startswith('python3 <skill folder>/scripts/run.py '))

    def test_no_document_for_the_agent_runs_a_script_by_a_bare_relative_path(self):
        for path in text_files():
            with self.subTest(os.path.basename(path)), open(path, encoding="utf-8") as f:
                self.assertNotIn("python3 scripts/", f.read())

    def test_the_agent_never_accepts_terms_or_solves_a_captcha_for_the_reader(self):
        lower = self.text.lower()
        self.assertRegex(lower, r"never accept[^\n]*(terms|cookie)")
        self.assertIn("do not use cdsl", lower)
        self.assertNotIn("accepting that site's terms, and go on", lower)

    def test_translation_adds_nothing_and_keeps_the_english_report(self):
        lower = self.text.lower()
        self.assertIn("add no claims", lower)
        self.assertIn("english report", lower)

    def test_it_asks_for_issuer_filings_quoted_verbatim_from_the_exchanges_and_regulators(self):
        start = self.text.index("`issuer_filings`")
        part = self.text[start:self.text.index("\n### ", start)].lower()
        for words in ("corporate announcements", "nse", "bse", "sebi", "rbi", "last 12 months",
                      "verbatim", "never summarise", "default history"):
            with self.subTest(words):
                self.assertIn(words, part)

    def test_it_asks_for_group_companies_with_a_quoted_relation_never_inferred(self):
        start = self.text.index("`group_entities`")
        part = self.text[start:self.text.index("\n### ", start)].lower()
        for words in ("parent", "offer document", "names both", "never infer", "via",
                      "one hop", "12 months", "verbatim", "group_entities_checked"):
            with self.subTest(words):
                self.assertIn(words, part)

    def test_it_asks_for_every_earlier_bond_and_every_ones_payments(self):
        start = self.text.index("`earlier_bonds`")
        part = self.text[start:self.text.index("\n### ", start)].lower()
        for words in ("nsdl india bond info", "nse", "bse", "outstanding debentures", "annexure",
                      "regulation 57", "every earlier bond", "earlier_bonds_complete",
                      "payments_checked", "defaults.events", "never say", "not counted"):
            with self.subTest(words):
                self.assertIn(words, part)

    def test_it_says_when_a_news_item_may_carry_a_signal(self):
        start = self.text.index("### News")
        part = self.text[start:self.text.index("\n## ", start)].lower()
        for words in ("signal", "news_names", "names the issuer", "wrongdoing", "never paraphrase",
                      "question", "exact headline", "not a judgement"):
            with self.subTest(words):
                self.assertIn(words, part)

    def test_it_forbids_the_agents_own_scraping_and_limits_the_effort(self):
        for words in ("Never write your own scraper", "`curl`", "User-Agent", "hidden API",
                      "Try each page at most twice", "no time limit"):
            with self.subTest(words=words):
                self.assertIn(words, self.text)

    def test_issue_size_is_every_tranche_and_quotes_are_never_shortened(self):
        for text in (self.text, read("references", "facts-file.md")):
            self.assertIn("all tranches of the ISIN", text)
            self.assertIn('never shorten a quote with "..."', text)

    def test_an_issue_size_is_never_added_up_and_a_dotted_headline_is_left_out(self):
        for text in (self.text, read("references", "facts-file.md")):
            self.assertIn("never add tranches up yourself", text)
            self.assertIn('headline that itself holds "..."', text)

    def test_the_published_references_do_not_point_at_unpublished_notes(self):
        self.assertIsNone(re.search(r"\bsource\.md\b", read("references", "sources.md")))

    def test_it_names_the_terms_of_the_glossary(self):
        for term in ("Reader", "Issuer type", "Agent-found", "Data coverage", "Trust signal",
                     "Stated purpose", "Credible outlet", "Not found", "Not checked"):
            with self.subTest(term):
                self.assertIn(term, self.text)


class WordingTest(unittest.TestCase):
    def test_skill_md_and_every_reference_pass_the_no_advice_check(self):
        files = text_files()
        self.assertGreaterEqual(len(files), 5)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_wording.main(files)
        self.assertEqual(code, 0, out.getvalue())

    def test_the_references_folder_holds_no_placeholder(self):
        self.assertNotIn(".gitkeep", os.listdir(REFERENCES))


def fenced_json(text):
    return [json.loads(body) for body in re.findall(r"```json\n(.*?)\n```", text, re.S)]


class FactsFileFormatTest(unittest.TestCase):
    """The format in references/facts-file.md must be what run.py accepts."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.example = json.loads(read("references", "example-facts.json"))

    def run_with(self, found, require_searches=False):
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        out = os.path.join(self.dir, "bundle.json")
        req = os.path.join(self.dir, "requirements.txt")
        with open(req, "w") as f:
            f.write("")
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([found["isin"], "--found", path, "--out", out, "--report-dir",
                             os.path.join(self.dir, "reports")], requirements_path=req,
                            fetcher=fetcher, today=TODAY,
                            require_searches=require_searches)
        self.assertEqual(code, 0, err.getvalue())
        with open(out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def test_the_example_file_passes_the_search_check_of_the_command_line(self):
        self.run_with(self.example, require_searches=True)

    def test_the_skill_tells_the_agent_to_search_everything_and_record_it(self):
        text = read("SKILL.md")
        for words in ("never stop while a topic has no search",
                      "Record only what you really did", "go and look", "every page of the list",
                      "never tell the Reader that a Bond is unrated when an exchange shows"):
            self.assertIn(words, text)

    def test_the_example_file_loads_and_gives_a_full_report(self):
        resolve.load_found(os.path.join(REFERENCES, "example-facts.json"))
        data = self.run_with(self.example)
        self.assertEqual(data["data_coverage"]["usable"], data["data_coverage"]["total"])
        self.assertEqual(data["warnings"], [])
        self.assertEqual([n for n in data["notes"] if "Still to check" in n], [])
        self.assertEqual(data["news"]["state"], "found")
        self.assertEqual(data["issue_purpose"]["stated"]["state"], "found")
        self.assertEqual(data["defaults"]["history"]["state"], "found")

    def test_the_example_values_are_marked_as_examples(self):
        text = read("references", "example-facts.json")
        self.assertNotIn("SYNTHETIC", text)
        quotes = re.findall(r'"quote": "([^"]*)"', text)
        self.assertTrue(quotes)
        self.assertTrue(all(q.startswith("EXAMPLE:") for q in quotes))

    def test_every_json_block_in_the_facts_file_doc_is_accepted_and_is_read(self):
        blocks = fenced_json(read("references", "facts-file.md"))
        base = {"isin": self.example["isin"], "fields": self.example["fields"]}
        baseline = self.run_with(base)
        self.assertGreaterEqual(len(blocks), 14)
        seen = set()
        for block in blocks:
            keys = set(block)
            if keys <= {"value", "source_url", "fetched_at", "status", "quote"}:
                continue  # the shape of one field
            seen |= keys
            with self.subTest(keys=sorted(keys)):
                # A block's fields add to (or replace some of) the example's fields.
                found = dict(base, **block)
                found["fields"] = dict(base["fields"], **block.get("fields", {}))
                data = self.run_with(found)
                for key in keys - {"rating_pages", "fields"}:
                    section = {"rating_history": "rating_history", "ratings": "ratings",
                               "trust_signals": "trust_signals", "defaults": "defaults",
                               "financials": "financials", "issue_purpose": "issue_purpose",
                               "news": "news", "stated_warnings": "stated_warnings",
                               "issuer_filings": "issuer_filings",
                               "issuer_filings_checked": "issuer_filings",
                               "group_entities": "group_entities",
                               "group_entities_checked": "group_entities",
                               "group_lists": "group_entities",
                               "earlier_bonds": "earlier_bonds",
                               "earlier_bonds_complete": "earlier_bonds",
                               "earlier_bonds_checked": "earlier_bonds",
                               "group_parent_checked": "group_entities",
                               "news_names": "news", "searches": "searches",
                               "exchange_ratings": "exchange_ratings"}[key]
                    self.assertNotEqual(data[section], baseline[section], key)
        self.assertEqual(seen, {"fields", "rating_pages", "ratings", "rating_history",
                                "trust_signals", "stated_warnings", "issuer_filings",
                                "issuer_filings_checked", "group_entities",
                                "group_entities_checked", "group_lists",
                                "group_parent_checked", "defaults",
                                 "earlier_bonds", "earlier_bonds_complete",
                                 "earlier_bonds_checked", "financials",
                                "issue_purpose", "news", "news_names",
                                "exchange_ratings", "searches"})

    def test_the_doc_names_every_top_level_key_the_code_reads(self):
        text = read("references", "facts-file.md")
        for key in sorted(resolve.RATING_KEYS) + ["fields"]:
            with self.subTest(key):
                self.assertRegex(text, r"(?m)^## `?{}".format(re.escape(key)) if key != "ratings"
                                 else r"(?m)^## ratings")



class BondFactsNoteTest(unittest.TestCase):
    """The note the script gives the agent says the same as SKILL.md about terms and CAPTCHAs."""

    def test_the_still_to_check_note_never_has_the_agent_accept_terms_for_the_reader(self):
        note = next(n for n in resolve.resolve("INE000000005", None, None, datetime.date(2026, 12, 17))[3]
                    if n.startswith("Still to check"))
        lower = note.lower()
        self.assertNotIn("accepting that site's terms", lower)
        self.assertNotIn("without waiting for a reply", lower)
        self.assertIn("never accept terms, cookie banners or sign-ins", lower)
        self.assertIn("do not use cdsl", lower)
        self.assertIn("not_checked", lower)


if __name__ == "__main__":
    unittest.main()
