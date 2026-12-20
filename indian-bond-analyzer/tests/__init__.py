"""Block the network for the whole test run (rules.md: no live calls in unit tests).

Loaded only when tests run as a package: python3 -m unittest discover -s tests -t .
Subprocesses inherit the block through PYTHONPATH (not if started with -I, -E or -S).
"""

import os
import runpy

_GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard")

runpy.run_path(os.path.join(_GUARD, "sitecustomize.py"))
os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [_GUARD, os.environ.get("PYTHONPATH")]))

# run.py also writes the report into the current directory by default. Tests that call it without
# --report-dir must not leave reports in the project folder: work from a throwaway folder.
import atexit  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

_WORKDIR = tempfile.mkdtemp(prefix="bond-tests-")
atexit.register(shutil.rmtree, _WORKDIR, True)
os.chdir(_WORKDIR)
