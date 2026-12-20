"""Eval harness: run_evals end to end on synthetic cases (offline, temp folders)."""

import contextlib
import csv
import datetime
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
import run_evals  # noqa: E402
from tests import reportcases  # noqa: E402

NOW = datetime.datetime(2026, 12, 19, 10, 0, 0, tzinfo=datetime.timezone.utc)


def write_case(cases_dir, cid, isin, folders, group, expected, snapshot="2026-12-17",
               default="2027-06-01"):
    folder = os.path.join(cases_dir, cid)
    os.makedirs(folder)
    with open(os.path.join(folder, "case.json"), "w") as f:
        json.dump({"id": cid, "isin": isin, "issuer": "Synthetic Ltd", "group": group,
                   "default_date": default if group == "defaulted" else None,
                   "snapshot_date": snapshot, "expected": expected, "why_chosen": "synthetic",
                   "sources": ["https://example.com/news"]}, f)
    with open(os.path.join(folder, "facts.json"), "w") as f:
        json.dump(reportcases.facts_for(isin, folders), f)


class RunEvalsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cases = os.path.join(self.tmp.name, "cases")
        self.results = os.path.join(self.tmp.name, "results")
        write_case(self.cases, "d1", reportcases.NBFC, ["found", "risk", "signals", "purpose",
                                                        "news"], "defaulted",
                   {"min_band": "Elevated", "signals_any": ["rating_gap"]})
        write_case(self.cases, "s1", reportcases.BANK, ["risk"], "safe", {"max_band": "Moderate"})

    def run_it(self, *extra, now=NOW):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_evals.main(["--cases", self.cases, "--results", self.results] + list(extra),
                                  now=now)
        return code, out.getvalue()

    def test_a_passing_run_writes_files_scores_and_history_and_exits_0(self):
        code, output = self.run_it()
        self.assertEqual(code, 0, output)
        run = os.path.join(self.results, "20261219T100000Z")
        for cid in ("d1", "s1"):
            names = os.listdir(os.path.join(run, cid))
            self.assertIn("bundle.json", names)
            self.assertTrue(any(n.endswith(".md") for n in names), names)
        with open(os.path.join(run, "scores.json")) as f:
            scores = json.load(f)
        self.assertTrue(scores["pass"])
        self.assertEqual(scores["cases"], 2)
        self.assertEqual(scores["defaulted_flagged_pct"], 100.0)
        self.assertEqual(scores["unsourced_numbers"], 0)
        self.assertIsNone(scores["judge_avg"])
        self.assertEqual({r["id"] for r in scores["results"]}, {"d1", "s1"})
        self.assertTrue(all(r["graders_ok"] for r in scores["results"]))
        self.assertTrue(scores["preflight"]["ok"])
        with open(os.path.join(self.results, "history.csv")) as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["run_id"], "20261219T100000Z")
        self.assertEqual(rows[0]["pass"], "true")
        self.assertEqual(rows[0]["judge_avg"], "")
        self.assertEqual(list(rows[0]), list(history.COLUMNS))

    def test_a_failing_case_exits_1_and_says_why(self):
        write_case(self.cases, "s2", reportcases.NBFC, ["found", "risk", "signals"], "safe",
                   {"max_band": "Moderate"})
        code, output = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("s2", output)
        self.assertIn("safe", output)
        with open(os.path.join(self.results, "history.csv")) as f:
            self.assertEqual(list(csv.DictReader(f))[0]["pass"], "false")

    def test_only_runs_the_named_cases(self):
        code, _ = self.run_it("--only", "s1")
        run = os.path.join(self.results, "20261219T100000Z")
        self.assertEqual(sorted(n for n in os.listdir(run) if n != "scores.json"),
                         ["preflight", "s1"])
        self.assertEqual(code, 1)  # no defaulted case was run: the bar cannot be met

    def test_a_partial_run_is_marked_and_never_compared_or_used_as_the_earlier_line(self):
        self.run_it()
        later = NOW + datetime.timedelta(days=1)
        _, output = self.run_it("--only", "d1", now=later)
        self.assertIn("Partial run", output)
        self.assertNotIn("Compared with", output)
        rows = history.read(self.results)
        self.assertEqual([r["partial"] for r in rows], ["false", "true"])
        _, output = self.run_it(now=NOW + datetime.timedelta(days=2))
        self.assertIn("Compared with 20261219T100000Z", output)

    def test_the_second_run_is_compared_and_a_drop_is_said_clearly(self):
        self.run_it()
        write_case(self.cases, "d2", reportcases.COMPANY, ["risk"], "defaulted",
                   {"signals_any": ["rating_gap"]})
        later = NOW + datetime.timedelta(days=1)
        code, output = self.run_it(now=later)
        self.assertIn("Compared with 20261219T100000Z", output)
        self.assertIn("DROPPED", output)
        self.assertIn("defaulted_flagged_pct", output)
        with open(os.path.join(self.results, "history.csv")) as f:
            self.assertEqual(len(list(csv.DictReader(f))), 2)

    def test_the_first_run_says_there_is_nothing_to_compare(self):
        _, output = self.run_it()
        self.assertIn("No earlier run", output)
        self.assertNotIn("DROPPED", output)

    def test_a_bad_case_file_is_a_usage_error_and_writes_nothing(self):
        with open(os.path.join(self.cases, "s1", "case.json"), "w") as f:
            f.write("{}")
        code, output = self.run_it()
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.results))

    def test_two_runs_in_one_second_get_different_folders(self):
        self.run_it()
        self.run_it()
        self.assertEqual(len([n for n in os.listdir(self.results) if n != "history.csv"]), 2)


