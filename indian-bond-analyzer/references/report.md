# What the report holds

`python3 scripts/run.py` writes the report, and `python3 scripts/report.py BUNDLE.json` can write it again from a saved bundle. It is made by script, never by hand, and is plain English for a Reader who may know nothing about bonds. The agent never edits a number in it.

The file is `<ISIN>_<YYYY-MM-DD>.md` (the run day, UTC; the same day the header shows as "Data as of", or as "Checked on" for a run about an earlier evidence day), in `--report-dir` (default: `reports` under the current directory).

## Layout

Header: title, ISIN, Issuer name and Issuer type (each with its source), "Data as of" (the run day, UTC; a run of the eval harness about an earlier evidence day says "Data as of: <evidence day>. Checked on <run day> (UTC), using only evidence dated up to <evidence day>; each fetched date is the day the page was read.", and every age and window then counts to the evidence day), "Data coverage: X of Y sections usable" with a reason for each section, every warning (a Name mismatch, a Rating that is older than 12 months, undated or dated after today, Financials or issue purpose figures older than 12 months, Ratings not compared, differing reasons), a line saying it is not advice, and how to read "Agent-found", "Not found" and "Not checked".

"How to read a Rating" (`report.RATING_GRADE_BLOCK`), right after the header and before Part 1 (so before section 1; it is not part of the chat summary, which keeps its 5 to 10 lines): the fixed long-term scale in a table (Rating, What it means, Grade) from AAA to D, with BBB- named as the lowest investment grade, one line on plus and minus and on the agency name in front of a Rating (CRISIL AAA, [ICRA]AA, CARE A, IND BB), and a fixed note that the grade is not advice and not a guarantee. The text holds no digit. Under the table, one fact line built by script from the lowest readable current long-term Rating, the same one the risk factor "Rating" uses (`analyze.risk.lowest_long_term`): "This Bond's lowest long-term Rating is <symbol> by <agency>: investment grade." (or "below investment grade", or "default grade"), with its source link and fetch date; or "No readable long-term Rating was found, so the grade is not stated." Then a fixed paragraph, "An investment grade Rating is not a guarantee." (`report.NOT_A_GUARANTEE`), with four past cases, each a Rating held before trouble, its date and what happened, with its source links and fetch date: IL&FS Financial Services (IND AA, delays redeeming commercial paper), Reliance Infrastructure (CRISIL BBB+, an unpaid non-convertible debenture), Kinara Capital ([ICRA]BBB-, then cut to IND C citing delays) and Yes Bank (IND A-, additional tier one bonds written down; never called a default, because the agency treated the write-down under the bond terms as not a default). Dates are written as digits (for example 24 August 2018); the eval grader `no_invented_numbers` skips a report line only when it is byte-identical to a line of this constant, so a changed digit is still flagged. Neutral facts only, no blame. Last, the fixed note that the grade is not advice and not a guarantee. A Government bond has no block (credit analysis does not apply).

Part 1, the Issuer:

