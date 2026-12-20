"""One reading of the parts of each bundle section: what is stated, what was not found, what
could not be read, what does not apply, and the sources each part used or checked.

A "part" here is a piece of one bundle section as the scripts read it (a Bond fact, an agency's
Rating, one figure, a default group, the Stated purpose, News, a check). It is a code term
only: it has nothing to do with the report's headings "Part 1: Issuer" and "Part 2: Bond".

Each section's module reads its own shape once, in its parts() function (resolve.parts for the
Bond facts, history.parts, defaults.parts, signals.parts, financials.parts, purpose.parts,
news.parts, stated_warnings.parts); scripts/sections.py lists them and sections.parts gives
them all. The report (the source list, the list of sources that could not be read, the
checklist, every "Not found. Checked:" line) and Data coverage (analyze/risk.py, given them by its step) read these parts,
never the raw section, so they cannot disagree.

A Part is (name, label, state, sources, role):
- name: its id within its section (a field name, an agency key, a figure id, a group, ...).
- label: the Reader name of the part (for a check: its title, from the module that owns it).
- state: one of STATES. stated: a value is stated (status ok or agent_found). not_found: the
  source was read and holds nothing (rules.md rule 3); its sources are the pages checked, and
  there may be none when what was read could not be used (News items that were all dropped).
  unread: the source could not be read (not checked, or an error). not_applicable: the part
  does not apply to this Issuer (a company-only Bond fact of a Government bond, Financials with
  no ratio set, issue-purpose checks that do not apply).
- sources: ((source_url, fetched_at), ...), each once, in the order read.
- role: one of ROLES.
  fact: a part the Reader is told about on its own. When unread it is listed among the sources
  that could not be read and in the checklist; it counts for Data coverage.
  check: a rule-based check on the data (a Trust signal, a Purpose check): stated when judged,
  unread when it could not be judged; its sources are its evidence. Never listed as missing:
  the report says under the check why it could not be judged.
  backing: read only to back the checks or another part (the earlier issues, the Rating
  actions of an agency with no entry in ratings). Its sources are listed among the sources
  used, its own line is shown in its section (the earlier issues in section 8), but it is
  never listed among the sources that could not be read, never a checklist item and never
  counted for Data coverage.

The interface for readers of parts (the report, Data coverage) is Part, STATES, ROLES, usable,
field_sources and reader_name. The other functions below build parts for the sections' parts()
functions only.
"""

import collections

import bundle

STATES = ("stated", "not_found", "unread", "not_applicable")
ROLES = ("fact", "check", "backing")

Part = collections.namedtuple("Part", "name label state sources role", defaults=("fact",))


def usable(one):
    """True when a part holds usable data: stated, or not found on a page that was checked."""
    return one.state == "stated" or (one.state == "not_found" and bool(one.sources))


def field_sources(field):
    """((source_url, fetched_at),) of a field that is stated or not found, else ()."""
    if isinstance(field, dict) and field.get("status") in bundle.NEEDS_SOURCE:
        return ((field["source_url"], field["fetched_at"]),)
    return ()


def reader_name(names, key):
    """The Reader name of an id, from the table of the module that owns the id (signals.TITLES,
    purpose.CHECK_TITLES, news.CATEGORY_NAMES, ...). An id the table does not know is shown as
    its own words, never a traceback."""
    return names.get(key) or str(key).replace("_", " ")


# --- builders, for the sections' parts() functions only ----------------------------------------

def of_status(status):
    """The state of a field with this bundle status."""
    if status in bundle.HAS_VALUE:
        return "stated"
    return "not_found" if status == "not_found" else "unread"


def of_state(state):
    """The state of a section part with the state found, not_found or not_checked."""
    return {"found": "stated", "not_found": "not_found"}.get(state, "unread")


def link_sources(links):
    """The sources of evidence links ({source_url, fetched_at, ...})."""
    return tuple((link["source_url"], link["fetched_at"]) for link in links)


def page_sources(item):
    """The source of a section part that carries source_url and fetched_at itself, when it
    has both."""
    if item["source_url"] and item["fetched_at"]:
        return ((item["source_url"], item["fetched_at"]),)
    return ()


def unique(sources):
    return tuple(dict.fromkeys(sources))


def of_field(name, label, field, applies=True):
    """The part of one field (bundle.py contract)."""
    state = of_status(field.get("status") if isinstance(field, dict) else None)
    return Part(name, label, state if applies else "not_applicable", field_sources(field))
