"""The bundle's sections, in the order they are made and checked: one list. Each entry names the
bundle key(s) the section fills, its step (how a run makes it), its validator (the contract,
owned by the analyze/ module that makes it) and the keys of earlier sections that validator
also reads (reads; the rating comparison is checked against the Ratings), and its one reading
of its parts (parts: what is stated, not found, unread or not applicable, and the sources used;
analyze/part.py), which the report and Data coverage share. A new section is one entry here.

A step is step(context) -> (data by key, notes, warnings). Warnings are sentences for the Reader
only; anything a later part acts on (an age, a Name mismatch) goes in the data. The context
holds what every step may read: the facts file (found), the resolved fields, the ISIN, the run
day, the fetcher, and the sections made so far (read-only, by key). run.py runs the steps in list order; validate(data)
is the whole-bundle check: the envelope and fields (bundle.validate_bundle), then every section.
"""

import collections
import types

import bundle
from fetch import Result
from analyze import (compare, defaults, earlier_bonds, exchange_ratings, facts, financials, group,
                     history, issuer_filings, news, purpose, ratings, resolve, risk, searches,
                     signals, stated_warnings)

# reads: keys of earlier sections the validator also checks against (given after its own keys).
# parts: the section's one reading of its parts (analyze/part.py), given the section's own keys,
# or None when the section has no parts of its own (the comparison, Data coverage and risk).
Section = collections.namedtuple("Section", "keys step validate reads parts",
                                 defaults=((), None))


class _NoPages:
    """A fetcher that reads nothing (Context.without_facts)."""

    def get(self, source_name, url):
        return Result("not_checked", None, url, None, "the facts file is refused")

    def was_read(self, url):
        return False


class Context:
    """What a step reads. sections holds the data of the steps run so far, by bundle key."""

    def __init__(self, found, fields, isin, run_day, fetcher, problems=None):
        self.found, self.fields, self.isin = found, fields, isin
        self.run_day, self.fetcher = run_day, fetcher
        self.problems = facts.Problems() if problems is None else problems
        self._made = {}
        self.sections = types.MappingProxyType(self._made)

    def add(self, section, data):
        """Keep what a section's step made; it must be exactly the section's keys."""
        if set(data) != set(section.keys):
            raise ValueError("The step for {} gave {}".format(
                ", ".join(section.keys), ", ".join(sorted(data))))
        self._made.update(data)

    @property
    def broken(self):
        """What is faulty (facts.Problems.broken): Bond facts and sections' first keys."""
        return self.problems.broken

    @property
    def fields_to_check(self):
        """The fields to judge the facts file by (resolve.assumed_fields)."""
        return resolve.assumed_fields(self.isin, self.fields, self.problems.assumed)

    @property
    def issuer_unknown(self):
        """True when the Issuer's name is faulty and unreadable, so nothing that names the
        Issuer can be judged."""
        return "issuer_name" in self.broken and "issuer_name" not in self.problems.assumed

    def without_facts(self):
        """The same context as if the agent had given no facts, reading no page: what a section
        is made from once its facts are refused, so the other sections can still be checked."""
        empty = Context(None, self.fields, self.isin, self.run_day, _NoPages(), self.problems)
        empty._made, empty.sections = self._made, self.sections
        return empty

    def parts(self):
        """The parts (analyze/part.py) of the Bond facts and of every section made so far."""
        return parts(dict(self._made, fields=self.fields))


def _ratings(context):
    found_ratings, rating_history, notes, warnings = history.collect(
        context.isin, context.fields["issuer_name"], context.found, context.fetcher,
        context.run_day)
    # rules.md rule 8: each stated Rating's age, counted to the run day, as data (rating_ages)
    # and as a warning sentence for the Reader.
    warnings = warnings + ratings.old_rating_warnings(found_ratings, context.run_day)
    return {"ratings": found_ratings, "rating_history": rating_history,
            "rating_ages": ratings.ages(found_ratings, context.run_day)}, notes, warnings


def _comparison(context):
    comparison = compare.compare(context.sections["ratings"])
    return {"rating_comparison": comparison}, [], compare.warnings(comparison)


def _defaults(context):
    section, notes, warnings = defaults.collect(
        context.found, context.sections["ratings"], context.sections["rating_history"],
        context.run_day)
    return {"defaults": section}, notes, warnings


def _trust_signals(context):
    made = context.sections
    found, notes = signals.collect(made["ratings"], made["rating_history"],
                                   made["rating_comparison"], made["defaults"], context.fields,
                                   context.found, context.run_day)
    return {"trust_signals": found}, notes, []


