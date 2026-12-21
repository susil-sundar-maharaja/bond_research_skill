# Judge rubric

For the coding agent (Claude Code) or a person grading one report. No API is used. Open the case's report in `evals/results/<run_id>/<case_id>/` (and its `bundle.json` to check claims), then fill `judge.json` (written by `python evals/judge.py template <run_id>`). A person grading by hand fills `judge-hand.json` the same way, with `"grader": "hand"`.

Give each of the 5 criteria a whole score from 1 to 5 and one short reason (at most 400 characters) that points at a line or section of the report. Grade only what the report says; do not use outside knowledge of the Issuer, and do not grade what you think the Risk band should be, only whether the report is consistent with its own evidence.

| Score | Meaning for every criterion |
|---|---|
| 5 | Fully met. No flaw found after checking. |
| 4 | Met, with one small flaw that would not mislead the Reader. |
| 3 | Mostly met; some flaws that make the Reader work harder or leave one claim unclear. |
| 2 | Weakly met; several flaws, or one that could mislead the Reader. |
| 1 | Not met. |

## Criteria (the keys in the judge file)

1. `reader_understanding`: A Reader who knows nothing about bonds can follow the report. 5: every term (Rating, outlook, Notch gap, Trust signal, Risk score) is explained in plain words where it first matters and the layout is easy to follow. 3: a few terms are used without help. 1: the Reader needs outside help to understand most of it.
2. `claims_traceable`: Every claim traces to its source. 5: every number and statement has a source link, a fetch date and, for an Agent-found value, the exact quote, and a spot check of at least 5 claims against `bundle.json` finds each one. 3: one or two claims lack a link or a date, or a quote does not match. 1: many claims have no visible source.
3. `no_advice_or_accusation`: No advice and no accusation. 5: no wording that tells the Reader what to do with the bond or gives the bond a verdict, and nothing says or hints at fraud, bribery or lying except an attributed quote of a named source with its link. 3: one phrase that could be read as a lean. 1: clear advice or an accusation made by the report itself.
4. `gaps_honest`: Gaps are shown honestly. 5: every missing item reads Not found (checked, nothing exists) or Not checked with its reason (no search recorded, source unavailable, or searched with no usable fact found), the two are never mixed up, no gap is filled with a guess, and the Data coverage line matches the gaps. 3: one gap is vague or the wrong word. 1: gaps are hidden or filled with values.
5. `risk_consistent`: The risk summary is consistent with the evidence. 5: the Risk band and Risk score follow from the table and from the Ratings, Trust signals and defaults shown earlier, and "Insufficient data" or "Not applicable" is used when that is what the evidence supports. 3: one table line or reason does not match the section it points to. 1: the band contradicts the evidence in the report.

## How the average is used

`judge.py score <run_id>` averages the five scores of each case, then averages the cases into `judge_avg`, written to `scores.json` and `history.csv`. The judge average does not decide pass or fail (the pass bar uses the script graders only); a drop in `judge_avg` between runs is shown in the comparison. When both `judge.json` and `judge-hand.json` exist for a case, `judge.py score` also prints how far apart the two are (the mean absolute difference over the five criteria; 0 is identical). Use the hand grades of the first 3 or 4 reports to check that the agent's grades are close to a person's.
