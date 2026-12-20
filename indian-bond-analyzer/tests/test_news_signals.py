"""News signals (analyze/news.py, change 5): a News item may carry a signal from a closed list,
counted only from the words of its exact headline (each signal's required words, the headline
names the Issuer or a short name the agent showed is the Issuer, no wrongdoing word, no
hypothetical, question or negation), never a judgement of the news. The Risk factor
news_signals (4 points per distinct signal, at most 12, counted once with the same event in
another factor) and the report's section 6 (synthetic test data, no network)."""

import copy
import datetime
import unittest

from tests import test_stated_warnings as sws

import bundle  # noqa: E402  (sys.path is set by test_stated_warnings)
import clock  # noqa: E402
import report  # noqa: E402
import sections  # noqa: E402
from analyze import facts, news, risk, screen  # noqa: E402
from analyze.facts import FactsError  # noqa: E402
from tests import reportcases  # noqa: E402
from tests.bundles import empty_sections  # noqa: E402

RUN_DAY = datetime.date(2026, 12, 17)
BS = "https://www.business-standard.com/finance/news/synthetic-{}"
ISSUER = "Acme Finance Limited"


def name_field(value=ISSUER, status="agent_found"):
    if status != "agent_found":
        return {"value": None, "source_url": None, "fetched_at": None, "status": status}
    return {"value": value, "source_url": "https://www.nseindia.com/get-quotes/synthetic",
            "fetched_at": "2026-12-16", "status": "agent_found",
            "quote": "SYNTHETIC: " + value}


FIELDS = {"issuer_name": name_field()}
# One headline that holds the required words of each signal and names the Issuer.
GOOD = {
    "payment_trouble": "Acme Finance delays interest payment on NCDs",
    "legal_or_lender_action": "NCLT admits insolvency plea against Acme Finance",
    "funding_stress": "Acme Finance hit by cash crunch as lenders pull back",
    "management_or_auditor_exit": "Acme Finance CEO resigns",
    "regulatory_action": "RBI imposes penalty on Acme Finance",
    "rating_cut_elsewhere": "Moody's downgrades Acme Finance ratings",
}
# A headline that names the Issuer but misses (some of) the signal's required words.
MISSING = {
    "payment_trouble": "Acme Finance delays product launch",
    "legal_or_lender_action": "Acme Finance files quarterly results with the exchange",
    "funding_stress": "Acme Finance raises funds from banks",
    "management_or_auditor_exit": "Acme Finance appoints new CEO",
    "regulatory_action": "RBI governor speaks at Acme Finance event",
    "rating_cut_elsewhere": "Moody's reviews Acme Finance",
}
_COUNT = [0]


def item(quote, signal=None, **over):
    _COUNT[0] += 1
    base = {"category": "legal_or_default", "outlet": "Business Standard", "date": "2026-11-10",
            "source_url": BS.format(_COUNT[0]), "fetched_at": "2026-12-16", "quote": quote}
    if signal is not None:
        base["signal"] = signal
    base.update(over)
    return base


def alias(name="Acme", quote="SYNTHETIC: Acme Finance Limited (Acme) is a non-bank lender",
          **over):
    base = {"name": name, "quote": quote, "source_url": BS.format("profile"),
            "fetched_at": "2026-12-16"}
    base.update(over)
    return base


def given(*items, names=None):
    found = {"news": {"status": "agent_found", "source_url": None, "fetched_at": None,
                      "items": list(items)}}
    if names is not None:
        found["news_names"] = names
    return found


def collect(*items, names=None, fields=FIELDS, run_day=RUN_DAY):
    return news.collect(given(*items, names=names), fields, run_day)


def shown_items(section):
    return [one for group in section["groups"] for one in group["items"]]


