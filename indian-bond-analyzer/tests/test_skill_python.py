"""run.py finds the skill's own virtual environment by itself (ticket 20)."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                                       "scripts"))
sys.path.insert(0, SCRIPTS)

import preflight  # noqa: E402
import run  # noqa: E402


class SkillPythonTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "my home")
        os.mkdir(self.home)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(preflight.HANDED_OVER, None)
        self.missing = os.path.join(tmp.name, "missing.txt")
        with open(self.missing, "w") as f:
            f.write("not-a-real-pkg-xyz==1.0\n")
        self.nothing = os.path.join(tmp.name, "nothing.txt")
        open(self.nothing, "w").close()

    def make_venv(self):
        folder = os.path.join(self.home, ".venvs", "indian-bond-analyzer")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", folder], check=True)
        return preflight.skill_python()

    def test_no_environment_means_no_skill_python(self):
        self.assertIsNone(preflight.skill_python())

    def test_the_environment_in_the_home_folder_is_found(self):
        python = self.make_venv()
        self.assertTrue(python.startswith(self.home), python)

    def test_the_windows_layout_is_found(self):
        path = os.path.join(preflight.skill_environment(), "Scripts", "python.exe")
        os.makedirs(os.path.dirname(path))
        open(path, "w").close()
        self.assertEqual(preflight.skill_python(), path)

    def test_a_python_without_the_packages_hands_the_run_over(self):
        python = self.make_venv()
        with mock.patch.object(run.subprocess, "call", return_value=4) as call:
            code = run.start(["INE1", "--out", "a b.json"], self.missing)
        self.assertEqual(code, 4)  # the exit code of the run that was handed over
        self.assertEqual(call.call_args[0][0],
                         [python, os.path.join(SCRIPTS, "run.py"), "INE1", "--out", "a b.json"])

    def test_a_python_that_passes_is_kept(self):
        self.make_venv()
        with mock.patch.object(run.subprocess, "call") as call, \
                mock.patch.object(run, "main", return_value=0) as main:
            self.assertEqual(run.start(["INE1"], self.nothing), 0)
        call.assert_not_called()
        main.assert_called_once()

    def test_a_run_is_handed_over_only_once(self):
        # The new environment has no packages either: it must stop with exit 3, not start again.
        python = self.make_venv()
        out = os.path.join(self.home, "bundle.json")
        code = "import sys; sys.path.insert(0, {!r}); import run; sys.exit(run.start({!r}, {!r}))"
        done = subprocess.run(
            [sys.executable, "-c", code.format(SCRIPTS, ["INE296A07RS9", "--out", out],
                                               self.missing)],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, run.EXIT_PREFLIGHT_FAILED, done.stderr)
        self.assertEqual(done.stderr.count("Preflight failed"), 1)
        self.assertIn(python, done.stderr)

    def test_an_environment_that_cannot_start_gives_the_normal_message(self):
        self.make_venv()
        err = io.StringIO()
        with mock.patch.object(run.subprocess, "call", side_effect=OSError("broken")), \
                mock.patch.object(sys, "stderr", err), \
                mock.patch.object(run, "main", return_value=3) as main:
            self.assertEqual(run.start(["INE1"], self.missing), 3)
        main.assert_called_once()

    def test_with_no_environment_the_only_advice_is_to_make_it(self):
        # A system Python often blocks pip, so the message must not also offer that way.
        advice = preflight.check(sys.version_info, self.missing)[-1]
        self.assertIn('virtual environment made at "{}"'.format(preflight.skill_environment()),
                      advice)
        self.assertNotIn("into the Python", advice)
        self.make_venv()
        advice = preflight.check(sys.version_info, self.missing)[-1]
        self.assertNotIn("virtual environment made at", advice)
        self.assertIn("into the Python", advice)

    def test_an_environment_with_an_old_python_is_to_be_made_again(self):
        (plain,) = preflight.check((3, 9, 18), self.missing)
        self.assertNotIn(preflight.skill_environment(), plain)
        with mock.patch.dict(os.environ, {preflight.HANDED_OVER: "1"}):
            (handed_over,) = preflight.check((3, 9, 18), self.missing)
        self.assertIn('make the virtual environment at "{}" again'.format(
            preflight.skill_environment()), handed_over)


if __name__ == "__main__":
    unittest.main()
