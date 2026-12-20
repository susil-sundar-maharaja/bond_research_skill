"""The text screen (rules.md rules 1 and 2): agent text the report repeats, and the report itself,
must never accuse anyone or read as buy, sell or hold advice.

screen_message(where, label, text) refuses a value that accuses or advises, or a quote that
advises (a quote is the source's own words and may accuse); advice_matches(text) lists the advice
phrases in text, the one advice check the Agent-found checker (analyze/facts.py), the wording
check script (scripts/check_wording.py) and the report (scripts/report.py) all use. The word and
phrase lists below are the rule, public so tests can read them.
"""

import re
import unicodedata

# The report repeats agent-supplied text (rules.md rules 1 and 2). Text that accuses anyone, or
# that reads as buy, sell or hold advice, is refused, never edited: the agent gives the neutral
# wording as published, or leaves it out.
# - The skill never accuses in its own voice, but a credible source may (a news outlet, an
#   exchange filing, an agency page: rules.md rule 9), and the Reader must see what it says. So
#   the exact quote of an agent_found field may hold accusing words: it is shown only as
#   evidence, attributed to its source_url, never put in a fact or a why line. Accusing words in
#   a value (the agent's own wording, which a fact may repeat) are refused, and so is advice
#   everywhere, quotes included (rules.md rule 1). A news headline that says "fraud" therefore
#   goes in as a quote of the source, not as the agent's description.
# - ACCUSING_WORDS and ACCUSING_STEMS are refused in a value wherever they appear, also inside
#   a hyphenated word ("fraud-related") or beside digits or an underscore. Text is first
#   folded: look-alike letters (Cyrillic and Greek) and leetspeak digits are turned into the
#   letters they imitate, and letters spaced apart ("f r a u d") are joined. "lie" is only
#   matched in the phrases below ("the strength lies in" is ordinary agency wording).
# - ADVICE_PHRASES are phrases that carry an object or a verdict, because "buy", "sell", "hold",
#   "accumulate" and "recommend" are ordinary words in real agency text ("the rating should hold
#   at AA", "ability to accumulate reserves", "buy-back", "on hold"). A space and a hyphen in a
#   phrase are the same ("sell-now"). Compounds are let through after a phrase that ends in buy, sell or hold: -in and -co (buy-in),
#   and -back (buy-back) after buy. Two uses are let through, each only for its own phrase: "buy it back" and
#   "buy this back" ("-back"), and "hold this rating" (agency wording). "BUY rating" and "hold
#   rating" are advice.
# - A quote is capped at 300 characters (bundle.py) and is the exact words of the page; nothing
#   here checks that it is, so the report never says a quote is verified.
ACCUSING_WORDS = (
    "fraud", "frauds", "fraudulent", "fraudulently", "fraudster", "fraudsters", "defraud",
    "defrauded", "defrauding", "bribe", "bribes", "bribed", "bribing", "bribery", "lying",
    "liar", "liars", "lied", "cheat", "cheats", "cheated", "cheater", "cheaters", "cheating",
    "scam", "scams", "scammed", "scamming", "scammer", "scamster", "scamsters", "crook",
    "crooks", "crooked", "dishonest", "dishonestly", "deceive", "deceives", "deceived",
    "deceiving", "deceit", "swindle", "swindles", "swindled", "swindler", "swindlers",
    "swindling", "embezzle", "embezzles", "embezzled", "embezzler", "embezzlers",
    "embezzling", "embezzlement", "kickback", "kickbacks", "forged", "forgery", "forgeries",
    "ponzi", "money laundering", "diverted funds")
ACCUSING_STEMS = ("fraud", "brib", "corrupt", "misappropriat", "siphon", "embezzl", "swindl")
ACCUSING_PHRASES = ("a lie", "told a lie", "told lies", "tell lies", "tells lies", "telling lies")
ADVICE_PHRASES = (
    "do not buy", "don't buy", "should buy", "should not buy", "shouldn't buy", "must buy",
    "buy now", "buy it", "buy this", "buys this", "keep buying", "start buying", "stop buying",
    "buying opportunity", "good buy", "strong buy", "safe to buy", "safe to hold",
    "safe to invest", "time to buy", "time to hold", "worth buying",
    "do not sell", "don't sell", "should sell", "should not sell", "shouldn't sell",
    "must sell", "sell now", "sell it", "sell this", "sells this", "keep selling", "time to sell",
    "do not hold", "don't hold", "should hold this", "should hold it", "should not hold this",
    "hold this", "hold on to", "hold onto", "keep holding", "accumulate this", "accumulate it",
    "accumulate on", "avoid this", "avoid it", "avoid buying",
    "safe investment", "safe bet", "safe to purchase", "consider buying", "consider selling",
    "consider holding", "buy recommendation", "sell recommendation", "hold recommendation",
    "worth holding", "exit this bond", "i would buy", "not recommended for",
    "we recommend you", "we recommend that you", "we recommend this", "i recommend",
    "recommend buying", "recommend selling", "strongly recommend",
    "buy rating", "sell rating", "hold rating")
# Phrases that take an object. They fail closed: each is advice whatever follows it (the end of
# the text, a dash, a bracket, a slash, another word), except when the next words are one of the
# few objects of the same verb that rating rationales use in ordinary English (EXEMPT_OBJECTS,
# matched whole, words joined by spaces or hyphens, no letter after). The list is short on
# purpose: a slip past it would be advice to the Reader (rules.md rule 1), a false refusal only
# asks the agent for other wording.
OBJECT_PHRASES = ("buy this", "buy it", "buys this", "sell this", "sell it", "sells this",
                  "hold this", "hold on to", "hold onto", "accumulate this", "accumulate it",
                  "accumulate on", "avoid this", "avoid it")
