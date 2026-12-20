"""Trust signals through run.main, for three synthetic test ISINs (see fixtures/README.md)."""

import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

import sections  # noqa: E402
import run  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

ALERTS = "INE296A07RS9"
QUIET = "INE733E07KI9"
NOTHING = "INE115A07QA1"
# The run day is pinned, so the outcomes cannot drift with the real clock.
TODAY = datetime.date(2026, 12, 17)
IDS = ["rating_gap", "agency_switch", "unaccepted_rating", "withdrawn_rating", "slow_mover",
       "issuer_not_cooperating", "sharp_drop", "high_rating_before_default"]


class RunSignalsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, isin, edit=None):
        with open(os.path.join(TESTS, "fixtures", "signals", isin + ".json")) as f:
            found = json.load(f)
        if edit:
            edit(found)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher, today=TODAY)
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def states(self):
        return {s["id"]: s["state"] for s in self.read()["trust_signals"]}


class TrustSignalsInTheBundleTest(RunSignalsCase):
    def test_the_bundle_has_the_eight_signals_in_order_and_with_evidence_when_fired(self):
        code, err = self.run_bond(ALERTS)
        self.assertEqual(code, 0, err)
        found = self.read()["trust_signals"]
        self.assertEqual([s["id"] for s in found], IDS)
        self.assertEqual(self.states(), {
            "rating_gap": "fired", "agency_switch": "not_fired", "unaccepted_rating": "fired",
            "withdrawn_rating": "not_fired", "slow_mover": "not_fired",
            "issuer_not_cooperating": "not_fired", "sharp_drop": "fired",
            "high_rating_before_default": "fired"})
        for signal in found:
            if signal["state"] == "fired":
                self.assertTrue(signal["fact"] and signal["why"] and signal["evidence"])
        gap = found[0]
        self.assertIn("CRISIL AA-", gap["fact"])
        self.assertIn("[ICRA]A", gap["fact"])
        self.assertTrue(gap["evidence"][0]["source_url"].startswith("https://www.crisilratings"))

    def test_a_quiet_issuer_fires_nothing_and_says_what_it_could_not_judge(self):
        code, err = self.run_bond(QUIET)
        self.assertEqual(code, 0, err)
        states = self.states()
        self.assertNotIn("fired", states.values())
        self.assertEqual(states["rating_gap"], "not_checked")  # only one agency's Rating
        self.assertEqual(states["unaccepted_rating"], "not_fired")
        self.assertEqual(states["high_rating_before_default"], "not_fired")

    def test_no_trust_signals_in_the_facts_file_is_not_checked_and_the_agent_is_told(self):
        code, err = self.run_bond(NOTHING)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(self.states()["unaccepted_rating"], "not_checked")
        self.assertTrue(any('trust_signals.unaccepted' in note for note in data["notes"]))

    def test_the_run_day_is_the_one_given_not_the_real_clock(self):
        self.run_bond(ALERTS)
        self.assertEqual(self.read()["warnings"], [])  # no Rating is over 12 months old on TODAY
        with open(os.path.join(TESTS, "fixtures", "signals", ALERTS + ".json")) as f:
            found = json.load(f)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            run.main([ALERTS, "--found", path, "--out", self.out], requirements_path=self.req,
                     fetcher=fetcher, today=datetime.date(2030, 1, 1))
        self.assertTrue(any("more than 12 months ago" in w for w in self.read()["warnings"]))

    def test_notes_from_the_scripts_ask_for_exact_words_and_a_short_quote(self):
        self.run_bond(NOTHING)
        notes = self.read()["notes"]
        for needle in ("defaults.events", "defaults.payment_status\"", "rating_history", "trust_signals.unaccepted"):
            asked = [n for n in notes if needle in n]
            self.assertTrue(asked, needle)
            self.assertTrue(all("exact words" in n and "300" in n for n in asked), needle)

    def test_a_sources_accusing_quote_is_kept_as_a_quote_and_repeated_nowhere_else(self):
        said = "SEBI alleges fraud by the promoter"

        def quote_it(found):
            event = found["defaults"]["events"][0]
            for name in ("event_date", "kind", "description"):
                event[name]["quote"] = said
            found["ratings"]["crisil"]["rating"]["quote"] = said
        code, err = self.run_bond(ALERTS, edit=quote_it)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["defaults"]["history"]["rows"][0]["kind"]["quote"], said)
        self.assertEqual(data["ratings"]["crisil"]["rating"]["quote"], said)

        def without_quotes(node):
            if isinstance(node, dict):
                return {k: without_quotes(v) for k, v in node.items() if k != "quote"}
            if isinstance(node, list):
                return [without_quotes(v) for v in node]
            return node
        self.assertNotIn("fraud", json.dumps(without_quotes(data)).lower())
        for signal in data["trust_signals"]:
            self.assertNotIn("fraud", (signal["fact"] + signal["why"] + (signal["reason"] or "")).lower())

    def test_a_bad_trust_signals_entry_stops_the_run_and_writes_no_bundle(self):
        def break_it(found):
            found["trust_signals"]["unaccepted"][0]["agency"]["value"] = "infomerics"
        code, err = self.run_bond(ALERTS, edit=break_it)
        self.assertEqual(code, 1)
        self.assertIn("trust_signals", err)
        self.assertFalse(os.path.exists(self.out))

    def test_the_rest_of_the_bundle_is_unchanged(self):
        self.run_bond(QUIET)
        data = self.read()
        for key in ("fields", "ratings", "rating_history", "rating_comparison", "defaults"):
            self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()
