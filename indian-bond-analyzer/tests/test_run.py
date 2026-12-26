import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(TESTS, os.pardir, "scripts"))
sys.path.insert(0, SCRIPTS)

import sections  # noqa: E402
import run  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def call(self, argv, **kwargs):
        err = io.StringIO()
        fetcher, self.web = make_fetcher({}, os.path.join(self.dir, "cache"))  # no real network
        kwargs.setdefault("fetcher", fetcher)
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main(argv, **kwargs)
        return code, err.getvalue()

    def test_command_line_run_writes_a_valid_bundle(self):
        result = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "run.py"), "INE000000005", "--out", self.out],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(self.out) as f:
            data = json.load(f)
        self.assertEqual(data["isin"], "INE000000005")
        sections.validate(data)

    def test_the_bundle_file_lists_its_parts_in_a_fixed_order(self):
        found = os.path.join(TESTS, "fixtures", "found", "INE296A07RS9.json")
        code, err = self.call(["INE296A07RS9", "--found", found, "--out", self.out],
                              requirements_path=self.req)
        self.assertEqual(code, 0, err)
        with open(self.out) as f:
            keys = list(json.load(f))
        self.assertEqual(keys, ["isin", "created_at", "fields", "name_mismatch", "ratings", "rating_history",
                                "rating_ages", "rating_comparison", "warnings", "notes", "defaults",
                                "trust_signals", "stated_warnings", "issuer_filings", "financials",
                                "issue_purpose", "news", "group_entities", "earlier_bonds",
                                "data_coverage", "risk", "exchange_ratings", "searches"])

    def test_old_python_stops_with_message_and_no_bundle(self):
        code, err = self.call(
            ["INE000000005", "--out", self.out],
            version_info=(3, 9, 0), requirements_path=self.req,
        )
        self.assertEqual(code, 3)
        self.assertIn("Python 3.12 or newer", err)
        self.assertFalse(os.path.exists(self.out))

    def test_missing_package_stops_naming_python_and_no_bundle(self):
        with open(self.req, "w") as f:
            f.write("not-a-real-pkg-xyz==1.0\n")
        code, err = self.call(
            ["INE000000005", "--out", self.out], requirements_path=self.req
        )
        self.assertNotEqual(code, 0)
        self.assertIn(self.req, err)
        self.assertIn(sys.executable, err)
        self.assertFalse(os.path.exists(self.out))

    def test_pypdf_is_not_imported_before_preflight_passes(self):
        with open(self.req, "w") as f:
            f.write("not-a-real-pkg-xyz==1.0\n")
        code = ("import sys; sys.path.insert(0, {!r}); import run; "
                "run.main(['INE000000005', '--out', {!r}], requirements_path={!r}); "
                "print('pypdf' in sys.modules)".format(SCRIPTS, self.out, self.req))
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(result.stdout.strip(), "False", result.stderr)

    def test_failed_preflight_deletes_a_stale_bundle(self):
        self.write_stale()
        code, _ = self.call(
            ["INE000000005", "--out", self.out],
            version_info=(3, 9, 0), requirements_path=self.req,
        )
        self.assertNotEqual(code, 0)
        self.assertFalse(os.path.exists(self.out))

    def test_wrong_argument_count_is_a_usage_error_with_no_bundle(self):
        for argv in ([], ["A", "B"]):
            code, err = self.call(argv + ["--out", self.out], requirements_path=self.req)
            self.assertNotEqual(code, 0)
            self.assertIn("usage", err.lower())
            self.assertFalse(os.path.exists(self.out))

    def write_stale(self):
        with open(self.out, "w") as f:
            json.dump({"isin": "OLD", "created_at": "2026-01-01T00:00:00+00:00", "fields": {}}, f)

    def test_exit_codes_usage_2_preflight_3_help_0(self):
        code, _ = self.call([], requirements_path=self.req)
        self.assertEqual(code, 2)
        code, _ = self.call(["I", "--out", self.out], version_info=(3, 9, 0), requirements_path=self.req)
        self.assertEqual(code, 3)
        with contextlib.redirect_stdout(io.StringIO()):
            code, _ = self.call(["--help"], requirements_path=self.req)
        self.assertEqual(code, 0)

    def test_stale_bundle_is_removed_on_usage_error(self):
        self.write_stale()
        code, _ = self.call(["A", "B", "--out", self.out], requirements_path=self.req)
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.out))

    def test_non_bundle_file_at_out_is_never_touched(self):
        cases = {"notes.txt": "my notes", "list.json": "[1, 2]", "other.json": '{"a": 1}'}
        for name, text in cases.items():
            out = os.path.join(self.dir, name)
            with open(out, "w") as f:
                f.write(text)
            for kwargs in ({"requirements_path": self.req},
                           {"requirements_path": self.req, "version_info": (3, 9, 0)}):
                code, err = self.call(["INE000000005", "--out", out], **kwargs)
                self.assertEqual(code, 1)
                self.assertIn("exists and is not a bundle; not overwriting", err)
                with open(out) as f:
                    self.assertEqual(f.read(), text)

    def test_directory_at_out_is_a_clean_error(self):
        code, err = self.call(["INE000000005", "--out", self.dir], requirements_path=self.req)
        self.assertEqual(code, 1)
        self.assertIn("directory", err)
        self.assertNotIn("Traceback", err)

    def test_empty_isin_fails_cleanly_with_no_bundle(self):
        self.write_stale()
        code, err = self.call(["", "--out", self.out], requirements_path=self.req)
        self.assertEqual(code, 4)
        self.assertIn("ISIN", err)
        self.assertFalse(os.path.exists(self.out))

    def test_write_failure_leaves_no_bundle_and_no_temp_files(self):
        self.write_stale()
        blocker = os.path.join(self.dir, "blocker")
        with open(blocker, "w") as f:  # a file where the folder should be
            f.write("x")
        out = os.path.join(blocker, "bundle.json")
        code, err = self.call(["INE000000005", "--out", out], requirements_path=self.req)
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertEqual(sorted(os.listdir(self.dir)), ["blocker", "bundle.json", "requirements.txt"])

    def test_successful_run_replaces_stale_bundle_and_leaves_no_temp_files(self):
        self.write_stale()
        code, _ = self.call(["INE000000005", "--out", self.out], requirements_path=self.req)
        self.assertEqual(code, 0)
        with open(self.out) as f:
            self.assertEqual(json.load(f)["isin"], "INE000000005")
        self.assertEqual(sorted(os.listdir(self.dir)), ["bundle.json", "requirements.txt"])

    def test_importing_run_repeatedly_does_not_grow_sys_path(self):
        self.call(["I", "--out", self.out], requirements_path=self.req)
        before = len(sys.path)
        self.call(["I", "--out", self.out], requirements_path=self.req)
        self.assertEqual(len(sys.path), before)


