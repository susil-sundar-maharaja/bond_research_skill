import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import preflight  # noqa: E402


def write_requirements(directory, text):
    path = os.path.join(directory, "requirements.txt")
    with open(path, "w") as f:
        f.write(text)
    return path


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_passes_on_current_python_with_empty_requirements(self):
        req = write_requirements(self.tmp.name, "# none yet\n\n")
        self.assertEqual(preflight.check(sys.version_info, req), [])

    def test_python_3_12_and_newer_pass(self):
        req = write_requirements(self.tmp.name, "")
        for version in [(3, 12, 0), (3, 13, 1), (3, 14, 0), (4, 0, 0)]:
            self.assertEqual(preflight.check(version, req), [], version)

    def test_python_older_than_3_12_fails(self):
        # User decision 2026-12-17: 3.10 is past end of life; 3.12 is the minimum (ADR 0002).
        req = write_requirements(self.tmp.name, "")
        for version in [(3, 9, 18), (3, 10, 14), (3, 11, 9)]:
            with self.subTest(version=version):
                (problem,) = preflight.check(version, req)
                self.assertIn("Python 3.12 or newer", problem)

    def test_python_3_9_fails_naming_found_version_and_fix(self):
        req = write_requirements(self.tmp.name, "")
        problems = preflight.check((3, 9, 18), req)
        self.assertEqual(len(problems), 1)
        self.assertIn("3.9.18", problems[0])
        self.assertIn("Python 3.12 or newer", problems[0])
        self.assertIn("python.org", problems[0])
        self.assertIn(sys.executable, problems[0])

    def test_missing_package_fails_naming_python_and_requirements(self):
        req = write_requirements(
            self.tmp.name, "# deps\n\nnot-a-real-pkg-xyz==1.2.3\n"
        )
        problems = preflight.check(sys.version_info, req)
        self.assertEqual(len(problems), 2)  # the package, then the install advice once
        self.assertIn("not-a-real-pkg-xyz==1.2.3", problems[0])
        self.assertIn(sys.executable, problems[1])
        self.assertIn(req, problems[1])
        self.assertNotIn("-m pip", problems[1])
        self.assertNotIn("pip install", problems[1])
        self.assertIn("exact interpreter", problems[1])

    def test_wrong_pinned_version_fails_naming_python_and_requirements(self):
        from importlib import metadata

        installed = metadata.version("pip")
        req = write_requirements(self.tmp.name, "pip==0.0.1\n")
        problems = preflight.check(sys.version_info, req)
        self.assertEqual(len(problems), 2)  # the package, then the install advice once
        self.assertIn("0.0.1", problems[0])
        self.assertIn(installed, problems[0])
        self.assertIn(sys.executable, problems[1])
        self.assertIn(req, problems[1])

    def test_install_advice_is_given_once_for_many_missing_packages(self):
        req = write_requirements(
            self.tmp.name, "not-a-real-pkg-aaa==1.0\nnot-a-real-pkg-bbb==2.0\npip==0.0.1\n"
        )
        problems = preflight.check(sys.version_info, req)
        text = "\n".join(problems)
        for name in ("not-a-real-pkg-aaa==1.0", "not-a-real-pkg-bbb==2.0", "0.0.1"):
            self.assertIn(name, text)
        self.assertEqual(text.count("Install the packages in"), 1)
        self.assertEqual(text.count("exact interpreter"), 1)
        self.assertTrue(problems[-1].startswith("Install the packages in"))

    def test_unsupported_line_and_missing_package_give_advice_once_and_last(self):
        req = write_requirements(self.tmp.name, "pkg>=1\nnot-a-real-pkg-xyz==1.0\n")
        problems = preflight.check(sys.version_info, req)
        self.assertEqual(len(problems), 3)
        self.assertIn("line not supported: pkg>=1", problems[0])
        self.assertIn("not-a-real-pkg-xyz==1.0", problems[1])
        self.assertTrue(problems[2].startswith("Install the packages in"))

    def test_matching_pinned_version_passes(self):
        from importlib import metadata

        req = write_requirements(
            self.tmp.name, "pip=={}\n".format(metadata.version("pip"))
        )
        self.assertEqual(preflight.check(sys.version_info, req), [])

    def test_unsupported_requirement_lines_are_reported(self):
        for line in ["pkg>=1.0", "pkg~=1.0", "-r other.txt", "pkg==1.0; python_version<'3.12'",
                     "pkg==1.0 --hash=sha256:abc", "pkg"]:
            req = write_requirements(self.tmp.name, line + "\n")
            problems = preflight.check(sys.version_info, req)
            self.assertEqual(len(problems), 1, line)
            self.assertIn("requirements.txt line not supported: " + line, problems[0])
            self.assertNotIn("Install the packages", problems[0])

    def test_extras_are_stripped_for_lookup(self):
        from importlib import metadata

        req = write_requirements(
            self.tmp.name, "pip[extra]=={}\n".format(metadata.version("pip"))
        )
        self.assertEqual(preflight.check(sys.version_info, req), [])

    def test_missing_requirements_file_is_a_clean_problem(self):
        path = os.path.join(self.tmp.name, "nope.txt")
        problems = preflight.check(sys.version_info, path)
        self.assertEqual(len(problems), 1)
        self.assertIn(path, problems[0])

    def test_paths_with_spaces_are_shown_whole(self):
        d = os.path.join(self.tmp.name, "my dir")
        os.mkdir(d)
        req = write_requirements(d, "not-a-real-pkg-xyz==1.0\n")
        problems = preflight.check(sys.version_info, req)
        self.assertIn('"' + req + '"', problems[-1])
        self.assertIn('"' + sys.executable + '"', problems[-1])

    def test_unknown_interpreter_is_said_plainly(self):
        from unittest import mock

        req = write_requirements(self.tmp.name, "not-a-real-pkg-xyz==1.0\n")
        for empty in ("", None):
            with mock.patch.object(sys, "executable", empty):
                problems = preflight.check(sys.version_info, req)
            self.assertIn("could not be found", problems[-1], repr(empty))
            self.assertNotIn('""', problems[-1])
            self.assertNotIn("None", problems[-1])


if __name__ == "__main__":
    unittest.main()
