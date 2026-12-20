"""Age and Name mismatch are data in the bundle, not words in a warning (rules.md rule 8): each
stated Rating has an age (rating_ages), the issue purpose check says whether its figures are old
(issue_purpose.old_data), and the envelope holds the Name mismatch (name_mismatch). The warning
sentences stay for the Reader; nothing reads meaning out of them."""

import copy
import unittest

import tests.reportcases as cases  # noqa: E402  (also puts scripts/ on sys.path)
import bundle  # noqa: E402
import sections  # noqa: E402
from tests.bundles import full_bundle  # noqa: E402

_CACHE = {}


def bundle_of(name):
    if name not in _CACHE:
        _CACHE[name] = cases.build(name)
    return copy.deepcopy(_CACHE[name])


URL = "https://www.icra.in/Rationale/x"


def stated(value):
    return {"value": value, "source_url": URL, "fetched_at": "2026-12-15", "status": "agent_found",
            "quote": "SYNTHETIC"}


NOT_CHECKED = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


class RatingAgesTest(unittest.TestCase):
    def test_each_stated_rating_has_its_age_on_the_run_day(self):
        for name, ages in (("company", {"icra": "current"}),
                           ("old_and_mismatch", {"icra": "old"}),
                           ("purpose_old", {"icra": "current"}),
                           ("rating_undated", {"icra": "undated"}),
                           ("rating_future", {"icra": "future"}),
                           ("nbfc_everything", {"crisil": "current", "icra": "current"}),
                           ("acuite_script", {"acuite": "current"}),
                           ("nothing_checked", {})):
            with self.subTest(name):
                self.assertEqual(bundle_of(name)["rating_ages"], ages)

    def test_the_ages_sit_beside_the_ratings_and_leave_every_field_as_it_was(self):
        """Every value under ratings[agency] is still a field and nothing else: value,
        source_url, fetched_at and status (and quote when Agent-found)."""
        checked = 0
        for name in cases.CASES:
            data = bundle_of(name)
            for agency, fields in data["ratings"].items():
                for key, field in fields.items():
                    with self.subTest(name=name, agency=agency, key=key):
                        self.assertIsInstance(field, dict)
                        extra = {"quote"} if field.get("status") == "agent_found" else set()
                        self.assertEqual(set(field), bundle.KEYS | extra)
                        checked += 1
            self.assertNotIn("age", {key for f in data["ratings"].values() for key in f})
        self.assertGreater(checked, 100)

    def rejected(self, ratings, ages, *words):
        data = full_bundle(ratings=ratings, rating_ages=ages)
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        for word in ("rating_ages",) + words:
            self.assertIn(word, str(ctx.exception))

    def test_the_validator_keeps_ages_to_stated_ratings_and_their_dates(self):
        dated = {"icra": {"rating": stated("[ICRA]A"), "rating_date": stated("2026-06-01")}}
        undated = {"icra": {"rating": stated("[ICRA]A"), "rating_date": dict(NOT_CHECKED)}}
        none = {"icra": {"rating": dict(NOT_CHECKED)}}
        for ages in ("old", [], {"icra": "stale"}, {"icra": None}):
            with self.subTest(ages=ages):
                self.rejected(dated, ages)
        self.rejected(dated, {}, "icra")
        self.rejected(none, {"icra": "current"}, "icra")
        self.rejected(dated, {"icra": "undated"}, "icra")
        for age in ("current", "old", "future"):
            with self.subTest(age=age):
                self.rejected(undated, {"icra": age}, "icra")
        for ratings, ages in ((dated, {"icra": "current"}), (dated, {"icra": "old"}),
                              (dated, {"icra": "future"}), (undated, {"icra": "undated"}),
                              (none, {})):
            with self.subTest(ages=ages):
                sections.validate(full_bundle(ratings=ratings, rating_ages=ages))


class FinancialsAgesTest(unittest.TestCase):
    """Each found figure has its own age (clock.AGES) on the run day; any other figure has
    none. It is the one record of how old the Financials are: there is no second flag."""

    def ages(self, name):
        return [(m["state"], m["age"]) for m in bundle_of(name)["financials"]["metrics"]]

    def test_each_found_figure_has_its_age_and_no_other_figure_has_one(self):
        for name, age in (("figures_company", "old"), ("financials_undated", "undated"),
                          ("financials_future", "future"), ("figures", "current")):
            with self.subTest(name):
                ages = self.ages(name)
                self.assertTrue(any(state == "found" for state, _ in ages))
                for state, one in ages:
                    self.assertEqual(one, age if state == "found" else None)
        for name in ("company", "nothing_checked"):
            with self.subTest(name):
                self.assertTrue(all(one is None for _, one in self.ages(name)))

    def test_the_section_has_no_second_age_flag(self):
        for name in ("figures_company", "government", "company"):
            with self.subTest(name):
                self.assertNotIn("old_data", bundle_of(name)["financials"])

    def rejected(self, data, *words):
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        for word in ("financials",) + words:
            self.assertIn(word, str(ctx.exception))

    def test_the_validator_ties_each_age_to_the_figure_and_its_date(self):
        good = bundle_of("figures_company")
        sections.validate(good)
        for bad in ("stale", None, True):
            data = copy.deepcopy(good)
            data["financials"]["metrics"][0]["age"] = bad
            with self.subTest(bad=bad):
                self.rejected(data, "age")
        data = copy.deepcopy(good)
        data["financials"]["metrics"][0]["age"] = "undated"  # it has a period_end
        self.rejected(data, "age")
        data = bundle_of("financials_undated")
        data["financials"]["metrics"][0]["age"] = "current"  # it has no period_end
        self.rejected(data, "age")
        data = bundle_of("company")
        data["financials"]["metrics"][0]["age"] = "current"  # not found: no age
        self.rejected(data, "age")
        data = copy.deepcopy(good)
        del data["financials"]["metrics"][0]["age"]
        self.rejected(data)


class PurposeOldDataTest(unittest.TestCase):
    def test_old_data_is_true_when_the_newest_purpose_figure_is_older_than_a_year(self):
        for name, old in (("purpose_old", True), ("nbfc_everything", False),
                          ("company", False), ("government", False), ("nothing_checked", False)):
            with self.subTest(name):
                self.assertIs(bundle_of(name)["issue_purpose"]["old_data"], old)

    def test_the_validator_wants_true_or_false_and_false_when_the_check_does_not_apply(self):
        good = bundle_of("purpose_old")
        sections.validate(good)
        for bad in (None, "yes", 1):
            data = copy.deepcopy(good)
            data["issue_purpose"]["old_data"] = bad
            with self.subTest(bad=bad):
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(data)
                self.assertIn("issue_purpose.old_data", str(ctx.exception))
        data = bundle_of("government")
        data["issue_purpose"]["old_data"] = True
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        self.assertIn("issue_purpose.old_data", str(ctx.exception))
        data = bundle_of("purpose_old")
        del data["issue_purpose"]["old_data"]
        with self.assertRaises(bundle.ContractError):
            sections.validate(data)


if __name__ == "__main__":
    unittest.main()