def _financials(context):
    fields = context.fields_to_check
    if ({"issuer_business", "issuer_ownership"} & context.broken
            and financials.metric_ids((fields.get("issuer_type") or {}).get("value")) is None):
        financials.check_any_type(context.found, context.run_day)
    section, notes, warnings = financials.collect(context.found, fields, context.run_day)
    return {"financials": section}, notes, warnings


def _issue_purpose(context):
    section, notes, warnings = purpose.collect(context.found, context.fields, context.run_day)
    # One issue size (ticket 22 Part C): a Bond fact the agent did not give or found nothing of
    # (or that is faulty, which is told once, there) takes the Stated purpose's own size, with its
    # source and quote. A Bond fact with a value is the agent's own and wins.
    size = purpose.size_fact(section)
    if (size and "issue_size" not in context.broken
            and context.fields["issue_size"]["status"] in ("not_checked", "not_found")):
        context.fields["issue_size"] = size
    return {"issue_purpose": section}, notes, warnings


SECTIONS = (
    Section(("ratings", "rating_history", "rating_ages"), _ratings, history.validate,
            parts=history.parts),
    Section(("rating_comparison",), _comparison, compare.validate, ("ratings",)),
    Section(("defaults",), _defaults, defaults.validate, parts=defaults.parts),
    Section(("trust_signals",), _trust_signals, signals.validate, parts=signals.parts),
    Section(("stated_warnings",), stated_warnings.step, stated_warnings.validate, ("ratings",),
            parts=stated_warnings.parts),
    Section(("issuer_filings",), issuer_filings.step, issuer_filings.validate,
            parts=issuer_filings.parts),
    Section(("financials",), _financials, financials.validate, parts=financials.parts),
    Section(("issue_purpose",), _issue_purpose, purpose.validate, parts=purpose.parts),
    Section(("news",), news.step, news.validate, ("fields",), parts=news.parts),
    Section(("group_entities",), group.step, group.validate, ("fields", "ratings", "news"),
            parts=group.parts),
    Section(("earlier_bonds",), earlier_bonds.step, earlier_bonds.validate,
            ("defaults", "fields", "isin", "issue_purpose"), parts=earlier_bonds.parts),
    Section(("data_coverage", "risk"), risk.step, risk.validate),
    Section(("exchange_ratings",), exchange_ratings.step, exchange_ratings.validate, ("isin",),
            parts=exchange_ratings.parts),
    Section(("searches",), searches.step, searches.validate),  # last: it reads every part's gaps
)


# bundle.json keeps the order of its parts as it was before the sections were listed: the
# envelope's warnings and notes come right after this section's keys.
_LINES_AFTER = "rating_comparison"


def run(context):
    """Make every section, in list order, into the context. Return (notes, warnings). A section
    whose facts are refused keeps its faults in context.problems, is marked broken and is made
    as if no facts were given, so every other section is still checked."""
    notes, warnings = [], []
    for section in SECTIONS:
        try:
            made, more_notes, more_warnings = section.step(context)
        except facts.FactsError as error:
            context.problems.found.extend(error.problems)
            context.broken.add(section.keys[0])
            made, more_notes, more_warnings = section.step(context.without_facts())
        context.add(section, made)
        notes, warnings = notes + more_notes, warnings + more_warnings
    return notes, warnings


def assemble(envelope, made):
    """The bundle: the envelope (bundle.new_bundle, filled) and every section's data, in the
    bundle.json order: isin, created_at, fields, then the sections in list order, with warnings
    and notes after rating_comparison. A section added to the list goes at the end."""
    data = {key: value for key, value in envelope.items() if key not in ("warnings", "notes")}
    for section in SECTIONS:
        for key in section.keys:
            data[key] = made[key]
            if key == _LINES_AFTER:
                data.update(warnings=envelope["warnings"], notes=envelope["notes"])
    return data


def validate(data):
    """Check a whole bundle: every section is required. Raise bundle.ContractError naming the
    first fault."""
    bundle.validate_bundle(data)
    for section in SECTIONS:
        for key in section.keys:
            if key not in data:
                raise bundle.ContractError("Bundle: {} is missing".format(key))
        section.validate(*(data[key] for key in section.keys + section.reads))
    purpose.check_size_tie(data["fields"], data["issue_purpose"])


def parts(data):
    """The parts (analyze/part.py) of a bundle, or of the sections made so far, by the first key
    of each section that has parts (a section not made yet is left out), the Bond facts first as
    "fields": {"fields": [Part, ...], "ratings": [...], ...}. The one list of part readings the
    report and Data coverage (analyze/risk.py, through the step context) share."""
    found = {"fields": resolve.parts(data["fields"])}
    for section in SECTIONS:
        if section.parts is not None and all(key in data for key in section.keys):
            found[section.keys[0]] = section.parts(*(data[key] for key in section.keys))
    return found
