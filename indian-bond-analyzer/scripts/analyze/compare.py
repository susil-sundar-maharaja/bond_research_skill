"""Compare the Ratings of different agencies for one Bond.

Only agencies with a stated Rating are compared (status ok or agent_found). Two Ratings are
read and compared by analyze/rating_reader.py: only when they are on the same scale and for the
same instrument; otherwise the pair is flagged, never compared. Also flags stated reasons of two agencies that point opposite ways on
the same topic. The result has gaps and names only, never positions on the notch scale.
"""

import datetime
import itertools
import re

import bundle
from analyze import agencies, rating_reader, screen
from analyze.ratings import STATED

# --- pairs ---------------------------------------------------------------------------------

def _stated(fields, name):
    field = (fields.get(name) or {})
    return field["value"] if field.get("status") in STATED else None


def _days_between(a, b):
    if not (isinstance(a, str) and isinstance(b, str)):
        return None
    try:
        return abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days)
    except ValueError:
        return None


_WHY_NOT = {
    rating_reader.UNREAD_PLAIN_D: "a plain D could be a short-term or a long-term rating and the "
                                  "instrument does not say which, so the gap is not worked out",
    rating_reader.UNREAD: "a rating symbol is not one this tool recognises, so the gap is not "
                          "worked out",
    rating_reader.TERMS_DIFFER: "one is a short-term rating and the other a long-term rating",
    rating_reader.INSTRUMENT_UNKNOWN: "the instrument of a Rating is not stated or not "
                                      "recognised, so it is not confirmed that both are for the "
                                      "same instrument",
    rating_reader.INSTRUMENTS_DIFFER: "they are for different instruments ({} and {})",
}


def _pair(a, b, ratings):
    first, second = ratings[a], ratings[b]
    result = {"agencies": [a, b], "compared": False, "not_compared_because": None,
              "higher": None, "notch_gap": None, "date_gap_days": None}
    sides = [(_stated(fields, "rating"), _stated(fields, "instrument"))
             for fields in (first, second)]
    found = rating_reader.compared(*[(text, instrument, rating_reader.read(text, instrument))
                                     for text, instrument in sides])
    if found.reason is None:
        result.update(
            compared=True, notch_gap=found.notch_gap,
            higher=None if found.higher is None else (a, b)[found.higher],
            date_gap_days=_days_between(_stated(first, "rating_date"),
                                        _stated(second, "rating_date")))
    else:
        result["not_compared_because"] = _WHY_NOT[found.reason].format(
            sides[0][1], sides[1][1])
    return result


# --- conflicting reasons -------------------------------------------------------------------

_TOPICS = (
    ("liquidity", r"\bliquidity\b"),
    ("asset quality", r"\basset\s+quality\b"),
    ("capital adequacy", r"\bcapitali[sz]ation\b|\bcapital\s+adequacy\b"
                         r"|(?<!working\s)\bcapital\b(?!\s+(?:market|expenditure|goods))"),
    ("profitability", r"\bprofitability\b|\bearnings\b|\bmargins?\b"),
    ("gearing", r"\bgearing\b|\bleverage\b"),
    ("debt coverage", r"\bdebt\s+coverage\b|\bdscr\b|\binterest\s+cover(?:age)?\b"),
)
_TOPICS = tuple((name, re.compile(pattern, re.I)) for name, pattern in _TOPICS)
_POSITIVE = re.compile(r"\b(?:adequate|comfortable|strong|healthy|robust|sufficient|ample|"
                       r"improved)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:stretched|weak|weakened|tight|constrained|inadequate|"
                       r"insufficient|deteriorated)\b", re.I)
# Reasons about a group, another entity, a basis or a period are not about this Bond today.
_OTHER = re.compile(r"\b(?:group|parent|promoters?|subsidiar(?:y|ies)|standalone|consolidated|"
                    r"fy\s*[0-9]{0,4}|20[0-9]{2}|quarters?|q[1-4]|h[12]|months?)\b", re.I)