class OldPythonSyntaxTest(unittest.TestCase):
    def test_entry_files_parse_with_old_python_grammar(self):
        for name in ("preflight.py", "run.py", "setup_skill.py", "downloads.py"):
            with open(os.path.join(SCRIPTS, name)) as f:
                source = f.read()
            try:
                ast.parse(source, feature_version=(3, 7))
            except SyntaxError as e:
                self.fail("{} is not parseable by Python 3.7: {}".format(name, e))

    def test_entry_files_avoid_annotations_fstrings_and_walrus(self):
        banned = (ast.JoinedStr, ast.AnnAssign, ast.NamedExpr)
        for name in ("preflight.py", "run.py", "setup_skill.py", "downloads.py"):
            with open(os.path.join(SCRIPTS, name)) as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                self.assertNotIsInstance(node, banned, name)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.assertIsNone(node.returns, name)
                if isinstance(node, ast.arg):
                    self.assertIsNone(node.annotation, name)


class DeeplyNestedOutTest(unittest.TestCase):
    def test_an_out_file_nested_too_deep_to_read_is_refused_and_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "deep.json")
            with open(out, "w") as f:
                f.write("[" * 100000)
            err = io.StringIO()
            fetcher, _ = make_fetcher({}, os.path.join(tmp, "cache"))
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = run.main(["INE000000005", "--out", out], fetcher=fetcher)
            self.assertEqual(code, 1, err.getvalue())
            self.assertTrue(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
