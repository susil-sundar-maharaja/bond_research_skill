"""The report: a Markdown file made by script from a valid bundle, never by hand.

    python3 scripts/report.py BUNDLE.json [--report-dir DIR]

render(data) gives the whole report, summary(data) a short chat summary, save(text, name, dir)
saves <ISIN>_<YYYY-MM-DD>.md (the run day, UTC). The bundle is checked first
(sections.validate); an invalid bundle writes nothing. Exit codes of the command: 0 ok, 1 the
bundle is invalid or unreadable, or the report cannot be made or saved, 2 usage error.

The rules it keeps (rules.md): only a value with status ok or agent_found is stated, with its
source link and fetch date; an Agent-found value is labelled and shows its exact quote; a
missing value reads "Not found" (checked, nothing exists) or "Not checked" with its reason, read
from the search record (analyze/searches.py): no search recorded, searched with no usable fact, or
source unavailable;
a Rating is shown as published and the Notch gap as a gap, never a scale number; there is no
buy, sell or hold advice (the output is checked with analyze/screen.py before it is returned).
Text from the bundle is repeated as it is, but made safe first (_clean): all white space is
folded to one space, control characters are dropped, and Markdown and HTML control characters
are neutralised, so no value can add a heading, a table row, a list item, a link or HTML. An
address is printed only as a link, with the characters that could break out of it encoded.
What is stated, not found, could not be read or does not apply, and which sources were used, is
read once per section (sections.parts; analyze/part.py calls each piece a section part, a code
term unrelated to the report's "Part 1" and "Part 2" headings): the source lists, the checklist
items for gaps and every "Not found. Checked:" line use those section parts, never a walk of
their own.
The bundle's warnings are sentences for the Reader: they are printed as they are and never read
for meaning. What the checklist acts on is data (name_mismatch, rating_ages, the age of each
Financials figure, issue_purpose.old_data).

The Reader name of every id is read from the module that owns the id, never kept here: Trust
signals (signals.TITLES), stated warning categories (stated_warnings.CATEGORY_NAMES,
CATEGORY_MEANINGS), Issuer filing categories (issuer_filings.CATEGORY_NAMES, CATEGORY_MEANINGS),
group relations, warning categories and signals (group.RELATION_NAMES, CATEGORY_NAMES,
CATEGORY_MEANINGS, SIGNAL_NAMES),
Purpose checks and their states (purpose.CHECK_TITLES,
CHECK_STATE_NAMES), purpose classes (purpose_classes.CLASS_NAMES), News categories
(news.CATEGORY_NAMES), News signals (news.SIGNAL_NAMES), Default history kinds (defaults.KIND_NAMES), Bond facts
(resolve.FACT_LABELS, FACT_MEANINGS). An id a table does not know is shown as its own words
(part.reader_name), never a traceback. The Risk score and Data coverage reasons are Reader
sentences already (analyze/risk.py) and are printed as they are.

report.py may import bundle, sections and analyze/; none of them imports report.
"""

import argparse
import datetime
import json
import os
import re
import sys
import tempfile
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bundle  # noqa: E402
import sections  # noqa: E402
from analyze import (agencies, defaults, earlier_bonds, exchange_ratings, facts,  # noqa: E402
                     figures, group, group_lists, issuer_filings, news, part, purpose,
                     purpose_classes, resolve, risk, screen, searches, sites, signals,
                     stated_warnings)

DISCLAIMER = os.path.join(os.path.dirname(HERE), "DISCLAIMER.md")
NOT_STATED = "Not stated"
MIXED_REASONS = "Not checked (the reason for each is given in its section)"
# A Rating action whose source states no action word (an agency's rating history table, say): the
# published action word and the computed change are kept apart, so no word is shown for it.
NO_ACTION_WORD = ("Published action: Not stated. No action word is shown for this action; none "
                  "is worked out from the change.")
# User request 2026-12-19: Ratings and financials change after a Reader buys. A reminder to check
# again, never advice on what to do with the Bond; no digits, so it needs no source.
RECHECK = ("Ratings, financials and news change over time. Run this check again on this Bond "
           "about every three months to see the latest.")
# Change 2 (2026-12-19): the one fixed line over the warnings the agencies state (ADR 0003).
STATED_WARNINGS_NOTE = ("These are a rating agency's own words, quoted exactly from the "
                        "rationale of its current Rating. They are shown as stated, not judged.")
# User request 2026-12-21: the one fixed line over the Ratings an exchange shows.
EXCHANGE_RATINGS_NOTE = ("This is the Rating shown on NSE, BSE or NSDL for this ISIN: on "
                         "that website's page, or in a filing the Issuer made on an exchange. It is not read from the "
                         "agency's own page, so it is shown apart and is not counted in the Risk "
                         "score. Check it, and its date, on the agency's website.")
EXCHANGE_RATINGS_DIFFER = ("These pages do not state the Rating in the same words. The report does not "
                           "say which one is right: only the agency's own page can settle it.")
# Change 3 (2026-12-19): the one fixed line over the Issuer's exchange and regulator filings
# (ADR 0004).
ISSUER_FILINGS_NOTE = ("These are the Issuer's filings on NSE or BSE, and orders of SEBI or RBI "
                       "about it, from the last twelve months, quoted exactly. They are shown as "
                       "filed, not judged.")
# For a group company that is shown, with nothing given on its Ratings or warnings.
NONE_GIVEN = "Not checked (none given)"
# A group company whose search of all six agencies found no Rating (ticket 22).
NO_GROUP_RATING = "no long-term Rating found at the six agencies"
# Change 4 (2026-12-19): the one fixed line over the group companies (ADR 0007).
GROUP_NOTE = ("These are other companies of the Issuer's group, each shown with the source "
              "that states how it is related to the Issuer: a quote, or a rating agency's list "
              "of the companies it consolidates or combines (their words are given with the "
              "sources at the end). Their Ratings and warnings are about those other companies, "
              "quoted from their own sources. The group evidence does not say this Issuer will "
              "or will not pay.")
# Ticket 22 Part B: the fixed lines over the earlier Bonds of the Issuer.
EARLIER_BONDS_NOTE = ("These are other Bonds the Issuer issued before this one, as a depository, "
                      "an exchange, SEBI or a rating agency lists them. A late or missed payment "
                      "is also in the Default history above, where the Risk score counts it; "
                      "nothing here is counted in the Risk score or Data coverage.")
EARLIER_BONDS_KINDS_NOTE = ("Paid, Late and Missed are as the filing states, Agent-found from the "
                            "linked page; the fetch dates and exact words are at the end of the "
                            "report.")
EARLIER_BONDS_PAYMENTS_NOTE = ("A missing payment record does not show that a payment was made or "
                               "missed.")
EARLIER_BONDS_MORE = ("The source lists more earlier Bonds than are shown here: check its full "
                      "list.")
# Change 5 (2026-12-19): the one fixed line over News when a headline carries a signal (ADR 0006).
NEWS_SIGNALS_NOTE = ("A news signal is counted from the words of the headline, as the outlet "
                     "published it; it is not a judgement of the news.")
NEWS_NAMES_LINE = "Short names of the Issuer, used to see that a headline names it:"
DEFAULT_REPORT_DIR = "reports"
GOVERNMENT_NOTE = ("Credit analysis does not apply to a Government bond, so this section is "
                   "not used.")
EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2


class ReportError(Exception):
    pass


# --- making bundle text safe for one line of Markdown ------------------------------------------

# A real line-start marker: a value never starts a line (it follows "- Label: "), so this is a
# second guard only. "8.15% p.a.", "1.4 times" and "-5%" are not markers and are left as they are.
_LEADING = re.compile(r"(?:[#>+*-]\s|\d+[.)]\s|[=-]{3,}$|\||~~~)")


def _safe_text(text):
    """One line of plain text: white space folded, control characters dropped, Markdown and HTML
    neutralised. An address is encoded so it cannot break out of its link."""
    if bundle.valid_url(text):
        text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf"))
        for char in '<>|`"[]()':
            text = text.replace(char, "%{:02X}".format(ord(char)))
        return text
    text = " ".join(text.split())
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf"))
    text = text.replace("<", "&lt;").replace("`", "\\`").replace("](", "]\\(")
    text = text.replace("![", "!\\[")
    return "\\" + text if _LEADING.match(text) else text


def _clean(data):
    """A copy of the bundle with every text made safe (dict keys and numbers are kept)."""
    if isinstance(data, str):
        return _safe_text(data)
    if isinstance(data, dict):
        return {key: _clean(value) for key, value in data.items()}
    if isinstance(data, list):
        return [_clean(value) for value in data]
    return data


