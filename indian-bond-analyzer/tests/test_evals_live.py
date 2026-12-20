"""Eval harness: the weekly live-source check, run only against a fake transport."""

import contextlib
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

import live_check  # noqa: E402
from tests.fakeweb import make_fetcher, page  # noqa: E402
from tests import infomerics_pdfs

FIXTURES = os.path.join(HERE, "fixtures")


def read(*parts):
    with open(os.path.join(FIXTURES, *parts), "rb") as f:
        return f.read()


def listed():
    with open(live_check.DEFAULT_PAGES, encoding="utf-8") as f:
        return {p["name"]: p["url"] for p in json.load(f)["pages"]}


class LiveCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.urls = listed()

    def pages(self, **change):
        if not infomerics_pdfs.PRESENT:
            self.skipTest(infomerics_pdfs.REASON)
        html = read("acuite", "icl_fincorp_2026-03-09.html")
        served = {"acuite": page(html),
                  "infomerics": (200, {"content-type": "application/pdf"},
                                 read("infomerics", "capri_global_2025-05-09.pdf")),
                  "sebi": page(b"<html><title>Website Policy | SEBI</title></html>"),
                  "wayback": page(html)}
        served.update(change)
        return {self.urls[name]: reply for name, reply in served.items()}

    def check(self, **change):
        fetcher, web = make_fetcher(self.pages(**change), os.path.join(self.tmp.name, "c"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = live_check.main([], fetcher=fetcher)
        return code, out.getvalue(), web

    def test_the_four_sources_are_listed_and_cdsl_is_not(self):
        self.assertEqual(sorted(self.urls), ["acuite", "infomerics", "sebi", "wayback"])

    def test_all_pages_as_expected_is_ok_and_exit_0(self):
        code, output, web = self.check()
        self.assertEqual(code, 0, output)
        for name in self.urls:
            self.assertRegex(output, r"(?m)^ok +{} ".format(name))
        self.assertFalse(any("cdsl" in url for url in web.calls))

    def test_a_changed_layout_is_reported_changed_and_exits_1(self):
        code, output, _ = self.check(acuite=page(b"<html><body>New design</body></html>"))
        self.assertEqual(code, 1)
        self.assertRegex(output, r"(?m)^changed +acuite ")
        self.assertRegex(output, r"(?m)^ok +infomerics ")

    def test_a_page_that_lost_its_expected_text_is_changed(self):
        code, output, _ = self.check(sebi=page(b"<html><body>Moved</body></html>"))
        self.assertEqual(code, 1)
        self.assertRegex(output, r"(?m)^changed +sebi ")

    def test_a_page_that_cannot_be_fetched_is_not_checked_and_does_not_fail(self):
        code, output, _ = self.check(wayback=(503, {}, b""))
        self.assertEqual(code, 0)
        self.assertRegex(output, r"(?m)^not_checked +wayback ")

    def test_when_no_source_could_be_checked_the_exit_code_is_3(self):
        down = {name: (503, {}, b"") for name in self.urls}
        code, output, _ = self.check(**down)
        self.assertEqual(code, 3)
        self.assertNotRegex(output, r"(?m)^ok ")

    def test_a_bad_pages_file_is_a_usage_error_not_a_crash(self):
        entries = (
            {"name": "x", "source": "nosuchsource", "url": "https://a.example/", "check": {"contains": "a"}},
            {"source": "sebi", "url": "https://www.sebi.gov.in/a", "check": {"contains": "a"}},
            {"name": "x", "source": "sebi", "url": "https://www.sebi.gov.in/a"},
            {"name": "x", "source": "sebi", "url": "https://www.sebi.gov.in/a", "check": {"parser": "acuite"}},
            {"name": "x", "source": "cdsl", "url": "https://www.cdslindia.com/a", "check": {"contains": "a"}},
        )
        for entry in entries:
            path = os.path.join(self.tmp.name, "p.json")
            with open(path, "w") as f:
                json.dump({"pages": [entry]}, f)
            with self.subTest(entry=entry):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = live_check.main(["--pages", path], fetcher=make_fetcher({}, self.tmp.name)[0])
                self.assertEqual(code, 2)
                self.assertTrue(err.getvalue())


if __name__ == "__main__":
    unittest.main()
