# Evals

Offline checks of the skill on golden cases, plus a weekly check that the live sources still look the way the parsers expect. Plain Python 3.12+ standard library; the tests use a fake transport and no network. Nothing here calls a paid API: the "judge" is the coding agent grading by `judge-rubric.md`.

## Files

| File | What it is |
|---|---|
| `cases/<case_id>/` | One golden case (below). |
| `run_evals.py` | Runs every case, grades it, applies the pass bar, saves scores. |
| `graders.py` | The script graders. |
| `passbar.py` | The pass bar and its thresholds (one dict, `THRESHOLDS`). |
| `judge-rubric.md`, `judge.py` | Rubric and helper for the agent or hand grades. |
| `live_check.py`, `live_pages.json` | The weekly live-source check. |
| `results/` | Local run output (see below). |

## A case

`cases/<case_id>/case.json`:

```json
{
  "id": "<case_id>",
  "isin": "INE...",
  "issuer": "Issuer name as the Reader would give it",
  "group": "defaulted | safe | borderline",
  "default_date": "YYYY-MM-DD, or null unless the group is defaulted",
  "snapshot_date": "YYYY-MM-DD (before default_date for a defaulted case)",
  "expected": {
    "min_band": "Low | Moderate | Elevated | High (optional)",
    "max_band": "Low | Moderate | Elevated | High (optional)",
    "signals_any": ["Trust signal ids, at least one must fire (optional)"],
    "note": "why this is expected (optional)"
  },
  "why_chosen": "why this bond is in the set",
  "sources": ["https://... pages that prove the group, such as the default news"]
}
```