class AcceptedTest(unittest.TestCase):
    def test_each_signal_is_kept_on_its_item_when_the_headline_holds_its_words(self):
        for signal, headline in GOOD.items():
            with self.subTest(signal):
                section, _, _ = collect(item(headline, signal))
                (one,) = shown_items(section)
                self.assertEqual(one["signal"], signal)
                self.assertEqual(one["headline"], headline)  # exact, never changed
                news.validate(section, FIELDS)

    def test_an_item_without_a_signal_is_shown_as_before_with_no_signal_key(self):
        section, _, _ = collect(item("Acme Finance reports quarterly results"))
        (one,) = shown_items(section)
        self.assertNotIn("signal", one)
        self.assertNotIn("names", section)

    def test_the_signals_are_a_closed_list_with_plain_reader_names(self):
        self.assertEqual(news.SIGNALS, tuple(GOOD))
        self.assertEqual(set(news.SIGNAL_NAMES), set(news.SIGNALS))
        with self.assertRaises(FactsError) as caught:
            collect(item(GOOD["payment_trouble"], "distress"))
        self.assertIn("payment_trouble", str(caught.exception))

    def test_the_two_published_yes_bank_headlines_are_accepted(self):
        fields = {"issuer_name": name_field("Yes Bank Limited")}
        section, _, _ = collect(
            item("Moody's downgrades Yes Bank's ratings, assigns negative outlook",
                 "rating_cut_elsewhere", date="2026-10-01"),
            item("RBI found Rs 3,277-cr divergence in NPA provisioning for FY19: YES Bank",
                 "regulatory_action", date="2026-09-01"), fields=fields)
        self.assertEqual([one["signal"] for one in shown_items(section)],
                         ["rating_cut_elsewhere", "regulatory_action"])
        news.validate(section, fields)

    def test_an_item_of_the_evidence_window_is_accepted_with_an_as_of_day(self):
        as_of = clock.evidence_day(datetime.date(2025, 7, 31), RUN_DAY)
        section, _, _ = collect(item(GOOD["regulatory_action"], "regulatory_action",
                                     date="2024-08-20"), run_day=as_of)
        (one,) = shown_items(section)
        self.assertEqual((one["date"], one["signal"]), ("2024-08-20", "regulatory_action"))
        news.validate(section, FIELDS)


class RequiredWordsTest(unittest.TestCase):
    def test_a_headline_without_the_words_of_its_signal_is_refused_naming_them(self):
        for signal, headline in MISSING.items():
            with self.subTest(signal):
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, signal))
                self.assertIn(signal, str(caught.exception))
                self.assertIn("must hold", str(caught.exception))

    def test_the_words_count_only_at_the_start_of_a_word(self):
        # "ban" inside "bank" and "plea" inside "pleased" do not count.
        for signal, headline in (("regulatory_action", "RBI praises Acme Finance bank unit"),
                                 ("legal_or_lender_action",
                                  "NCLT pleased with Acme Finance insolvency rules")):
            with self.subTest(headline):
                with self.assertRaises(FactsError):
                    collect(item(headline, signal))

    def test_case_and_punctuation_do_not_matter(self):
        section, _, _ = collect(item("ACME FINANCE: NON-PAYMENT OF DEBENTURE DUES",
                                     "payment_trouble"))
        self.assertEqual(shown_items(section)[0]["signal"], "payment_trouble")

    def test_short_debt_words_of_real_headlines_count(self):
        for headline in ("Acme Finance defaults on CP repayment", "Acme Finance misses CP",
                         "Acme Finance delays coupon", "Acme Finance delays dues to lenders"):
            with self.subTest(headline):
                section, _, _ = collect(item(headline, "payment_trouble"))
                self.assertEqual(shown_items(section)[0]["signal"], "payment_trouble")

    def test_a_reversal_of_the_event_is_refused(self):
        for signal, headline in (("legal_or_lender_action",
                                  "NCLT dismisses insolvency plea against Acme Finance"),
                                 ("payment_trouble", "Acme Finance repays overdue NCD dues")):
            with self.subTest(headline):
                with self.assertRaises(FactsError):
                    collect(item(headline, signal))