_NEGATION = re.compile(r"\b(?:not|no|nor|never|lack|lacks|without|neither)\b|n't", re.I)


def _read_item(text):
    """(topic, +1 or -1) of one reason, or None when it is not clearly one topic and one sign."""
    topics = [name for name, pattern in _TOPICS if pattern.search(text)]
    positive, negative = _POSITIVE.search(text), _NEGATIVE.search(text)
    if (len(topics) != 1 or bool(positive) == bool(negative) or _NEGATION.search(text)
            or _OTHER.search(text)):
        return None
    return topics[0], (1 if positive else -1)


def _reasons(fields):
    """{topic: {+1: first item, -1: first item}} for one agency's stated reasons."""
    found = {}
    for name in ("strengths", "weaknesses"):
        field = fields.get(name) or {}
        if field.get("status") not in STATED or not isinstance(field["value"], list):
            continue
        for item in field["value"]:
            read = _read_item(item) if isinstance(item, str) else None
            if read:
                found.setdefault(read[0], {}).setdefault(read[1], item)
    return found


def _conflicts(agencies, ratings):
    reasons = {agency: _reasons(ratings[agency]) for agency in agencies}
    found = []
    for a, b in itertools.combinations(agencies, 2):
        for topic, _ in _TOPICS:
            signs_a, signs_b = reasons[a].get(topic, {}), reasons[b].get(topic, {})
            if len(signs_a) == 1 and len(signs_b) == 1 and set(signs_a) != set(signs_b):
                found.append({"topic": topic, "agencies": [a, b],
                              "texts": {a: next(iter(signs_a.values())),
                                        b: next(iter(signs_b.values()))}})
    return found


def compare(ratings):
    """Return {"pairs": [...], "conflicts": [...]} for {agency: {field name: field}}."""
    agencies = [agency for agency, fields in ratings.items()
                if _stated(fields, "rating") is not None]
    return {"pairs": [_pair(a, b, ratings) for a, b in itertools.combinations(agencies, 2)],
            "conflicts": _conflicts(agencies, ratings)}


def warnings(comparison):
    """Plain, neutral sentences for the Reader about pairs not compared and differing reasons."""
    def name(agency):
        return agencies.display_name(agency)

    lines = []
    for pair in comparison["pairs"]:
        if not pair["compared"]:
            a, b = pair["agencies"]
            lines.append("The {} and {} Ratings were not compared: {}.".format(
                name(a), name(b), pair["not_compared_because"]))
    for conflict in comparison["conflicts"]:
        a, b = conflict["agencies"]
        lines.append("{} and {} describe {} differently: {} says \"{}\"; {} says \"{}\". Read "
                     "both rationales.".format(name(a), name(b), conflict["topic"], name(a),
                                               conflict["texts"][a], name(b),
                                               conflict["texts"][b]))
    return lines


PAIR_KEYS = {"agencies", "compared", "not_compared_because", "higher", "notch_gap",
             "date_gap_days"}
CONFLICT_KEYS = {"topic", "agencies", "texts"}
TOPICS = tuple(name for name, _ in _TOPICS)


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _reason_items(fields):
    """Every stated strengths and weaknesses item of one agency (what a conflict may quote)."""
    items = []
    for name in ("strengths", "weaknesses"):
        value = _stated(fields, name)
        if isinstance(value, list):
            items += value
    return items


