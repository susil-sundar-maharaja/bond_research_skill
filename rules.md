# Rules

These rules override everything else in this repo. If a task conflicts with one, stop and ask.

## Product rules

1. **No advice.** Never write buy, sell or hold advice, or "safe to buy" language, in the report, SKILL.md, templates or tests. The report shows how safe the bond looks, with evidence.
2. **No accusations by inference.** The skill never concludes or implies fraud, bribery or lying from its own analysis (for example, a stated purpose that does not match the financials is shown as a mismatch with evidence, and the Reader decides). Only when SEBI, a rating agency, an exchange or a credible named outlet says it directly, the report may show their exact words as an attributed quote with a source link. State Trust signals as facts with evidence and one neutral "why it matters" line.
3. **No guessing.** Every number and claim has a source URL and fetch date. Missing data is "Not found" (checked, nothing exists) or "Not checked" with its reason (no search recorded, source unavailable, or searched with no usable fact found). Never invent or estimate a value.
4. **Allowed statuses.** The report may state only values with status `ok` or `agent_found`. `agent_found` is always labelled, with source and exact quote.
5. **Sources.** Scripts obey robots.txt and each site's terms. The agent reads only public pages and never bypasses CAPTCHAs, logins or blocks. See `docs/adr/0001-respect-robots-txt-no-bypass.md`.
6. **Preflight first.** Step 0 of every run checks Python 3.12 or newer, the required packages and a browser the agent can use, before any search. If something is missing, the agent shows one list, asks the Reader once, and sets it up. If the Reader says no or setup fails, stop, say what is missing, and produce no report. See `docs/adr/0002-python-scripts-required-no-limited-mode.md`.
7. **Government bonds** get a snapshot and a "credit analysis does not apply" note.
8. **Data freshness.** Show "Data as of" and warn on rating or financial data older than 12 months.
9. **News** comes only from credible named outlets, exchange filings and agency press releases. No blogs, forums, rumours or social media.
10. Use the exact terms in `GLOSSARY.md`.

## Engineering rules

1. **Test-first.** All code is written with the `tdd` skill: one failing test (RED), the minimum code to pass (GREEN), then refactor. No production code without a failing test first.
2. **Test behaviour, not internals.** Parsers and analyzers are tested against saved HTML and PDF fixtures. No live network calls in unit tests.
3. **Scripts do the work, the model only reasons.** Fetchers write raw pages to a cache; analyzers read only parsed JSON, never raw HTML.
4. **Deep modules.** Prefer small, stable interfaces that hide a lot. After a group of slices, ask the user to run `/improve-codebase-architecture` (it cannot be run by an agent).
5. **Review.** After each implementation slice, an independent review runs against `CODE_IMPROVEMENT_ADVISOR.md`. The agent that wrote the code does not review it.
6. **Small and minimal.** Plain Python 3.12+, minimal pinned dependencies, no agent-specific tools or MCP servers. One exception: Step 0 may set up one pinned MCP server that gives the agent a browser, when it has none (ADR 0002). Nothing else in the skill may depend on it. Runs fine on an 8 GB laptop.

## Workflow rules

1. **Approval first.** Ask before: adding a dependency, calling a paid API, adding infrastructure, changing the architecture or an ADR, starting a new phase, publishing anything, or fetching live pages (Phase 0).
2. **One step at a time.** Do only what the user has asked for. Do not start the next phase on your own.
3. **Workspace boundary.** Work only inside this project folder. Never write to real databases or accounts.
4. **Keep records current.** When a term is resolved, update `GLOSSARY.md`. When a hard-to-reverse, surprising decision is made, offer an ADR. Update `memory.md` at the end of each step.
5. **Tickets** live as local markdown under `.scratch/`; see `docs/agents/issue-tracker.md`.
6. **Do not commit** anything until the user asks. Never include secrets.
