"""Ratings through run.main, with a fetcher over a fake web."""

import contextlib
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
from tests.fakeweb import make_fetcher, page  # noqa: E402
from tests import infomerics_pdfs

ISIN = "INE01CY077R3"
PAGE_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26"
CRISIL_URL = "https://www.crisilratings.com/en/rationale/x.html"


def fixture_bytes(*path):
    with open(os.path.join(TESTS, "fixtures", *path), "rb") as f:
        return f.read()


class RunRatingsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def facts(self, **extra):
        found = json.loads(fixture_bytes("found", ISIN + ".json"))
        found.update(extra)
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            json.dump(found, f)
        return path

    def run_with(self, pages, **extra):
        fetcher, self.web = make_fetcher(pages, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([ISIN, "--found", self.facts(**extra), "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher)
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data


class AcuiteRatingEndToEndTest(RunRatingsCase):
    def test_the_press_release_the_agent_found_gives_the_acuite_rating_in_the_bundle(self):
        code, err = self.run_with(
            {PAGE_URL: page(fixture_bytes("acuite", "icl_fincorp_2026-03-09.html"))},
            rating_pages={"acuite": PAGE_URL})
        self.assertEqual(code, 0, err)
        rating = self.read()["ratings"]["acuite"]["rating"]
        self.assertEqual((rating["value"], rating["status"]), ("ACUITE BBB-", "ok"))
        self.assertEqual(rating["source_url"], PAGE_URL)

    def test_a_press_release_that_cannot_be_fetched_does_not_stop_the_run(self):
        code, err = self.run_with({PAGE_URL: (503, {}, b"x")}, rating_pages={"acuite": PAGE_URL})
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["ratings"]["acuite"]["rating"]["status"], "not_checked")
        self.assertTrue(any(PAGE_URL in note for note in data["notes"]), data["notes"])
        self.assertEqual(data["fields"]["issuer_name"]["value"], "ICL Fincorp Limited")

    def test_without_a_page_the_issuer_name_is_searched_on_acuite(self):
        search = "https://connect.acuite.in/company-search?query=icl%20fincorp"
        code, err = self.run_with(
            {search: page(fixture_bytes("acuite", "company_search_icl_fincorp.json"))})
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual(data["ratings"]["acuite"]["rating"]["status"], "not_checked")
        self.assertTrue(any("rating_pages.acuite" in note for note in data["notes"]))
        self.assertIn(search, self.web.calls)

    def test_a_run_with_no_facts_requests_nothing(self):
        fetcher, web = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([ISIN, "--out", self.out], requirements_path=self.req,
                            fetcher=fetcher)
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(web.calls, [])
        self.assertEqual(self.read()["ratings"]["acuite"]["rating"]["status"], "not_checked")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "cache")))


class InfomericsEndToEndTest(RunRatingsCase):
    @infomerics_pdfs.needed
    def test_a_real_press_release_puts_the_rating_and_reasons_in_the_bundle(self):
        url = "https://infomerics.com/admin/uploads/x.pdf"
        data = fixture_bytes("infomerics", "capri_global_2025-05-09.pdf")
        isin = "INE180C07072"
        found = {"isin": isin, "fields": {}, "rating_pages": {"infomerics": url}}
        path = os.path.join(self.dir, "capri.json")
        with open(path, "w") as f:
            json.dump(found, f)
        fetcher, _ = make_fetcher({url: (200, {}, data)}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--found", path, "--out", self.out],
                            requirements_path=self.req, fetcher=fetcher)
        self.assertEqual(code, 0, err.getvalue())
        fields = self.read()["ratings"]["infomerics"]
        self.assertEqual(fields["rating"]["value"], "IVR AA")
        self.assertEqual(fields["weaknesses"]["value"],
                         ["Geographical concentration of operations"])
        self.assertEqual(self.read()["ratings"]["acuite"]["strengths"]["status"], "not_checked")


