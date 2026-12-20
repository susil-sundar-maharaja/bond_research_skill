"""Eval harness: the rubric and README keep the project's wording rules."""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
for sub in ("evals", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, sub))

import judge  # noqa: E402


class DocsTest(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, "evals", name), encoding="utf-8") as f:
            return f.read()

    def test_the_rubric_names_every_criterion_and_all_five_scores(self):
        text = self.read("judge-rubric.md")
        for key in judge.CRITERIA:
            self.assertIn("`{}`".format(key), text)
        for score in "12345":
            self.assertIn("| {} |".format(score), text)

    def test_no_advice_wording_in_the_rubric_or_readme(self):
        paths = [os.path.join(ROOT, "evals", n) for n in ("judge-rubric.md", "README.md")]
        done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_wording.py")]
                              + paths, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_the_readme_says_how_to_run_the_weekly_check_by_hand(self):
        text = self.read("README.md")
        self.assertIn("python evals/live_check.py", text)
        self.assertIn("by hand", text)


if __name__ == "__main__":
    unittest.main()
