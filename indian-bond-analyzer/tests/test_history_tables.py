"""Rating history tables: rows with a date and the Rating as published but no action word.

Agencies' own rating history tables (CRISIL "Annexure - Rating History for last 3 Years",
India Ratings "Rating History") state a date and the Rating, never an action word. Such rows
are given with no action (approved 2026-12-19). The change is worked out from the Ratings as
usual; the published action word stays not stated and is never worked out from the change.

The dates and Ratings below follow the CRISIL rating history table of Reliance Infrastructure
NCDs (an excerpt); the pages and quotes are SYNTHETIC.
"""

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

import report  # noqa: E402
import run  # noqa: E402
import sections  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

ISIN = "INE733E07KI9"  # the quiet synthetic signals fixture; its Ratings are replaced here
TODAY = datetime.date(2026, 12, 17)
TABLE = "https://www.crisilratings.com/en/rationale/synthetic-history-table.html"
NCD = "Non Convertible Debentures"
# (date, Rating) as in the table excerpt; the newest row is the current Rating.
EXCERPT = (("2015-01-23", "CRISIL A"), ("2015-03-20", "CRISIL A"), ("2016-02-12", "CRISIL A-"),
           ("2017-04-26", "CRISIL A-"), ("2017-07-26", "CRISIL BBB+"),
           ("2017-11-13", "CRISIL BBB+"))
CURRENT = ("2018-01-02", "CRISIL BBB+")


def table_field(value, quote=None):
    return {"value": value, "source_url": TABLE, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": "SYNTHETIC: " + (quote or value)}


def table_row(day, rating):
    """One row of the table: a date and the Rating, no action word."""
    return {"rating_date": table_field(day), "rating": table_field(rating),
            "instrument": table_field(NCD)}


class HistoryTableCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def run_bond(self, rows, current=CURRENT):
        with open(os.path.join(TESTS, "fixtures", "signals", ISIN + ".json")) as f:
            found = json.load(f)
        day, rating = current
        found["ratings"] = {"crisil": {"rating": table_field(rating),
                                       "rating_date": table_field(day),
                                       "instrument": table_field(NCD)}}
        found["rating_history"] = {"crisil": [table_row(*row) for row in rows]}
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([ISIN, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher, today=TODAY)
        self.assertEqual(code, 0, err.getvalue())
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def signal(self, data, name):
        return next(s for s in data["trust_signals"] if s["id"] == name)


class TimelineTest(HistoryTableCase):
    def test_table_rows_are_on_the_timeline_with_the_change_and_no_action_word(self):
        entries = self.run_bond(EXCERPT)["rating_history"]["crisil"]
        self.assertEqual([e["fields"]["rating_date"]["value"] for e in entries],
                         [day for day, _ in EXCERPT + (CURRENT,)])
        self.assertEqual(
            [(e["change"]["direction"], e["change"]["notches"]) if e["change"] else None
             for e in entries],
            [None, ("same", 0), ("down", 1), ("same", 0), ("down", 1), ("same", 0),
             ("same", 0)])
        for entry in entries:
            self.assertNotIn("action", entry["fields"])  # never worked out from the change


class SignalsTest(HistoryTableCase):
    def test_the_excerpt_does_not_fall_three_notches_within_twelve_months(self):
        # A to BBB+ is 2 notches, and it took more than 12 months (THRESHOLDS: 3 in 12).
        sharp = self.signal(self.run_bond(EXCERPT), "sharp_drop")
        self.assertEqual(sharp["state"], "not_fired", sharp)

    def test_a_three_notch_fall_within_twelve_months_from_table_rows_fires_sharp_drop(self):
        rows = (("2017-01-10", "CRISIL A"), ("2017-07-26", "CRISIL A-"),
                ("2017-11-13", "CRISIL BBB"))
        sharp = self.signal(self.run_bond(rows, ("2018-01-02", "CRISIL BBB")), "sharp_drop")
        self.assertEqual(sharp["state"], "fired", sharp)
        self.assertIn("fell 3 notches within 12 months, from CRISIL A on 2017-01-10 to "
                      "CRISIL BBB on 2017-11-13", sharp["fact"])
        self.assertTrue(all(link["source_url"] == TABLE for link in sharp["evidence"]))

    def test_no_withdrawal_or_issuer_not_cooperating_is_read_from_rows_with_no_action(self):
        # The last row before a long gap is not a withdrawal: only a published word is.
        data = self.run_bond(EXCERPT[:2], ("2015-03-20", "CRISIL A"))
        for name in ("withdrawn_rating", "issuer_not_cooperating", "agency_switch"):
            self.assertEqual(self.signal(data, name)["state"], "not_fired", name)


class ReportTest(HistoryTableCase):
    def test_the_report_shows_the_action_as_not_stated_and_never_a_worked_out_word(self):
        text = report.render(self.run_bond(EXCERPT))
        history = text.split("### 2. Rating history", 1)[1].split("### 3.", 1)[0]
        self.assertEqual(history.count(report.NO_ACTION_WORD), 7)
        self.assertEqual(report.NO_ACTION_WORD, "Published action: Not stated. No action word "
                         "is shown for this action; none is worked out from the change.")
        self.assertNotRegex(history.lower(), r"downgrad|reaffirm|assigned")
        self.assertIn("Change from the earlier action (worked out from the Ratings): down, "
                      "1 notches, from CRISIL A to CRISIL A-.", history)


if __name__ == "__main__":
    unittest.main()
