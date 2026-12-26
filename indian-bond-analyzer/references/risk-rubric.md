# Risk rubric

**First guess, finalised after the first eval run (ticket 18).** The weights live in `RUBRIC` in `scripts/analyze/risk.py`, so an eval can change them without changing the code.

The Risk score is **concern points**: higher means more concern, from 0 to 100. The Issuer drives it; Bond details adjust it. Every point appears in the breakdown with a plain reason, and the breakdown always adds up to the score. The report gives no buy, sell or hold advice.

## Issuer factors (always listed in this order)

| Factor | Points |
|---|---|
| Rating level: the lowest readable long-term Rating of any agency | AAA 0; AA+ to AA- 5; A+ to A- 12; BBB+ to BBB- 22; BB band 35; B band 45; CCC+ down to C 55; D 70 |
| Outlook or watch: each agency whose current long-term Rating is readable and states a negative outlook or negative watch (an agency's outlook and watch count once) | 8 per agency, at most 24 (three agencies) |
| Warnings stated by the agencies: each distinct category (covenant breach, refinancing risk, liquidity stress, asset quality stress, capital weakness) that any agency states in the rationale of its current Rating; two agencies stating the same category count once | 6 per category, at most 18 |
| Default history: at least one default, payment-delay or default-grade Rating record found | 30, once |
| Exchange and regulator filings: each distinct category (covenant breach, change to debt terms, auditor event, insolvency proceeding, regulator action) of the Issuer's NSE or BSE filings and SEBI or RBI orders of the last 12 months; two filings of the same category count once, and a category also counted under the warnings stated by the agencies (only a covenant breach can be both) counts once, there | 6 per category, at most 18 |
| Group companies: each distinct kind of group signal the script works out from the group companies listed with a quoted relation (a default or payment delay in the group: a Rating of CCC+ down to C, or D, or a stated payment delay; a downgrade in the group: a cut of two or more notches by one agency on one instrument, also from the earlier Rating the same page states when that one is dated within the 12 months, or a stated rating cut; a negative outlook or watch on a group company's newest Rating; stress stated in the group: refinancing risk, liquidity stress, a covenant breach or an insolvency proceeding); two companies with the same kind count once | 12 for a default or payment delay in the group, 6 for each other kind, at most 18 |
| News signals: each distinct signal (payment trouble, legal or lender action, funding stress, management or auditor exit, regulator action, rating cut by an agency outside the six) a News headline carries; two headlines of the same signal count once, and a signal whose event another factor already counts (a regulator action or insolvency proceeding filed on an exchange or by a regulator, a payment trouble when the default history has points) counts once, there | 4 per signal, at most 12 |
| Trust signals: each signal that fired | 6 each, at most 24 |
| Issue purpose: each check flagged | 4 each, at most 12 |

A short-term Rating, or a Rating text that cannot be read, is not read and never guessed. A plain D counts as D. "Not checked" and "Not found" give 0 points and are worded differently. A check that "cannot verify" is neither a pass nor a fail: 0 points, and the reason says how many could not be verified.

## Bond adjustments

| Factor | Points |
|---|---|
| Security: stated unsecured | 5 |
| Listing: stated unlisted | 3 |

A fact that is not stated gives 0 points.

The earlier Bonds of the Issuer (`earlier_bonds`) give no points and do not count for Data coverage; a late or missed payment on one counts only as a row of the Default history, once. Financials, News items without a signal and payment status give no points: the report does not judge financial levels or news, and payment status is free text. They count only for Data coverage.

A plain D Rating also creates a default-grade row in the default history, so an Issuer with a D gets 70 for the Rating and 30 for the default history. This is intended: the total is capped at 100 and the band is High either way.

A negative outlook or watch is scored only when the stated wording is negative now (for example "Negative", "Outlook revised to Negative", "Outlook changed from Stable to Negative", "Outlook: Negative", "Negative (from Stable)", "Watch Negative", "Rating Watch with Negative Implications", and India Ratings' "RWN", Rating Watch Negative, as a whole word; "RWP" and "RWE" are not negative). A negative that is past, denied or ended gives 0 points: a word such as from, earlier, previously, formerly, was, removed, withdrawn, no or not just before it ("Stable from Negative", "Was on watch negative", "Not Negative"; "from" does not cancel a move "to Negative"), or removed or withdrawn just after it ("Watch negative removed", "Removed from RWN"). When unsure, 0.

A stated warning counts only when the script accepts its quote (`scripts/analyze/stated_warnings.py`, ADR 0003): it comes from the rationale of the agency's current Rating (its `rationale_url`, or the page its Rating was read on), it holds the required words of its category, and it holds no condition or rating-sensitivity word as a whole word (if, could, would, may except as the month before a year, might, should, unless, any, sensitivity, sensitivities, upward or downward factor), and no negation as a whole word (no, not, nil, without, never, none, absence, nobody, cannot, neither, nor, zero, a contraction such as "didn't", free of). Only an agency whose current long-term Rating is readable adds points (as for the outlook); an item of any other agency (short-term only, withdrawn, unreadable) is still shown in the report, but the factor does not count it and its reason says how many warnings are not counted. "Not found" (every current rationale read, none stated) and "Not checked" give 0 points. The warnings do not count for Data coverage and do not change the Insufficient data rules.

A filing counts only when the script accepts it (`scripts/analyze/issuer_filings.py`, ADR 0004): its page is on `nseindia.com`, `bseindia.com`, `sebi.gov.in` or `rbi.org.in`, its date is within the 12 months before the run day and not after today, its quote holds the required words of its category, holds no "delay" or "default" (a payment delay or default is the default history's, so it is not counted twice), and passes the same condition, negation and plain-text guards as a stated warning. The reason names each category counted with its filing dates; when a category is also counted under the warnings stated by the agencies, the filings line gives it no points and its reason says it is counted once, there. "Not found" (searched, none found, with the page checked) and "Not checked" give 0 points. The filings do not count for Data coverage and do not change the Insufficient data rules.

A news signal counts only when the script accepts it (`scripts/analyze/news.py`, ADR 0006): the item is a credible News item of the last 12 months that is shown (at most 10), and its exact headline holds the required words of its signal (each at the start of a word), names the Issuer (its name without the legal ending, or a short name the agent showed is the Issuer, under `news_names`), and holds no word of wrongdoing, forecast, condition, negation, question mark or reversal. A rating cut counts only when the headline names an agency outside the six and none of the six. The signal is counted from the words of the headline, never a judgement of the news. The reason names each signal counted with its outlets and dates, and every headline with a signal is in the evidence. A regulator action also filed (an Issuer filing of the regulator action category) and a legal or lender action with an insolvency proceeding filed count once, under the filings; a payment trouble counts nothing when the default history already has points; the reason says so. "Not checked", "not found" and News with no signal give 0 points. News stays one of the six Data coverage sections, as before.

A group signal counts only when the script accepts the group company (`scripts/analyze/group.py`, ADR 0007): its relation to the Issuer is stated in a quote on a rating agency, NSE, BSE, SEBI or RBI page that names both and joins them with a relation word in one clause, in the direction its label says, or it is on a rating agency's own list of the companies it consolidates or combines that names the Issuer, is on the Issuer's own rating page or names a parent already shown (`scripts/analyze/group_lists.py`; never inferred from a shared name; one hop through a listed parent at most), it is not the Issuer itself (nor one of its short names or stated abbreviations), and each Rating or warning is dated within the 12 months to the run day (an agency's newest Rating from before them is shown, marked, but counts for nothing; the earlier Rating a page states may be older, but a cut from it counts only when it too is dated within them; a month of a list of outstanding ratings is never ordered against a day in it). The evidence is about other companies: a group Rating never enters the Rating or outlook lines, and the reason names the company, its relation, the signal, the date and the site. A group warning that names the Issuer is counted here, labelled as about the Issuer, not as a stated warning (a stated warning needs the Issuer's own current rationale), unless the Stated warnings or the Issuer filings already count the same category: then it is counted once, there, and the reason says so. A payment delay or rating cut that names the Issuer is refused here (it belongs in the Default history or the Ratings). Group news is not counted (a known limit).

Every line with points lists its evidence links (except the cap line).

If the total is over 100, a final `cap` line brings it to exactly 100.

## Risk band

Under 20 Low; 20 to 39 Moderate; 40 to 59 Elevated; 60 or more High.

## Data coverage

Six sections, each usable or not:

- Bond facts: at least half of the 9 facts are stated.
- Ratings: at least one agency states a Rating.
- Defaults and servicing: the default history or the payment status is found or not found (checked).
- Financials: applies to the Issuer, and at least one figure is found or not found.
- Issue purpose: applies, and the stated purpose is found or not found, or a check is judged (flagged or not flagged).
- News: items found, or not found with the source that was checked.

## Insufficient data

The band is **Insufficient data**, with no score and no breakdown, when no readable long-term Rating is stated, or fewer than 3 of the 6 sections are usable. A reason says which.

## Government bond

The band is **Not applicable**, with no score: credit analysis does not apply to a Government bond. Data coverage is still shown.