1. Ratings, agency by agency, exactly as published: symbol, outlook, watch, date, instrument, rationale link, strengths, weaknesses and key figures when stated. A Rating whose age is a concern on the run day has an "Age:" line: old (more than a year before Data as of), no date, or dated after Data as of.
2. Rating history, per agency, oldest first, with the published action word and the change from the earlier action.
3. Rating comparison and Trust signals: the Notch gap and the Date gap for each pair on the same instrument, reasons that conflict, then each Trust signal. A fired one shows what happened, the evidence links with their quotes, and one neutral "why it matters" line. Then "Warnings stated by the agencies": one fixed line saying these are an agency's own words from the rationale of its current Rating, shown as stated and not judged (`report.STATED_WARNINGS_NOTE`), then each warning with its category in plain words, the agency, the exact quote in double quotes, labelled Agent-found, its link and fetch date; "Not found" with the rationales checked; or "Not checked". When a warning is stated, the checklist has an item to check it (See section 3).
4. Financials, the ratio set for the Issuer type, each figure with a one-line plain explanation, its period, source and fetch date.
5. Default and servicing history: Default history rows and Payment-status disclosures. Then "Exchange and regulator filings": one fixed line saying these are the Issuer's NSE or BSE filings and SEBI or RBI orders of the last twelve months, quoted exactly and shown as filed, not judged (`report.ISSUER_FILINGS_NOTE`), then each filing with its category in plain words and a one-line meaning, its filing date, the exact quote in double quotes, labelled Agent-found, its link and fetch date; "- Exchange and regulator filings: Not found. Checked: ..." with the page searched; or "- Exchange and regulator filings: Not checked (source unavailable)". When a filing is shown, the checklist has an item to check it (See section 5). Then "Group companies": one fixed line (`report.GROUP_NOTE`) saying these are other companies of the Issuer's group, each with a quote stating how it is related, that their Ratings and warnings are about those other companies, quoted from their own sources, and that the group evidence does not say this Issuer will or will not pay; then each company with its relation and the relation quote as the page states it, with the fetch date (and, when given, the page's words that name the company: "the company is named on the page as ..."), its Ratings and warnings (each Agent-found, with source and fetch date, "Counted as: <group signal>" where one applies, and "About the Issuer, stated in a group company's source" for a warning that names the Issuer). An empty list reads "Not found" with the page checked; no list reads Not checked.
6. News, grouped by type, each item with outlet, date, exact headline and link. An item with a news signal ends with "Counted as: <signal>" (for example "Counted as: Regulator action"), and the section then opens with one fixed line (`report.NEWS_SIGNALS_NOTE`): a signal is counted from the words of the headline, not a judgement of the news. Short names of the Issuer (`news_names`) are listed with their quote and link. The headline is never changed.

Part 2, the Bond:

7. Bond snapshot: coupon, maturity, security, listing, issue size and the Issuer facts.
8. Issue purpose check: the Stated purpose (each object as an exact quote with its share), earlier issues, and the five Purpose checks.

9. Risk summary: Risk band, Risk score and the full breakdown table, or "Insufficient data" (no score) or "Not applicable" (Government). Then "Before you buy, check these": a list built from the gaps in the data. Each item begins with "Check" and never says what to do with the Bond. Items come from the bundle's data, never from the wording of a warning: the Name mismatch item from `name_mismatch`, the Rating-date item from `rating_ages` (old, undated or dated after Data as of; it names the agency), the Financials-date item from the `age` of each found figure in `financials.metrics` (the same three cases) and the issue purpose figures item from `issue_purpose.old_data`. The Bond facts items name every Bond fact that could not be read or was not found, the issuer business and issuer ownership included for a company Issuer (never for a Government bond, where they are not asked for). When a News headline carries a news signal, an item asks to check those headlines at their sources, naming the signals (See section 6). The News item says Not checked when News was not searched, and, when the agent gave items but none was from a Credible outlet within the last year, that the items found were not from a Credible outlet or were older than a year. The section ends with a reminder to run the check again on the Bond about every three months, because Ratings, financials and news change (`report.RECHECK`; the chat summary holds it too).
10. Sources and disclaimer: every source used with its fetch date; every Bond fact, Rating, Warnings stated by the agencies, figure, default group, Exchange and regulator filings, Group companies, Stated purpose or News that could not be read (for a Government bond only the Bond facts and News; earlier issues that could not be read are shown in section 8, not in this list); and the disclaimer.

## Status wording

| Status in the bundle | What the report says |
|---|---|
| ok (read by script) | The value, its source link and fetch date. |
| agent_found | The value labelled "Agent-found", the exact quote, the source link and fetch date. |
| not_found | "Not found", with the page that was checked: the source was read and holds nothing. |
| not_checked or error | "Not checked (source unavailable)". Nothing is guessed. A field the agent left out of a page it did read (an outlook, for example) reads "Not stated". |

A Purpose check is "Flagged" (with evidence), "Not flagged", "Cannot verify" (with what is missing) or "Not applicable". A Trust signal that did not fire reads "Not seen in the data checked"; one that could not be tested reads "Cannot check" with the reason.

## Rules the script keeps

- Only values with status ok or agent_found are stated. The tests check that every line of the report that holds a digit has a link and "fetched YYYY-MM-DD". The exceptions are exactly these, and none states a sourced value:
  - the header lines that start `- ISIN:`, `- Data as of:`, `- Data coverage:` (with its indented coverage lines) and `- Warning:` (a warning repeats what the sections show with its source);
  - the fixed explanations that start `What it means:` or `Why it matters:`;
  - in section 9: the `Risk score:` line, plain paragraphs, and a table row whose evidence is `none`. Such a row holds digits only in its points cell, in a count of checks or signals the scorer made ("3 could not be verified"), and in "capped at 100";
  - a check item, which holds no digit except in its closing "See section N" pointer;
  - the title and heading lines.
  They also check that each stated value's line carries that value's own source and date.
- Lines that are worked out (the Notch gap, the Date gap, a change between Rating actions) say so and carry the dates of the Ratings they come from.
- Text from the bundle is made safe before it is printed: white space is folded to one line and Markdown and HTML characters are neutralised, so a value cannot add a heading, a table row, a link or HTML.
- Raw ids and status words (`rating_gap`, `not_checked`) are shown as plain words.
- A Rating is shown as published. The report shows the Notch gap, never a scale number.
- A Government bond gets the Bond snapshot and a note that credit analysis does not apply; the Issuer sections say so instead of showing empty tables.
- The text is checked for buy, sell or hold advice before it is returned. If it finds any, no report is written (the third-party text it repeats was already screened when the facts file was read).
- A quote has its runs of white space folded to one space so it stays on one line.
- Warnings are printed as they are, in the header (and the first ones in the chat summary). Nothing reads meaning out of their words; the tests check that rewording every warning changes no other line.

## The chat summary

About six plain lines: Issuer, ISIN, Risk band with the Risk score (or "Insufficient data" or "Not applicable"), Data coverage, how many Trust signals fired and Purpose checks were flagged, the first warnings, and the report path.
