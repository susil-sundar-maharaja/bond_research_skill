"""The real Infomerics press releases are third-party documents, so they are not in git.

Get them from the links in fixtures/README.md. Without them the tests that need them skip.
"""

import os
import unittest

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "infomerics")
NAMES = ("capri_global_2025-05-09.pdf", "embassy_developments_2025-09-09.pdf",
         "trust_investment_2025-09-24.pdf")
PRESENT = all(os.path.exists(os.path.join(FOLDER, name)) for name in NAMES)
REASON = "real Infomerics PDFs are not in git; see tests/fixtures/README.md"
needed = unittest.skipUnless(PRESENT, REASON)


def read(name):
    """The bytes of one release, or b"" when it is absent (its tests are skipped)."""
    path = os.path.join(FOLDER, name)
    if not os.path.exists(path):
        return b""
    with open(path, "rb") as f:
        return f.read()
