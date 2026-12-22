"""Step 0 in SKILL.md, the browser reference, README, rules.md and ADR 0002 agree (ticket 20)."""

import os
import re
import unittest

SKILL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
ROOT = os.path.dirname(SKILL)


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def part(text, heading):
    level = heading.split(" ", 1)[0]
    rest = text.split("\n" + heading, 1)[1]
    return re.split(r"\n#{{1,{}}} ".format(len(level)), rest, maxsplit=1)[0]


class StepZeroTest(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL, "SKILL.md")
        self.step = part(self.text, "## Step 0")

    def test_the_browser_is_checked_before_any_search_and_the_first_pass(self):
        self.assertRegex(self.step, r"before the first pass and before any search")
        self.assertIn("A web search tool is not a browser", self.step)
        for action in ("open a page", "type", "click", "screenshot"):
            self.assertIn(action, self.step)
        self.assertLess(self.text.index("## Step 0"), self.text.index("first-pass"))

    def test_it_runs_the_setup_script_for_the_list_and_with_go_after_the_ok(self):
        commands = re.findall(r"`(python3 [^`]*setup_skill\.py[^`]*)`", self.step)
        self.assertEqual(len(commands), 1)
        self.assertTrue(commands[0].startswith('python3 <skill folder>/scripts/setup_skill.py '))
        self.assertIn("--go", self.step)
        self.assertRegex(self.step, r"(?i)ask once")

    def test_it_names_every_exit_code_of_the_setup(self):
        for code in ("0", "1", "2", "3", "4"):
            self.assertRegex(self.step, r"(?m)^\| {} \|".format(code))

    def test_a_refusal_or_a_failure_means_no_report(self):
        self.assertRegex(self.step, r"says no[^\n]*no report")
        self.assertIn("one website", self.step)  # that is not a setup failure

    def test_a_browser_only_the_reader_can_turn_on_is_said_not_asked(self):
        self.assertRegex(self.step, r"turned on in the app's settings[^\n]*stop")
        self.assertIn("full path of the new Python", self.step)

    def test_nothing_still_says_to_go_on_without_a_browser(self):
        self.assertNotIn("if you have no browser", self.text)

    def test_the_browser_reference_covers_each_agent(self):
        text = read(SKILL, "references", "browser-setup.md")
        for heading in ("## Antigravity", "## Codex", "## Claude Code"):
            with self.subTest(heading):
                self.assertIn("\n" + heading + "\n", text)
        self.assertNotIn("@latest", text)
        self.assertIn("mcp_config.json", text)
        self.assertRegex(text, r"(?i)other entries stay")


class DocumentsTest(unittest.TestCase):
    def setUp(self):
        self.part = part(read(SKILL, "SKILL.md"), "### Saved documents")

    def test_where_they_go_and_when_they_are_deleted(self):
        self.assertIn("reports/downloads/<ISIN>/", self.part)
        self.assertIn("python3 <skill folder>/scripts/downloads.py <ISIN>", self.part)
        self.assertRegex(self.part, r"deletes that folder")

    def test_the_reader_is_not_asked_for_each_and_none_is_saved_twice(self):
        self.assertRegex(self.part, r"(?i)never ask the Reader about each file")
        self.assertRegex(self.part, r"(?i)never save the same document twice")
        self.assertRegex(self.part, r"topic that is still open")

    def test_a_saved_file_is_not_read_as_a_failed_page(self):
        self.assertIn("net::ERR_ABORTED", self.part)


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "rules.md")),
                     "installed copy: these files stay in the repository")
class DecisionsTest(unittest.TestCase):
    def test_rules_and_adr_say_no_browser_no_report(self):
        rules = read(ROOT, "rules.md")
        self.assertRegex(rules, r"Preflight first[^\n]*browser[^\n]*no report")
        self.assertRegex(rules, r"no agent-specific tools or MCP servers\. One exception: Step 0")
        adr = read(ROOT, "docs", "adr", "0002-python-scripts-required-no-limited-mode.md")
        self.assertIn("No browser means no report", adr)

    def test_the_readme_says_what_is_needed_and_who_sets_it_up(self):
        readme = read(ROOT, "README.md")
        needs = part(readme, "## Requirements")
        for word in ("browser", "Google Chrome", "Node.js", "asks you once"):
            with self.subTest(word):
                self.assertIn(word, needs)
        self.assertNotIn("ideally in its own browser", readme)


if __name__ == "__main__":
    unittest.main()
