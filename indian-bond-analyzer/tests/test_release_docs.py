"""The README tells a new Reader how to install the skill in each agent."""

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "indian-bond-analyzer", "scripts"))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
        return handle.read()


def section(text, heading):
    return text.split("\n" + heading + "\n", 1)[1].split("\n## ", 1)[0]


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "README.md")),
                     "installed copy: the README stays in the repository")
class ReadmeTest(unittest.TestCase):
    def test_install_steps_for_each_agent(self):
        install = section(read("README.md"), "## Install")
        for agent, path in (("Claude Code", "~/.claude/skills"),
                            ("Codex", "~/.agents/skills"),
                            ("Antigravity", "~/.gemini/config/skills")):
            with self.subTest(agent=agent):
                part = install.split("### " + agent + "\n", 1)[1].split("\n### ", 1)[0]
                self.assertIn("cp -r indian-bond-analyzer " + path + "/", part)

    def test_opencode_is_not_a_supported_agent(self):
        self.assertNotIn("opencode", read("README.md").lower())

    def test_the_live_check_runs_weekly_without_secrets(self):
        text = read(os.path.join(".github", "workflows", "live-check.yml"))
        for words in ("schedule:", "workflow_dispatch:", "contents: read",
                      "persist-credentials: false", "working-directory: indian-bond-analyzer",
                      "python evals/live_check.py", "timeout-minutes:"):
            with self.subTest(words=words):
                self.assertIn(words, text)
        self.assertRegex(text, r'cron: "\d+ \d+ \* \* [0-6]"')
        self.assertNotIn("secrets.", text)

    def test_python_requirement_matches_preflight(self):
        import preflight
        version = ".".join(str(part) for part in preflight.MIN_PYTHON)
        self.assertIn("Python {} or newer".format(version),
                      section(read("README.md"), "## Requirements"))


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")), "not a git checkout")
class NotPublishedTest(unittest.TestCase):
    def test_real_infomerics_press_releases_stay_out_of_git(self):
        path = "indian-bond-analyzer/tests/fixtures/infomerics/any_release.pdf"
        code = subprocess.call(["git", "check-ignore", "-q", path], cwd=ROOT)
        self.assertEqual(code, 0, path + " would be committed")

    def ignored(self, path):
        return subprocess.call(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT) == 0

    def test_internal_working_files_stay_out_of_git(self):
        for path in (".scratch/x.md", "memory.md", "source.md",
                     "Indian bond analysis skill plan and architecture.md", "AGENTS.md",
                     "CLAUDE.md", "CODE_IMPROVEMENT_ADVISOR.md", "issues/prd.md",
                     "docs/agents/domain.md"):
            with self.subTest(path=path):
                self.assertTrue(self.ignored(path), path + " would be committed")

    def test_what_the_skill_refers_to_is_published(self):
        for path in ("README.md", "rules.md", "GLOSSARY.md",
                     "docs/adr/0001-respect-robots-txt-no-bypass.md",
                     "indian-bond-analyzer/SKILL.md"):
            with self.subTest(path=path):
                self.assertFalse(self.ignored(path), path + " would be left out")
