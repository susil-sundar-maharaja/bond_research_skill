"""ISIN to Bond, Issuer and Issuer type, end to end through run.main."""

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
from analyze import resolve  # noqa: E402

FOUND = os.path.join(TESTS, "fixtures", "found")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "bundle.json")
        self.req = os.path.join(self.dir, "requirements.txt")
        with open(self.req, "w") as f:
            f.write("")

    def call(self, isin, *extra):
        err = io.StringIO()
        fetcher, self.web = make_fetcher({}, os.path.join(self.dir, "cache"))  # no real network
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = run.main([isin, "--out", self.out] + list(extra), requirements_path=self.req,
                            fetcher=fetcher)
        return code, err.getvalue()

    def read(self):
        with open(self.out) as f:
            data = json.load(f)
        sections.validate(data)
        return data

    def assertRefused(self, code, expected, err, *words):
        self.assertEqual(code, expected, err)
        self.assertFalse(os.path.exists(self.out))
        self.assertNotIn("Traceback", err)
        for word in words:
            self.assertIn(word, err)


class IsinTest(Case):
    def test_wrong_check_digit_is_an_invalid_isin(self):
        code, err = self.call("INE296A07RS8")
        self.assertRefused(code, 4, err, "INE296A07RS8", "check digit")

    def test_text_that_is_not_shaped_like_an_indian_isin_is_invalid(self):
        for text in ("", "INE296A07RS", "INE296A07RS90", "US0378331005", "INE296A07-S9",
                     "\u0131NE296A07RS9"):
            with self.subTest(text=text):
                code, err = self.call(text)
                self.assertRefused(code, 4, err, "ISIN", "IN")

    def test_spaces_and_lower_case_are_normalised_in_the_bundle(self):
        code, err = self.call("  ine296a07rs9 ")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.read()["isin"], "INE296A07RS9")

    def test_an_isin_that_is_not_a_bond_this_tool_handles_is_refused(self):
        # A mutual fund unit and an IN9 code, both with correct check digits.
        for isin in ("INF204KB14I2", "IN9155A01020"):
            with self.subTest(isin=isin):
                code, err = self.call(isin)
                self.assertRefused(code, 4, err, isin, "not a Bond this tool handles")

UNCHECKED = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}
FACT_FIELDS = resolve.FACT_FIELDS  # the Bond facts the agent may give


class FieldsTest(Case):
    def test_without_facts_every_field_is_not_checked(self):
        code, err = self.call("INE296A07RS9")
        self.assertEqual(code, 0, err)
        fields = self.read()["fields"]
        self.assertEqual(set(fields), set(FACT_FIELDS) | {"issuer_type"})
        for name, field in fields.items():
            self.assertEqual(field, UNCHECKED, name)

class FoundTest(Case):
    def found(self, isin, *extra):
        code, err = self.call(isin, "--found", os.path.join(FOUND, isin + ".json"), *extra)
        self.assertEqual(code, 0, err)
        return self.read()

    def issuer_type(self, isin):
        return self.found(isin)["fields"]["issuer_type"]

    def test_nbfc_bond_snapshot_issuer_and_issuer_type_with_source_and_date(self):
        fields = self.found("INE296A07RS9")["fields"]
        expected = {
            "issuer_name": "Bajaj Finance Limited", "coupon": "7.90% p.a.",
            "maturity": "2028-03-15", "security": "secured", 
            "listing": "listed", "issue_size": "Rs 500 crore", "issuer_type": "NBFC",
        }
        for name, value in expected.items():
            field = fields[name]
            self.assertEqual(
                (field["value"], field["status"], field["source_url"], field["fetched_at"]),
                (value, "agent_found", "https://www.indiabondinfo.nsdl.com/bonds/INE296A07RS9", "2026-11-30"),
                name)
            self.assertTrue(field["quote"].startswith("SYNTHETIC:"), name)

    def test_hfc_is_told_apart(self):
        self.assertEqual(self.issuer_type("INE115A07QA1")["value"], "HFC")

    def test_government_owned_bank_is_a_bank_not_a_psu(self):
        field = self.issuer_type("INE062A08231")
        self.assertEqual(field["value"], "bank")
        self.assertEqual(field["quote"], "SYNTHETIC: issuer business is bank")

    def test_government_owned_company_is_a_psu_sourced_from_the_ownership_fact(self):
        field = self.issuer_type("INE733E07KI9")
        self.assertEqual((field["value"], field["status"]), ("PSU", "agent_found"))
        self.assertEqual(field["quote"], "SYNTHETIC: issuer ownership is government")

    def test_privately_owned_company_is_a_normal_company(self):
        field = self.issuer_type("INE081A08314")
        self.assertEqual(field["value"], "normal company")
        self.assertEqual(field["quote"], "SYNTHETIC: issuer ownership is private")