def validate(comparison, found_ratings):
    """Check the bundle's "rating_comparison" against its "ratings" (already checked), with the
    shape compare() gives. pairs: one for each two agencies with a stated Rating, in the order
    of ratings, each {agencies: [a, b], compared, not_compared_because, higher, notch_gap,
    date_gap_days}; a compared pair has a Notch gap (0 or more), higher (a or b, null exactly
    when the gap is 0), the Date gap of the two stated rating dates (null when one is not a
    date) and no reason; a pair not compared has a reason and no gaps. conflicts: each {topic
    (one of TOPICS), agencies (a pair), texts: {a: text, b: text}}, each text one of that
    agency's stated strengths or weaknesses, with no advice wording. Raise
    bundle.ContractError naming the fault."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: rating_comparison{} {}".format(where, reason))

    if not (isinstance(comparison, dict) and set(comparison) == {"pairs", "conflicts"}
            and all(isinstance(comparison[key], list)
                    and all(isinstance(item, dict) for item in comparison[key])
                    for key in ("pairs", "conflicts"))):
        fail("", "must be a dict with the lists pairs and conflicts")
    rated = [agency for agency, fields in found_ratings.items()
             if _stated(fields, "rating") is not None]
    expected = [list(pair) for pair in itertools.combinations(rated, 2)]
    for at, pair in enumerate(comparison["pairs"]):
        if set(pair) != PAIR_KEYS:
            fail(".pairs[{}]".format(at), "must have exactly {}".format(
                ", ".join(sorted(PAIR_KEYS))))
    if [pair["agencies"] for pair in comparison["pairs"]] != expected:
        fail(".pairs", "must be one pair for each two agencies with a stated Rating, in the "
             "order of ratings")
    for at, pair in enumerate(comparison["pairs"]):
        where = ".pairs[{}]".format(at)
        a, b = pair["agencies"]
        if not isinstance(pair["compared"], bool):
            fail(where + ".compared", "must be true or false")
        if pair["compared"]:
            gap = pair["notch_gap"]
            if not _count(gap):
                fail(where + ".notch_gap", "must be a whole number, 0 or more")
            if not ((pair["higher"] is None) == (gap == 0) and pair["higher"] in (None, a, b)):
                fail(where + ".higher", "must be one of the two agencies, or null exactly "
                     "when the Notch gap is 0")
            days = _days_between(_stated(found_ratings[a], "rating_date"),
                                 _stated(found_ratings[b], "rating_date"))
            if not (pair["date_gap_days"] is None if days is None
                    else _count(pair["date_gap_days"]) and pair["date_gap_days"] == days):
                fail(where + ".date_gap_days", "must be the days between the two stated "
                     "rating dates, or null when one is not stated")
            if pair["not_compared_because"] is not None:
                fail(where + ".not_compared_because", "must be null for a compared pair")
        else:
            reason = pair["not_compared_because"]
            if not (isinstance(reason, str) and reason.strip()):
                fail(where + ".not_compared_because", "must say why the pair is not compared")
            if any(pair[key] is not None for key in ("higher", "notch_gap", "date_gap_days")):
                fail(where, "a pair not compared has no higher, notch_gap or date_gap_days")
    seen = []
    for at, conflict in enumerate(comparison["conflicts"]):
        where = ".conflicts[{}]".format(at)
        if set(conflict) != CONFLICT_KEYS:
            fail(where, "must have exactly {}".format(", ".join(sorted(CONFLICT_KEYS))))
        topic, pair, texts = conflict["topic"], conflict["agencies"], conflict["texts"]
        if not (isinstance(topic, str) and topic in TOPICS):
            fail(where + ".topic", "must be one of {}".format(", ".join(TOPICS)))
        if pair not in expected or [pair, topic] in seen:
            fail(where + ".agencies", "must be a pair of agencies with a stated Rating, "
                 "once for each topic")
        seen.append([pair, topic])
        if not (isinstance(texts, dict) and set(texts) == set(pair)):
            fail(where + ".texts", "must have exactly the text of each of the two agencies")
        for agency in pair:
            text = texts[agency]
            if not (isinstance(text, str) and text in _reason_items(found_ratings[agency])):
                fail("{}.texts.{}".format(where, agency), "must be one of the agency's "
                     "stated strengths or weaknesses")
            if screen.screen_message(where, "quote", text):
                fail("{}.texts.{}".format(where, agency), "must not read as advice")
