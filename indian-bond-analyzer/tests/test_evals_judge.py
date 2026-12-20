"""Eval harness: judge.py (template and score), no API: the coding agent fills the files."""

import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
for sub in ("evals", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, sub))

import history  # noqa: E402
import judge  # noqa: E402

RUN = "20261219T100000Z"


def read_json(path):
    with open(path) as f:
        return json.load(f)


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.results = self.tmp.name
        self.run_dir = os.path.join(self.results, RUN)
        for cid in ("a", "b"):
            os.makedirs(os.path.join(self.run_dir, cid))
        os.makedirs(os.path.join(self.run_dir, "preflight"))
        scores = {"run_id": RUN, "date": "2026-12-19", "cases": 2, "defaulted_flagged_pct": 100.0,
                  "safe_high_count": 0, "unsourced_numbers": 0, "judge_avg": None, "pass": True,
                  "failures": [], "results": [], "preflight": {"ok": True, "reasons": []}}
        with open(os.path.join(self.run_dir, "scores.json"), "w") as f:
            json.dump(scores, f)
        history.append(self.results, scores)

    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = judge.main(list(argv) + ["--results", self.results])
        return code, out.getvalue() + err.getvalue()

    def fill(self, cid, marks, name="judge.json", grader="claude-code"):
        path = os.path.join(self.run_dir, cid, name)
        with open(path) as f:
            data = json.load(f)
        data["grader"] = grader
        for key, mark in zip(judge.CRITERIA, marks):
            data["scores"][key] = {"score": mark, "reason": "because"}
        with open(path, "w") as f:
            json.dump(data, f)

    def test_template_writes_one_skeleton_per_case_and_never_overwrites(self):
        code, _ = self.call("template", RUN)
        self.assertEqual(code, 0)
        with open(os.path.join(self.run_dir, "a", "judge.json")) as f:
            data = json.load(f)
        self.assertEqual(data["case_id"], "a")
        self.assertEqual(list(data["scores"]), list(judge.CRITERIA))
        self.assertIsNone(data["scores"][judge.CRITERIA[0]]["score"])
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "preflight", "judge.json")))
        self.fill("a", [5, 5, 5, 5, 5])
        self.call("template", RUN)
        self.assertEqual(read_json(os.path.join(self.run_dir, "a", "judge.json"))
                         ["scores"][judge.CRITERIA[0]]["score"], 5)
        self.call("template", RUN, "--hand")
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "a", "judge-hand.json")))

    def test_score_averages_updates_scores_json_and_the_history_line(self):
        self.call("template", RUN)
        self.fill("a", [5, 4, 5, 5, 4])  # 4.6
        self.fill("b", [3, 3, 4, 4, 3])  # 3.4
        code, output = self.call("score", RUN)
        self.assertEqual(code, 0, output)
        with open(os.path.join(self.run_dir, "scores.json")) as f:
            scores = json.load(f)
        self.assertAlmostEqual(scores["judge_avg"], 4.0)
        self.assertEqual(scores["judge"]["cases_graded"], 2)
        self.assertEqual(history.read(self.results)[0]["judge_avg"], "4.00")

    def test_a_bad_file_is_refused_and_nothing_is_updated(self):
        self.call("template", RUN)
        self.fill("a", [5, 5, 5, 5, 5])
        self.fill("b", [5, 5, 5, 5, 6])
        code, output = self.call("score", RUN)
        self.assertEqual(code, 1)
        self.assertIn("b", output)
        self.assertEqual(history.read(self.results)[0]["judge_avg"], "")
        self.fill("b", [5, 5, 5, 5, True])
        self.assertEqual(self.call("score", RUN)[0], 1)
        self.fill("b", [5, 5, 5, 5, 5], grader="gpt")
        self.assertEqual(self.call("score", RUN)[0], 1)
        self.fill("b", [5, 5, 5, 5, None])
        self.assertEqual(self.call("score", RUN)[0], 1)

    def test_a_reason_is_needed_for_every_score(self):
        self.call("template", RUN)
        self.fill("a", [5, 5, 5, 5, 5])
        path = os.path.join(self.run_dir, "a", "judge.json")
        data = read_json(path)
        data["scores"][judge.CRITERIA[1]]["reason"] = " "
        with open(path, "w") as f:
            json.dump(data, f)
        self.fill("b", [5, 5, 5, 5, 5])
        self.assertEqual(self.call("score", RUN)[0], 1)

    def test_agreement_is_the_mean_absolute_difference_of_hand_and_agent_grades(self):
        self.call("template", RUN)
        self.call("template", RUN, "--hand")
        self.fill("a", [5, 5, 5, 5, 5])
        self.fill("b", [4, 4, 4, 4, 4])
        self.fill("a", [5, 4, 5, 3, 5], name="judge-hand.json", grader="hand")  # differs by 0,1,0,2,0
        code, output = self.call("score", RUN)
        self.assertEqual(code, 0, output)
        scores = read_json(os.path.join(self.run_dir, "scores.json"))
        self.assertAlmostEqual(scores["judge"]["agreement_mean_abs_diff"], 0.6)
        self.assertEqual(scores["judge"]["agreement_cases"], 1)
        self.assertIn("0.60", output)

    def test_a_run_id_with_a_path_is_refused(self):
        for bad in ("../x", "a/b", "..", "a\\b"):
            for command in ("template", "score"):
                with self.subTest(bad=bad, command=command):
                    self.assertEqual(self.call(command, bad)[0], 1)

    def test_an_unknown_run_or_no_judge_file_is_an_error(self):
        self.assertEqual(self.call("score", "nope")[0], 1)
        self.assertEqual(self.call("score", RUN)[0], 1)  # no judge.json yet


if __name__ == "__main__":
    unittest.main()