def fact(value, status="agent_found", **overrides):
    field = {"value": value, "source_url": "https://www.indiabondinfo.nsdl.com/bonds/x",
             "fetched_at": "2026-11-30", "status": status}
    if status == "agent_found":
        field["quote"] = "SYNTHETIC: " + str(value)
    field.update(overrides)
    return field


NOT_FOUND = fact(None, "not_found")


class FactsCase(Case):
    """Runs with a facts file written by the test."""

    def write_facts(self, content):
        path = os.path.join(self.dir, "found.json")
        with open(path, "w") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def run_facts(self, fields, *extra, isin="INE296A07RS9"):
        path = self.write_facts({"isin": isin, "fields": fields})
        return self.call(isin, "--found", path, *extra)

    def bundle_for(self, fields, *extra, isin="INE296A07RS9"):
        code, err = self.run_facts(fields, *extra, isin=isin)
        self.assertEqual(code, 0, err)
        return self.read()

GSEC = "IN0020230085"


class GovernmentTest(FactsCase):
    def test_government_security_has_a_snapshot_and_the_not_applicable_note(self):
        code, err = self.call(GSEC, "--found", os.path.join(FOUND, GSEC + ".json"))
        self.assertEqual(code, 0, err)
        data = self.read()
        fields = data["fields"]
        self.assertEqual(fields["coupon"]["value"], "7.18% p.a.")
        self.assertEqual(fields["maturity"]["value"], "2033-08-14")
        self.assertEqual(fields["issuer_type"]["value"], "Government")
        self.assertEqual(fields["issuer_type"]["status"], "agent_found")
        self.assertEqual(fields["issuer_type"]["quote"],
                         "SYNTHETIC: issuer name is Government of India")
        self.assertIn("credit analysis does not apply", " ".join(data["notes"]))

    def test_without_an_issuer_name_the_type_is_not_checked_but_the_note_stands(self):
        data = self.bundle_for({}, isin=GSEC)
        self.assertEqual(data["fields"]["issuer_type"], UNCHECKED)
        self.assertIn("credit analysis does not apply", " ".join(data["notes"]))

    def test_company_bond_has_no_government_note(self):
        data = self.bundle_for({"issuer_name": fact("Bajaj Finance Limited")})
        self.assertNotIn("credit analysis", " ".join(data["notes"]))

class ShareIsinTest(Case):
    def test_a_company_share_isin_is_not_a_bond(self):
        code, err = self.call("INE002A01018")
        self.assertRefused(code, 4, err, "INE002A01018", "not a Bond", "share")


class MissingFactsNoteTest(FactsCase):
    def test_facts_still_missing_after_the_name_is_found_are_asked_for(self):
        note = " ".join(self.bundle_for({"issuer_name": fact("Bajaj Finance Limited")})["notes"])
        for word in ("issuer_business", "issuer_ownership", "coupon", "--found"):
            self.assertIn(word, note)
        self.assertNotIn("issuer_name (", note)

    def test_the_note_says_a_blocked_source_is_not_checked_not_not_found(self):
        note = " ".join(self.bundle_for({})["notes"])
        for word in ("not_found only", "CAPTCHA", "blocked", "not_checked"):
            self.assertIn(word, note)


