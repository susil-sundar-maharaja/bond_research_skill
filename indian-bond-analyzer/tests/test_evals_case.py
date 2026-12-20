"""Eval harness: the case format, its validator and the offline fetcher."""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
for sub in ("evals", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, sub))

import case  # noqa: E402
import offline  # noqa: E402

GOOD = {"id": "alpha", "isin": "INE296A07RS9", "issuer": "Alpha Ltd", "group": "defaulted",
        "default_date": "2020-01-10", "snapshot_date": "2019-06-30",
        "expected": {"min_band": "Elevated", "signals_any": ["rating_gap"], "note": "n"},
        "why_chosen": "w", "sources": ["https://example.com/news"]}


def make(root, data, facts=True, name="alpha"):
    folder = os.path.join(root, name)
    os.makedirs(folder)
    with open(os.path.join(folder, "case.json"), "w") as f:
        json.dump(data, f)
    if facts:
        with open(os.path.join(folder, "facts.json"), "w") as f:
            json.dump({"isin": data.get("isin"), "fields": {}}, f)
    return folder


class CaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def bad(self, **change):
        data = dict(GOOD, **change)
        root = os.path.join(self.tmp.name, "r{}".format(len(os.listdir(self.tmp.name))))
        os.makedirs(root)
        folder = make(root, data, name=data["id"] if isinstance(data["id"], str) and
                      "/" not in data["id"] else "zz")
        with self.assertRaises(case.CaseError) as caught:
            case.load(folder)
        return str(caught.exception)

    def test_a_good_case_loads_with_its_facts_path(self):
        loaded = case.load(make(self.tmp.name, GOOD))
        self.assertEqual(loaded.id, "alpha")
        self.assertTrue(loaded.facts_path.endswith("facts.json"))
        self.assertEqual(loaded.pages, {})

    def test_each_bad_case_is_refused_with_the_reason(self):
        self.assertIn("group", self.bad(group="risky"))
        self.assertIn("default_date", self.bad(default_date=None))
        self.assertIn("snapshot_date", self.bad(snapshot_date="June"))
        self.assertIn("before", self.bad(snapshot_date="2021-01-01"))
        self.assertIn("min_band", self.bad(expected={"min_band": "Huge"}))
        self.assertIn("signals_any", self.bad(expected={"signals_any": ["nope"]}))
        self.assertIn("isin", self.bad(isin=""))
        self.assertIn("id", self.bad(id="../x"))
        self.assertIn("why_chosen", self.bad(why_chosen=""))
        self.assertIn("sources", self.bad(sources=["not a url"]))

    def test_a_defaulted_case_must_expect_a_signal_and_a_date_may_not_end_in_a_newline(self):
        self.assertIn("signals_any", self.bad(expected={"min_band": "Elevated"}))
        self.assertIn("signals_any", self.bad(expected={}))
        self.assertIn("snapshot_date", self.bad(snapshot_date="2019-06-30\n"))

    def test_signals_any_may_list_at_most_four_signals(self):
        five = ["rating_gap", "agency_switch", "slow_mover", "sharp_drop", "withdrawn_rating"]
        self.assertIn("at most 4", self.bad(expected={"signals_any": five}))

    def test_a_safe_case_must_have_no_default_date(self):
        self.assertIn("default_date", self.bad(group="safe"))

    def test_the_id_must_match_the_folder_and_facts_must_exist(self):
        folder = make(self.tmp.name, dict(GOOD, id="other"), name="x1")
        with self.assertRaises(case.CaseError):
            case.load(folder)
        folder = make(self.tmp.name, GOOD, facts=False, name="alpha2")
        with self.assertRaises(case.CaseError):
            case.load(folder)

    def test_load_all_lists_cases_in_order_and_only_filters(self):
        make(self.tmp.name, dict(GOOD, id="b"), name="b")
        make(self.tmp.name, GOOD, name="alpha")
        self.assertEqual([c.id for c in case.load_all(self.tmp.name)], ["alpha", "b"])
        self.assertEqual([c.id for c in case.load_all(self.tmp.name, only=["b"])], ["b"])
        with self.assertRaises(case.CaseError):
            case.load_all(self.tmp.name, only=["zzz"])


class OfflineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_saved_page_is_served_and_any_other_url_is_not_checked(self):
        folder = make(self.tmp.name, GOOD)
        os.makedirs(os.path.join(folder, "pages"))
        with open(os.path.join(folder, "pages", "p.html"), "wb") as f:
            f.write(b"<html><body>saved page</body></html>")
        with open(os.path.join(folder, "pages", "index.json"), "w") as f:
            json.dump({"https://connect.acuite.in/fcompany-details/X/9th_Mar_19": "p.html"}, f)
        loaded = case.load(folder)
        fetcher = offline.make_fetcher(loaded.pages, os.path.join(self.tmp.name, "cache"))
        got = fetcher.get("acuite", "https://connect.acuite.in/fcompany-details/X/9th_Mar_19")
        self.assertEqual((got.status, got.body), ("ok", b"<html><body>saved page</body></html>"))
        missing = fetcher.get("acuite", "https://connect.acuite.in/fcompany-details/Y/1st_Jan_19")
        self.assertEqual(missing.status, "not_checked")

    def test_a_served_page_is_dated_the_run_day_not_a_fixed_past_day(self):
        # Found in the first full run: a fixed clock dated a March 2026 page "fetched 2025-06-15".
        start = 1_797_000_000.0  # 2026-12-11T13:20:00Z
        fetcher = offline.make_fetcher({"https://connect.acuite.in/a": b"<html></html>"},
                                       os.path.join(self.tmp.name, "cache"), start=start)
        got = fetcher.get("acuite", "https://connect.acuite.in/a")
        self.assertTrue(got.fetched_at.startswith("2026-12-11"), got.fetched_at)

    def test_an_index_entry_pointing_outside_the_pages_folder_is_refused(self):
        folder = make(self.tmp.name, GOOD)
        os.makedirs(os.path.join(folder, "pages"))
        with open(os.path.join(folder, "pages", "index.json"), "w") as f:
            json.dump({"https://connect.acuite.in/a": "../case.json"}, f)
        with self.assertRaises(case.CaseError):
            case.load(folder)


if __name__ == "__main__":
    unittest.main()
