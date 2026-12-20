"""The field names every rating agency's Rating has, in one place."""

# The agency's own reasons: each a list of short headings or figure rows, as published.
REASON_FIELDS = ("strengths", "weaknesses", "key_figures")
RATING_FIELDS = ("rating", "as_published", "outlook", "watch", "rating_date", "instrument",
                 "rationale_url") + REASON_FIELDS
# What one entry of the rating history may hold (see analyze/history.py).
HISTORY_FIELDS = ("rating", "action", "rating_date", "instrument", "rationale_url")
# Short headings or figures, never paragraphs: quotes from the agencies stay short.
MAX_ITEMS = 15
MAX_ITEM_CHARS = 200