# verb -> the objects after its phrases that are not advice. "hold this rating" is the agency
# keeping its Rating ("able to hold this rating"; "you should hold this rating" is still caught
# by "should hold this"); "buy it back" and "buy this back" are a buy-back.
EXEMPT_OBJECTS = {
    "hold": ("rating", "level", "market share", "its market share", "its position",
             "the position", "the rating", "its rating", "its customers"),
    "buy": ("back", "raw material", "raw materials", "in bulk"),
    "sell": ("land", "product", "products", "to a group company"),
    "avoid": ("risk", "through hedging"),
    "accumulate": ("on the balance sheet", "the balance sheet", "balance sheet", "the books",
                   "books"),
}
_VERBS = {"buys": "buy", "sells": "sell"}

# Look-alike letters of other alphabets, and digits used as letters, as they are folded.
_LOOKALIKES = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0441": "c", "\u0440": "p", "\u0445": "x",
    "\u0456": "i", "\u03b1": "a", "\u03b5": "e", "\u03bf": "o", "\u03c1": "p", "\u03b9": "i",
    "\u03c7": "x", "\u0443": "y", "4": "a", "3": "e", "0": "o", "1": "i", "@": "a"})
_SPACED = re.compile(r"(?<![^\W\d_])(?:[a-z][ .\-_*]){2,}[a-z](?![^\W\d_])")


def _normal(text):
    """Text as compared: compatibility forms folded (full-width letters), invisible format
    characters removed, quotes straightened, case folded, look-alike letters and leetspeak
    digits turned into letters, letters spaced apart joined, spaces collapsed."""
    text = unicodedata.normalize("NFKC", text).replace("\u2019", "'").replace("\u2018", "'")
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = text.casefold().translate(_LOOKALIKES)
    text = _SPACED.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group()), text)
    return " ".join(text.split())


def _advice_alternatives(words, space):
    """Each phrase with its own ending: no letter may follow it, and only the named phrases may be
    followed by the compound or the word that makes them ordinary text."""
    parts = []
    for w in sorted(words, key=len, reverse=True):
        ending = "(?!" + _L
        if w.split(" ")[-1] in ("buy", "sell", "hold"):
            ending += r"|-in\b|-co\b"
        if w.split(" ")[-1] == "buy":
            ending += r"|-back\b"          # the company's buy-back, joined by a hyphen only
        if w in OBJECT_PHRASES:
            ending += "|" + _exempt_object(w)
        ending += ")"
        parts.append(space.join(re.escape(part) for part in w.split(" ")) + ending)
    return "|".join(parts)


def _exempt_object(phrase):
    """The ordinary objects that may follow an OBJECT_PHRASES phrase (inside its negative
    lookahead): a space or hyphen, then one of EXEMPT_OBJECTS of its verb, then no letter."""
    verb = phrase.split(" ")[0]
    objects = EXEMPT_OBJECTS[_VERBS.get(verb, verb)]
    return r"[\s-]+(?:{})(?!{})".format(
        "|".join(r"[\s-]+".join(re.escape(word) for word in one.split(" "))
                 for one in sorted(objects, key=len, reverse=True)), _L)


def _alternatives(words, space):
    return "|".join(space.join(re.escape(part) for part in w.split(" "))
                    for w in sorted(words, key=len, reverse=True))


_L = r"[^\W\d_]"  # a letter: digits and the underscore are not part of a word here
_ACCUSATION = (r"(?<!{L})(?:{words})(?!{L})"                 # also inside hyphenated words
               r"|(?<!{L})(?:{stems}){L}*"                   # fraud, fraudulent, brib...
               r"|(?<![\w-])(?:{phrases})(?![\w-])")        # "a lie" but not "lie-in"
_ADVICE = r"(?<!{L})(?:{advice})"
_PARTS = dict(L=_L, words=_alternatives(ACCUSING_WORDS, r"[\s-]+"),
              stems="|".join(ACCUSING_STEMS),
              phrases=_alternatives(ACCUSING_PHRASES, r"\s+"),
              advice=_advice_alternatives(ADVICE_PHRASES, r"[\s-]+"))
_SCREEN = re.compile((_ACCUSATION + "|" + _ADVICE).format(**_PARTS))  # a value: all
_SCREEN_ADVICE_ONLY = re.compile(_ADVICE.format(**_PARTS))            # a quote: advice only


def screen_message(where, label, text):
    """A message refusing text that accuses or advises, else None. A quote may accuse (it is the
    source's own words) but may not advise."""
    pattern = _SCREEN_ADVICE_ONLY if label == "quote" else _SCREEN
    found = pattern.search(_normal(text)) if isinstance(text, str) else None
    if found:
        return ("{}: the {} contains {!r}, which the report does not repeat (it states facts, "
                "never accusations or advice). Give the neutral wording as published or leave "
                "it out.".format(where, label, found.group(0)))


def advice_matches(text):
    """The advice phrases found in text (as normalised for the screen), in order; [] when there
    are none. This is the one advice check: the screen above, the wording check script and the
    report (scripts/report.py) all use it. Accusing words are not looked for here."""
    if not isinstance(text, str):
        return []
    return [found.group(0) for found in _SCREEN_ADVICE_ONLY.finditer(_normal(text))]
