"""run.py makes the report too: one command, a bundle and a saved report, and nothing at all of
either when the run does not succeed (rules.md rule 6)."""

import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(TESTS, os.pardir, "scripts"))
sys.path.insert(0, SCRIPTS)

import report  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

FOUND = os.path.join(TESTS, "fixtures", "risk", "INE081A08314.json")
TODAY = datetime.date(2026, 12, 17)


class RunReportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.reports = os.path.join(self.dir, "reports")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def call(self, argv, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        kwargs.setdefault("fetcher", fetcher)
        kwargs.setdefault("requirements_path", self.req)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run.main(argv, **kwargs)
        return code, out.getvalue(), err.getvalue()

    def bundle(self):
        with open(self.out) as f:
            return json.load(f)

    def good(self, *extra):
        return self.call(["INE081A08314", "--found", FOUND, "--out", self.out,
                          "--report-dir", self.reports] + list(extra), today=TODAY)

    def test_one_run_writes_the_bundle_and_the_report_and_prints_path_and_summary(self):
        code, out, err = self.good()
        self.assertEqual(code, 0, err)
        with open(self.out) as f:
            data = json.load(f)
        path = os.path.join(self.reports, report.report_name(data))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), report.render(data))
        self.assertIn("Report saved: " + path, out)
        self.assertIn(report.summary(data), out)
        sections.validate(data)

    def test_the_report_goes_to_a_reports_folder_by_default(self):
        here = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, here)
        code, out, err = self.call(["INE081A08314", "--found", FOUND, "--out", self.out],
                                   today=TODAY)
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(os.path.join(self.dir, "reports")),
                         [report.report_name(self.bundle())])
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".md")], [])

    def test_a_run_with_things_still_missing_prints_the_notes_for_the_agent(self):
        code, out, err = self.call(["INE081A08314", "--out", self.out, "--report-dir",
                                    self.reports], today=TODAY)
        self.assertEqual(code, 0, err)
        self.assertIn("Notes for the agent", out)
        self.assertIn("Still to check", out)
        self.assertLess(out.index("Report saved"), out.index("Notes for the agent"))
        for note in self.bundle()["notes"]:
            self.assertIn(note, out)

    def test_a_failed_preflight_writes_no_bundle_and_no_report_and_makes_no_folder(self):
        code, out, err = self.good_with_old_python()
        self.assertEqual(code, 3)
        self.assertFalse(os.path.exists(self.out))
        self.assertFalse(os.path.exists(self.reports))
        self.assertEqual(out, "")
        self.assertIn("No report was produced", err)

    def good_with_old_python(self):
        return self.call(["INE081A08314", "--found", FOUND, "--out", self.out,
                          "--report-dir", self.reports], version_info=(3, 9, 0))

    def test_a_failed_preflight_leaves_an_existing_report_folder_untouched(self):
        os.makedirs(self.reports)
        code, _, _ = self.good_with_old_python()
        self.assertEqual(code, 3)
        self.assertEqual(os.listdir(self.reports), [])

    def test_every_other_failure_writes_no_report_either(self):
        cases = (([""], 4), (["INE000000005x"], 4), (["A", "B"], 2),
                 (["INE081A08314", "--found", os.path.join(self.dir, "missing.json")], 1))
        for argv, wanted in cases:
            with self.subTest(argv=argv):
                code, _, _ = self.call(argv + ["--out", self.out, "--report-dir", self.reports])
                self.assertEqual(code, wanted)
                self.assertFalse(os.path.exists(self.reports))
                self.assertFalse(os.path.exists(self.out))

    def test_a_report_that_cannot_be_saved_is_exit_one_and_leaves_no_bundle(self):
        with open(self.reports, "w") as f:  # a file where the folder should be
            f.write("x")
        code, out, err = self.good()
        self.assertEqual(code, 1)
        self.assertIn("Could not write the report", err)
        self.assertFalse(os.path.exists(self.out))
        self.assertNotIn("Traceback", err)

    def test_advice_wording_in_the_bundle_text_stops_the_run_with_nothing_written(self):
        original = report.render

        def refuse(data):
            raise report.ReportError("advice wording")
        report.render = refuse
        self.addCleanup(setattr, report, "render", original)
        code, _, err = self.good()
        self.assertEqual(code, 1)
        self.assertIn("advice wording", err)
        self.assertFalse(os.path.exists(self.out))
        self.assertFalse(os.path.exists(self.reports))

    def test_a_nested_out_and_report_dir_are_made_on_an_empty_folder(self):
        out = os.path.join(self.dir, "reports", "first-pass", "bundle.json")
        code, _, err = self.call(["INE081A08314", "--found", FOUND, "--out", out, "--report-dir",
                                  os.path.join(self.dir, "reports", "first-pass")], today=TODAY)
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "reports", "first-pass"))),
                         ["INE081A08314_2026-12-17.md", "bundle.json"])

    def test_nothing_is_made_when_the_preflight_or_the_usage_is_wrong(self):
        out = os.path.join(self.dir, "deep", "er", "bundle.json")
        for argv, kwargs in ((["INE081A08314", "--out", out], {"version_info": (3, 9, 0)}),
                             (["A", "B", "--out", out], {}),
                             ([""], {"out": True})):
            with self.subTest(argv=argv):
                if kwargs.pop("out", False):
                    argv = argv + ["--out", out]
                code, _, _ = self.call(argv, **kwargs)
                self.assertNotEqual(code, 0)
                self.assertFalse(os.path.exists(os.path.join(self.dir, "deep")))

    def test_the_docstring_names_the_report_option(self):
        self.assertIn("--report-dir", run.__doc__)
        self.assertIn("Report saved", run.__doc__)


if __name__ == "__main__":
    unittest.main()