class IssuerNamedTest(unittest.TestCase):
    def test_the_headline_must_name_the_issuer_without_its_legal_suffix(self):
        section, _, _ = collect(item("RBI imposes penalty on Acme Finance Ltd", "regulatory_action"))
        self.assertEqual(shown_items(section)[0]["signal"], "regulatory_action")
        for headline in ("RBI imposes penalty on Acme", "RBI imposes penalty on Acme Group unit",
                         "RBI imposes penalty on NBFCs"):
            with self.subTest(headline):
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, "regulatory_action"))
                self.assertIn("Issuer", str(caught.exception))
                self.assertIn("news_names", str(caught.exception))

    def test_a_short_name_with_a_credible_quote_names_the_issuer(self):
        section, _, _ = collect(item("RBI imposes penalty on Acme", "regulatory_action"),
                                names=[alias()])
        self.assertEqual(shown_items(section)[0]["signal"], "regulatory_action")
        self.assertEqual(section["names"], [dict(alias(), status="agent_found")])
        news.validate(section, FIELDS)

    def test_a_short_name_is_refused_when_its_quote_or_page_does_not_show_it_is_the_issuer(self):
        bad = [alias(quote="SYNTHETIC: Acme is a lender"),                     # no Issuer name
               alias(quote="SYNTHETIC: Acme Finance Limited is a lender"),     # no short name
               alias(source_url="https://someblog.example.com/acme"),          # not credible
               alias(name="Finance", quote="SYNTHETIC: Acme Finance Limited (Finance)"),
               alias(name="RBI", quote="SYNTHETIC: Acme Finance Limited (RBI)"),
               alias(name="A"), alias(name=""), alias(name=7)]
        for one in bad:
            with self.subTest(one):
                with self.assertRaises(FactsError):
                    collect(item(GOOD["regulatory_action"], "regulatory_action"), names=[one])

    def test_news_names_need_agent_found_news_a_list_and_at_most_five(self):
        with self.assertRaises(FactsError):
            news.collect({"news_names": [alias()]}, FIELDS, RUN_DAY)
        with self.assertRaises(FactsError):
            news.collect({"news": {"status": "not_found", "items": [],
                                   "source_url": BS.format("search"), "fetched_at": "2026-12-16"},
                          "news_names": [alias()]}, FIELDS, RUN_DAY)
        with self.assertRaises(FactsError):
            collect(item("Acme Finance reports results"), names=alias())
        many = [alias(name="Acme{}".format(n),
                      quote="SYNTHETIC: Acme Finance Limited (Acme{})".format(n))
                for n in range(news.MAX_NAMES + 1)]
        with self.assertRaises(FactsError):
            collect(item("Acme Finance reports results"), names=many)
        with self.assertRaises(FactsError):
            collect(item("Acme Finance reports results"), names=[alias(), alias()])

    def test_no_signal_can_be_given_when_the_issuer_name_is_not_stated(self):
        with self.assertRaises(FactsError) as caught:
            collect(item(GOOD["regulatory_action"], "regulatory_action"),
                    fields={"issuer_name": name_field(status="not_checked")})
        self.assertIn("Issuer name", str(caught.exception))
        section, _, _ = collect(item("Acme Finance reports results"),
                                fields={"issuer_name": name_field(status="not_checked")})
        self.assertEqual(section["state"], "found")

    def test_the_resolver_accepts_the_news_names_key(self):
        from analyze import resolve
        self.assertIn("news_names", resolve.RATING_KEYS)