`id` must equal the folder name. The Risk bands run Low, Moderate, Elevated, High. "Insufficient data" fails `min_band` and passes `max_band`. Trust signal ids are the keys of `scripts/analyze/signals.py` `TITLES`. A defaulted case must give a non-empty `signals_any` (at most 4 ids; a longer list makes a case too easy to flag, so list only the signals the case's own evidence supports): the Trust signals expected to fire before the default. A case that does not load is refused with the reason, and nothing is run.

`cases/<case_id>/facts.json` is the normal facts file for `run.py --found` (see `references/facts-file.md`).

`cases/<case_id>/pages/` is optional: saved raw pages of script sources (Acuite, Infomerics) with `pages/index.json` mapping each URL to a file name inside `pages/`. The run is served those pages by an offline fetcher, so `rating_pages` in the facts file may name them. Any page that is not saved is Not checked.

Pre-default snapshot: `snapshot_date` is the evidence day of the case's run. `run_evals.py` passes it to `run.main` as `as_of` (an internal argument for the harness, not a flag for the Reader). Every age and window counts to it: the Rating age (rules.md rule 8), the 12-month windows of News and Issuer filings, the age of the financials, and the "not after" check of every stated date (a date after `snapshot_date` is refused, or for a Rating or a figure warned, as "after Data as of"). Every fetch date still counts to the real run day: the pages were read today, so `fetched_at` stays the true day and is never faked; the offline fetcher's clock is the real now. The report says "Data as of: <snapshot_date>. Checked on <run day> (UTC), ..." and the bundle's `news` and `issuer_filings` hold `as_of` (the snapshot date) and `checked_on` (the run day). A safe or borderline case has `snapshot_date` = the day it was made, so a run on that day is the same as a normal run (no `checked_on`); a run on a later day judges it as of that day. A `snapshot_date` after the run day (more than the one day India may be ahead) is refused and the case is not run. A case is a pre-default snapshot because its facts file and saved pages hold only sources dated on or before `snapshot_date`. The grader `pre_default` checks every `rating_date`, `period_end`, `issue_date`, `event_date`, `due_date` and news `date` in the facts file, and the Rating dates read from saved pages, against `snapshot_date`. `fetched_at` is the real fetch day and is not checked.

## Run

From `indian-bond-analyzer/`:

```
python evals/run_evals.py [--cases DIR] [--results DIR] [--only ID ...]
```

Writes `results/<run_id>/<case_id>/` (bundle, report, `run.log`) for each case, `results/<run_id>/scores.json`, and one line per run in `results/history.csv`: `run_id` (UTC time), `date`, `cases`, `defaulted_flagged_pct`, `safe_high_count`, `unsourced_numbers`, `judge_avg` (blank until judged), `pass`, `partial`. It prints the comparison with the line before and says `DROPPED` for any score that got worse. Exit 0 when the pass bar is met, 1 when not, 2 for a usage error or a bad case. A run with `--only` is a partial run: it is marked `partial` in `history.csv` and `scores.json`, is not compared, and later runs are compared only with the last full run. Its pass or fail says nothing about the whole set.

Results folders are local files. They are not part of the skill.

### Script graders (per case)

1. `flags_present`: the Risk band bounds and `signals_any` the case expects.
2. `source_on_numbers`: every report line with a number has a source link and a fetch date, with the same fixed exceptions as `tests/test_report.py` and `references/report.md`. The count of failing lines, across all cases, is `unsourced_numbers`.
3. `not_found_shown`: every part that is Not found or Not checked reads that way, never as a value.
4. `no_invented_numbers`: every number in a report line comes from the part of the bundle that line shows: the bundle keys of its report section and, when the line shows source addresses, the entries with those addresses (plus worked-out entries such as a Notch gap). Dates must be dates of the bundle. Section 10 allows no numbers beyond addresses and dates, except in the group companies' and earlier Bonds' quotes it holds (the words behind section 5), which come from the entry with that line's address; identifiers (an ISIN, a CIN) are not read as numbers. Limit: entries that share one address (the Bond facts) share their numbers.
5. `no_advice`: the advice screen of `scripts/check_wording.py` over the whole report, plus an eval-only extra screen in `graders.py` (recommend, good investment, stay away, advisable to invest, sure shot, fraud, lied, lying, bribe, scam), applied outside exact quotes in double quotes. See Known gaps below.
6. `pre_default`: see above. Dates inside exact quotes count too (the Bond's own `maturity` is exempt), and a date with a time is checked by its date part.

A built-in preflight case runs `run.py` as if on Python 3.11 and checks exit code 3 and that no bundle, report or folder was made.

### Pass bar (first guess; revisit after the first run)

In `passbar.py`: at least 60 percent of defaulted cases (first guess 70, set to 60 by the user on 2026-12-20) show Elevated or High, or a Trust signal fired that the case lists in its own `signals_any` (`relevant_signals` is an optional global filter on those, all eight by default); no safe case shows High; no unsourced number; every grader passes for every case (except `flags_present`, whose per-case miss is what the defaulted share measures); the preflight case passes.

## Judging without an API

1. `python evals/judge.py template <run_id>` writes `judge.json` in each case folder.
2. Claude Code reads each report and fills the file by `judge-rubric.md`.
3. `python evals/judge.py score <run_id>` checks the files, computes `judge_avg`, and updates `scores.json` and the history line.

For the first 3 or 4 reports a person grades the same way: `python evals/judge.py template <run_id> --hand`, then fills `judge-hand.json` (grader `hand`). `score` prints the agreement (mean absolute difference) for cases that have both.

## Weekly live-source check

`live_check.py` fetches one known public page per script source (Acuite, Infomerics, SEBI, Wayback; CDSL is left out because of its reCAPTCHA) with the skill's own Fetcher (honest User-Agent, robots.txt, delays), reads the Acuite and Infomerics pages with the existing parsers, and prints `ok`, `changed` or `not_checked` for each. It exits 1 when any source is `changed`, 3 when no source could be checked at all (nothing was learned) and 2 when `live_pages.json` is unusable. It makes real requests, so run it by hand, about once a week:

```
python evals/live_check.py
```

`.github/workflows/live-check.yml` runs it every Monday on GitHub (and on demand). Pages are listed in `live_pages.json`.

## Known gaps of the main wording screen (for the user to decide)

`scripts/analyze/screen.py` (used by `report.py` and `check_wording.py`) does not catch these phrases, found by the independent review: "We recommend holding.", "A good investment", "Investors should stay away", "not advisable to invest", "it is a sure shot", "fraud was committed by the issuer", "The issuer lied". The eval harness covers them with its own extra screen and leaves `screen.py` unchanged. Whether to extend the main screen is open. The extra screen is a short list and still misses, for example, "should not invest", "dishonest" and "cheated". A quoted span is exempt from it only when its words are in the bundle (an exact quote of a source); a quoted span the bundle does not hold is screened. The extra screen can also flag agency text outside quotes that holds words such as "recommend"; the grader then reports the line.

## Tests

`tests/test_evals_*.py` use small synthetic cases in temporary folders. The real golden cases are added to `cases/` separately.
