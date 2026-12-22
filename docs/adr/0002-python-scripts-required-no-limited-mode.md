# Python scripts and a browser are required; if the environment check fails, the skill stops

All fetching, parsing and analysis is done by Python scripts (3.12 or any newer version). Step 0 of every run checks the Python version and the required packages. If the check fails, the skill stops, tells the Reader what to install, and produces no report. There is no "limited mode" where the agent writes a report from web search alone.

## Amendment (2026-12-17, user decision)

The minimum was first Python 3.10. It is now 3.12: 3.10 reached end of life in October 2026 (no more security fixes), 3.12 is supported until October 2028 and ships with Ubuntu 24.04, and the author can test 3.12 and the latest locally. 3.14 as the minimum was rejected: too new, so many Readers with a system Python (Ubuntu 24.04 has 3.12) would have to install another one.

## Amendment (2026-12-22, user decision, ticket 20)

A browser is now part of the environment. NSDL, NSE and BSE are read in a browser, and a web search tool is not one. Step 0 checks Python, the packages and the browser before any search. A script cannot see the agent's tools, so the agent says whether it has a browser and `scripts/setup_skill.py` does the rest.

- **No browser means no report.** This replaces the decision of 2026-12-17 to carry on without a browser and mark those facts `not_checked`: such a run missed the sources that matter most. A browser that is there but cannot open one website is not a setup failure: that website is recorded as `unavailable`, and the run goes on.
- **One question.** Everything missing is shown in one list and the Reader is asked once. This replaces the earlier rule never to ask the Reader for permission. Nothing outside that list is changed, and later runs ask nothing.
- **An MCP server, only for this.** When the agent has no browser, setup may add one pinned MCP server (`chrome-devtools-mcp`) to that agent's own configuration. The skill does not depend on it: any browser the agent has will do.
- **`pypdf` stays in a virtual environment** in the Reader's home folder. Shipping a copy inside the skill was not chosen.

## Considered Options

- **Limited mode (agent web search only when Python is missing):** nothing to install, but results are unrepeatable, cost more tokens, and are unsourced in a way a Reader could mistake for verified. A wrong report can mislead a buying decision, so this was rejected.

## Consequences

Python 3.12+, the pinned requirements and a browser must be in place before first use; the agent sets up what is missing with the Reader's OK. Setting up a browser needs Google Chrome and Node.js, which the setup script checks but does not install. SKILL.md must say explicitly that a failed preflight means no report and no guessing, and an eval case must check this. CI must test the oldest supported Python and the latest.