class ReviewOfChangeFiveTest(unittest.TestCase):
    # Review of change 5: another entity holding the Issuer's name scored, and some words of
    # wrongdoing were not refused.
    def test_another_entity_holding_the_issuer_name_carries_no_signal(self):
        for headline, signal in (
                ("Acme Finance Securities defaults on bond payment", "payment_trouble"),
                ("Acme Finance unit defaults on payment of bond", "payment_trouble"),
                ("Acme Finance Ltd's parent defaults on payment", "payment_trouble"),
                ("Acme Finance's arm defaults on NCD payment", "payment_trouble"),
                ("Subsidiary of Acme Finance defaults on NCD payment", "payment_trouble"),
                ("SEBI bans Acme Finance Foundation", "regulatory_action"),
                ("Moody's downgrades Acme Finance Holdings rating", "rating_cut_elsewhere")):
            with self.subTest(headline):
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, signal))
                self.assertIn("Issuer", str(caught.exception))
        section, _, _ = collect(item("Acme Finance Ltd's NCD payment delayed", "payment_trouble"))
        self.assertEqual(shown_items(section)[0]["signal"], "payment_trouble")

    def test_more_words_of_wrongdoing_carry_no_signal(self):
        for headline, signal in (
                ("Enforcement Directorate attaches Acme Finance assets", "legal_or_lender_action"),
                ("RBI imposes penalty on Acme Finance over diversion of funds",
                 "regulatory_action"),
                ("RBI penalty on Acme Finance for fund diversion", "regulatory_action"),
                ("RBI fines Acme Finance for evergreening loans", "regulatory_action"),
                ("Income Tax searches Acme Finance; NCD payment delayed", "payment_trouble"),
                ("Acme Finance diverted funds, NCD payment delayed", "payment_trouble"),
                ("Acme Finance siphoned money; lenders file insolvency plea",
                 "legal_or_lender_action")):
            with self.subTest(headline):
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, signal))
                self.assertIn("wrongdoing", str(caught.exception).lower())


class GuardTest(unittest.TestCase):
    def test_a_headline_with_wrongdoing_words_is_shown_but_cannot_carry_a_signal(self):
        for headline in ("ED raids Acme Finance over loan defaults",
                         "Acme Finance CEO resigns amid fraud probe",
                         "CBI books Acme Finance promoters; lenders recall loans",
                         "Acme Finance CFO arrested, NCD payment delayed",
                         "Acme Finance scam: auditor resigns",
                         "Money laundering case: RBI bars Acme Finance"):
            with self.subTest(headline):
                signal = next(s for s, words in (
                    ("payment_trouble", ("default", "delayed")),
                    ("legal_or_lender_action", ("recall",)),
                    ("regulatory_action", ("bars",)),
                    ("management_or_auditor_exit", ("resigns",))) if any(
                        w in headline for w in words))
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, signal))
                self.assertIn("wrongdoing", str(caught.exception))
                section, _, _ = collect(item(headline))
                self.assertEqual(shown_items(section)[0]["headline"], headline)

    def test_a_hypothetical_or_a_question_is_shown_but_cannot_carry_a_signal(self):
        for headline in ("Acme Finance may delay interest payment on NCDs",
                         "Acme Finance could default on bond payment",
                         "Acme Finance likely to miss NCD payment",
                         "Fears of default on Acme Finance NCDs",
                         "Concerns over Acme Finance debt default",
                         "Acme Finance set to delay NCD redemption",
                         "Acme Finance plans to defer loan payment by default",
                         "Will Acme Finance default on its NCDs?"):
            with self.subTest(headline):
                with self.assertRaises(FactsError):
                    collect(item(headline, "payment_trouble"))
                section, _, _ = collect(item(headline))
                self.assertEqual(shown_items(section)[0]["headline"], headline)

    def test_a_negation_cannot_carry_a_signal(self):
        with self.assertRaises(FactsError):
            collect(item("Acme Finance has not delayed interest payment", "payment_trouble"))

    def test_a_headline_that_is_not_plain_text_cannot_carry_a_signal(self):
        with self.assertRaises(FactsError):
            collect(item("Acme Finance d\u0435lays interest payment", "payment_trouble"))

    def test_a_downgrade_by_one_of_the_six_agencies_is_refused_as_already_in_ratings(self):
        for headline in ("CRISIL downgrades Acme Finance ratings",
                         "ICRA cuts Acme Finance rating", "CARE Ratings lowers Acme Finance rating",
                         "India Ratings downgrades Acme Finance rating",
                         "Acuite downgrades Acme Finance rating",
                         "Infomerics cuts Acme Finance rating",
                         "Fitch and CRISIL downgrade Acme Finance ratings"):
            with self.subTest(headline):
                with self.assertRaises(FactsError) as caught:
                    collect(item(headline, "rating_cut_elsewhere"))
                self.assertIn("Ratings", str(caught.exception))
                self.assertIn("counted", str(caught.exception))

    def test_a_downgrade_must_name_an_agency_outside_the_six(self):
        for headline in ("S&P cuts Acme Finance rating", "Fitch lowers Acme Finance ratings",
                         "Brickwork downgrades Acme Finance rating"):
            with self.subTest(headline):
                section, _, _ = collect(item(headline, "rating_cut_elsewhere"))
                self.assertEqual(shown_items(section)[0]["signal"], "rating_cut_elsewhere")
        with self.assertRaises(FactsError):
            collect(item("Acme Finance rating downgraded", "rating_cut_elsewhere"))