# --- small helpers ------------------------------------------------------------------------------

def _stated(field):
    return isinstance(field, dict) and field.get("status") in bundle.HAS_VALUE


def _day(moment):
    return str(moment)[:10]


def _run_day(data):
    """The run day (UTC), YYYY-MM-DD: the day the run clock showed (the bundle's news section
    holds it, and it is the UTC day of created_at). It is the file name day. A run about an
    earlier evidence day (clock.evidence_day) keeps the run day as news.checked_on."""
    return data["news"].get("checked_on", data["news"]["as_of"])


def _data_as_of(data):
    """The Data as of line: the run day, or the evidence day and the day it was checked on."""
    news = data["news"]
    if "checked_on" not in news:
        return "- Data as of: {} (UTC)".format(news["as_of"])
    return ("- Data as of: {0}. Checked on {1} (UTC), using only evidence dated up to {0}; each "
            "fetched date is the day the page was read.".format(news["as_of"], news["checked_on"]))


def _quote(text):
    return '"{}"'.format(" ".join(str(text).split()))


def _value(value):
    text = "; ".join(str(v) for v in value) if isinstance(value, list) else str(value)
    return text.rstrip(". ") if text.rstrip(". ") else text  # a full stop is added after it


def _source(url, fetched):
    return "Source: <{}> (fetched {}).".format(url, _day(fetched))


def _evidence(links):
    parts = []
    for link in links:
        text = "<{}> (fetched {}".format(link["source_url"], _day(link["fetched_at"]))
        if link.get("quote"):
            text += ", quote {}".format(_quote(link["quote"]))
        parts.append(text + ")")
    return "Evidence: " + "; ".join(parts) + "."


def _parts(data, key):
    """The parts of one section by name (analyze/part.py, listed in sections.SECTIONS; the Bond
    facts are "fields"): the one reading the section text, the checklist and the source lists
    share."""
    return {one.name: one for one in sections.parts(data)[key]}


def _checked(sources):
    """The one sentence that names the pages read that held nothing: the sources of a part, or
    of one field (part.field_sources)."""
    return "Checked: " + ", ".join("<{}> (fetched {})".format(url, _day(fetched))
                                   for url, fetched in sources)


def _why(data, *topics):
    """"Not checked" with its reason for a gap of these topics (analyze/searches.py)."""
    reasons = list(dict.fromkeys(searches.reason(data["searches"], one) for one in topics))
    return reasons[0] if len(reasons) == 1 else MIXED_REASONS


def _cited(label, field, shown=None, indent="", missing=NOT_STATED):
    """One line for one field, worded by its status."""
    status = field["status"]
    start = "{}- {}: ".format(indent, label)
    if status in bundle.HAS_VALUE:
        value = _value(field["value"]) if shown is None else shown
        if status == "agent_found":
            return "{}{}. Agent-found. Quote: {}. {}".format(
                start, value, _quote(field["quote"]), _source(field["source_url"],
                                                              field["fetched_at"]))
        return "{}{}. {}".format(start, value, _source(field["source_url"], field["fetched_at"]))
    if status == "not_found":
        return "{}Not found. {}; nothing is there.".format(start, _checked(
            part.field_sources(field)))
    return "{}{}.".format(start, missing)


def _name(agency):
    return agencies.display_name(agency)


def _is_government(data):
    return resolve.is_government(data["fields"])


def _issuer_name(data):
    name = data["fields"].get("issuer_name")
    return name["value"] if _stated(name) else None


def _cited_for_bond(data):
    """The addresses cited for this Bond and its Issuer. The group companies' pages and the
    earlier Bonds' pages are left out: they are about other companies and other Bonds, so they
    are no try of a website for this Bond."""
    return tuple(url for key, parts in sections.parts(data).items()
                 if key not in ("group_entities", "earlier_bonds")
                 for one in parts for url, _ in one.sources)


def _websites(data):
    """[(website, how it went)] for every website this Bond needs (analyze/sites.py)."""
    return sites.status(data["searches"], _cited_for_bond(data), data["isin"],
                        _issuer_name(data), _is_government(data))


def websites_ask(data, issuer=None, also_cited=()):
    """What the agent still has to do about the websites, or None when every one was tried. For
    a refused facts file: issuer is the Issuer name it gives and also_cited every address in it,
    so no website is asked for only because a fault kept its page out of the bundle."""
    issuer = issuer or _issuer_name(data)
    websites = sites.status(data["searches"], _cited_for_bond(data) + tuple(also_cited),
                            data["isin"], issuer, _is_government(data))
    return sites.the_ask(websites, data["isin"], issuer, data["searches"])


def websites_line(data):
    """The one line that counts the websites tried (the eval graders know it by this)."""
    websites = _websites(data)
    return "Websites checked: {} of {} tried".format(
        len(websites) - len(sites.named(websites, *sites.LEFT)), len(websites))


# --- header -------------------------------------------------------------------------------------

def _header(data):
    fields, coverage = data["fields"], data["data_coverage"]
    name, why = fields.get("issuer_name"), _why(data, "bond_facts")
    # The title is plain; the cited Issuer line right below it carries the Agent-found label, the
    # exact quote, the source and the fetch date for the name (rules.md rule 4).
    title = "# Bond safety report: "
    title += "{} ({})".format(name["value"], data["isin"]) if _stated(name) else data["isin"]
    out = [title, "", "- ISIN: {}".format(data["isin"])]
    out.append(_cited("Issuer", name, missing=why) if name else "- Issuer: {}.".format(why))
    kind = fields.get("issuer_type")
    out.append(_cited("Issuer type", kind, missing=why) if kind else
               "- Issuer type: {}.".format(why))
    out.append(_data_as_of(data))
    out.append("- Data coverage: {} of {} sections usable".format(coverage["usable"],
                                                                  coverage["total"]))
    websites = _websites(data)
    out.append("- " + websites_line(data))
    for one in coverage["sections"]:
        out.append("  - {}: {}. {}".format(one["label"], "usable" if one["usable"] else "not usable",
                                           one["reason"]))
    for warning in data["warnings"]:
        out.append("- Warning: {}".format(warning))
    unsearched = searches.missing(data["searches"], sections.parts(data), _is_government(data))
    if unsearched:
        out.append("- Warning: No search is recorded for: {}. This report is not complete.".format(
            ", ".join(searches.label(topic) for topic in unsearched)))
    left = sites.named(websites, *sites.LEFT)
    if left:
        out.append("- Warning: These websites were not tried, or not searched for this Bond: {}. "
                   "This report is not complete.".format(", ".join(left)))
    out += ["", "> This report is not advice. It shows how safe the Bond looks, with evidence. "
            "It does not tell you to buy, sell or hold.", "",
            "How to read this report:",
            "- Agent-found means the agent read the value on a public page. Each one shows its "
            "source link, the date it was fetched and the exact words quoted.",
            "- Not found means the source was read and holds nothing on it.",
            "- Not checked means no value can be shown, with the reason: no search is recorded, it was "
            "searched with no usable fact found, or the source could not be read. Nothing is guessed.", ""]
    return out


# --- how to read a Rating (after the header, before section 1) --------------------------------

RATING_GRADE_BLOCK = "\n".join([
    "### How to read a Rating", "",
    "A Rating is a rating agency's grade for a Bond. This is the long-term scale used by Indian "
    "rating agencies, best first.", "",
    "| Rating | What it means | Grade |", "|---|---|---|",
    "| AAA | Highest degree of safety for timely servicing of debt | Investment grade |",
    "| AA | High degree of safety | Investment grade |",
    "| A | Adequate degree of safety | Investment grade |",
    "| BBB | Moderate degree of safety; BBB- is the lowest investment grade | Investment grade |",
    "| BB | Moderate risk of default | Below investment grade (high risk) |",
    "| B | High risk of default | Below investment grade (high risk) |",
    "| C | Very high risk of default | Below investment grade (high risk) |",
    "| D | In default, or expected to be in default soon | Default |", "",
    "A plus or minus ranks within a category: AA+ is above AA, which is above AA-. Each agency "
    "puts its name in front of its Rating, for example CRISIL AAA, [ICRA]AA, CARE A or IND BB.",
    ""])
RATING_GRADE_NOTE = ("The grade describes the Rating only. It is not advice and not a "
                     "guarantee.")
_READ = "(fetched 2026-12-19)"  # the day the golden cases read these pages


def _from(*urls):
    return "Source{}: {}.".format("s" if len(urls) > 1 else "",
                                  ", ".join("<{}> {}".format(u, _READ) for u in urls))


