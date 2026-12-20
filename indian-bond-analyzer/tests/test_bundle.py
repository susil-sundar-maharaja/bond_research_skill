import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402

URL = "https://www.example.com/page"


def field(**overrides):
    base = {"value": 5, "source_url": URL, "fetched_at": "2026-12-16", "status": "ok"}
    base.update(overrides)
    return base


class ValidFieldsTest(unittest.TestCase):
    def test_each_status_accepts_a_good_field(self):
        good = {
            "ok": field(),
            "agent_found": field(status="agent_found", quote="exact words"),
            "not_found": field(value=None, status="not_found"),
            "not_checked": field(value=None, source_url=None, fetched_at=None, status="not_checked"),
            "error": field(value=None, source_url=None, fetched_at=None, status="error"),
        }
        for status, f in good.items():
            bundle.validate_field("coupon", f)  # must not raise

    def test_timezone_aware_datetime_is_a_valid_fetched_at(self):
        bundle.validate_field("x", field(fetched_at="2026-12-15T10:30:00+00:00"))

    def test_not_checked_and_error_may_carry_valid_source_and_date(self):
        for status in ("not_checked", "error"):
            bundle.validate_field(
                "x", field(value=None, status=status)
            )

    def test_new_bundle_is_empty_and_valid(self):
        b = bundle.new_bundle("INE000000000")
        self.assertEqual(b["isin"], "INE000000000")
        self.assertEqual(b["fields"], {})
        created = datetime.datetime.fromisoformat(b["created_at"])
        self.assertIsNotNone(created.utcoffset())
        bundle.validate_bundle(b)


class InvalidFieldsTest(unittest.TestCase):
    def assertRejected(self, f, *words):
        with self.assertRaises(bundle.ContractError) as ctx:
            bundle.validate_field("coupon", f)
        message = str(ctx.exception)
        self.assertIn("coupon", message)
        for word in words:
            self.assertIn(word, message)

    def test_missing_key_is_rejected(self):
        f = field()
        del f["fetched_at"]
        self.assertRejected(f, "fetched_at")

    def test_unknown_status_is_rejected(self):
        self.assertRejected(field(status="maybe"), "status")

    def test_ok_with_none_value_is_rejected(self):
        self.assertRejected(field(value=None), "value")

    def test_ok_without_source_url_is_rejected(self):
        self.assertRejected(field(source_url=None), "source_url")

    def test_source_url_must_be_http_or_https(self):
        self.assertRejected(field(source_url="ftp://x.com/a"), "source_url")
        self.assertRejected(field(source_url="not a url"), "source_url")

    def test_bad_or_naive_date_is_rejected(self):
        self.assertRejected(field(fetched_at="16/12/2026"), "fetched_at")
        self.assertRejected(field(fetched_at="2026-02-30"), "fetched_at")
        self.assertRejected(field(fetched_at="2026-12-16T10:30:00"), "fetched_at")

    def test_agent_found_requires_a_non_empty_quote(self):
        self.assertRejected(field(status="agent_found"), "quote")
        self.assertRejected(field(status="agent_found", quote="  "), "quote")

    def test_not_found_with_a_value_is_rejected(self):
        self.assertRejected(field(status="not_found"), "value")

    def test_not_found_requires_source_and_date(self):
        self.assertRejected(field(value=None, status="not_found", source_url=None), "source_url")
        self.assertRejected(field(value=None, status="not_found", fetched_at=None), "fetched_at")

    def test_not_checked_and_error_with_a_value_are_rejected(self):
        for status in ("not_checked", "error"):
            self.assertRejected(field(status=status), "value")

    def test_given_but_invalid_optional_source_is_rejected(self):
        self.assertRejected(
            field(value=None, status="error", source_url="junk"), "source_url"
        )

    def test_extra_key_is_rejected(self):
        self.assertRejected(field(note="hi"), "note")

    def test_quote_on_non_agent_found_is_rejected(self):
        self.assertRejected(field(quote="x"), "quote")

    def test_empty_or_non_finite_values_are_rejected_for_reportable_statuses(self):
        for status in ("ok", "agent_found"):
            extra = {"quote": "q"} if status == "agent_found" else {}
            for bad in ["", "   ", [], {}, float("nan"), float("inf"), float("-inf")]:
                self.assertRejected(field(value=bad, status=status, **extra), "value")

    def test_bool_and_zero_values_are_allowed(self):
        bundle.validate_field("x", field(value=False))
        bundle.validate_field("x", field(value=True))
        bundle.validate_field("x", field(value=0))

    def test_source_url_with_whitespace_is_rejected(self):
        self.assertRejected(field(source_url="https://a.com/x y"), "source_url")
        self.assertRejected(field(source_url="https://a.com/x\n"), "source_url")

    def test_z_suffix_datetime_is_accepted(self):
        bundle.validate_field("x", field(fetched_at="2026-12-15T10:30:00Z"))

    def test_non_calendar_date_forms_are_rejected(self):
        for bad in ["2026-W50-1", "20261216", "2026-12-1", "٢٠٢٦-١٢-١٦"]:
            self.assertRejected(field(fetched_at=bad), "fetched_at")

    def test_future_fetch_date_is_rejected(self):
        utc = datetime.timezone.utc
        today = datetime.datetime.now(utc).date()
        later = datetime.datetime.now(utc) + datetime.timedelta(hours=1)
        for bad in [(today + datetime.timedelta(days=3)).isoformat(), "2099-01-01",
                    later.isoformat(), later.strftime("%Y-%m-%dT%H:%M:%SZ")]:
            self.assertRejected(field(fetched_at=bad), "fetched_at", "future", "date the page was fetched")
            self.assertRejected(
                field(value=None, status="not_checked", fetched_at=bad), "fetched_at", "future"
            )

    def test_today_and_now_are_valid_fetch_dates_in_any_time_zone(self):
        utc = datetime.timezone.utc
        today = datetime.datetime.now(utc).date()
        now = datetime.datetime.now(utc)
        # Tomorrow (UTC) is allowed: in India it can already be tomorrow.
        for good in [today.isoformat(), (today + datetime.timedelta(days=1)).isoformat(),
                     now.isoformat(), now.astimezone(datetime.timezone(datetime.timedelta(
                         hours=5, minutes=30))).isoformat()]:
            bundle.validate_field("x", field(fetched_at=good))