class AgentRatingEndToEndTest(RunRatingsCase):
    def crisil(self, url=CRISIL_URL, status="agent_found"):
        return {"crisil": {"rating": {
            "value": "CRISIL AA+", "source_url": url, "fetched_at": "2026-12-15",
            "status": status, "quote": "SYNTHETIC: CRISIL AA+"}}}

    def test_an_agent_found_rating_is_in_the_bundle_with_its_source_and_quote(self):
        code, err = self.run_with({}, ratings=self.crisil())
        self.assertEqual(code, 0, err)
        rating = self.read()["ratings"]["crisil"]["rating"]
        self.assertEqual((rating["value"], rating["status"]), ("CRISIL AA+", "agent_found"))
        self.assertEqual(rating["source_url"], CRISIL_URL)
        self.assertEqual(rating["quote"], "SYNTHETIC: CRISIL AA+")

    def test_a_rating_older_than_12_months_is_a_warning_in_the_bundle(self):
        given = self.crisil()
        given["crisil"]["rating_date"] = {
            "value": "2023-06-30", "source_url": CRISIL_URL, "fetched_at": "2026-12-15",
            "status": "agent_found", "quote": "SYNTHETIC: June 30, 2023"}
        code, err = self.run_with({}, ratings=given)
        self.assertEqual(code, 0, err)
        warnings = self.read()["warnings"]
        self.assertTrue(any("CRISIL" in w and "2023-06-30" in w for w in warnings), warnings)

    def test_a_rating_from_the_wrong_website_stops_the_run_with_no_bundle(self):
        code, err = self.run_with({}, ratings=self.crisil("https://example.com/x"))
        self.assertEqual(code, 1)
        self.assertIn("source_url", err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(os.path.exists(self.out))

    def test_an_acuite_rating_given_by_the_agent_stops_the_run_with_no_bundle(self):
        given = {"acuite": self.crisil()["crisil"]}
        code, err = self.run_with({}, ratings=given)
        self.assertEqual(code, 1)
        self.assertIn("rating_pages", err)
        self.assertFalse(os.path.exists(self.out))


def walk_keys(node):
    """Every dict key anywhere in a JSON tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from walk_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk_keys(item)


class HistoryAndComparisonEndToEndTest(RunRatingsCase):
    OLD_URL = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/1st_Sep_25"

    def agent_rating(self, symbol, instrument, date, **reasons):
        url = "https://www.icra.in/Rationale/x"
        def f(value):
            return {"value": value, "source_url": url, "fetched_at": "2026-12-15",
                    "status": "agent_found", "quote": "SYNTHETIC: " + str(value)[:40]}
        fields = {"rating": f(symbol), "instrument": f(instrument), "rating_date": f(date)}
        fields.update({name: f(value) for name, value in reasons.items()})
        return fields

    def pages(self):
        html = fixture_bytes("acuite", "icl_fincorp_2026-03-09.html")
        old = html.replace(b"March 09, 2026", b"September 01, 2025").replace(
            b"ACUITE BBB- | Stable | Reaffirmed", b"ACUITE BB+ | Stable | Assigned")
        return {PAGE_URL: page(html), self.OLD_URL: page(old)}

    def test_the_bundle_has_the_timeline_with_the_change_and_the_comparison(self):
        ratings = {"icra": self.agent_rating(
            "[ICRA]BBB-", "Non-convertible debentures", "2026-01-15",
            strengths=["Adequate liquidity"])}
        code, err = self.run_with(self.pages(), ratings=ratings, rating_pages={
            "acuite": [PAGE_URL, self.OLD_URL]})
        self.assertEqual(code, 0, err)
        data = self.read()
        timeline = data["rating_history"]["acuite"]
        self.assertEqual([e["fields"]["rating"]["value"] for e in timeline],
                         ["ACUITE BB+", "ACUITE BBB-"])
        self.assertEqual(timeline[1]["change"]["direction"], "up")
        self.assertEqual(len(data["rating_history"]["icra"]), 1)
        pair = data["rating_comparison"]["pairs"][0]
        self.assertEqual(pair["agencies"], ["acuite", "icra"])
        self.assertEqual((pair["compared"], pair["notch_gap"], pair["higher"],
                          pair["date_gap_days"]), (True, 0, None, 53))

    def test_different_instruments_become_a_warning(self):
        ratings = {"icra": self.agent_rating("[ICRA]BBB-", "Commercial paper", "2026-01-15")}
        code, err = self.run_with(self.pages(), ratings=ratings,
                                  rating_pages={"acuite": PAGE_URL})
        self.assertEqual(code, 0, err)
        data = self.read()
        warnings = data["warnings"]
        self.assertTrue(any("not compared" in w and "ICRA" in w and "Acuit" in w
                            for w in warnings), warnings)
        pair = data["rating_comparison"]["pairs"][0]
        self.assertEqual((pair["compared"], pair["notch_gap"]), (False, None))

    def test_a_conflict_in_stated_reasons_is_a_warning(self):
        ratings = {
            "icra": self.agent_rating("[ICRA]BBB-", "NCD", "2026-01-15",
                                      weaknesses=["Stretched liquidity"]),
            "crisil": self.agent_rating("CRISIL BBB-", "NCD", "2026-01-20",
                                        strengths=["Adequate liquidity"])}
        ratings["crisil"] = {name: dict(field, source_url=CRISIL_URL)
                             for name, field in ratings["crisil"].items()}
        code, err = self.run_with({}, ratings=ratings)
        self.assertEqual(code, 0, err)
        data = self.read()
        self.assertEqual([c["topic"] for c in data["rating_comparison"]["conflicts"]],
                         ["liquidity"])
        self.assertTrue(any("liquidity" in w and "Stretched liquidity" in w
                            for w in data["warnings"]), data["warnings"])

    def test_an_unread_page_among_several_is_a_warning_in_the_bundle(self):
        down = "https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/1st_Jun_26"
        pages = dict(self.pages(), **{down: (503, {}, b"x")})
        code, err = self.run_with(pages, rating_pages={"acuite": [PAGE_URL, down]})
        self.assertEqual(code, 0, err)
        warnings = self.read()["warnings"]
        self.assertTrue(any(down in w and "may not be the current" in w for w in warnings),
                        warnings)

    def test_no_position_on_the_scale_is_in_the_bundle_file(self):
        ratings = {"icra": self.agent_rating("[ICRA]BBB-", "NCD", "2026-01-15")}
        code, err = self.run_with(self.pages(), ratings=ratings,
                                  rating_pages={"acuite": [PAGE_URL, self.OLD_URL]})
        self.assertEqual(code, 0, err)
        with open(self.out) as f:
            data = json.load(f)
        # The Risk score is not a place on the scale: only the top-level risk.score may be called score.
        keys = set(walk_keys({k: v for k, v in data.items() if k != "risk"}))
        keys |= set(walk_keys({k: v for k, v in data["risk"].items() if k != "score"}))
        for name in ("position", "notch_value", "scale", "rank", "score", "level"):
            self.assertNotIn(name, keys)
        self.assertEqual(data["ratings"]["acuite"]["rating"]["value"], "ACUITE BBB-")

    def test_older_actions_the_agent_read_are_on_the_timeline(self):
        ratings = {"icra": self.agent_rating("[ICRA]BBB-", "NCD", "2026-01-15")}
        older = {"icra": [{
            "rating_date": ratings["icra"]["rating_date"] | {"value": "2025-01-15"},
            "action": ratings["icra"]["rating"] | {"value": "Assigned"},
            "rating": ratings["icra"]["rating"] | {"value": "[ICRA]BB+"},
            "instrument": ratings["icra"]["instrument"]}]}
        code, err = self.run_with({}, ratings=ratings, rating_history=older)
        self.assertEqual(code, 0, err)
        timeline = self.read()["rating_history"]["icra"]
        self.assertEqual([e["fields"]["rating"]["value"] for e in timeline],
                         ["[ICRA]BB+", "[ICRA]BBB-"])
        self.assertEqual(timeline[1]["change"]["notches"], 1)

    def test_a_bad_rating_history_stops_the_run_with_no_bundle(self):
        code, err = self.run_with({}, rating_history={"acuite": []})
        self.assertEqual(code, 1)
        self.assertIn("rating_pages.acuite", err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
