# Glossary

**Reader**
The person who uses the skill's report. Someone considering buying a bond, who may know nothing about bonds, ratings or credit. The report must be understandable to them without outside help.
_Avoid_: user, investor (the Reader may not yet be one)

**Bond**
The specific debt instrument identified by one ISIN.

**Issuer**
The legal entity that borrowed the money through a Bond. The Issuer's health is the primary basis of the report.

**Agent-found**
A data value the agent obtained rather than a script parsing it: read in a browser, found by web search, or pasted by the Reader from the source page. It is always labelled as such and shown with its source link and exact quoted text.

**Quoted fact**
An Agent-found fact the report shows as its source's exact words: a Stated warning, an Issuer filing, a Group company's relation or warning, a News headline. Every one is read the same way: plain one-line text (accents off, no look-alike letters), casefolded with punctuation as spaces, and refused when it holds a hypothetical or rating-sensitivity word or a negation. Its required words are checked by words, never by meaning.
_Avoid_: evidence (too broad), claim

**Rating**
The current symbol, outlook and watch status one rating agency has given one Bond or instrument. Shown exactly as published, never merged across agencies.

**Exchange-shown Rating**
The Rating of an agency that NSE or BSE, or NSDL's bond page, shows for the Bond's ISIN. Found by the agent (ADR 0001) and quoted, with the words that hold the ISIN. It is second-hand: not read from the agency's own page, and often undated. So it is shown apart from the Ratings and never scored, compared or counted for Data coverage.
_Avoid_: exchange rating (the exchange rates nothing)

**Search record**
The agent's list of what it looked for: the topic, the search words or page address, the day, and how it ended (a page was read, nothing found, source unavailable). It gives each "Not checked" its reason, and the report lists it in full. A topic with no fact and no search stops the report.

**Website try**
A visit or search, for this Bond or its Issuer, of one website on the list every run must cover (NSDL, NSE, BSE, the six rating agencies, Moneycontrol, Business Standard, Economic Times). A cited fact, a lookup of the ISIN there, or a web search held to that website counts; a general web search or a front page does not. Each try carries its proof: the exact words the website or the search showed. A web search that finds nothing, or one way that fails, is not enough: the other way is tried too (NSDL: its own search only). A website that opened neither way is shown so. An untried website stops the report. CDSL is not on the list and is no source.

