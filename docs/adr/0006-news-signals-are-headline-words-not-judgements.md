# News signals are words of a headline, never the skill's judgement of the news

Until change 5 News gave no Risk score points: the report never judges news. A study of five defaulted Indian bonds found distress headlines in credible outlets months before default (for example Business Standard's "Moody's downgrades Yes Bank's ratings, assigns negative outlook" and "RBI found Rs 3,277-cr divergence in NPA provisioning for FY19: YES Bank"). So a News item may now carry a `signal`, one of a closed list (payment trouble, legal or lender action, funding stress, management or auditor exit, regulator action, a rating cut by an agency outside the six). The agent gives it; the script (`scripts/analyze/news.py`, `signal_fault`) accepts it only when all of these hold, and refuses the item otherwise (given without a signal, the same item is shown as before):

- The exact headline holds a word of every group of the signal's required words, each at the start of a word (a few short ones such as "ban" and "plea" only as whole words), read the way stated warnings are read (`stated_warnings.plain_words`). The signal is checked by words, never inferred from meaning.
- The headline names the Issuer: its name without the legal ending (Limited, Ltd, Private ...) as whole words, or a short name given in `news_names`, each with a quote of a credible page that holds both the short name and the Issuer's name. A single distinctive word is not enough: "Reliance" would let news of another Reliance group company score for Reliance Infrastructure. News about a sector, a parent or a group company carries no signal.
- It holds no word of wrongdoing (the text screen's accusing words, and raid, probe, arrest, ED, CBI, SFIO, investigation, laundering, forensic and the like). Such a headline may still be shown, as the outlet's words (rules.md rule 2), but the score never rests on an accusation.
- It is a reported fact: no forecast or condition (may, could, likely, fears, concerns, set to, plans to, and the stated warnings' hypothetical words), no negation (the stated warnings' list), no question mark, no word that reverses the event (dismisses, rejects, repays, withdraws ...).
- A rating cut names an agency outside the six (Moody's, S&P, Fitch, Brickwork) and none of the six: a cut by one of the six is already in the Ratings.

The News rules do not change: credible outlets only, the 12 months to the run day or evidence day, at most 10 items, the headline exact. The report shows "Counted as: <signal>" after the item and one fixed line saying a signal is counted from the words of the headline, not a judgement of the news. The Risk score adds 4 points per distinct signal, at most 12 (`RUBRIC` in `analyze/risk.py`, factor `news_signals`, after the Issuer filings). An event another factor already counts counts once, there: a regulator action when an Issuer filing of the regulator action category is found, a legal or lender action when an insolvency proceeding is filed, a payment trouble when the default history has points; the reason says so. News stays one of the six Data coverage sections. This does not change ADR 0003: a stated warning is still never inferred from News.

## Considered Options

- **Read the meaning of the article (a classifier or the agent's judgement):** catches more, but the signal would be the skill's judgement of the news, against rules.md rules 2 and 3. Rejected.
- **Any distinctive word of the Issuer's name:** simple, but scores group news. Rejected for the full name or a quoted short name.
- **Score headlines that report a probe or a fraud allegation:** they are early warnings too, but the score would rest on an accusation. Rejected: shown, never scored.

## Consequences

The required words are a floor, not proof: a headline can hold them and be about something else, and a real distress headline can miss them. The fail-closed guards refuse some real facts (a headline holding "not", "any", "concerns" or "?"; "term not extended" was left out of the management words for that reason); the agent then gives the item without a signal. A short name the agent gives is checked only by its quote. Group news (an IL&FS headline for IL&FS Financial Services) is a later change.

Update 2026-12-19 (review): a headline names the Issuer only where its name is not part of, or tied to, another entity's name ("Acme Finance Securities", "Acme Finance's arm", "subsidiary of Acme Finance"); more words of wrongdoing (Enforcement Directorate, diversion, siphon, evergreening, a search, income tax and others) are refused for a signal.
