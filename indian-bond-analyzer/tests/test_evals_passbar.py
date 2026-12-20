"""Eval harness: the pass bar."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
for sub in ("evals", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, sub))

import passbar  # noqa: E402


def row(group, band="Low", fired=(), ok=True, unsourced=0, cid=None, expected=("sharp_drop", "rating_gap")):
    return {"id": cid or "{}-{}-{}".format(group, band, len(fired)), "group": group,
            "band": band, "fired": list(fired), "graders_ok": ok, "unsourced": unsourced,
            "expected_signals": list(expected)}


class PassBarTest(unittest.TestCase):
    def test_defaulted_flagged_by_band_or_a_relevant_signal(self):
        rows = [row("defaulted", "High"), row("defaulted", "Elevated"),
                row("defaulted", "Low", ["sharp_drop"]), row("defaulted", "Low")]
        self.assertEqual(passbar.defaulted_flagged_pct(rows), 75.0)
        self.assertEqual(passbar.defaulted_flagged_pct(rows, relevant=["rating_gap"]), 50.0)
        self.assertIsNone(passbar.defaulted_flagged_pct([row("safe")]))

    def test_a_signal_counts_only_when_the_case_expects_it(self):
        rows = [row("defaulted", "Low", ["slow_mover"])]
        self.assertEqual(passbar.defaulted_flagged_pct(rows), 0.0)
        rows = [row("defaulted", "Low", ["slow_mover"], expected=["slow_mover"])]
        self.assertEqual(passbar.defaulted_flagged_pct(rows), 100.0)
        self.assertEqual(passbar.defaulted_flagged_pct(rows, relevant=["rating_gap"]), 0.0)

    def test_it_passes_when_every_condition_holds(self):
        rows = [row("defaulted", "High"), row("defaulted", "Elevated"), row("defaulted", "Moderate",
                ["rating_gap"]), row("safe", "Low"), row("borderline", "High")]
        result = passbar.judge(rows)
        self.assertTrue(result["pass"], result)
        self.assertEqual(result["safe_high_count"], 0)

    def test_each_failure_is_named(self):
        base = [row("defaulted", "High")]
        for rows, word in (
                (base + [row("defaulted", "Low")], "defaulted"),  # 50 percent
                (base + [row("safe", "High")], "safe"),
                (base + [row("safe", unsourced=2, cid="u")], "unsourced"),
                (base + [row("safe", ok=False, cid="g")], "grader")):
            result = passbar.judge(rows)
            self.assertFalse(result["pass"], word)
            self.assertTrue(any(word in why for why in result["failures"]), result["failures"])

    def test_the_thresholds_are_one_dict(self):
        self.assertEqual(passbar.THRESHOLDS["defaulted_flagged_pct"], 60)
        strict = passbar.judge([row("defaulted", "High"), row("defaulted", "Elevated")],
                               thresholds=dict(passbar.THRESHOLDS, defaulted_flagged_pct=101))
        self.assertFalse(strict["pass"])

    def test_a_case_missing_its_own_expected_flag_is_judged_by_the_share_not_as_a_grader(self):
        # User decision 2026-12-20: the bar is 60 percent of defaulted cases flagged. A defaulted
        # case that is not flagged fails its own flags_present grader; that is what the share
        # measures, so it must not fail the bar a second time. Every other grader still must pass.
        flagged = [row("defaulted", "Elevated", cid="d%d" % i) for i in range(3)]
        missed = []
        for i in range(2):
            one = row("defaulted", "Moderate", ok=False, cid="m%d" % i)
            one["graders"] = {"flags_present": {"ok": False, "reasons": ["below"]},
                              "no_advice": {"ok": True, "reasons": []}}
            missed.append(one)
        result = passbar.judge(flagged + missed + [row("safe")])
        self.assertTrue(result["pass"], result["failures"])
        self.assertEqual(result["defaulted_flagged_pct"], 60.0)
        missed[0]["graders"]["no_advice"] = {"ok": False, "reasons": ["advice"]}
        result = passbar.judge(flagged + missed + [row("safe")])
        self.assertFalse(result["pass"])
        self.assertTrue(any("m0" in why for why in result["failures"]), result["failures"])

    def test_sixty_percent_passes_and_fifty_does_not(self):
        three_of_five = [row("defaulted", "High", cid="h%d" % i) for i in range(3)] + [
            row("defaulted", "Low", cid="l%d" % i) for i in range(2)]
        self.assertTrue(passbar.judge(three_of_five)["pass"])
        self.assertFalse(passbar.judge([row("defaulted", "High"), row("defaulted", "Low", cid="x")])["pass"])

    def test_no_defaulted_case_is_not_a_pass_by_default(self):
        self.assertFalse(passbar.judge([row("safe")])["pass"])
        self.assertFalse(passbar.judge([])["pass"])


if __name__ == "__main__":
    unittest.main()