class OfficialSourceTest(FactsCase):
    def test_a_fact_from_any_other_website_is_refused(self):
        urls = ("https://www.indiabonds.com/x", "https://example.com/x",
                "https://nsdl.com.evil.example/x", "https://fakensdl.com/x",
                "https://evil.example/?u=https://nsdl.com", "https://:443/x", "https://nsdl.com@evil.example/x",
                "https://evil.example\\@nsdl.com/x")
        for url in urls:
            for field in (fact("7%", source_url=url), fact(None, "not_found", source_url=url)):
                with self.subTest(url=url, status=field["status"]):
                    code, err = self.run_facts({"coupon": field})
                    self.assertRefused(code, 1, err, "'coupon'", "NSDL", "CDSL")

    def test_exchange_and_rating_agency_pages_are_accepted_as_a_fallback(self):
        for url in ("https://www.nseindia.com/x", "https://nsearchives.nseindia.com/x.pdf",
                    "https://www.bseindia.com/x", "https://www.crisil.com/x",
                    "https://www.crisilratings.com/x", "https://www.icra.in/x",
                    "https://www.careratings.com/x.pdf", "https://www.careedge.in/x",
                    "https://www.indiaratings.co.in/x", "https://connect.acuite.in/x",
                    "https://www.infomerics.com/x.pdf",
                    "https://infomericstorage.blob.core.windows.net/uploads/x.pdf"):
            with self.subTest(url):
                data = self.bundle_for({"coupon": fact("7%", source_url=url)})
                self.assertEqual(data["fields"]["coupon"]["source_url"], url)

    def test_bond_selling_sites_and_other_storage_accounts_stay_refused(self):
        for url in ("https://www.brickworkratings.com/x", "https://bcrisp.in/x",
                    "https://gripinvest.in/x", "https://www.jiraaf.com/x",
                    "https://other.blob.core.windows.net/uploads/x.pdf",
                    "https://bseindia.com.evil.example/x"):
            with self.subTest(url):
                code, err = self.run_facts({"coupon": fact("7%", source_url=url)})
                self.assertRefused(code, 1, err, "'coupon'", "NSE", "BSE", "rating agency")

    def test_a_not_checked_fact_carries_no_link(self):
        field = fact(None, "not_checked", source_url="https://gripinvest.in/x", fetched_at=None)
        code, err = self.run_facts({"coupon": field})
        self.assertRefused(code, 1, err, "'coupon'", "not_checked", "null")

    def test_the_note_says_only_nsdl_or_cdsl_can_give_not_found(self):
        note = " ".join(self.bundle_for({})["notes"])
        self.assertIn("Use not_found only after reading NSDL or CDSL", note)
        self.assertIn("an NSE, BSE or agency page without it is not_checked", note)

    def test_the_note_keeps_not_checked_for_when_nsdl_and_cdsl_could_not_be_read(self):
        note = " ".join(self.bundle_for({})["notes"])
        self.assertIn("If two sources disagree, or NSDL and CDSL could not be read and no "
                      "fallback has the fact", note)
        self.assertNotIn("or none has the fact", note)

    def test_only_nsdl_or_cdsl_can_show_that_something_is_not_found(self):
        for url in ("https://www.bseindia.com/x", "https://www.icra.in/x"):
            with self.subTest(url):
                field = fact(None, "not_found", source_url=url)
                code, err = self.run_facts({"issuer_name": field})
                self.assertRefused(code, 1, err, "'issuer_name'", "not_found", "NSDL", "CDSL")

    def test_nsdl_and_cdsl_pages_are_accepted(self):
        for url in ("https://www.indiabondinfo.nsdl.com/CBDServices/#/couponDetails",
                    "https://nsdl.co.in/x", "https://WWW.CDSLINDIA.COM:443/x"):
            with self.subTest(url):
                data = self.bundle_for({"coupon": fact("7%", source_url=url)})
                self.assertEqual(data["fields"]["coupon"]["source_url"], url)

    def test_the_note_sends_the_agent_to_read_nsdl_or_cdsl_itself_without_asking(self):
        note = " ".join(self.bundle_for({})["notes"])
        for word in ("indiabondinfo.nsdl.com", "CDSL", "your own browser",
                     "Never accept terms, cookie banners or sign-ins for the Reader",
                     "NSE", "BSE", "rating agency", "Never use a bond-selling",
                     "If two sources disagree",
                     "leave the field not_checked and carry on"):
            self.assertIn(word, note)
        self.assertNotIn("ask the Reader to search", note)
        self.assertNotIn("public pages", note)


class NoteSafetyTest(FactsCase):
    def test_the_note_covers_a_page_that_will_not_open_terms_and_pasted_text(self):
        note = " ".join(self.bundle_for({})["notes"])
        for word in ("cannot be opened", "rejected", "block", "login", "certificate warning",
                     "accept", "terms", "page address", "date",
                     "pasted by the Reader"):
            self.assertIn(word, note)