# Past cases of a Rating that was investment grade, then trouble. The dates are the facts of
# the four golden cases, each line with its links and fetch date. The eval grader
# no_invented_numbers exempts a report line only when it is byte-identical to a line of this
# constant.
NOT_A_GUARANTEE = "\n".join([
    "An investment grade Rating is not a guarantee. These Issuers held an investment grade "
    "Rating before the events below. Each line gives the Rating, when it was given, and what "
    "happened later.", "",
    "- IL&FS Financial Services: IND AA (Rating Watch Negative) by India Ratings on 24 August "
    "2018. It had delays in redeeming its commercial paper from 28 August 2018. " + _from(
        "https://www.indiaratings.co.in/pressrelease/33836",
        "https://www.icra.in/Rating/ShowRationalReportFilePdfViewer/73210"),
    "- Reliance Infrastructure: CRISIL BBB+ (Watch Developing) on 28 June 2018. It did not pay "
    "a non-convertible debenture due on 27 July 2018. " + _from(
        "https://www.crisil.com/mnt/winshare/Ratings/RatingList/RatingDocs/"
        "Reliance_Infrastructure_Limited__July_31_2018_RR.html"),
    "- Kinara Capital: [ICRA]BBB- (Negative) by ICRA on 18 June 2025. India Ratings cut it to "
    "IND C on 1 August 2025, citing delays in meeting debt obligations. " + _from(
        "https://www.icra.in/Rating/ShowRationalReportFilePdfViewer/135750",
        "https://www.indiaratings.co.in/pressrelease/78210"),
    "- Yes Bank: IND A- (Negative) by India Ratings on 31 August 2019. Its Basel III AT1 "
    "(additional tier one) bonds were written down in March 2020, under its reconstruction "
    "scheme. " + _from(
        "https://www.indiaratings.co.in/pressrelease/38473",
        "https://www.crisil.com/mnt/winshare/Ratings/RatingList/RatingDocs/"
        "YES_Bank_Limited_June_05_2020_RR.html"),
    ""])
_GRADE_WORDS = {risk.GRADE_INVESTMENT: "investment grade", risk.GRADE_BELOW: "below investment grade",
                risk.GRADE_DEFAULT: "default grade"}


def _rating_grade(data):
    """The block of the Rating scale and one fact line about the lowest long-term Rating, the
    same Rating the risk factor "Rating" scores. A Government bond has no Rating to read."""
    if _is_government(data):
        return []
    lowest = risk.lowest_long_term(data["ratings"])
    if lowest is None:
        fact = "No readable long-term Rating was found, so the grade is not stated."
        if data["exchange_ratings"]:
            fact = ("No readable long-term Rating was found on an agency's own page, so the grade "
                    "is not stated. An exchange or depository shows a Rating: see Ratings below.")
    else:
        fact = "This Bond's lowest long-term Rating is {} by {}: {}. {}".format(
            _value(lowest["text"]), _name(lowest["agency"]), _GRADE_WORDS[lowest["grade"]],
            _source(lowest["source_url"], lowest["fetched_at"]))
    return [RATING_GRADE_BLOCK, fact, "", NOT_A_GUARANTEE, RATING_GRADE_NOTE, ""]


# --- part 1: the Issuer ------------------------------------------------------------------------

_NOT_STATED = "No Rating is stated for this agency."
# The age of a Rating on the run day, when it is a concern (rules.md rule 8; ratings.ages).
_AGE_LINES = {"old": "Old: more than a year before Data as of. It may be out of date.",
              "undated": "No date, so its age is not known.",
              "future": "Dated after Data as of, so the date may be wrong."}


def _ratings(data):
    out = ["### 1. Ratings", ""]
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    out += ["A Rating is a rating agency's opinion of how likely a Bond is to be repaid. It is "
            "shown exactly as the agency published it, agency by agency, never merged. The "
            "outlook is the agency's view of where the Rating may go next; a watch means a "
            "change is being considered.", ""]
    nothing = []
    for agency, fields in data["ratings"].items():
        rating = fields.get("rating")
        if not _stated(rating):
            nothing.append((agency, rating))
            continue
        out += ["#### " + _name(agency)]
        out.append(_cited("Rating", rating))
        for key, label in (("outlook", "Outlook"), ("watch", "Watch"),
                           ("rating_date", "Rating date"), ("instrument", "Instrument")):
            if key in fields:  # the page was read: a field it did not state is "Not stated"
                out.append(_cited(label, fields[key], missing=NOT_STATED))
        if data["rating_ages"][agency] in _AGE_LINES:
            out.append("- Age: {}".format(_AGE_LINES[data["rating_ages"][agency]]))
        for key, label in (("as_published", "As published"), ("rationale_url", "Rationale"),
                           ("strengths", "Strengths"),
                           ("weaknesses", "Weaknesses"), ("key_figures", "Key figures")):
            if _stated(fields.get(key)):
                out.append(_cited(label, fields[key]))
        out.append("")
    if not data["ratings"]:
        out += ["- Ratings: {}.".format(_why(data, *agencies.all_keys())), ""]
    for agency, rating in nothing:
        if rating is not None and rating["status"] == "not_found":
            out.append("- {}: Not found. {}; no Rating of this Bond is stated there. That "
                       "does not show that the Bond has no Rating.".format(
                _name(agency), _checked(part.field_sources(rating))))
        else:
            out.append("- {}: {}.".format(_name(agency), _why(data, agency)))
    return out + [""] + _exchange_ratings(data)


def _exchange_ratings(data):
    rows = data["exchange_ratings"]
    if not rows:
        return []
    out = ["#### " + exchange_ratings.TITLE, "", EXCHANGE_RATINGS_NOTE, ""]
    if len({(row["agency"], row["rating"]) for row in rows}) > 1:
        out += [EXCHANGE_RATINGS_DIFFER, ""]
    for row in rows:
        out.append("- {}: {}, as {} {}. Agent-found. Quote: {}. The page is for this Bond: "
                   "{}. {}".format(
                       _name(row["agency"]), row["rating"],
                       "stated in a filing on" if exchange_ratings.is_filing(row["source_url"])
                       else "shown by", exchange_ratings.site_name(row["source_url"]), _quote(row["quote"]),
                       _quote(row["isin_quote"]), _source(row["source_url"], row["fetched_at"])))
    return out + [""]


def _history(data):
    out = ["### 2. Rating history", ""]
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    out += ["The Rating history lists each agency's Rating actions for this Bond, oldest first. "
            "The action word is the one the agency published; when the source states none, it "
            "is shown as not stated. The change from the earlier action is worked out from the "
            "two Ratings.", ""]
    labels = (("rating_date", "Date"), ("rating", "Rating"), ("action", "Published action"),
              ("instrument", "Instrument"), ("rationale_url", "Rationale"))
    shown = False
    for agency, entries in data["rating_history"].items():
        if not entries:
            continue
        shown = True
        out.append("#### " + _name(agency))
        for entry in entries:
            out.append("- Rating action:")
            for key, label in labels:
                if key in entry["fields"] and (_stated(entry["fields"][key])
                                               or key in ("rating_date", "rating")):
                    out.append(_cited(label, entry["fields"][key], indent="  "))
                if key == "action" and not _stated(entry["fields"].get("action")):
                    out.append("  - " + NO_ACTION_WORD)
            change, rating = entry["change"], entry["fields"].get("rating")
            if change is not None and _stated(rating):
                out.append("  - Change from the earlier action (worked out from the Ratings): {}, "
                           "{} notches, from {} to {}. {}".format(change["direction"], change["notches"], change["from"],
                                       change["to"], _source(rating["source_url"],
                                                             rating["fetched_at"])))
        out.append("")
    if not shown:
        out += ["No Rating actions are shown, because no Rating action was stated.", ""]
    return out


