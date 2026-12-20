# Issuer filings are quoted filings, never the skill's judgement

An Issuer filing is what the Issuer filed on NSE or BSE, or a SEBI or RBI order about it, in the 12 months before the run day (for example Kinara Capital's "Intimation of Breach of Covenant ... under Regulation 51", 358 days before its default). The agent quotes it (ADR 0001) under `issuer_filings`; the script (`scripts/analyze/issuer_filings.py`) accepts it only when all of these hold, and refuses it otherwise:

- Its page is on `nseindia.com`, `bseindia.com`, `sebi.gov.in` or `rbi.org.in` (or a subdomain). No other host.
- Its filing date is not after today and within the 12 months before the run day, the window News uses. An older filing is refused, with a message saying so.
- Its category is one of a closed list (covenant breach, change to debt terms, auditor event, insolvency proceeding, regulator action), and the quote holds a word of every group of that category's required words, each at the start of a word. The category is checked by words, never inferred from meaning.
- It holds no "delay" or "default": a payment delay or default belongs to the Default history, which already scores it, so it is never counted twice.
- It passes the guards of the stated warnings (ADR 0003): plain one-line text of at most 300 characters, no condition or rating-sensitivity word, no negation, no advice.

An empty list means searched and none found, and needs the page checked (`issuer_filings_checked`); no key means Not checked. The report shows each filing in section 5 with its date, link and fetch date under one fixed line ("shown as filed, not judged"). The Risk score adds 6 points per distinct category, at most 18 (`RUBRIC` in `analyze/risk.py`). A category also counted as a stated warning (only a covenant breach can be both) counts once, under the stated warnings, and the filings reason says so. Data coverage and the Insufficient data rules do not change.

## Considered Options

- **Read the meaning of the announcements (a free-text classifier or the agent's judgement):** catches more, but the category would be the skill's judgement, against rules.md rules 2 and 3. Rejected.
- **Take payment delays here too:** they would score twice, here and in the Default history. Rejected: they go in the Default history.

## Consequences

The required words are a floor, not proof. A subject line can hold them and not be about the Issuer's own debt (an order about another entity, a routine "revision of terms" of an employee scheme that also names a debenture), and a real filing can miss them (a covenant breach filed as "Disclosure under Regulation 51"). SKILL.md tells the agent to quote only filings about the Issuer itself, verbatim, never summarised. The fail-closed guards also refuse some real filings (a subject line holding "no", "any" or "default"); the agent then picks another sentence of the filing, gives the event in the Default history, or gives none.