class UnknownIsinTest(FactsCase):
    def test_issuer_checked_and_not_found_means_no_bond_and_no_bundle(self):
        for isin in ("INE296A07RS9", GSEC):
            with self.subTest(isin):
                code, err = self.run_facts({"issuer_name": NOT_FOUND}, isin=isin)
                self.assertRefused(code, 5, err, "No Bond was found", isin,
                                   "https://www.indiabondinfo.nsdl.com/bonds/x")

class StillToFindTest(FactsCase):
    def test_issuer_not_checked_writes_a_bundle_that_says_what_to_find_and_how(self):
        code, err = self.call("INE296A07RS9")
        self.assertEqual(code, 0, err)
        note = " ".join(self.read()["notes"])
        words = ("--found", "agent_found", "not_found", "not_checked", "bank, hfc, nbfc, other",
                 "government, private", "secured, unsecured", "listed, unlisted",
                 "YYYY-MM-DD", "perpetual") + FACT_FIELDS
        for word in words:
            self.assertIn(word, note)

    def test_government_note_does_not_ask_for_company_facts(self):
        note = " ".join(self.bundle_for({}, isin=GSEC)["notes"])
        self.assertIn("coupon", note)
        self.assertNotIn("issuer_business", note)
        self.assertNotIn("issuer_ownership", note)

class NameMismatchTest(FactsCase):
    def warnings_for(self, reader_name, found_name="Bajaj Finance Limited"):
        data = self.bundle_for({"issuer_name": fact(found_name)}, "--issuer", reader_name)
        return data["warnings"]

    def test_a_different_issuer_name_warns_showing_both_names(self):
        for reader_name in ("Bajaj Housing Finance", "Bajaj Finserv", "Bajaj"):
            with self.subTest(reader_name):
                warnings = self.warnings_for(reader_name)
                self.assertEqual(len(warnings), 1)
                self.assertTrue(warnings[0].startswith("Name mismatch"), warnings[0])
                self.assertIn(reader_name, warnings[0])
                self.assertIn("Bajaj Finance Limited", warnings[0])
                self.assertIn("check", warnings[0].lower())

    def test_case_punctuation_ampersand_and_legal_form_words_do_not_warn(self):
        pairs = (
            ("bajaj finance ltd.", "Bajaj Finance Limited"),
            ("The Bajaj Finance", "Bajaj Finance Limited"),
            ("Larsen and Toubro", "Larsen & Toubro Limited"),
            ("Example Capital Pvt. Ltd", "Example Capital Private Limited"),
            ("Example Capital Pvt Ltd", "Example Capital (Private) Ltd."),
        )
        for reader_name, found_name in pairs:
            with self.subTest(reader_name):
                self.assertEqual(self.warnings_for(reader_name, found_name), [])

    def test_private_limited_and_limited_are_different_names(self):
        warnings = self.warnings_for("Tata Capital Private Limited", "Tata Capital Limited")
        self.assertTrue(warnings and warnings[0].startswith("Name mismatch"), warnings)

    def test_the_same_accented_name_typed_two_ways_does_not_warn(self):
        self.assertEqual(self.warnings_for("Nestle\u0301 India", "Nestl\u00e9 India"), [])

    def test_a_name_with_nothing_left_to_compare_warns(self):
        for reader_name, found_name in (("", "Bajaj Finance Limited"), ("Ltd.", "The Limited")):
            with self.subTest(reader_name):
                warnings = self.warnings_for(reader_name, found_name)
                self.assertTrue(warnings and warnings[0].startswith("Name mismatch"), warnings)

    def test_name_given_before_the_issuer_is_found_is_noted_as_not_checked(self):
        data = self.bundle_for({}, "--issuer", "Bajaj Finance")
        self.assertEqual(data["warnings"], [])
        self.assertIn("'Bajaj Finance', could not be checked", " ".join(data["notes"]))
        self.assertIsNone(data["name_mismatch"])

    def test_the_bundle_holds_the_two_names_of_a_mismatch_as_data(self):
        for reader_name in ("Bajaj Housing Finance", ""):
            with self.subTest(reader_name):
                data = self.bundle_for({"issuer_name": fact("Bajaj Finance Limited")},
                                       "--issuer", reader_name)
                self.assertEqual(data["name_mismatch"],
                                 {"given": reader_name, "found": "Bajaj Finance Limited"})

    def test_no_mismatch_or_no_name_given_is_null(self):
        for argv in (("--issuer", "bajaj finance ltd."), ()):
            with self.subTest(argv):
                data = self.bundle_for({"issuer_name": fact("Bajaj Finance Limited")}, *argv)
                self.assertIsNone(data["name_mismatch"])


