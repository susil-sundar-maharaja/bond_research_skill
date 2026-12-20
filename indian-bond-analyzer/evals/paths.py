"""Where things are, and the scripts/ folder on sys.path. Every eval module imports this first."""

import os
import sys

EVALS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EVALS)
SCRIPTS = os.path.join(ROOT, "scripts")
for folder in (EVALS, SCRIPTS):
    if folder not in sys.path:
        sys.path.insert(0, folder)