class ValidateTest(unittest.TestCase):
    def found(self, *items, names=None):
        return collect(*items, names=names)[0]

    def test_news_is_validated_with_the_bond_fields(self):
        news_section = next(s for s in sections.SECTIONS if s.keys == ("news",))
        self.assertEqual(news_section.reads, ("fields",))

    def test_a_signal_the_rules_refuse_is_refused_in_the_bundle(self):
        section = self.found(item(GOOD["regulatory_action"], "regulatory_action"))
        news.validate(section, FIELDS)
        changes = [
            lambda s: s["groups"][0]["items"][0].update(signal="payment_trouble"),
            lambda s: s["groups"][0]["items"][0].update(signal="other"),
            lambda s: s["groups"][0]["items"][0].update(
                headline="RBI imposes penalty on Acme Finance amid fraud probe"),
            lambda s: s.update(names=[]),
        ]
        for change in changes:
            data = copy.deepcopy(section)
            change(data)
            with self.subTest(data=data):
                with self.assertRaises(bundle.ContractError):
                    news.validate(data, FIELDS)
        with self.assertRaises(bundle.ContractError):
            news.validate(section, {"issuer_name": name_field("Other Company Limited")})
        with self.assertRaises(bundle.ContractError):
            news.validate(section)  # no Bond fields: the Issuer is not known

    def test_a_short_name_is_checked_in_the_bundle(self):
        section = self.found(item("RBI imposes penalty on Acme", "regulatory_action"),
                             names=[alias()])
        news.validate(section, FIELDS)
        for change in (lambda s: s["names"][0].update(quote="SYNTHETIC: Acme is a lender"),
                       lambda s: s["names"][0].update(source_url="https://blog.example.com/a"),
                       lambda s: s["names"][0].pop("status"),
                       lambda s: s.pop("names")):
            data = copy.deepcopy(section)
            change(data)
            with self.subTest(data=data):
                with self.assertRaises(bundle.ContractError):
                    news.validate(data, FIELDS)


def risk_lines(news_section, filings_section=None, history=None):
    made = copy.deepcopy(empty_sections())
    made["ratings"] = sws.ratings(crisil=True)
    made["defaults"]["history"] = history or {
        "state": "not_found", "rows": [],
        "check": {"value": None, "source_url": "https://www.bseindia.com/x",
                  "fetched_at": "2026-12-16", "status": "not_found"}}
    made["news"] = news_section
    if filings_section is not None:
        made["issuer_filings"] = filings_section
    fields = {name: sws.stated("x", "https://www.example.com/f") for name in (
        "issuer_business", "issuer_ownership", "coupon", "maturity", "issue_size")}
    fields.update(issuer_name=name_field(),
                  issuer_type=sws.stated("NBFC", "https://www.example.com/f"),
                  security=sws.stated("secured", "https://www.example.com/f"),
                  listing=sws.stated("listed", "https://www.example.com/f"))
    result = risk.collect(made, fields, sections.parts(dict(made, fields=fields)))
    risk.validate(*result)
    return {line["factor"]: line for line in result[1]["breakdown"]}


