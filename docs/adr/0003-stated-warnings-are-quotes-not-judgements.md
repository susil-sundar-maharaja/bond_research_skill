# Stated warnings are the agency's quoted words, never the skill's judgement

A Stated warning is a weakness a rating agency states in its own words in the rationale of its current Rating (for example ICRA on Kinara Capital, 2025-06-18: "ICRA notes that the company was in breach of financial covenants for ~91% of its total debt"). The agent quotes it (ADR 0001); the script (`scripts/analyze/stated_warnings.py`) accepts it only when all of these hold, and refuses it otherwise:

- It comes from the rationale of that agency's current Rating: its `rationale_url`, or the page its Rating was read on when none is given. A warning is therefore as old as the Rating, and rules.md rule 8 warns on that age; there is no separate time window.
- Its category is one of a closed list (covenant breach, refinancing risk, liquidity stress, asset quality stress, capital weakness), and the quote holds that category's required words. The category is checked by words, never inferred from meaning.
- It holds no condition or rating-sensitivity word as a whole word (if, could, would, may, might, should, unless, any, sensitivity, sensitivities, upward or downward factor): a hypothetical is refused, so a "Rating sensitivities" line can never count as a stated warning. "May" is allowed only as the month before a year ("as of May 2025").
- It holds no negation as a whole word (no, not, nil, without, never, none, absence, nobody, cannot, neither, nor, zero, a contraction such as "didn't", or the phrase "free of"): "No covenant breach was reported" would otherwise pass the required words. Fail closed.
- It is plain one-line text, at most 300 characters, with no advice (analyze/screen.py).

The skill never infers a warning from figures, News or its own reading. The report shows each one as the agency's own words, with its link and fetch date, under one fixed neutral line, and never judges it. The Risk score adds 6 points per distinct category stated by any agency whose current long-term Rating is readable, at most 18 (an item of another agency is shown but not counted, and the reason says so) (`RUBRIC` in `analyze/risk.py`); Data coverage and the Insufficient data rules do not change.

## Considered Options

- **Read the meaning of the rationale (a free-text classifier or the agent's judgement of severity):** catches more, but the category would then be the skill's judgement, not the agency's words, against rules.md rules 2 and 3. Rejected.
- **Score the strengths and weaknesses headings already in `ratings`:** they are short headings, often neutral ("Moderate asset quality"), and give no exact sentence. Rejected; the headings stay as they are.

## Consequences

The required words are a floor, not proof. A sentence can hold them and still not be a weakness of the Issuer: market context (India Ratings on Yes Bank, 2019: "...with deposits and borrowings in a tight liquidity scenario..."), a strength ("access to refinance limits" was the reason refinancing now also needs a stress word) or an annexure line ("Working Capital Demand Loan", the reason "working capital" alone does not count as capital). SKILL.md therefore tells the agent to quote only sentences that state a weakness of the Issuer itself, from the weakness or challenge text, never strengths, market context, annexure tables or Rating sensitivities, and never to paraphrase. Fail-closed refusals also reject some real facts (a quote that says "any", "no" or "not", even where the sentence is a real warning); the agent then picks another sentence or gives none.