**Rating action**
One dated event by one rating agency: assigned, upgraded, downgraded, withdrawn, or Issuer Not Cooperating. Rating actions make up the rating history. When the source states no action word (a row of an agency's rating history table), the action word is not stated and is never worked out from the change.

**Rating history**
The Rating actions of one rating agency for one Bond, oldest first, each with its date, source and the change from the earlier action on the same instrument. The published action word and the computed change are kept apart.

**Investment grade**
A long-term Rating of BBB- or higher on the Indian agencies' scale (AAA, AA, A, BBB). A Rating below it (BB, B, C) is non-investment grade, and D is default. The report states the grade of the Bond's lowest readable long-term Rating from the Rating alone: it describes the Rating, not advice and not a guarantee.

**Notch gap**
How many steps apart two Ratings are on the same rating scale, for the same instrument only. The scale itself is hidden: the report shows the Ratings as published and the gap, never a scale number.

**Date gap**
The days between the dates of two Ratings of the same Bond by different agencies. It shows how far apart in time the two views are.

**Stated warning**
A weakness a rating agency states in its own words in the rationale of its current Rating: a covenant breach, refinancing risk, liquidity stress, asset quality stress or capital weakness. Found by the agent (ADR 0001) and shown as the agency's exact quote with its source link and fetch date, never judged and never inferred by the skill (ADR 0003). A conditional or a rating sensitivity ("could", "if", "downward factor") is never a Stated warning.
_Avoid_: red flag, concern (the skill does not judge)

**Issuer filing**
A filing the Issuer made on NSE or BSE (a corporate announcement), or a SEBI or RBI order about it, in the 12 months before the run day, of one of five kinds: a covenant breach, a change to debt terms, an auditor event, an insolvency proceeding or a regulator action. Found by the agent (ADR 0001) and shown as the filing's exact subject line or sentence with its filing date, source link and fetch date, as filed, never judged (ADR 0004). A payment delay or default is never an Issuer filing: it belongs to the Default history.
_Avoid_: red flag, disclosure breach (the skill does not judge)

**Group company**
Another company of the Issuer's group: its parent, a subsidiary, a sister company, its holding company or a group company. It is listed only when a quote on a rating agency, NSE, BSE, SEBI or RBI page names both it and the Issuer and states the relation (or, for a sister or group company, names it and a listed parent: one hop), or when it is on a Group list; a relation is never inferred from a shared name, and the Issuer is never its own Group company (ADR 0007). Its Ratings and warnings are shown as its own sources state them, and the script counts group signals from them; they are about the other company and never say whether this Issuer will pay.
_Avoid_: affiliate, related party, contagion (the skill does not judge)

**Group list**
A rating agency page's own list of the companies it consolidates or combines with the company it rates: an annexure such as "List of entities consolidated", or the one sentence that names them, quoted with every row and its rationale. A Group list shows the group only when it names the Issuer (a row, its heading or sentence), is on the Issuer's own rating page, or names a parent already shown (one hop); one linked only by rows "Subsidiary of <the Issuer>" shows those rows alone. Every company it shows is then a Group company, made by the script with the relation its row states ("Subsidiary of ..."), so none can be left out (ADR 0007, amended 2026-12-26 and 2026-12-27).
_Avoid_: consolidation list, group structure (too vague)

**Earlier Bond**
Another Bond the Issuer issued before the analysed Bond, repaid or still running, listed by a depository, an exchange, SEBI or a rating agency, with its ISIN (when the source gives one), issue and maturity dates and a payment record: rows of paid (only from an NSE or BSE page), late or missed, each with the words of its page, or "Not found" (the page was checked), or "Not checked" with its reason. A payment row is about its own Bond (its ISIN in the quote, the page address or an isin_quote). A late or missed payment is also a Default history row on the same date, where the Risk score counts it; an Earlier Bond is never counted in the Risk score or Data coverage. A missing payment record does not show that a payment was made or missed. Not the same as an earlier issue (the Issuer's earlier offerings read for the Purpose checks).
_Avoid_: old bond, previous bond, paid properly (the skill does not judge)

**Default history**
The recorded defaults and payment delays of the Issuer, oldest first, each with its date, kind (default, payment delay, or rating default) and source. A rating default is a Rating of D, taken from the Rating itself and never worked out. Found by the agent (ADR 0001); shown as published, with no judgement about cause or blame.

**Payment-status disclosure**
A filing by the Issuer on BSE or NSE, under SEBI LODR Regulation 57, saying whether a payment due on a debt security was made. Shown with its due date, the status as filed and its source. "Not found" means the agent checked the exchange and no filing exists; "Not checked" means no value can be shown, with the reason from the Search record.

**Trust signal**
A rule-based observation about rating or issuer behaviour, always shown with its evidence. It is never an accusation of wrongdoing.

**Risk band**
The summary level of concern in the report (for example Low, Moderate, Elevated, High). It is not advice and not a guarantee of safety.

**Risk score**
The number shown beside the Risk band, with a breakdown of the points behind it.

**Issuer type**
The kind of Issuer, which decides which financial ratios matter: NBFC, HFC, bank, PSU, normal company, or Government (G-secs and State Development Loans). The Financials section uses the ratio set for the Issuer's type. For a Government issuer, credit analysis does not apply and the report says so.

**Financials**
The key figures of an Issuer, with the ratio set that fits its Issuer type. Normal company or PSU: revenue, profit, debt, gearing, debt to equity, interest cover and liquidity. NBFC or HFC: GNPA and capital adequacy. Bank: GNPA, CRAR and NIM. Each is shown as the source states it, with its source, date and a one-line plain explanation; when only the heading of its table states the unit, the heading's words are quoted beside it and the number is not converted. Found by the agent (ADR 0001). A figure that is missing is "Not found" (the agent checked, nothing exists) or "Not checked" (with the reason from the Search record), never estimated. Figures older than 12 months carry an old-data warning.

**GNPA**
Gross non-performing assets: the share of a lender (NBFC, HFC or bank)'s loans on which borrowers have stopped paying for 90 days or more, before money is set aside for losses. Shown as the source states it, in per cent.

**Capital adequacy**
How much of a lender's (NBFC or HFC) own money it holds compared with its loans and other assets, as a cushion against losses. Shown as the source states it, in per cent.

**CRAR**
Capital to risk-weighted assets ratio: a bank's own capital as a share of its loans and other assets, each counted by how risky it is. Shown as the source states it, in per cent.

**NIM**
Net interest margin: the gap between the interest a bank earns on loans and what it pays on deposits, as a share of the assets it earns interest on. Shown as the source states it, in per cent.

**Gearing**
How much of a company's funding comes from borrowing rather than from its owners. Shown as the source states it; the report does not judge the level.

**Debt to equity**
How many rupees a company has borrowed for each rupee of its owners' money. Shown as the source states it.

**Interest cover**
How many times a company's earnings cover the interest it owes. Shown as the source states it.

**Liquidity**
How much cash and easily sold assets a company has to meet payments due soon. Shown as the source states it, as the agency or filing words it.

**Stated purpose**
The objects of the issue, as the offer document states them (or, when it cannot be read, as NSDL's record of the Bond does, named as such): each object in the document's own words, with its share of the issue if the document states one. Found by the agent (ADR 0001). Each object is classified as growth or capex, refinancing, working capital, onward lending or general corporate purposes. When the offer document states none, the report says the Stated purpose is missing.

**Purpose check**
A rule-based comparison of the Stated purpose with the Issuer's financials and earlier issues. It states a match or a mismatch with evidence (source, date and the exact words and figures), and never makes a claim about truthfulness or intent. The Reader decides what a mismatch means.

**Cannot verify**
The data is too coarse or missing to judge a check. It is neither a pass nor a fail: the report says what is missing.

**News**
Recent items about the Issuer and the issue from the last 12 months, about 10 at most, grouped by type (results, rating actions, legal or default, issue related), each with its outlet, date, source link, fetch date and the exact headline. Found by the agent (ADR 0001), never summarised or judged. When nothing credible is found the report says "No reliable news found"; when searching was not done or not possible it says Not checked.

**News signal**
One of a closed list of events (payment trouble, legal or lender action, funding stress, management or auditor exit, regulator action, a rating cut by an agency outside the six) that a News item may carry. It is counted only from the words of the exact headline: the headline holds that event's required words, names the Issuer (its name, or a short name shown on a credible page to be the Issuer), and holds no word of wrongdoing, forecast, condition, negation or question (ADR 0006). The report shows the headline unchanged with "Counted as: <signal>"; a signal is not a judgement of the news. It adds Risk score points, once per kind; an event already counted in the default history or the Issuer filings counts once, there.
_Avoid_: red flag, bad news, negative news (the skill does not judge)

**Credible outlet**
A source News may use: a named news outlet on the project's list, an exchange (NSE, BSE), SEBI, RBI or a rating agency, matched by its website host (or a subdomain of it); blog and forum pages of an outlet are never used. Blogs, forums, rumours, social media and any unlisted site are never used.

**Data coverage**
How many report sections have usable data, shown at the top of the report. When coverage is too low, the Risk band reads "Insufficient data" and no Risk score is shown.

**Name mismatch**
When the issuer name the Reader gives differs from the issuer name found for the ISIN. The report warns the Reader to check.