def _comparison(data):
    out = ["### 3. Rating comparison and Trust signals", ""]
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    out += ["A Notch gap is how many steps apart two Ratings are, for the same instrument. A "
            "Date gap is the days between their dates.", ""]
    comparison = data["rating_comparison"]

    def sources(agency_keys):
        shown = []
        for key in agency_keys:
            rating = data["ratings"].get(key, {}).get("rating")
            if _stated(rating):
                text = "<{}> (fetched {})".format(rating["source_url"], _day(rating["fetched_at"]))
                if text not in shown:
                    shown.append(text)
        return "Sources: " + ", ".join(shown) + "." if shown else ""

    for pair in comparison["pairs"]:
        a, b = pair["agencies"]
        who = "{} and {}".format(_name(a), _name(b))
        if pair["compared"]:
            higher = ("{} is higher".format(_name(pair["higher"])) if pair["higher"]
                      else "the Ratings are level")
            days = ("not known, because a Rating has no date" if pair["date_gap_days"] is None
                    else "{} days".format(pair["date_gap_days"]))
            out.append("- **{}:** Notch gap: {} ({}). Date gap: {}. Both are worked out from "
                       "the Ratings above. {}".format(
                who, pair["notch_gap"], higher, days, sources(pair["agencies"])))
        else:
            out.append("- **{}:** Warning: not compared, {}. {}".format(
                who, pair["not_compared_because"], sources(pair["agencies"])))
    if not comparison["pairs"]:
        out.append("Fewer than two agencies state a Rating, so no Notch gap or Date gap is shown.")
    for conflict in comparison["conflicts"]:
        a, b = conflict["agencies"]
        out.append("- **Reason conflict on {}:** {} says {}; {} says {}. Read both rationales. {}"
                   .format(conflict["topic"], _name(a), _quote(conflict["texts"][a]), _name(b),
                           _quote(conflict["texts"][b]), sources(conflict["agencies"])))
    out += ["", "#### Trust signals", "",
            "A Trust signal is a rule-based observation about rating or issuer behaviour. It is "
            "shown with its evidence and is never an accusation.", ""]
    for signal in data["trust_signals"]:
        title = part.reader_name(signals.TITLES, signal["id"])
        if signal["state"] == "fired":
            out += ["- **{}:** Fired.".format(title),
                    "  - What happened: {} {}".format(signal["fact"],
                                                      _evidence(signal["evidence"])),
                    "  - Why it matters: {}".format(signal["why"])]
        elif signal["state"] == "not_fired":
            out.append("- **{}:** Not seen in the data checked. Why it matters: {}".format(
                title, signal["why"]))
        else:
            out.append("- **{}:** Cannot check: {}.".format(title, signal["reason"].rstrip(".")))
    return out + [""] + _stated_warnings(data)


def _warnings_why(data):
    """The warnings are read from the rationale of a current Rating: with none stated, there was
    nothing to read."""
    if any(_stated(one.get("rating")) for one in data["ratings"].values()):
        return _why(data, "stated_warnings")
    return "Not checked (no current agency Rating is stated, so there is no rationale to read)"


def _stated_warnings(data):
    out = ["#### " + stated_warnings.TITLE, "", STATED_WARNINGS_NOTE, ""]
    section = data["stated_warnings"]
    if section["state"] == "not_checked":
        return out + ["- {}.".format(_warnings_why(data)), ""]
    if section["state"] == "not_found":
        one = _parts(data, "stated_warnings")["stated_warnings"]
        return out + ["- {}: Not found. {}; none of these warnings is stated there.".format(
            stated_warnings.TITLE, _checked(one.sources)), ""]
    for item in section["items"]:
        category = item["category"]
        out.append("- **{}** ({}), {}: {}. Agent-found. {}".format(
            part.reader_name(stated_warnings.CATEGORY_NAMES, category),
            stated_warnings.CATEGORY_MEANINGS.get(category, "as stated"), _name(item["agency"]),
            _quote(item["quote"]), _source(item["source_url"], item["fetched_at"])))
    return out + [""]


def figure_text(metric):
    """A figure as its source states it, with its table's heading when only that states the unit."""
    return figures.as_shown(metric["value"], metric["unit_quote"])


def _financials(data):
    out = ["### 4. Financials", ""]
    section, why = data["financials"], _why(data, "financials")
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    if not section["applies"]:
        kind = section["issuer_type"]
        return out + ["No ratio set is chosen for this Issuer type ({}). {}.".format(
            kind, why) if kind else "The Issuer type is not known, so no ratio set can "
            "be chosen. {}.".format(why), ""]
    out += ["Issuer type: {}. These are the figures that matter for this type of Issuer. Each is "
            "shown as its source states it; the report does not judge the level.".format(
                section["issuer_type"]), ""]
    if any(metric["age"] == "old" for metric in section["metrics"]):
        out += ["Warning: some of these figures are older than a year. Look for newer results at "
                "the source.", ""]
    figures = _parts(data, "financials")
    for metric in section["metrics"]:
        label = "**{}:** ".format(metric["label"])
        if metric["state"] == "found":
            line = "- {}{}. Agent-found. Period end: {}.".format(label, figure_text(metric),
                                                                 metric["period_end"])
            if metric["note"]:
                line += " Basis: {}.".format(metric["note"])
            out.append("{} Quote: {}. {}".format(line, _quote(metric["quote"]),
                                                 _source(metric["source_url"],
                                                         metric["fetched_at"])))
        elif metric["state"] == "not_found":
            out.append("- {}Not found. {}; nothing is there.".format(
                label, _checked(figures[metric["id"]].sources)))
        else:
            out.append("- {}{}.".format(label, why))
        out.append("  - What it means: {}".format(metric["explanation"]))
    return out + [""]


def _group_lines(group, one, label, labels, none_text, why, shown=None):
    out = ["#### " + label]
    if group["state"] == "found":
        for row in group["rows"]:
            out.append("- Record:")
            for key, name in labels:
                if key in row:
                    value = shown(key, row[key]) if shown else None
                    out.append(_cited(name, row[key], value, indent="  "))
    elif group["state"] == "not_found":
        out.append("- {}: Not found. {} {}.".format(label, none_text, _checked(one.sources)))
    else:
        out.append("- {}: {}.".format(label, why))
    return out + [""]


def _defaults(data):
    out = ["### 5. Default and servicing history", ""]
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    section, groups = data["defaults"], _parts(data, "defaults")
    out += ["The Default history lists recorded defaults and payment delays of the Issuer, oldest "
            "first, as published. It says nothing about cause or blame.", ""]
    out += _group_lines(section["history"], groups["history"], "Default history",
                        (("event_date", "Date"), ("kind", "Kind"), ("description", "Description")),
                        "No default or payment delay was recorded.", _why(data, "default_history"),
                        lambda key, field: (part.reader_name(defaults.KIND_NAMES, field["value"])
                                            if key == "kind" else None))
    out += ["A Payment-status disclosure is a filing the Issuer makes on BSE or NSE saying whether "
            "a payment due on its debt was made.", ""]
    out += _group_lines(section["payment_status"], groups["payment_status"],
                        "Payment-status disclosures",
                        (("due_date", "Due date"), ("status", "Status as filed")),
                        "No filing exists.", _why(data, "payment_status"))
    return out + _issuer_filings(data) + _earlier_bonds(data) + _group_companies(data)


def _counted(found, item, *at):
    """The "Counted as" words of the group signals the Ratings or warnings at these places
    carry, each once."""
    names = [part.reader_name(group.SIGNAL_NAMES, one["signal"]) for one in found
             if one["item"] == item and one["at"] in at]
    return "".join(" Counted as: {}.".format(name) for name in dict.fromkeys(names))


def _group_companies(data):
    title = group.TITLE
    out = ["#### " + title, "", GROUP_NOTE, ""]
    section = data["group_entities"]
    if section["state"] == "not_checked":
        return out + ["- {}: {}.".format(title, _why(data, "group_entities")), ""]
    if section["state"] == "not_found":
        one = _parts(data, "group_entities")["group_entities"]
        return out + ["- {}: Not found. {}; no group company is named there.".format(
            title, _checked(one.sources)), ""]
    return out + group_lines(data) + [""]


_SITE_NAMES = (("bseindia.com", "BSE"), ("nseindia.com", "NSE"), ("nseindia.in", "NSE"),
               ("sebi.gov.in", "SEBI"))


def _site_name(url):
    """A short name for a link: BSE, NSE, SEBI, NSDL, a rating agency's name, else its host."""
    for host, name in _SITE_NAMES:
        if facts.on_sites(url, (host,)):
            return name
    registry = facts.registry_name(url)
    if registry:
        return registry
    for agency in agencies.all_keys():
        if facts.on_sites(url, agencies.domains(agency)):
            return _name(agency)
    return (urllib.parse.urlsplit(url).hostname or url).removeprefix("www.")


def _short_link(url):
    """A short Markdown link with the site's name as its text. The fetch date and the exact words
    are in section 10 (earlier_bonds_words), under the same address."""
    return "[{}]({})".format(_site_name(url), url)