class InvalidBundleTest(unittest.TestCase):
    def test_bundle_names_the_offending_field(self):
        b = bundle.new_bundle("INE000000000")
        b["fields"]["rating"] = field(value=None)
        with self.assertRaises(bundle.ContractError) as ctx:
            bundle.validate_bundle(b)
        self.assertIn("rating", str(ctx.exception))

    def test_future_created_at_is_rejected(self):
        b = bundle.new_bundle("INE000000000")
        b["created_at"] = "2099-01-01T00:00:00+00:00"
        with self.assertRaises(bundle.ContractError) as ctx:
            bundle.validate_bundle(b)
        self.assertIn("created_at", str(ctx.exception))

    def test_bundle_missing_isin_is_rejected(self):
        b = bundle.new_bundle("INE000000000")
        del b["isin"]
        with self.assertRaises(bundle.ContractError):
            bundle.validate_bundle(b)

    def test_warnings_and_notes_must_be_lists_of_strings(self):
        for key in ("warnings", "notes"):
            for bad in (None, "text", [1]):
                b = bundle.new_bundle("INE000000000")
                b[key] = bad
                with self.assertRaises(bundle.ContractError, msg=(key, bad)) as ctx:
                    bundle.validate_bundle(b)
                self.assertIn(key, str(ctx.exception))

    def test_malformed_bundle_parts_raise_contract_error(self):
        good = bundle.new_bundle("INE000000000")
        for key, bad in [("fields", []), ("fields", None), ("isin", ""), ("isin", 5),
                         ("created_at", "yesterday"), ("created_at", "2026-12-16"),
                         ("created_at", "2026-12-16T10:00:00")]:
            b = dict(good)
            b[key] = bad
            with self.assertRaises(bundle.ContractError, msg=(key, bad)) as ctx:
                bundle.validate_bundle(b)
            self.assertIn(key, str(ctx.exception))
        with self.assertRaises(bundle.ContractError):
            bundle.validate_bundle([])


class NewBundleTest(unittest.TestCase):
    def test_a_new_bundle_is_only_the_envelope(self):
        b = bundle.new_bundle("INE000000000")
        self.assertEqual(list(b), ["isin", "created_at", "fields", "name_mismatch", "warnings",
                                   "notes"])
        self.assertEqual((b["fields"], b["warnings"], b["notes"]), ({}, [], []))
        self.assertIsNone(b["name_mismatch"])

    def test_a_name_mismatch_is_null_or_the_two_names_the_found_one_being_the_issuer_name(self):
        name = {"value": "Bajaj Finance Limited", "source_url": "https://www.nsdl.co.in/x",
                "fetched_at": "2026-12-15", "status": "agent_found", "quote": "Bajaj Finance"}
        good = bundle.new_bundle("INE000000000")
        good["fields"]["issuer_name"] = name
        for mismatch in (None, {"given": "Bajaj", "found": "Bajaj Finance Limited"},
                         {"given": "", "found": "Bajaj Finance Limited"}):
            bundle.validate_bundle(dict(good, name_mismatch=mismatch))
        for bad in ("Bajaj", [], {"given": "Bajaj"}, {"given": None, "found": name["value"]},
                    {"given": "Bajaj", "found": "Other Limited"},
                    {"given": "Bajaj", "found": name["value"], "more": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(bundle.ContractError) as ctx:
                    bundle.validate_bundle(dict(good, name_mismatch=bad))
                self.assertIn("name_mismatch", str(ctx.exception))
        unnamed = bundle.new_bundle("INE000000000")
        with self.assertRaises(bundle.ContractError):
            bundle.validate_bundle(dict(unnamed, name_mismatch={"given": "Bajaj", "found": "X"}))
        del unnamed["name_mismatch"]
        with self.assertRaises(bundle.ContractError) as ctx:
            bundle.validate_bundle(unnamed)
        self.assertEqual(str(ctx.exception), "Bundle: name_mismatch is missing")


if __name__ == "__main__":
    unittest.main()