def signalled(*signals):
    return collect(*[item(GOOD[s], s, date="2026-{:02d}-01".format(10 - n))
                     for n, s in enumerate(signals)])[0]


def filings(*categories):
    from tests import test_issuer_filings as tif
    return tif.collect([tif.item(category=c, quote=tif.GOOD[c]) for c in categories])[0]


class RiskTest(unittest.TestCase):
    def test_the_factor_comes_after_the_filings_and_the_group_with_its_rubric(self):
        self.assertEqual(risk.FACTORS[risk.FACTORS.index("issuer_filings") + 1:][:2],
                         ("group", "news_signals"))
        self.assertEqual((risk.RUBRIC["news_signal_points"], risk.RUBRIC["news_signal_max"]),
                         (4, 12))

    def test_four_points_per_distinct_signal_at_most_twelve(self):
        order = ["funding_stress", "management_or_auditor_exit", "rating_cut_elsewhere",
                 "regulatory_action", "legal_or_lender_action"]
        for count, points in ((1, 4), (2, 8), (3, 12), (4, 12), (5, 12)):
            with self.subTest(count):
                line = risk_lines(signalled(*order[:count]))["news_signals"]
                self.assertEqual(line["points"], points)

    def test_two_headlines_of_one_signal_count_once_and_the_reason_names_outlets_dates(self):
        section = collect(item(GOOD["funding_stress"], "funding_stress", date="2026-10-01"),
                          item("Acme Finance struggles to raise funds", "funding_stress",
                               date="2026-11-02", outlet="Reuters",
                               source_url="https://www.reuters.com/synthetic-1"))[0]
        line = risk_lines(section)["news_signals"]
        self.assertEqual(line["points"], 4)
        for words in ("Funding stress", "Business Standard", "2026-10-01", "Reuters",
                      "2026-11-02"):
            self.assertIn(words, line["reason"])
        self.assertEqual(len(line["evidence"]), 2)

    def test_news_without_signals_not_found_and_not_checked_give_no_points(self):
        plain = collect(item("Acme Finance reports results"))[0]
        self.assertEqual(risk_lines(plain)["news_signals"]["points"], 0)
        unchecked = risk_lines(news.collect(None, FIELDS, RUN_DAY)[0])["news_signals"]
        self.assertEqual((unchecked["points"], unchecked["reason"]), (0, "Not checked."))
        none = news.collect({"news": {"status": "not_found", "items": [],
                                      "source_url": BS.format("search"),
                                      "fetched_at": "2026-12-16"}}, FIELDS, RUN_DAY)[0]
        self.assertEqual(risk_lines(none)["news_signals"]["points"], 0)

    def test_a_regulator_action_also_filed_counts_once_under_the_filings(self):
        lines = risk_lines(signalled("regulatory_action", "funding_stress"),
                           filings("regulatory_action"))
        self.assertEqual(lines["issuer_filings"]["points"], 6)
        self.assertEqual(lines["news_signals"]["points"], 4)
        self.assertIn("counted once", lines["news_signals"]["reason"])
        self.assertIn("Exchange and regulator filings", lines["news_signals"]["reason"])

    def test_a_legal_action_with_an_insolvency_filing_counts_once_under_the_filings(self):
        lines = risk_lines(signalled("legal_or_lender_action"), filings("insolvency"))
        self.assertEqual(lines["news_signals"]["points"], 0)
        self.assertIn("counted once", lines["news_signals"]["reason"])
        other = risk_lines(signalled("legal_or_lender_action"), filings("auditor_event"))
        self.assertEqual(other["news_signals"]["points"], 4)

    def test_payment_trouble_adds_nothing_when_the_default_history_has_points(self):
        alone = risk_lines(signalled("payment_trouble"))["news_signals"]
        self.assertEqual(alone["points"], 4)
        history = {"state": "found", "check": {"value": None, "source_url": None,
                                               "fetched_at": None, "status": "not_checked"},
                   "rows": [{"event_date": sws.stated("2026-05-01", "https://www.bseindia.com/d"),
                             "kind": sws.stated("payment_delay", "https://www.bseindia.com/d"),
                             "description": sws.stated("Delay", "https://www.bseindia.com/d")}]}
        lines = risk_lines(signalled("payment_trouble"), history=history)
        self.assertEqual(lines["default_history"]["points"], 30)
        self.assertEqual(lines["news_signals"]["points"], 0)
        self.assertIn("Default history", lines["news_signals"]["reason"])

    def test_news_still_counts_for_data_coverage_as_before(self):
        self.assertNotIn("news", risk.NOT_COUNTED)
        self.assertEqual([name for name, _ in risk.COVERAGE][-1], "news")