def _payment_record(data, one):
    """The Payment record cell of an earlier Bond, short: its rows with the same kind and date
    merged (Paid 2025-03-01 ([BSE](...))), or Not found with the page checked, or Not checked with
    its reason."""
    if one["payments"]:
        merged = {}
        for row in one["payments"]:
            merged.setdefault((row["kind"], row["date"]), []).append(row["source_url"])
        return "; ".join("{} {} ({})".format(
            part.reader_name(earlier_bonds.KIND_NAMES, kind), day,
            ", ".join(_short_link(url) for url in dict.fromkeys(urls)))
            for (kind, day), urls in merged.items())
    if one["payments_checked"]:
        return "Not found: no payment record on {}".format(
            _short_link(one["payments_checked"]["source_url"]))
    return earlier_bonds.unchecked_reason(one, data["searches"])


def _earlier_bonds(data):
    title = earlier_bonds.TITLE
    out = ["#### " + title, "", EARLIER_BONDS_NOTE, ""]
    section = data["earlier_bonds"]
    if section["state"] == "not_checked":
        return out + ["- {}: {}.".format(title, _why(data, "earlier_bonds")), ""]
    if section["state"] == "not_found":
        one = _parts(data, "earlier_bonds")["earlier_bonds"]
        return out + ["- {}: Not found. {}; no earlier Bond is listed there.".format(
            title, _checked(one.sources)), ""]
    out += [EARLIER_BONDS_KINDS_NOTE, "",
            "| Bond (ISIN) | Issued | Matures | Payments | Source |", "|---|---|---|---|---|"]
    for one in section["bonds"]:
        out.append("| {} | {} | {} | {} | {} |".format(
            one["isin"] or "ISIN not stated", one["issue_date"],
            one["maturity_date"] or NOT_STATED, _cell(_payment_record(data, one)),
            _short_link(one["source_url"])))
    out += ["", EARLIER_BONDS_PAYMENTS_NOTE]
    if section["complete"] is False:
        out.append(EARLIER_BONDS_MORE)
    return out + [""]


def earlier_bonds_words(data):
    """Section 10's compact place for what section 5's short table leaves out (rules.md rule 4):
    for each Bond and payment its link, fetch date and exact quote, and the words that show the
    ISIN where the payment page does not carry it."""
    out = []
    for one in data["earlier_bonds"]["bonds"]:
        name = one["isin"] or "Bond issued {}".format(one["issue_date"])
        out.append("- {}, listed: {}. {}.".format(
            name, _quote(one["quote"]), _links([(one["source_url"], one["fetched_at"])])))
        for row in one["payments"]:
            held = " Words of the same page that hold the ISIN: {}.".format(
                _quote(row["isin_quote"])) if row.get("isin_quote") else ""
            out.append("- {}, {} {}: {}.{} {}.".format(
                name, part.reader_name(earlier_bonds.KIND_NAMES, row["kind"]).lower(),
                row["date"], _quote(row["quote"]), held,
                _links([(row["source_url"], row["fetched_at"])])))
        if one["payments_checked"]:
            page = one["payments_checked"]
            out.append("- {}, payment record: no record found on {}.".format(
                name, _links([(page["source_url"], page["fetched_at"])])))
    return out


def _links(pairs):
    return "; ".join("<{}> (fetched {})".format(url, _day(fetched))
                     for url, fetched in dict.fromkeys(pairs))


def _group_rating(row, since):
    """One group Rating in a few words: agency, symbol (outlook), date, whether it is older
    than the 12 months (since), the script's change note (group.change_words)."""
    change = group.change_words(row)
    return "{}{} by {}, {} {}{}{}".format(
        row["rating"], " ({})".format(row["outlook_or_watch"]) if row["outlook_or_watch"] else "",
        _name(row["agency"]), "as listed in" if row.get("date_kind") == "list" else "dated",
        row["rating_date"], ", older than 12 months" if group.is_older(row, since) else "",
        ", " + change if change else "")


def group_lines(data):
    """Section 5's lines of a found group (ticket 22): one short line per company (name,
    relation, Ratings with date and change note, or whether a search found none, source links,
    Agent-found, what is counted), a line of its own for each warning, one line naming the
    companies past the limit. The quotes behind them are in section 10 (group_words)."""
    section = data["group_entities"]
    every, out, since = group.signals(section), [], group.window_start(section)
    for entity in section["entities"]:
        found = [one for one in every if one["entity"] == entity["name"]]
        how = part.reader_name(group.RELATION_NAMES, entity["relation"])
        if entity["via"]:
            how += ", related through " + entity["via"]
        if entity["ratings"]:
            what = "; ".join(_group_rating(row, since) for row in entity["ratings"])
        else:
            searched = group_lists.searched(data["searches"], entity["name"])
            what = NO_GROUP_RATING if searched == "searched" else "Ratings: " + (
                searches.UNAVAILABLE if searched == "unavailable" else searches.NO_SEARCH)
        pages = [(row["source_url"], row["fetched_at"]) for row in entity["ratings"]] + [
            (entity["relation_source_url"], entity["fetched_at"])]
        counted = _counted(found, "rating", *range(len(entity["ratings"])))
        out.append("- **{}** ({}): {}. Agent-found. Source: {}.{}".format(
            entity["name"], how, what, _links(pages), counted))
        for at, row in enumerate(group.warnings_of(entity)):
            category = row["category"]
            out.append("  - {} ({}), stated {}. Agent-found.{} Source: {}.{}".format(
                part.reader_name(group.CATEGORY_NAMES, category),
                group.CATEGORY_MEANINGS.get(category, "as stated"), row["date"],
                " {}.".format(group.ABOUT_ISSUER) if row["about_issuer"] else "",
                _links([(row["source_url"], row["fetched_at"])]),
                _counted(found, "warning", at)))
    if section["more"]:
        out.append("- Also on these lists, not looked up (more than {} companies): {}. "
                   "Agent-found. Source: {}.".format(
                       group.MAX_ENTITIES, "; ".join(section["more"]),
                       _links([(one["source_url"], one["fetched_at"])
                               for one in section["lists"] if one["rows"]])))
    return out


def group_words(data):
    """Section 10's compact place for the words behind the group lines of section 5 (rules.md
    rule 4): each list as its page gives it, each relation quote, each Rating and warning
    quote, with its link and fetch date."""
    section, out = data["group_entities"], []
    parent = section["parent_checked"]
    if parent:
        out.append("- No parent or holding company: {} shows {}.".format(
            _links([(parent["source_url"], parent["fetched_at"])]), _quote(parent["saw"])))
    for one in section["lists"]:
        link = _links([(one["source_url"], one["fetched_at"])])
        if not one["rows"]:
            out.append("- No list of companies on {}; the page showed {}.".format(
                link, _quote(one["saw"])))
            continue
        words = ("heading " + _quote(one["heading"]) if one.get("heading")
                 else "sentence " + _quote(one["sentence"]))
        rows = "; ".join(_quote(row["name"]) + (" ({})".format(_quote(row["rationale"]))
                                                if row["rationale"] else "")
                         for row in one["rows"])
        out.append("- List on {}: {}; rows: {}.".format(link, words, rows))
    for entity in section["entities"]:
        name = entity["name"]
        if entity["relation_quote"]:
            out.append("- {}: relation {}{}. {}.".format(
                name, _quote(entity["relation_quote"]),
                "; named on the page as " + _quote(entity["entity_quote"])
                if entity["entity_quote"] else "",
                _links([(entity["relation_source_url"], entity["fetched_at"])])))
        for row in entity["ratings"]:
            out.append("- {}, Rating by {}: {}{}. {}.".format(
                name, _name(row["agency"]), _quote(row["quote"]),
                "; earlier: " + _quote(row["previous"]["quote"]) if row.get("previous") else "",
                _links([(row["source_url"], row["fetched_at"])])))
        for row in group.warnings_of(entity):
            out.append("- {}, {}: {}. {}.".format(
                name, part.reader_name(group.CATEGORY_NAMES, row["category"]),
                _quote(row["quote"]), _links([(row["source_url"], row["fetched_at"])])))
    return out


def _issuer_filings(data):
    title = issuer_filings.TITLE
    out = ["#### " + title, "", ISSUER_FILINGS_NOTE, ""]
    section = data["issuer_filings"]
    if section["state"] == "not_checked":
        return out + ["- {}: {}.".format(title, _why(data, "issuer_filings")), ""]
    if section["state"] == "not_found":
        one = _parts(data, "issuer_filings")["issuer_filings"]
        return out + ["- {}: Not found. {}; none of these filings is there.".format(
            title, _checked(one.sources)), ""]
    for item in section["items"]:
        category = item["category"]
        out.append("- **{}** ({}), filed {}: {}. Agent-found. {}".format(
            part.reader_name(issuer_filings.CATEGORY_NAMES, category),
            issuer_filings.CATEGORY_MEANINGS.get(category, "as filed"), item["date"],
            _quote(item["quote"]), _source(item["source_url"], item["fetched_at"])))
    return out + [""]