class IssuerTypeEvidenceTest(FactsCase):
    def test_missing_deciding_evidence_is_not_checked_never_normal_company(self):
        cases = {
            "nothing": {},
            "ownership only": {"issuer_ownership": fact("government")},
            "business other only": {"issuer_business": fact("other")},
            "ownership not found": {"issuer_business": fact("other"),
                                    "issuer_ownership": NOT_FOUND},
            "business not found": {"issuer_business": NOT_FOUND,
                                   "issuer_ownership": fact("private")},
        }
        for case, fields in cases.items():
            with self.subTest(case):
                self.assertEqual(self.bundle_for(fields)["fields"]["issuer_type"], UNCHECKED)


class BadFactsFileTest(FactsCase):
    def assertFactsRefused(self, content, *words, isin="INE296A07RS9"):
        path = self.write_facts(content)
        code, err = self.call(isin, "--found", path)
        self.assertRefused(code, 1, err, "facts file", *words)

    def test_unreadable_or_invalid_json_is_a_clear_error(self):
        code, err = self.call("INE296A07RS9", "--found", os.path.join(self.dir, "nope.json"))
        self.assertRefused(code, 1, err, "facts file", "nope.json")
        code, err = self.call("INE296A07RS9", "--found", self.dir)
        self.assertRefused(code, 1, err, "facts file")
        for content in ("{not json", "[" * 100000):
            self.assertFactsRefused(content, "found.json")
        with open(os.path.join(self.dir, "latin.json"), "wb") as f:
            f.write(b"\xff\xfe{")
        code, err = self.call("INE296A07RS9", "--found", os.path.join(self.dir, "latin.json"))
        self.assertRefused(code, 1, err, "facts file")

    def test_an_empty_found_path_is_an_error_not_ignored(self):
        code, err = self.call("INE296A07RS9", "--found", "")
        self.assertRefused(code, 1, err, "facts file")

    def test_the_file_must_have_exactly_an_isin_and_fields(self):
        for content in ([], "null", {"fields": {}}, {"isin": "INE296A07RS9"},
                        {"isin": "INE296A07RS9", "fields": []},
                        {"isin": 5, "fields": {}},
                        {"isin": "INE296A07RS9", "fields": {}, "extra": 1}):
            with self.subTest(content=content):
                self.assertFactsRefused(content, '"isin"', '"fields"')

    def test_the_file_isin_must_be_the_requested_isin_after_normalising(self):
        self.assertFactsRefused({"isin": "INE115A07QA1", "fields": {}},
                                "INE115A07QA1", "INE296A07RS9")
        path = self.write_facts({"isin": " ine296a07rs9", "fields": {}})
        code, err = self.call("INE296A07RS9", "--found", path)
        self.assertEqual(code, 0, err)

    def assertFieldRefused(self, name, field, *words):
        content = {"isin": "INE296A07RS9", "fields": {name: field}}
        self.assertFactsRefused(content, "'{}'".format(name), *words)

    def test_a_field_name_the_agent_may_not_give_is_refused(self):
        for name in ("rating", "issuer_type", "Coupon"):
            with self.subTest(name):
                self.assertFieldRefused(name, fact("x"), "not a field")

    def test_the_agent_may_not_claim_ok_or_error(self):
        self.assertFieldRefused("coupon", fact("7%", "ok"), "status", "agent_found")
        error = {"value": None, "source_url": None, "fetched_at": None, "status": "error"}
        self.assertFieldRefused("coupon", error, "status")

    def test_a_field_that_breaks_the_bundle_contract_is_refused(self):
        no_quote = fact("7%")
        del no_quote["quote"]
        cases = (
            ("text", "dict"),
            (no_quote, "quote"),
            (fact("7%", note="x"), "note"),
            (fact("7%", source_url="not a url"), "source_url"),
            (fact("7%", source_url="http://[bad"), "source_url"),
            (fact("7%", fetched_at="2099-01-01"), "fetched_at"),
            (fact("7%", "not_found"), "value"),
        )
        for field, word in cases:
            with self.subTest(word=word, field=field):
                self.assertFieldRefused("coupon", field, word)

    def test_controlled_fields_take_only_their_listed_values(self):
        for name, value in (("issuer_business", "NBFC"), ("issuer_business", "insurer"),
                            ("issuer_ownership", "public"), ("security", "yes"),
                            ("listing", True), ("security", ["secured"])):
            with self.subTest(name=name, value=value):
                self.assertFieldRefused(name, fact(value), "value")

    def test_maturity_is_a_real_date_or_perpetual(self):
        for value in ("15/03/2028", "2028-02-30", "2028-3-15", "20280315", "2028", 2028,
                      "Perpetual", "2028-03-15T00:00:00"):
            with self.subTest(value=value):
                self.assertFieldRefused("maturity", fact(value), "value", "YYYY-MM-DD")
        for value in ("2099-12-31", "perpetual"):
            with self.subTest(value=value):
                data = self.bundle_for({"maturity": fact(value)})
                self.assertEqual(data["fields"]["maturity"]["value"], value)

    def test_free_text_fields_must_be_text(self):
        for name in ("issuer_name", "coupon", "security", "issue_size"):
            for value in (7.9, True, ["x"], "  "):
                with self.subTest(name=name, value=value):
                    self.assertFieldRefused(name, fact(value), "value")

