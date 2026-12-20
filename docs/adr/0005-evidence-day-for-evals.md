# The eval harness judges a golden case as of its evidence day; fetch dates stay true

A golden case is a snapshot of the evidence the day before a default (`snapshot_date` in `case.json`). A run counts every age and window to its run day (rules.md rule 8, the 12-month windows of News and Issuer filings), so a 2024 covenant-breach filing before a 2025 default was refused as older than 12 months, and old Ratings were warned as old. The pages, though, were read today: their `fetched_at` is today and must never be faked.

So a run may have an evidence day (`run.main(..., as_of=)`, an internal argument used only by `evals/run_evals.py`, which passes each case's `snapshot_date`; there is no flag for the Reader). It is a separate day from the run day, kept in one place, `scripts/clock.py`:

- Every age and window counts to the evidence day: the Rating age, the News and Issuer filings windows, the age of financials and issue purpose figures, and the "not after" check of every stated date. For the evidence day there is no day of slack: a date after it is refused (or, for a Rating or a figure, warned) as "after Data as of (<day>)". The windows of ADR 0004 and rules.md rule 8 count to it in place of the run day.
- Every fetch date still counts to the real run day (`clock.last_fetch_day`), and `bundle.py` still checks fetch dates and `created_at` against the wall clock. The fetch cache keeps its own clock.
- The evidence day is passed around as `clock.EvidenceDay`, a date that also carries `checked_on` (the run day), so the analyzers keep their one `run_day` argument.
- An evidence day may not be after the run day (more than the one day India may be ahead is refused). One that is not before the run day is the run day itself: the run is a normal run.
- The bundle's `news` and `issuer_filings` keep `as_of` (the evidence day, the Data as of day) and gain `checked_on` (the run day) only for an evidence day. The report header says "Data as of: <evidence day>. Checked on <run day> (UTC), using only evidence dated up to <evidence day>; each fetched date is the day the page was read." The file is named by the run day, like `created_at`. A normal run is byte for byte unchanged.

## Considered Options

- **Pass a second date (`checked_on`) to every analyzer:** explicit, but changes about 30 signatures and their tests for a harness-only need. Rejected for now; the date subclass keeps the knowledge in `clock.py`.
- **A `--as-of` flag for the Reader:** a Reader could make a report about a past day and mistake it for today's. Rejected: no Reader need, and rule 8 is about current data.
- **Fake the fetch dates to the snapshot day:** against rules.md rule 3. Rejected.

## Consequences

The eval can now hold filings and news from the year before an old default. A golden case whose `snapshot_date` is the day it was made runs as a normal run on that day; on a later day it is judged as of that day. A copy of an `EvidenceDay` keeps `checked_on`, but date arithmetic (`replace`, `+ timedelta`) gives a day whose `checked_on` is None, judged as a plain run day: code that needs the fetch day must call `clock.last_fetch_day` on the day it was given.

Update 2026-12-19 (review): adding to, subtracting from or replacing a part of an evidence day now gives a plain date, so a derived day can never pass for a plain run day with `checked_on` lost.