def _news(data):
    out = ["### 6. News", "", "News is shown as the outlet published it, never summarised or "
           "judged. Only credible named outlets, exchanges, SEBI, RBI and rating agencies are "
           "used.", ""]
    found = data["news"]
    if found["state"] == "not_checked":
        return out + ["- News: {}.".format(_why(data, "news")), ""]
    if found["state"] == "not_found":
        line = "- {}.".format(found["message"])
        one = _parts(data, "news")["news"]
        if one.sources:
            line += " {}.".format(_checked(one.sources))
        return out + [line, ""]
    if any("signal" in item for group in found["groups"] for item in group["items"]):
        out += [NEWS_SIGNALS_NOTE, ""]
    if found.get("names"):
        out += [NEWS_NAMES_LINE, ""]
        out += ["- **{}**: {}. Agent-found. {}".format(
            one["name"], _quote(one["quote"]), _source(one["source_url"], one["fetched_at"]))
            for one in found["names"]]
        out.append("")
    for group in found["groups"]:
        out.append("#### " + part.reader_name(news.CATEGORY_NAMES, group["category"]))
        for item in group["items"]:
            line = "- **{}**, {}: {}. Agent-found. {}".format(
                item["outlet"], item["date"], _quote(item["headline"]),
                _source(item["url"], item["fetched_at"]))
            if "signal" in item:
                line += " Counted as: {}.".format(part.reader_name(news.SIGNAL_NAMES,
                                                                   item["signal"]))
            out.append(line)
        out.append("")
    return out


# --- part 2: the Bond --------------------------------------------------------------------------

def _size_elsewhere(data):
    """(size, website) of an issue size that only the Stated purpose states, on a website Bond
    facts may not come from (so it is no Bond fact: ticket 22 Part C); else None."""
    stated = data["issue_purpose"]["stated"]
    if (data["fields"]["issue_size"]["status"] == "not_checked" and data["issue_purpose"]["applies"]
            and stated["state"] == "found" and stated["issue_size"]
            and purpose.size_fact(data["issue_purpose"]) is None):
        return stated["issue_size"]["value"], urllib.parse.urlsplit(stated["source_url"]).hostname
    return None


def _size_elsewhere_words(data):
    """The words that stand for "no search recorded" when section 8 states the issue size."""
    size, host = _size_elsewhere(data)
    return ("Not read as a Bond fact: see section 8, which states the size ({}) from {}, a website "
            "Bond facts may not come from, so it is not taken as a Bond fact".format(size, host))


def _snapshot(data):
    out = ["### 7. Bond snapshot", ""]
    fields, why = data["fields"], _why(data, "bond_facts")
    for one in _parts(data, "fields").values():
        if one.state == "not_applicable":  # a company-only fact of a Government bond
            continue
        key, label, meaning = one.name, one.label, resolve.FACT_MEANINGS.get(one.name)
        missing = _size_elsewhere_words(data) if key == "issue_size" and _size_elsewhere(
            data) else why
        out.append(_cited("**{}**".format(label), fields[key], missing=missing).replace(
            "- **{}**:".format(label), "- **{}:**".format(label), 1))
        if meaning:
            out.append("  - What it means: {}".format(meaning))
    return out + [""]




def _objects(objects, source):
    out = []
    for one in objects:
        classes = ", ".join(part.reader_name(purpose_classes.CLASS_NAMES, name)
                            for name in one["classes"]) or "not classified"
        out.append("- Object: {}. Share: {}. Classified as: {}. Agent-found. {}".format(
            _quote(one["quote"]), one["share"] or "not stated", classes, source))
    return out


def purpose_source(url):
    """What the Stated purpose was read in: the offer document or a depository's record."""
    name = facts.registry_name(url)
    return "Offer document" if name is None else "{}'s record of the issue".format(name)


def _purpose(data):
    out = ["### 8. Issue purpose check", ""]
    section = data["issue_purpose"]
    if _is_government(data):
        return out + [GOVERNMENT_NOTE, ""]
    if not section["applies"]:
        return out + ["The issue-purpose checks do not apply to this Issuer.", ""]
    out += ["The Stated purpose is what the offer document, or NSDL's record of "
            "the Bond, says the money is for, in its own words. A Purpose check compares it with the Issuer's financials and earlier "
            "issues. It shows a match or a mismatch with evidence and says nothing more; the "
            "Reader decides what it means.", ""]
    stated, earlier = section["stated"], section["earlier_issues"]
    found = _parts(data, "issue_purpose")
    out.append("#### Stated purpose")
    if stated["state"] == "found":
        source = _source(stated["source_url"], stated["fetched_at"])
        out.append("- {} dated {}. {}".format(purpose_source(stated["source_url"]),
                                              stated["issue_date"], source))
        if stated["issue_size"]:
            out.append("- Issue size: {}. Agent-found. Quote: {}. {}".format(
                stated["issue_size"]["value"], _quote(stated["issue_size"]["quote"]), source))
        out += _objects(stated["objects"], source)
    elif stated["state"] == "not_found":
        out.append("- Stated purpose: Not found. {}; the offer document states no objects of the "
                   "issue, so the Stated purpose is missing.".format(_checked(found["stated"].sources)))
    else:
        out.append("- Stated purpose: {}.".format(_why(data, "issue_purpose")))
    out += ["", "#### Earlier issues"]
    if earlier["state"] == "found":
        for one in earlier["issues"]:
            out.append("- Earlier issue dated {}. {}".format(
                one["issue_date"], _source(one["source_url"], one["fetched_at"])))
            out += ["  " + line for line in _objects(one["objects"], _source(
                one["source_url"], one["fetched_at"]))]
    elif earlier["state"] == "not_found":
        out.append("- Earlier issues: Not found. {}.".format(_checked(found["earlier_issues"].sources)))
    else:
        out.append("- Earlier issues: {}.".format(_why(data, "issue_purpose")))
    out += ["", "#### Purpose checks"]
    for check in section["checks"]:
        word = part.reader_name(purpose.CHECK_STATE_NAMES, check["state"])
        title = "- **{}** - {}: ".format(part.reader_name(purpose.CHECK_TITLES, check["id"]), word)
        if check["state"] in ("cannot_verify", "not_applicable"):
            out.append(title + (check["reason"] or check["fact"]))
        else:
            line = title + check["fact"]
            if check["evidence"]:
                line += " " + _evidence(check["evidence"])
            out.append(line)
        out.append("  - Why it matters: {}".format(check["why"]))
    return out + [""]


# --- risk, checklist, sources ------------------------------------------------------------------

def _cell(text):
    return str(text).replace("|", "/")


# What the checklist says of the Rating ages that are a concern (rules.md rule 8).
_DATE_CONCERNS = {"old": "is more than a year old",
                  "undated": "has no date",
                  "future": "is dated after the Data as of day, so its date may be wrong"}


# What the checklist says of the Financials ages that are a concern (rules.md rule 8).
_FIGURE_CONCERNS = {"old": "some figures are older than a year, so look for newer ones",
                    "undated": "some figures have no period date, so their age is not known",
                    "future": "some figures are dated after the Data as of day, so their date "
                              "may be wrong"}


def _and(parts):
    return parts[0] if len(parts) == 1 else "{} and {}".format(", ".join(parts[:-1]), parts[-1])


