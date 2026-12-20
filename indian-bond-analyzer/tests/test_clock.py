"""The run clock (scripts/clock.py): the one place a run's dates are judged. A date is a real
YYYY-MM-DD date; the latest date a source may state is the day after the run day; a date is old
when it is more than 12 calendar months before the run day (exactly 12 months is not old)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import clock  # noqa: E402

D = datetime.date


class IsDateTest(unittest.TestCase):
    def test_a_real_date_written_yyyy_mm_dd_is_a_date(self):
        for text in ("2026-12-17", "2024-02-29", "0001-01-01"):
            self.assertTrue(clock.is_date(text), text)

    def test_anything_else_is_not(self):
        for text in ("2026-02-30", "2025-02-29", "2026-1-01", "2026-01-01\n", " 2026-01-01",
                     "2026-01-01T00:00:00+00:00", "20260101", "٢٠٢٦-٠١-٠١", "", None, 20260101,
                     D(2026, 1, 1)):
            self.assertFalse(clock.is_date(text), repr(text))


class LastDayTest(unittest.TestCase):
    def test_the_latest_date_a_source_may_state_is_the_day_after_the_run_day(self):
        self.assertEqual(clock.last_day(D(2026, 12, 17)), "2026-12-18")
        self.assertEqual(clock.last_day(D(2026, 12, 31)), "2027-01-01")


class AYearBeforeTest(unittest.TestCase):
    def test_a_year_before_keeps_the_day_and_maps_29_february_to_28_february(self):
        self.assertEqual(clock.a_year_before(D(2026, 12, 17)), D(2025, 12, 17))
        self.assertEqual(clock.a_year_before(D(2028, 2, 29)), D(2027, 2, 28))


class AddMonthsTest(unittest.TestCase):
    def test_months_are_added_keeping_the_day_or_cutting_it_to_the_month_end(self):
        self.assertEqual(clock.add_months(D(2026, 1, 31), 1), D(2026, 2, 28))
        self.assertEqual(clock.add_months(D(2024, 1, 31), 1), D(2024, 2, 29))
        self.assertEqual(clock.add_months(D(2026, 11, 15), 2), D(2027, 1, 15))
        self.assertEqual(clock.add_months(D(2026, 3, 31), -1), D(2026, 2, 28))
        self.assertEqual(clock.add_months(D(2026, 5, 6), 24), D(2028, 5, 6))

    def test_a_day_written_yyyy_mm_dd_is_taken_too(self):
        self.assertEqual(clock.add_months("2026-01-31", 9), D(2026, 10, 31))


class AgeTest(unittest.TestCase):
    RUN = D(2026, 12, 17)

    def test_more_than_twelve_months_before_the_run_day_is_old_exactly_twelve_is_not(self):
        self.assertEqual(clock.age("2025-12-16", self.RUN), "old")
        self.assertEqual(clock.age("2025-12-17", self.RUN), "current")
        self.assertTrue(clock.is_old("2025-12-16", self.RUN))
        self.assertFalse(clock.is_old("2025-12-17", self.RUN))

    def test_29_february_counts_a_year_back_to_28_february(self):
        self.assertEqual(clock.age("2024-02-29", D(2025, 2, 28)), "current")
        self.assertEqual(clock.age("2024-02-28", D(2025, 2, 28)), "current")
        self.assertEqual(clock.age("2024-02-27", D(2025, 2, 28)), "old")
        self.assertEqual(clock.age("2024-02-29", D(2025, 3, 1)), "old")

    def test_after_the_last_day_is_future_the_day_after_the_run_day_is_not(self):
        self.assertEqual(clock.age("2026-12-18", self.RUN), "current")
        self.assertEqual(clock.age("2026-12-19", self.RUN), "future")

    def test_no_date_is_undated(self):
        self.assertEqual(clock.age(None, self.RUN), "undated")

    def test_the_ages_are_these_four(self):
        self.assertEqual(clock.AGES, ("current", "old", "undated", "future"))



class EvidenceDayTest(unittest.TestCase):
    """A run judged as of an earlier evidence day (the eval harness): ages and windows count to
    the evidence day, given exactly; fetch dates count to the day the pages were read."""

    def setUp(self):
        self.day = clock.evidence_day(D(2025, 7, 31), D(2026, 12, 19))

    def test_no_evidence_day_or_one_not_before_the_run_day_is_the_run_day_itself(self):
        for as_of in (None, D(2026, 12, 19), D(2026, 12, 20)):
            day = clock.evidence_day(as_of, D(2026, 12, 19))
            self.assertIs(type(day), D)
            self.assertEqual(day, D(2026, 12, 19))
            self.assertIsNone(clock.checked_on(day))
            self.assertEqual(clock.after_words(day), "after today")

    def test_an_earlier_evidence_day_is_the_day_for_ages_and_windows(self):
        self.assertEqual(self.day, D(2025, 7, 31))
        self.assertEqual(clock.checked_on(self.day), D(2026, 12, 19))
        self.assertEqual(clock.last_day(self.day), "2025-07-31")
        self.assertEqual(clock.age("2024-07-31", self.day), "current")
        self.assertEqual(clock.age("2024-07-30", self.day), "old")
        self.assertEqual(clock.age("2025-08-01", self.day), "future")
        self.assertEqual(clock.after_words(self.day), "after Data as of (2025-07-31)")

    def test_fetch_dates_count_to_the_day_the_pages_were_read(self):
        self.assertEqual(clock.last_fetch_day(self.day), "2026-12-20")
        self.assertEqual(clock.last_fetch_day(D(2026, 12, 19)), "2026-12-20")

    def test_an_evidence_day_keeps_its_run_day_when_copied(self):
        import copy
        import pickle
        for again in (copy.copy(self.day), copy.deepcopy(self.day),
                      pickle.loads(pickle.dumps(self.day))):
            self.assertEqual((again, clock.checked_on(again)), (self.day, D(2026, 12, 19)))

    def test_a_bundle_section_gives_back_the_same_day(self):
        self.assertEqual(clock.from_bundle("2026-12-19"), D(2026, 12, 19))
        day = clock.from_bundle("2025-07-31", "2026-12-19")
        self.assertEqual((day, clock.checked_on(day)), (self.day, D(2026, 12, 19)))
        for as_of, checked in (("2025-07-31", "2025-07-31"), ("2025-07-31", "2025-07-30"),
                               ("July", None), ("2025-07-31", "soon"), (None, None)):
            with self.assertRaises(ValueError, msg=(as_of, checked)):
                clock.from_bundle(as_of, checked)

if __name__ == "__main__":
    unittest.main()


class EvidenceDayArithmeticTest(unittest.TestCase):
    # Review of ADR 0005: a derived day must not pass for a plain run day with checked_on lost.
    def test_arithmetic_and_replace_give_a_plain_date(self):
        day = clock.evidence_day(datetime.date(2025, 7, 31), datetime.date(2026, 12, 19))
        for derived in (day + datetime.timedelta(days=1), day - datetime.timedelta(days=1),
                        day.replace(day=1)):
            with self.subTest(derived=derived):
                self.assertIs(type(derived), datetime.date)
        self.assertEqual(day - datetime.date(2025, 7, 1), datetime.timedelta(days=30))
