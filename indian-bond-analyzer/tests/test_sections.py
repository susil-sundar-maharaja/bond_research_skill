"""The whole-bundle check (sections.validate): the envelope, then every section in the order
of sections.SECTIONS, each with its own contract (synthetic test data)."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
import sections  # noqa: E402
from tests.bundles import full_bundle  # noqa: E402

URL = "https://www.example.com/page"


def field(**overrides):
    base = {"value": 5, "source_url": URL, "fetched_at": "2026-12-16", "status": "ok"}
    base.update(overrides)
    return base


# Every section key of a bundle, in the order the sections are checked.
SECTION_KEYS = ["ratings", "rating_history", "rating_ages", "rating_comparison", "defaults", "trust_signals",
                "stated_warnings", "issuer_filings", "financials", "issue_purpose", "news",
                "group_entities", "earlier_bonds", "data_coverage", "risk", "exchange_ratings", "searches"]


class EverySectionIsRequiredTest(unittest.TestCase):
    def test_a_bundle_with_every_section_is_valid(self):
        sections.validate(full_bundle())

    def test_a_bundle_missing_any_section_is_rejected_naming_it(self):
        for key in SECTION_KEYS:
            with self.subTest(key=key):
                data = full_bundle()
                del data[key]
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(data)
                self.assertEqual(str(ctx.exception), "Bundle: {} is missing".format(key))

    def test_the_section_list_has_every_section_key_once_in_order(self):
        self.assertEqual([key for section in sections.SECTIONS for key in section.keys],
                         SECTION_KEYS)

    def test_the_envelope_is_checked_first(self):
        data = full_bundle()
        del data["isin"], data["defaults"]
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        self.assertEqual(str(ctx.exception), "Bundle: isin is missing")


class ContextTest(unittest.TestCase):
    def context(self):
        return sections.Context(found=None, fields={}, isin="INE000000000",
                                run_day=datetime.date(2026, 12, 17), fetcher=None)

    def test_a_step_sees_the_sections_made_before_it_read_only(self):
        context = self.context()
        defaults_section = full_bundle()["defaults"]
        context.add(sections.Section(("defaults",), None, None), {"defaults": defaults_section})
        self.assertIs(context.sections["defaults"], defaults_section)
        with self.assertRaises(TypeError):
            context.sections["defaults"] = {}

    def test_a_step_must_give_exactly_the_keys_of_its_section(self):
        section = sections.Section(("ratings", "rating_history"), None, None)
        for data in ({"ratings": {}}, {"ratings": {}, "rating_history": {}, "defaults": {}}):
            with self.subTest(data=list(data)):
                with self.assertRaises(ValueError):
                    self.context().add(section, data)

    def test_every_listed_section_has_a_step_and_a_validator(self):
        for section in sections.SECTIONS:
            self.assertTrue(callable(section.step) and callable(section.validate), section.keys)


class RatingsTest(unittest.TestCase):
    def bundle_with(self, ratings, ages=None):
        b = full_bundle()
        b["ratings"] = ratings
        b["rating_ages"] = ages or {}
        return b

    def test_ratings_by_agency_and_field_name_are_checked_with_the_field_contract(self):
        sections.validate(self.bundle_with({"acuite": {"rating": field(value="ACUITE BBB-")}},
                                           {"acuite": "undated"}))
        bad = field(value=None)  # status ok but no value
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(self.bundle_with({"acuite": {"rating": bad}}))
        self.assertIn("rating", str(ctx.exception))

    def test_ratings_of_the_wrong_shape_are_rejected(self):
        for bad in ([], None, "x", {"acuite": []}, {"acuite": None}, {1: {}}):
            with self.assertRaises(bundle.ContractError, msg=bad) as ctx:
                sections.validate(self.bundle_with(bad))
            self.assertIn("ratings", str(ctx.exception))


class RatingHistoryTest(unittest.TestCase):
    CHANGE = {"from": "ACUITE BB+", "to": "ACUITE BBB-", "direction": "up", "notches": 1}

    def bundle_with(self, **extra):
        b = full_bundle()
        b.update(extra)
        return b

    def entry(self, change=None, **fields):
        fields = fields or {"rating": field(value="ACUITE BBB-")}
        return {"fields": fields, "change": change}

    def test_a_history_of_valid_entries_with_and_without_a_change_is_valid(self):
        history = {"acuite": [self.entry(), self.entry(self.CHANGE)]}
        sections.validate(self.bundle_with(rating_history=history))

    def test_a_field_in_an_entry_is_checked_with_the_field_contract(self):
        bad = {"acuite": [self.entry(rating=field(value=None))]}
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(self.bundle_with(rating_history=bad))
        self.assertIn("acuite", str(ctx.exception))
        self.assertIn("rating", str(ctx.exception))

    def test_a_history_of_the_wrong_shape_is_rejected(self):
        wrong = (
            [], None, {"acuite": {}}, {"acuite": [None]}, {"acuite": [{"fields": {}}]},
            {"acuite": [{"fields": [], "change": None}]},
            {"acuite": [{"fields": {}, "change": "up"}]},
            {"acuite": [{"fields": {}, "change": dict(self.CHANGE, direction="sideways")}]},
            {"acuite": [{"fields": {}, "change": dict(self.CHANGE, notches=-1)}]},
            {"acuite": [{"fields": {}, "change": {"from": "x"}}]}, {1: []})
        for bad in wrong:
            with self.subTest(bad=bad):
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(self.bundle_with(rating_history=bad))
                self.assertIn("rating_history", str(ctx.exception))

    def test_a_comparison_of_the_wrong_shape_is_rejected(self):
        for bad in ([], None, {"pairs": []}, {"pairs": {}, "conflicts": []},
                    {"pairs": [], "conflicts": [1]}, {"pairs": ["x"], "conflicts": []}):
            with self.subTest(bad=bad):
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(self.bundle_with(rating_comparison=bad))
                self.assertIn("rating_comparison", str(ctx.exception))

    def test_a_valid_comparison_is_valid(self):
        sections.validate(ComparisonContractTest().bundle())


def _rated(symbol, day, url, **more):
    def one(value):
        return field(value=value, source_url=url, status="agent_found", quote="q")
    fields = {"rating": one(symbol), "instrument": one("NCD")}
    if day:
        fields["rating_date"] = one(day)
    fields.update({name: one(value) for name, value in more.items()})
    return fields


class ComparisonContractTest(unittest.TestCase):
    """rating_comparison is checked against the Ratings: every key and type the report reads."""
    PAIR = {"agencies": ["crisil", "icra"], "compared": True, "not_compared_because": None,
            "higher": "crisil", "notch_gap": 2, "date_gap_days": 3}
    APART = {"agencies": ["crisil", "icra"], "compared": False, "higher": None,
             "notch_gap": None, "date_gap_days": None,
             "not_compared_because": "they are for different instruments"}
    CONFLICT = {"topic": "liquidity", "agencies": ["crisil", "icra"],
                "texts": {"crisil": "Liquidity is adequate", "icra": "Liquidity is stretched"}}

    def bundle(self, pairs=None, conflicts=None, icra_day="2026-06-04"):
        b = full_bundle()
        b["ratings"] = {
            "crisil": _rated("CRISIL AA", "2026-06-01", "https://www.crisilratings.com/x",
                             strengths=["Liquidity is adequate"]),
            "icra": _rated("[ICRA]A+", icra_day, "https://www.icra.in/x",
                           weaknesses=["Liquidity is stretched"])}
        b["rating_ages"] = {"crisil": "current",
                            "icra": "current" if icra_day else "undated"}
        b["rating_comparison"] = {"pairs": [self.PAIR] if pairs is None else pairs,
                                  "conflicts": [] if conflicts is None else conflicts}
        return b

    def refused(self, data):
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(data)
        self.assertIn("rating_comparison", str(ctx.exception))

    def test_the_shapes_compare_gives_are_valid(self):
        sections.validate(self.bundle())
        sections.validate(self.bundle(pairs=[self.APART], conflicts=[self.CONFLICT]))
        sections.validate(self.bundle(pairs=[dict(self.PAIR, higher=None, notch_gap=0)]))
        sections.validate(self.bundle(pairs=[dict(self.PAIR, date_gap_days=None)],
                                      icra_day=None))

    def test_a_pair_is_refused_unless_it_is_every_two_rated_agencies_in_order(self):
        for pairs in ([], [self.PAIR, self.PAIR], [dict(self.PAIR, agencies=["icra", "crisil"])],
                      [dict(self.PAIR, agencies=["crisil", "care"])],
                      [dict(self.PAIR, agencies="crisil")], [{"agencies": ["crisil", "icra"]}],
                      [dict(self.PAIR, extra=1)]):
            with self.subTest(pairs=pairs):
                self.refused(self.bundle(pairs=pairs))

    def test_a_compared_pair_needs_its_gaps_and_no_reason(self):
        for bad in (dict(self.PAIR, compared=1), dict(self.PAIR, compared=None),
                    dict(self.PAIR, notch_gap=None), dict(self.PAIR, notch_gap=-1),
                    dict(self.PAIR, notch_gap=True), dict(self.PAIR, notch_gap=1.5),
                    dict(self.PAIR, higher=None), dict(self.PAIR, higher="care"),
                    dict(self.PAIR, higher=["crisil"]), dict(self.PAIR, notch_gap=0),
                    dict(self.PAIR, date_gap_days=None), dict(self.PAIR, date_gap_days=4),
                    dict(self.PAIR, date_gap_days="3"), dict(self.PAIR, date_gap_days=True),
                    dict(self.PAIR, not_compared_because="a reason")):
            with self.subTest(bad=bad):
                self.refused(self.bundle(pairs=[bad]))
        self.refused(self.bundle(pairs=[self.PAIR], icra_day=None))  # no date, no Date gap

    def test_a_pair_not_compared_needs_a_reason_and_no_gaps(self):
        for bad in (dict(self.APART, not_compared_because=None),
                    dict(self.APART, not_compared_because=" "),
                    dict(self.APART, not_compared_because=5),
                    dict(self.APART, notch_gap=0), dict(self.APART, higher="crisil"),
                    dict(self.APART, date_gap_days=3)):
            with self.subTest(bad=bad):
                self.refused(self.bundle(pairs=[bad]))

    def test_a_conflict_quotes_each_agency_s_own_stated_reason_on_a_known_topic(self):
        texts = self.CONFLICT["texts"]
        for bad in (dict(self.CONFLICT, topic="mood"), dict(self.CONFLICT, topic=None),
                    dict(self.CONFLICT, topic=["liquidity"]),
                    dict(self.CONFLICT, agencies=["crisil", "care"]),
                    dict(self.CONFLICT, agencies=None),
                    dict(self.CONFLICT, texts=None), dict(self.CONFLICT, texts={}),
                    dict(self.CONFLICT, texts=dict(texts, care="x")),
                    dict(self.CONFLICT, texts=dict(texts, icra=5)),
                    dict(self.CONFLICT, texts=dict(texts, icra="Liquidity is fine")),
                    {"topic": "liquidity", "agencies": ["crisil", "icra"]}):
            with self.subTest(bad=bad):
                self.refused(self.bundle(conflicts=[bad]))
        self.refused(self.bundle(conflicts=[self.CONFLICT, self.CONFLICT]))

    def test_ordinary_agency_wording_with_hold_on_to_is_a_valid_conflict_text(self):
        text = "Adequate liquidity; ability to hold on to market share"
        data = self.bundle(pairs=[self.APART], conflicts=[dict(self.CONFLICT, texts=dict(
            self.CONFLICT["texts"], crisil=text))])
        data["ratings"]["crisil"]["strengths"]["value"] = [text]
        sections.validate(data)

    def test_a_conflict_text_that_reads_as_advice_is_refused(self):
        data = self.bundle(conflicts=[dict(self.CONFLICT, texts=dict(
            self.CONFLICT["texts"], icra="Liquidity is stretched, sell now"))])
        data["ratings"]["icra"]["weaknesses"]["value"] = ["Liquidity is stretched, sell now"]
        self.refused(data)


class RatingNamesTest(unittest.TestCase):
    """The agencies and field names of ratings and rating_history are the known ones."""

    def test_an_unknown_agency_or_field_name_is_refused(self):
        entry = {"fields": {"rating": field(value="CRISIL AA")}, "change": None}
        for key, value in (("ratings", {"moodys": {"rating": field(value="Aa1")}}),
                           ("ratings", {"crisil": {"score": field(value=5)}}),
                           ("rating_history", {"moodys": [entry]}),
                           ("rating_history", {"crisil": [dict(entry, fields={
                               "note": field(value="x")})]})):
            with self.subTest(key=key, value=value):
                b = full_bundle()
                b[key] = value
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(b)
                self.assertIn(key, str(ctx.exception))


class DefaultsSectionTest(unittest.TestCase):
    def bundle_with(self, **groups):
        b = full_bundle()
        b["defaults"] = dict({"history": self.NOT_CHECKED, "payment_status": self.NOT_CHECKED},
                             **groups)
        return b

    CHECK = {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}
    NOT_CHECKED = {"state": "not_checked", "check": CHECK, "rows": []}
    BSE = "https://www.bseindia.com/x"
    ROW = {"event_date": field(value="2024-03-01", status="agent_found", quote="q", source_url=BSE),
           "kind": field(value="default", status="agent_found", quote="q", source_url=BSE),
           "description": field(value="Delay", status="agent_found", quote="q", source_url=BSE)}
    PAID = {"due_date": field(value="2024-03-01", status="agent_found", quote="q", source_url=BSE),
            "status": field(value="paid", status="agent_found", quote="q", source_url=BSE)}

    def test_each_state_with_its_check_and_rows_is_valid(self):
        sections.validate(self.bundle_with(
            history={"state": "found", "check": None, "rows": [self.ROW]},
            payment_status={"state": "not_found",
                            "check": field(value=None, status="not_found", source_url=self.BSE),
                            "rows": []}))
        sections.validate(self.bundle_with(
            payment_status={"state": "found", "check": None, "rows": [self.PAID]}))
        sections.validate(self.bundle_with())

    def test_a_source_off_the_sites_the_facts_check_accepts_is_refused(self):
        blog = "https://www.example.com/blog"
        moved = dict(self.ROW, kind=dict(self.ROW["kind"], source_url=blog))
        rating_site = dict(self.PAID, status=dict(self.PAID["status"],
                                                  source_url="https://www.icra.in/x"))
        for groups in ({"history": {"state": "found", "check": None, "rows": [moved]}},
                       {"payment_status": {"state": "found", "check": None,
                                           "rows": [rating_site]}},  # filings: exchanges only
                       {"history": {"state": "not_found", "rows": [],
                                    "check": field(value=None, status="not_found",
                                                   source_url=blog)}}):
            with self.subTest(groups=groups):
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(self.bundle_with(**groups))
                self.assertIn("source_url", str(ctx.exception))

    def test_a_row_has_exactly_its_group_s_fields_and_a_known_kind(self):
        for row in (dict(self.ROW, kind=dict(self.ROW["kind"], value="fraud")),
                    dict(self.ROW, kind=dict(self.ROW["kind"], value=["default"])),
                    {key: value for key, value in self.ROW.items() if key != "description"},
                    dict(self.ROW, status=self.PAID["status"])):
            with self.subTest(row=row):
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(self.bundle_with(
                        history={"state": "found", "check": None, "rows": [row]}))
                self.assertIn("defaults", str(ctx.exception))

    def test_a_group_of_the_wrong_shape_is_rejected(self):
        found = {"state": "found", "check": None, "rows": [self.ROW]}
        wrong = (
            [], None, {"history": self.NOT_CHECKED}, {"history": [], "payment_status": []},
            dict(self.NOT_CHECKED, state="maybe"),
            dict(found, rows=[]),                      # found with nothing to show
            dict(found, check=self.CHECK),             # found must not carry a check
            dict(self.NOT_CHECKED, rows=[self.ROW]),   # not_checked with rows
            dict(self.NOT_CHECKED, check=None),
            dict(self.NOT_CHECKED, check=field(value=None, status="not_found")),  # wrong status
            {"state": "not_found", "check": self.CHECK, "rows": []},
            dict(found, rows=[{"kind": field(value=None, status="not_found")}]),
            dict(found, rows=[{"kind": field(value="default", status="error")}]),
            dict(found, rows=["x"]), dict(found, rows={}))
        for bad in wrong:
            with self.subTest(bad=bad):
                b = self.bundle_with()
                b["defaults"] = bad if not isinstance(bad, dict) or "state" not in bad else {
                    "history": bad, "payment_status": self.NOT_CHECKED}
                with self.assertRaises(bundle.ContractError) as ctx:
                    sections.validate(b)
                self.assertIn("defaults", str(ctx.exception))

    def test_a_row_field_is_checked_with_the_field_contract(self):
        row = {"kind": field(value=None, status="agent_found", quote="q")}
        with self.assertRaises(bundle.ContractError) as ctx:
            sections.validate(self.bundle_with(
                history={"state": "found", "check": None, "rows": [row]}))
        self.assertIn("kind", str(ctx.exception))


class TrustSignalsTest(unittest.TestCase):
    IDS = ["rating_gap", "agency_switch", "unaccepted_rating", "withdrawn_rating", "slow_mover",
           "issuer_not_cooperating", "sharp_drop", "high_rating_before_default"]
    LINK = {"source_url": "https://www.icra.in/x", "fetched_at": "2026-12-15"}

    def signals(self):
        return [{"id": name, "state": "not_fired", "fact": "", "why": "A neutral line.",
                 "evidence": [], "reason": None} for name in self.IDS]

    def check(self, found):
        b = full_bundle()
        b["trust_signals"] = found
        sections.validate(b)

    def test_eight_signals_in_order_are_valid(self):
        self.check(self.signals())

    def test_a_fired_signal_needs_fact_why_and_a_valid_evidence_link(self):
        fired = dict(self.signals()[0], state="fired", fact="A fact.", evidence=[self.LINK])
        found = self.signals()
        found[0] = fired
        self.check(found)
        for bad in (dict(fired, fact=" "), dict(fired, why=""), dict(fired, evidence=[]),
                    dict(fired, evidence=[{"source_url": "not a url", "fetched_at": "2026-12-15"}]),
                    dict(fired, evidence=[{"source_url": "https://www.icra.in/x"}]),
                    dict(fired, evidence=[dict(self.LINK, quote="")])):
            with self.subTest(bad=bad):
                found[0] = bad
                with self.assertRaises(bundle.ContractError) as ctx:
                    self.check(found)
                self.assertIn("trust_signals", str(ctx.exception))

    def test_an_evidence_quote_that_reads_as_advice_is_refused(self):
        found = self.signals()
        found[0] = dict(found[0], state="fired", fact="A fact.",
                        evidence=[dict(self.LINK, quote="Strong buy now")])
        with self.assertRaises(bundle.ContractError) as ctx:
            self.check(found)
        self.assertIn("trust_signals", str(ctx.exception))
        found[0]["evidence"] = [dict(self.LINK, quote="The lender alleged fraud")]  # attributed
        self.check(found)

    def test_signals_of_the_wrong_shape_are_rejected(self):
        found = self.signals()
        wrong = ([], None, {}, found[:7], list(reversed(found)),
                 [dict(found[0], state="maybe")] + found[1:],
                 [dict(found[0], extra=1)] + found[1:],
                 [dict(found[0], state="not_checked")] + found[1:],  # no reason given
                 [dict(found[0], fact=5)] + found[1:],
                 [dict(found[0], fact="A fact.")] + found[1:],  # not_fired states no fact
                 [dict(found[0], state="not_checked", reason="why",
                       evidence=[self.LINK])] + found[1:])  # not_checked has no evidence
        for bad in wrong:
            with self.subTest(bad=bad):
                with self.assertRaises(bundle.ContractError) as ctx:
                    self.check(bad)
                self.assertIn("trust_signals", str(ctx.exception))


class PurposeBundleHelpers:
    IDS = ["purpose_missing", "growth_not_seen", "refinancing_pattern", "vague_purpose",
           "issues_with_negative_cash_flow"]
    LINK = {"source_url": "https://www.bseindia.com/x.pdf", "fetched_at": "2026-12-15"}

    def section(self):
        checks = [{"id": name, "state": "cannot_verify", "fact": "Not enough data.",
                   "why": "A neutral line.", "evidence": [], "reason": "Not read."}
                  for name in self.IDS]
        return {"applies": True, "issuer_type": "normal company",
                "stated": {"state": "not_checked", "source_url": None, "fetched_at": None,
                           "issue_date": None, "issue_size": None, "objects": [], "classes": []},
                "earlier_issues": {"state": "not_checked", "source_url": None,
                                   "fetched_at": None, "issues": []},
                "checks": checks, "old_data": False}

    def found(self):
        section = self.section()
        section["stated"] = dict(
            section["stated"], state="found", source_url=self.LINK["source_url"],
            fetched_at="2026-12-15", issue_date="2026-06-10",
            issue_size={"value": "Rs 500 Cr", "quote": "Issue of Rs 500 Cr"},
            objects=[{"quote": "Repayment of loans", "share": None, "classes": ["refinancing"]}],
            classes=["refinancing"])
        section["checks"][0] = dict(section["checks"][0], state="not_flagged",
                                    fact="The offer document states the purpose.", reason=None)
        section["checks"][1] = dict(section["checks"][1], state="not_applicable",
                                    reason="No object of the issue is growth or capex.")
        return section

    def check(self, section):
        b = full_bundle()
        b["issue_purpose"] = section
        sections.validate(b)

    def rejected(self, section):
        with self.assertRaises(bundle.ContractError) as ctx:
            self.check(section)
        self.assertIn("issue_purpose", str(ctx.exception))



class IssuePurposeSectionTest(PurposeBundleHelpers, unittest.TestCase):
    def test_valid_sections_are_accepted(self):
        self.check(self.section())
        self.check(self.found())

    def test_a_section_that_does_not_apply_has_no_checks(self):
        self.check(dict(self.section(), applies=False, issuer_type="Government", checks=[]))
        self.rejected(dict(self.section(), applies=False, issuer_type="Government"))

    def test_five_checks_in_order_are_needed(self):
        section = self.section()
        for checks in (section["checks"][:4], list(reversed(section["checks"])), []):
            self.rejected(dict(section, checks=checks))

    def test_a_flagged_check_needs_evidence_with_a_source_url(self):
        section = self.section()
        section["stated"] = dict(section["stated"], state="not_found",
                                 source_url=self.LINK["source_url"], fetched_at="2026-12-15")
        flagged = dict(section["checks"][0], state="flagged", fact="A fact.", reason=None)
        section["checks"][0] = dict(flagged, evidence=[self.LINK])
        self.check(section)
        for bad in (dict(flagged, evidence=[]),
                    dict(flagged, evidence=[{"fetched_at": "2026-12-15"}]),
                    dict(flagged, evidence=[dict(self.LINK, source_url="not a url")]),
                    dict(flagged, evidence=[dict(self.LINK, quote="")]),
                    dict(flagged, fact=" ", evidence=[self.LINK]),
                    dict(flagged, why="", evidence=[self.LINK]),
                    dict(flagged, state="maybe", evidence=[self.LINK])):
            with self.subTest(bad=bad):
                section["checks"][0] = bad
                self.rejected(section)

    def test_a_cannot_verify_or_not_applicable_check_says_why(self):
        for state in ("cannot_verify", "not_applicable"):
            section = self.section()
            section["checks"][1] = dict(section["checks"][1], state=state, reason=" ")
            self.rejected(section)

    def test_the_stated_purpose_must_match_its_state(self):
        for change in ({"state": "found", "objects": []},
                       {"state": "found", "source_url": None},
                       {"state": "found", "issue_date": "June"},
                       {"state": "maybe"},
                       {"state": "found", "classes": ["growth_capex"]},
                       {"state": "not_checked", "source_url": "https://www.bseindia.com/x"}):
            with self.subTest(change=change):
                section = self.found()
                section["stated"] = dict(section["stated"], **change)
                self.rejected(section)

    def test_an_object_needs_a_quote_and_known_classes(self):
        for item in ({"quote": "", "share": None, "classes": []},
                     {"quote": "x", "share": None, "classes": ["fun"]},
                     {"quote": "x", "share": 5, "classes": []}):
            with self.subTest(item=item):
                section = self.found()
                section["stated"] = dict(section["stated"], objects=[item], classes=[])
                self.rejected(section)

    def test_earlier_issues_must_match_their_state(self):
        section = self.section()
        old = {"issue_date": "2025-01-10", "source_url": self.LINK["source_url"],
               "fetched_at": "2026-12-15",
               "objects": [{"quote": "Repayment of loans", "share": None,
                            "classes": ["refinancing"]}], "classes": ["refinancing"]}
        section["earlier_issues"] = {"state": "found", "source_url": self.LINK["source_url"],
                                     "fetched_at": "2026-12-15", "issues": [old]}
        self.check(section)
        for change in ({"issues": []}, {"state": "not_found"}, {"state": "not_checked"},
                       {"issues": [dict(old, issue_date="soon")]}):
            with self.subTest(change=change):
                bad = dict(section, earlier_issues=dict(section["earlier_issues"], **change))
                self.rejected(bad)


class IssuePurposeConsistencyTest(PurposeBundleHelpers, unittest.TestCase):
    """The check states must agree with the section they were built from, and every source
    must be on an allowed site."""

    def rejects(self, section):
        with self.assertRaises(bundle.ContractError) as ctx:
            self.check(section)
        self.assertIn("issue_purpose", str(ctx.exception))

    def with_check(self, section, at, **change):
        section["checks"][at] = dict(section["checks"][at], **change)
        return section

    def test_purpose_missing_follows_the_stated_state(self):
        flagged = {"state": "flagged", "fact": "The offer document states no purpose.",
                   "reason": None, "evidence": [self.LINK]}
        self.rejects(self.with_check(self.found(), 0, **flagged))  # found, but flagged
        missing = self.section()
        missing["stated"] = dict(missing["stated"], state="not_found",
                                 source_url=self.LINK["source_url"], fetched_at="2026-12-15")
        self.rejects(self.with_check(missing, 0, state="not_flagged", reason=None))
        self.check(self.with_check(missing, 0, **flagged))
        self.rejects(self.with_check(self.found(), 0, state="cannot_verify", reason="No."))
        self.rejects(self.with_check(self.section(), 0, state="not_flagged", reason=None))

    def test_growth_not_seen_is_not_applicable_when_no_object_is_growth_or_capex(self):
        self.rejects(self.with_check(self.found(), 1, state="not_flagged", reason=None))
        self.rejects(self.with_check(self.found(), 1, state="cannot_verify", reason="No."))

    def test_growth_not_applicable_with_a_growth_object_is_refused(self):
        section = self.found()
        section["stated"]["objects"][0] = {"quote": "Capital expenditure", "share": None,
                                           "classes": ["growth_capex"]}
        section["stated"]["classes"] = ["growth_capex"]
        self.rejects(section)  # growth_not_seen is still not_applicable

    def test_vague_purpose_with_no_general_corporate_object_is_not_flagged(self):
        self.rejects(self.with_check(self.found(), 3, state="flagged", fact="A fact.",
                                     reason=None, evidence=[self.LINK]))

    def test_a_lender_has_no_capex_or_cash_flow_check(self):
        for kind in ("NBFC", "HFC", "bank"):
            section = dict(self.found(), issuer_type=kind)
            self.rejects(section)  # growth_not_seen is not_applicable, cash flow is not
            section = self.with_check(section, 4, state="not_applicable", reason="Lender.")
            self.check(section)
            self.rejects(self.with_check(section, 1, state="cannot_verify", reason="No."))
        section = self.with_check(dict(self.found(), issuer_type=None), 1, state="cannot_verify",
                                  reason="Issuer type not known.")
        self.check(section)

    def test_the_classes_of_an_object_must_be_those_of_its_words(self):
        section = self.found()
        section["stated"]["objects"][0]["classes"] = ["growth_capex"]
        section["stated"]["classes"] = ["growth_capex"]
        self.rejects(section)
        section = self.found()
        section["stated"]["objects"][0]["classes"] = []
        section["stated"]["classes"] = []
        self.rejects(section)

    def test_the_classes_of_an_earlier_issue_must_be_those_of_its_words(self):
        section = self.found()
        old = {"issue_date": "2025-01-10", "source_url": self.LINK["source_url"],
               "fetched_at": "2026-12-15",
               "objects": [{"quote": "Repayment of loans", "share": None,
                            "classes": ["growth_capex"]}], "classes": ["growth_capex"]}
        section["earlier_issues"] = {"state": "found", "source_url": self.LINK["source_url"],
                                     "fetched_at": "2026-12-15", "issues": [old]}
        self.rejects(section)

    def test_every_source_must_be_on_an_allowed_site(self):
        bad = "https://example.com/x.pdf"
        section = self.found()
        section["stated"]["source_url"] = bad
        self.rejects(section)
        section = self.found()
        old = {"issue_date": "2025-01-10", "source_url": bad, "fetched_at": "2026-12-15",
               "objects": [{"quote": "Repayment of loans", "share": None,
                            "classes": ["refinancing"]}], "classes": ["refinancing"]}
        section["earlier_issues"] = {"state": "found", "source_url": self.LINK["source_url"],
                                     "fetched_at": "2026-12-15", "issues": [old]}
        self.rejects(section)
        section["earlier_issues"]["issues"][0]["source_url"] = self.LINK["source_url"]
        section["earlier_issues"]["source_url"] = bad
        self.rejects(section)
        section = self.found()
        section["checks"][0] = dict(section["checks"][0],
                                    evidence=[dict(self.LINK, source_url=bad)])
        self.rejects(section)

    def test_the_agency_sites_and_sebi_are_allowed(self):
        for url in ("https://www.sebi.gov.in/a.pdf", "https://www.nseindia.com/a",
                    "https://www.crisilratings.com/a"):
            section = self.found()
            section["stated"]["source_url"] = url
            self.check(section)


class SectionListTest(unittest.TestCase):
    def test_data_coverage_decides_about_every_section_with_parts(self):
        from analyze import risk
        self.assertEqual({section.keys[0] for section in sections.SECTIONS if section.parts},
                         (set(risk.COVERAGE_PARTS.values()) | set(risk.NOT_COUNTED)) - {"fields"})

    def test_a_validator_reads_only_keys_of_earlier_sections(self):
        made = ["isin", "fields"]  # the envelope and the Bond facts come before every section
        for section in sections.SECTIONS:
            for key in section.reads:
                with self.subTest(section=section.keys, key=key):
                    self.assertIn(key, made)
            made += section.keys


if __name__ == "__main__":
    unittest.main()