class RatingKeysInTheFactsFileTest(Case):
    ISIN = "INE296A07RS9"

    def facts(self, **extra):
        with open(os.path.join(FOUND, self.ISIN + ".json"), encoding="utf-8") as f:
            found = json.load(f)
        found.update(extra)
        return found

    def test_rating_pages_and_ratings_are_allowed_next_to_isin_and_fields(self):
        found = self.facts(rating_pages={"acuite": "https://connect.acuite.in/x"}, ratings={})
        isin, fields, _, _, _ = resolve.resolve(self.ISIN, None, found, datetime.date(2026, 12, 17))
        self.assertEqual(fields["issuer_name"]["status"], "agent_found")

    def test_isin_and_fields_stay_required_and_other_keys_stay_refused(self):
        for found in ({"isin": self.ISIN, "rating_pages": {}},
                      self.facts(extra=1), self.facts(ratings={}, other={})):
            with self.subTest(found=sorted(found)):
                with self.assertRaises(resolve.FactsError):
                    resolve.resolve(self.ISIN, None, found, datetime.date(2026, 12, 17))

    def test_name_words_is_public_and_ignores_case_punctuation_and_legal_form(self):
        self.assertEqual(resolve.name_words("ICL Fincorp Ltd."), resolve.name_words("icl fincorp limited"))


class SixTestIsinsTest(Case):
    def test_each_test_isin_resolves_from_its_facts_file(self):
        expected = {
            "INE296A07RS9": ("Bajaj Finance Limited", "NBFC"),
            "INE115A07QA1": ("LIC Housing Finance Limited", "HFC"),
            "INE062A08231": ("State Bank of India", "bank"),
            "INE733E07KI9": ("NTPC Limited", "PSU"),
            "INE081A08314": ("Tata Steel Limited", "normal company"),
            "IN0020230085": ("Government of India", "Government"),
        }
        for isin, (name, issuer_type) in expected.items():
            with self.subTest(isin):
                code, err = self.call(isin, "--issuer", name,
                                      "--found", os.path.join(FOUND, isin + ".json"))
                self.assertEqual(code, 0, err)
                data = self.read()
                self.assertEqual(data["isin"], isin)
                self.assertEqual(data["fields"]["issuer_name"]["value"], name)
                self.assertEqual(data["fields"]["issuer_type"]["value"], issuer_type)
                self.assertEqual(data["warnings"], [])


class FactNamesTest(unittest.TestCase):
    def test_every_bond_fact_and_the_issuer_type_has_one_reader_name(self):
        from analyze import resolve
        self.assertEqual(set(resolve.FACT_LABELS), set(resolve.FACT_FIELDS) | {"issuer_type"})

    def test_a_government_issuer_is_one_with_the_issuer_type_stated_as_government(self):
        from analyze import resolve
        stated = {"value": "Government", "source_url": "https://www.indiabondinfo.nsdl.com/x",
                  "fetched_at": "2026-12-16", "status": "agent_found", "quote": "q"}
        self.assertTrue(resolve.is_government({"issuer_type": stated}))
        for fields in ({}, {"issuer_type": dict(stated, value="PSU")},
                       {"issuer_type": {"value": None, "source_url": None, "fetched_at": None,
                                        "status": "not_checked"}}):
            with self.subTest(fields=fields):
                self.assertFalse(resolve.is_government(fields))


if __name__ == "__main__":
    unittest.main()