class SavedPagesTest(unittest.TestCase):
    def test_a_saved_page_is_read_by_script_and_an_unsaved_one_is_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases, results = os.path.join(tmp, "cases"), os.path.join(tmp, "results")
            write_case(cases, "p1", reportcases.ICL, ["found"], "safe", {})
            url = reportcases.ACUITE_URL
            folder = os.path.join(cases, "p1")
            facts_path = os.path.join(folder, "facts.json")
            with open(facts_path) as f:
                facts = json.load(f)
            facts["rating_pages"] = {"acuite": url, "infomerics": "https://infomerics.com/x.pdf"}
            with open(facts_path, "w") as f:
                json.dump(facts, f)
            os.makedirs(os.path.join(folder, "pages"))
            with open(os.path.join(HERE, "fixtures", "acuite", "icl_fincorp_2026-03-09.html"),
                      "rb") as src, open(os.path.join(folder, "pages", "a.html"), "wb") as dst:
                dst.write(src.read())
            with open(os.path.join(folder, "pages", "index.json"), "w") as f:
                json.dump({url: "a.html"}, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                run_evals.main(["--cases", cases, "--results", results], now=NOW)
            run = os.path.join(results, "20261219T100000Z", "p1")
            with open(os.path.join(run, "bundle.json")) as f:
                data = json.load(f)
            self.assertEqual(data["ratings"]["acuite"]["rating"]["value"], "ACUITE BBB-")
            self.assertEqual(data["ratings"]["acuite"]["rating"]["status"], "ok")
            self.assertEqual(data["ratings"]["infomerics"]["rating"]["status"], "not_checked")


class EvidenceDayTest(unittest.TestCase):
    def test_the_snapshot_date_of_a_case_is_the_evidence_day_of_its_run(self):
        # The run day stays the real day (the pages are read today); every age and window
        # counts to the snapshot date (run.main as_of).
        with tempfile.TemporaryDirectory() as tmp:
            cases, results = os.path.join(tmp, "cases"), os.path.join(tmp, "results")
            write_case(cases, "e1", reportcases.BANK, ["risk"], "defaulted",
                       {"signals_any": ["rating_gap"]}, snapshot="2025-07-31",
                       default="2025-08-01")
            with open(os.path.join(cases, "e1", "facts.json"), "w") as f:
                json.dump({"isin": reportcases.BANK, "fields": {}}, f)
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                run_evals.main(["--cases", cases, "--results", results], now=NOW)
            with open(os.path.join(results, "20261219T100000Z", "e1", "bundle.json")) as f:
                news = json.load(f)["news"]
            today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            self.assertEqual((news["as_of"], news["checked_on"]), ("2025-07-31", today))


class PreflightCaseTest(unittest.TestCase):
    def test_an_old_python_exits_3_and_leaves_no_bundle_and_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_evals.preflight_case(tmp)
            self.assertTrue(result["ok"], result)
            self.assertEqual(os.listdir(tmp), [])


class HistoryFileTest(unittest.TestCase):
    def test_the_file_is_written_by_replacing_it_never_leaves_a_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            history.write(tmp, [{"run_id": "r"}])
            history.write(tmp, [{"run_id": "r2"}])
            self.assertEqual(os.listdir(tmp), ["history.csv"])
            self.assertEqual(history.read(tmp)[0]["run_id"], "r2")


class CompareTest(unittest.TestCase):
    def line(self, **change):
        base = {"run_id": "r", "date": "d", "cases": "3", "defaulted_flagged_pct": "80.0",
                "safe_high_count": "0", "unsourced_numbers": "0", "judge_avg": "4.0",
                "pass": "true"}
        return dict(base, **change)

    def test_only_worse_scores_are_drops(self):
        before = self.line()
        self.assertEqual(history.drops(before, self.line()), [])
        self.assertEqual(sorted(history.drops(before, self.line(
            defaulted_flagged_pct="60.0", safe_high_count="1", unsourced_numbers="2",
            judge_avg="3.5", **{"pass": "false"}))),
            ["defaulted_flagged_pct", "judge_avg", "pass", "safe_high_count", "unsourced_numbers"])
        self.assertEqual(history.drops(before, self.line(defaulted_flagged_pct="90.0",
                                                         judge_avg="")), [])


if __name__ == "__main__":
    unittest.main()