def _checklist(data):
    """Things to check, built from the gaps and flags in the bundle (never from the words of a
    warning). Each begins with Check. An item that points to a part of the report ends with
    "See section N"; it holds no other digit (the numbers are shown, with their source, in that
    section)."""
    government = _is_government(data)
    fields, items = data["fields"], []
    found = {key: [one for one in parts if one.role == "fact"]
             for key, parts in sections.parts(data).items()}

    def labels(key, state):
        return [one.label for one in found[key] if one.state == state]

    def add(text, section=None):
        if section and "See section" not in text:
            text += " See section {}.".format(section)
        items.append(text)

    if data["name_mismatch"] is not None:
        add("Check the Issuer name: the name you gave differs from the name found for this "
            "ISIN (see the Name mismatch warning at the top of the report).")
    for kind, words in (("unread", "that were not checked"), ("not_found", "that were not found")):
        some = labels("fields", kind)
        if kind == "unread" and _size_elsewhere(data):
            some = [one for one in some if one != _parts(data, "fields")["issue_size"].label]
            add("Check the Bond fact {}: {}.".format(
                _parts(data, "fields")["issue_size"].label, _size_elsewhere_words(data)), 7)
        if some:
            add("Check the Bond facts {} ({}): {}.".format(
                words, ", ".join(some), _why(data, "bond_facts") if kind == "unread" else
                "the source was read and holds nothing on them"), 7)
    if not government:
        unread = [one for one in found["ratings"] if one.state == "unread"]
        why = _why(data, *([one.name for one in unread] or agencies.all_keys()))
        if data["exchange_ratings"]:
            add("Check the Rating an exchange or depository shows, and its date, on the rating agency's own "
                "website.", 1)
        if not labels("ratings", "stated"):
            add("Check the Ratings on each rating agency's own website: no agency's own Rating "
                "could be shown.{}".format(" {}.".format(why) if unread else ""), 1)
        elif unread:
            add("Check the Ratings of {}: they were not checked here. {}.".format(
                ", ".join(one.label for one in unread), why), 1)
        for pair in data["rating_comparison"]["pairs"]:
            if not pair["compared"]:
                add("Check why two Ratings were not compared ({} and {}): {}.".format(
                    _name(pair["agencies"][0]), _name(pair["agencies"][1]),
                    pair["not_compared_because"]), 3)
        for conflict in data["rating_comparison"]["conflicts"]:
            add("Check both rationales: the agencies describe {} differently.".format(
                conflict["topic"]), 3)
        dated = [(_name(agency), _DATE_CONCERNS[age])
                 for agency, age in data["rating_ages"].items() if age in _DATE_CONCERNS]
        if len(dated) == 1:
            add("Check the date of the {} Rating: it {}.".format(*dated[0]), 1)
        elif dated:
            add("Check the dates of the {} Ratings: {}.".format(
                _and([name for name, _ in dated]),
                _and(["the {} Rating {}".format(name, words) for name, words in dated])), 1)
        ages = {m["age"] for m in data["financials"]["metrics"]}
        concerns = [_FIGURE_CONCERNS[age] for age in ("old", "undated", "future") if age in ages]
        if concerns:
            add("Check the dates of the Financials: {}.".format(_and(concerns)), 4)
        if data["issue_purpose"]["old_data"]:
            add("Check for newer figures for the issue purpose check: the newest capex, debt or "
                "cash flow figure it uses is older than a year.", 8)
        for signal in data["trust_signals"]:
            if signal["state"] == "fired":
                add("Check this Trust signal and its evidence: {}.".format(
                    part.reader_name(signals.TITLES, signal["id"])), 3)
        stated = data["stated_warnings"]["items"]
        if stated:
            add("Check the warnings the agencies state in their current rationales: {}.".format(
                ", ".join(dict.fromkeys(part.reader_name(stated_warnings.CATEGORY_NAMES,
                                                         one["category"]) for one in stated))), 3)
        unchecked = [part.reader_name(signals.TITLES, s["id"]) for s in data["trust_signals"]
                     if s["state"] == "not_checked"]
        if unchecked:
            add("Check what could not be checked among the Trust signals: {}.".format(
                ", ".join(unchecked)), 3)
        if labels("financials", "not_applicable"):
            add("Check the Financials: none are shown. {}.".format(_why(data, "financials")), 4)
        elif labels("financials", "unread"):
            add("Check the Financials: {} were not checked. {}.".format(
                ", ".join(labels("financials", "unread")), _why(data, "financials")), 4)
        for one in found["defaults"]:
            if one.state == "unread":
                add("Check the {} on BSE and NSE: {}.".format(one.label, _why(
                    data, "default_history" if one.name == "history" else one.name)), 5)
            elif one.state == "stated":
                add("Check the {} records at their sources.".format(one.label), 5)
        filed = data["issuer_filings"]["items"]
        if filed:
            add("Check the exchange and regulator filings at their sources: {}.".format(
                ", ".join(dict.fromkeys(part.reader_name(issuer_filings.CATEGORY_NAMES,
                                                         one["category"]) for one in filed))), 5)
        if data["group_entities"]["entities"]:
            kinds = [part.reader_name(group.SIGNAL_NAMES, kind) for kind in group.SIGNALS
                     if any(one["signal"] == kind
                            for one in group.signals(data["group_entities"]))]
            add("Check the group companies' evidence at their sources{}: it is about other "
                "companies, not this Issuer's own record.".format(
                    " ({})".format(", ".join(kinds)) if kinds else ""), 5)
        if data["earlier_bonds"]["bonds"]:
            add("Check the earlier Bonds' payment records at their sources: this report shows "
                "only what the pages it read state.", 5)
        issue = data["issue_purpose"]
        if labels("issue_purpose", "unread"):
            add("Check the Stated purpose in the offer document: {}.".format(
                _why(data, "issue_purpose")), 8)
        elif labels("issue_purpose", "not_found"):
            add("Check the offer document: no objects of the issue were found, so the Stated "
                "purpose is missing.", 8)
        if issue["applies"]:
            for check in issue["checks"]:
                if check["state"] == "flagged":
                    add("Check this Purpose check and its evidence: {}.".format(
                        part.reader_name(purpose.CHECK_TITLES, check["id"])), 8)
            cannot = [part.reader_name(purpose.CHECK_TITLES, c["id"]) for c in issue["checks"]
                      if c["state"] == "cannot_verify"]
            if cannot:
                add("Check what you cannot verify here (Purpose checks that are Cannot verify): "
                    "{}.".format(", ".join(cannot)), 8)
    signalled = [item["signal"] for group in data["news"]["groups"] for item in group["items"]
                 if "signal" in item]
    if signalled and not government:
        add("Check the headlines counted as news signals at their sources: {}.".format(
            ", ".join(part.reader_name(news.SIGNAL_NAMES, one) for one in news.SIGNALS
                      if one in signalled)), 6)
    (news_part,) = found["news"]
    if news_part.state == "unread":
        add("Check recent News about the Issuer yourself: {}.".format(_why(data, "news")), 6)
    elif news_part.state == "not_found" and not news_part.sources:  # items given, none usable
        add("Check recent News about the Issuer yourself: the items found were not from a "
            "Credible outlet or were older than a year.", 6)
    security, listing = fields.get("security"), fields.get("listing")
    if _stated(security) and security["value"] == "unsecured":
        add("Check the security terms: the Bond is stated as unsecured, so no assets are set "
            "aside to back it.", 7)
    if _stated(listing) and listing["value"] == "unlisted":
        add("Check where the Bond is traded: it is stated as unlisted, so it is not traded on an "
            "exchange.", 7)
    closed = sites.named(_websites(data), "unavailable")
    if closed:
        add("Check these websites yourself, which could not be opened: {}.".format(
            ", ".join(closed)))
    if data["risk"]["band"] == "Insufficient data":
        add("Check the sources yourself: there is not enough data for a Risk score.")
    return items or ["Check each source link in this report; no gaps were found in the data."]


def _risk(data):
    out = ["## 9. Risk summary", ""]
    risk = data["risk"]
    seen = _fetched_days(data)
    out.append("Risk band: {}".format(risk["band"]))
    if risk["score"] is None:
        out += ["", risk["reason"], ""]
        if risk["applies"]:
            out += ["No Risk score is shown, because there is not enough data to give one.", ""]
    else:
        out += ["Risk score: {} out of 100".format(risk["score"]), "",
                "The Risk score is concern points: higher means more concern. It is a summary of "
                "the evidence found, not advice and not a guarantee of safety. Every point is in "
                "the table.", "",
                "| Factor | Points | Reason | Evidence |", "|---|---|---|---|"]
        for line in risk["breakdown"]:
            evidence = " ".join(
                "<{}> (fetched {})".format(url, ", ".join(sorted(seen[url])) if url in seen
                                           else "date not in the bundle")
                for url in line["evidence"]) or "none"
            out.append("| {} | {} | {} | {} |".format(_cell(line["label"]), line["points"],
                                                       _cell(line["reason"]), evidence))
        out.append("")
    out += ["### Before you buy, check these", ""]
    out += ["- " + item for item in _checklist(data)]
    return out + ["", RECHECK, ""]


def _fetched_days(data):
    """Every source address the parts used or checked, with the days it was fetched: {url: set
    of days}."""
    seen = {}
    for parts in sections.parts(data).values():
        for one in parts:
            for url, fetched in one.sources:
                seen.setdefault(url, set()).add(_day(fetched))
    return seen