def company(*items, names=None):
    found = reportcases.facts_for(reportcases.COMPANY, ["risk"])
    found["fields"]["issuer_name"] = name_field()
    found["news"] = {"status": "agent_found", "source_url": None, "fetched_at": None,
                     "items": list(items)}
    if names is not None:
        found["news_names"] = names
    return found


def news_part(text):
    return text[text.index("### 6. News"):text.index("## Part 2: Bond")]


class ReportTest(unittest.TestCase):
    def test_an_item_with_a_signal_says_what_it_is_counted_as_under_one_fixed_line(self):
        text = report.render(sws.build(company(
            item(GOOD["regulatory_action"], "regulatory_action"),
            item("Acme Finance reports results", category="results"))))
        part = news_part(text)
        self.assertIn(report.NEWS_SIGNALS_NOTE, part)
        line = next(one for one in part.splitlines() if GOOD["regulatory_action"] in one)
        self.assertIn('"{}"'.format(GOOD["regulatory_action"]), line)
        self.assertTrue(line.endswith("Counted as: Regulator action."))
        plain = next(one for one in part.splitlines() if "reports results" in one)
        self.assertNotIn("Counted as", plain)
        row = [one for one in text.splitlines() if one.startswith("| News signals |")]
        self.assertEqual(len(row), 1)
        self.assertIn("| 4 |", row[0])
        check = next(one for one in text.splitlines()
                     if one.startswith("- Check") and "news signal" in one)
        self.assertIn("Regulator action", check)
        self.assertIn("See section 6", check)

    def test_a_short_name_is_shown_with_its_quote_and_source(self):
        part = news_part(report.render(sws.build(company(
            item("RBI imposes penalty on Acme", "regulatory_action"), names=[alias()]))))
        line = next(one for one in part.splitlines() if one.startswith("- **Acme**"))
        self.assertIn('"{}"'.format(alias()["quote"]), line)
        self.assertIn("Agent-found", line)
        self.assertIn("<{}>".format(alias()["source_url"]), line)

    def test_news_without_signals_reads_as_before(self):
        text = report.render(sws.build(company(item("Acme Finance reports results"))))
        self.assertNotIn(report.NEWS_SIGNALS_NOTE, text)
        self.assertNotIn("Counted as", text)
        self.assertFalse([one for one in text.splitlines()
                          if one.startswith("- Check") and "news signal" in one])

    def test_the_fixed_text_holds_no_advice_no_accusation_and_no_digit(self):
        texts = [report.NEWS_SIGNALS_NOTE] + list(news.SIGNAL_NAMES.values())
        for text in texts:
            with self.subTest(text):
                self.assertEqual(screen.advice_matches(text), [])
                self.assertIsNone(screen.screen_message("fixed", "value", text))
                self.assertFalse(any(c.isdigit() for c in text))
                for word in ("fraud", "scam", "should", "must", "safe"):
                    self.assertNotIn(word, text.lower())
        self.assertIn("not a judgement", report.NEWS_SIGNALS_NOTE)


if __name__ == "__main__":
    unittest.main()