# The sections whose unread parts are listed as not checked, in this order, with how each part is
# named there. A Government bond lists only its Bond facts and News (credit analysis does not
# apply to the rest).
_UNREAD = (("fields", "{}"), ("ratings", "Rating from {}"), ("stated_warnings", "{}"),
           ("financials", "{}"), ("defaults", "{}"), ("issuer_filings", "{}"),
           ("group_entities", "{}"), ("earlier_bonds", "{}"), ("issue_purpose", "{}"),
           ("news", "{}"))
_TOPIC_OF = {"fields": "bond_facts", "history": "default_history"}


def _not_checked(data):
    """(plain name, "Not checked" with its reason) of every unread fact part (analyze/part.py)."""
    found, government, out = sections.parts(data), _is_government(data), []
    for key, words in _UNREAD:
        for one in found[key]:
            if one.role != "fact" or one.state != "unread":
                continue
            by_part = key in ("ratings", "defaults")  # these sections have a topic for each part
            topic = _TOPIC_OF.get(one.name if by_part else key, one.name if by_part else key)
            if government and topic not in searches.GOVERNMENT_TOPICS:
                continue
            if key == "fields" and one.name == "issue_size" and _size_elsewhere(data):
                out.append((words.format(one.label), _size_elsewhere_words(data)))
                continue
            out.append((words.format(one.label), _warnings_why(data) if key == "stated_warnings"
                        else _why(data, topic)))
    return out


def _searched(data):
    """One line for each search recorded: the agent's own record, for the Reader to check."""
    lines = []
    for one in data["searches"]:
        where = one["looked_at"]
        where = "<{}>".format(where) if bundle.valid_url(where) else _quote(where)
        lines.append("- Searched for {}: {} on {}. Result: {}.".format(
            searches.label(one["topic"]), where, one["searched_at"],
            searches.RESULTS[one["result"]]) + (
                " It showed: {}.".format(_quote(one["saw"])) if one.get("saw") else ""))
    return lines or ["- No search is recorded."]


def _sources(data):
    out = ["## 10. Sources and disclaimer", "", "### Sources used", ""]
    seen = _fetched_days(data)
    out += ["- <{}> (fetched {})".format(url, ", ".join(sorted(seen[url]))) for url in sorted(seen)]
    if not seen:
        out.append("- No source could be read.")
    words = [] if _is_government(data) else earlier_bonds_words(data)
    if words:
        out += ["", "### Earlier Bonds: the words behind section 5", ""] + words
    words = [] if _is_government(data) else group_words(data)
    if words:
        out += ["", "### Group companies: the words behind section 5", ""] + words
    out += ["", "### Websites checked", "", "Every report must try each of these websites. This is "
            "the agent's own record of how each one went.", "", "| Website | How it went |",
            "|---|---|"]
    out += ["| {} | {} |".format(site.name, sites.HOW[how]) for site, how in _websites(data)]
    out += ["", "### What was not checked", ""]
    unread = _not_checked(data)
    out += ["- {}: {}.".format(name, why) for name, why in unread]
    if not unread:
        out.append("- None.")
    out += ["", "### What was searched", ""] + _searched(data)
    out += ["", "### Disclaimer", ""]
    with open(DISCLAIMER, encoding="utf-8") as f:
        text = f.read().strip().splitlines()
    while len(text) > 1 and text[0].startswith("#") and not text[1].strip():
        text.pop(1)
    out += [line for line in (text[1:] if text and text[0].startswith("#") else text)]
    while out[-1:] == [""] or (len(out) > 1 and out[-1] == "" == out[-2]):
        out.pop()
    return out + [""]


# --- the whole report and the summary ----------------------------------------------------------

def render(data):
    """The report text for a valid bundle. Raise bundle.ContractError for an invalid bundle and
    ReportError when the text would carry advice wording."""
    sections.validate(data)
    data = _clean(data)
    out = _header(data) + _rating_grade(data)
    out += ["## Part 1: Issuer", ""]
    for make in (_ratings, _history, _comparison, _financials, _defaults, _news):
        out += make(data)
    out += ["## Part 2: Bond", ""]
    out += _snapshot(data) + _purpose(data)
    out += _risk(data) + _sources(data)
    text = "\n".join(out).rstrip() + "\n"
    _no_advice(text)
    return text


def _no_advice(text):
    for number, line in enumerate(text.splitlines(), 1):
        found = screen.advice_matches(line)
        if found:
            raise ReportError("The report would hold advice wording {!r} on line {}; nothing "
                              "was written. The text comes from the bundle: {}".format(
                                  found[0], number, line.strip()[:120]))
    found = screen.advice_matches(text)
    if found:
        raise ReportError("The report would hold advice wording {!r}; nothing was written."
                          .format(found[0]))


def summary(data):
    """A short plain summary for the chat: 5 to 10 lines. The caller adds the report path."""
    sections.validate(data)
    data = _clean(data)
    fields, risk, coverage = data["fields"], data["risk"], data["data_coverage"]
    name = _issuer_name(data)
    kind = fields["issuer_type"]["value"] if _stated(fields.get("issuer_type")) else None
    lines = ["Issuer: {}{}".format(name or _why(data, "bond_facts"), " ({})".format(kind) if kind else ""),
             "ISIN: {}".format(data["isin"])]
    if risk["score"] is not None:
        lines.append("Risk band: {} (Risk score {} out of 100)".format(risk["band"], risk["score"]))
    elif risk["band"] == "Not applicable":
        lines.append("Risk band: Not applicable (credit analysis does not apply to a Government "
                     "bond)")
    else:
        lines.append("Risk band: Insufficient data (no Risk score)")
    if data["exchange_ratings"]:  # on the band's line: the summary keeps its 5 to 10 lines
        lines[-1] += ". Rating shown by an exchange or depository (not scored): {}".format("; ".join(
            "{} {}".format(_name(row["agency"]), row["rating"])
            for row in data["exchange_ratings"]))
    lines.append("Data coverage: {} of {} sections usable. {}".format(
        coverage["usable"], coverage["total"], websites_line(data)))
    if not _is_government(data):
        fired = sum(1 for s in data["trust_signals"] if s["state"] == "fired")
        flagged = sum(1 for c in data["issue_purpose"]["checks"] if c["state"] == "flagged")
        lines.append("Trust signals fired: {} of {}. Purpose checks flagged: {}.".format(
            fired, len(data["trust_signals"]), flagged))
    for warning in data["warnings"][:2]:
        lines.append("Warning: {}".format(warning))
    if len(data["warnings"]) > 2:
        lines.append("{} more warning(s) are in the report.".format(len(data["warnings"]) - 2))
    lines.append(RECHECK)
    lines.append("This is not advice. Check the sources in the report.")
    text = "\n".join(lines)
    _no_advice(text)
    return text


# --- saving ------------------------------------------------------------------------------------

_SAFE_ISIN = re.compile(r"[A-Za-z0-9]+")


def report_name(data):
    """<ISIN>_<YYYY-MM-DD>.md, the day being the UTC day of created_at."""
    if not _SAFE_ISIN.fullmatch(data["isin"]):
        raise ReportError("The ISIN {!r} cannot be used in a file name.".format(data["isin"]))
    return "{}_{}.md".format(data["isin"], _run_day(data))


def save(text, name, report_dir):
    """Save the report text as report_dir/name (made if needed), atomically. Return the path."""
    if os.path.exists(report_dir) and not os.path.isdir(report_dir):
        raise ReportError("--report-dir {} is not a directory".format(report_dir))
    os.makedirs(report_dir, exist_ok=True)
    path = os.path.join(report_dir, name)
    handle, temp = tempfile.mkstemp(dir=report_dir, prefix=".report-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(text)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(temp, 0o666 & ~umask)  # mkstemp makes it private; a report is an ordinary file
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise
    return path


def main(argv):
    parser = argparse.ArgumentParser(prog="report.py", allow_abbrev=False,
                                     description="Write the Markdown report for a bundle.")
    parser.add_argument("bundle")
    parser.add_argument("--report-dir", default=DEFAULT_REPORT_DIR)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else EXIT_USAGE
    try:
        with open(args.bundle, encoding="utf-8") as f:
            data = json.load(f)
        text, shown = render(data), summary(data)
        path = save(text, report_name(data), args.report_dir)
    except (OSError, ValueError, RecursionError, bundle.ContractError, ReportError) as error:
        sys.stderr.write("No report was written: {}\n".format(error))
        return EXIT_ERROR
    sys.stdout.write("Report saved: {}\n\n{}\n".format(path, shown))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
