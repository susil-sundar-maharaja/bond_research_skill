# Python scripts are required; if the environment check fails, the skill stops

All fetching, parsing and analysis is done by Python scripts (3.12 or any newer version). Step 0 of every run checks the Python version and the required packages. If the check fails, the skill stops, tells the Reader what to install, and produces no report. There is no "limited mode" where the agent writes a report from web search alone.

## Amendment (2026-12-17, user decision)

The minimum was first Python 3.10. It is now 3.12: 3.10 reached end of life in October 2026 (no more security fixes), 3.12 is supported until October 2028 and ships with Ubuntu 24.04, and the author can test 3.12 and the latest locally. 3.14 as the minimum was rejected: too new, so many Readers with a system Python (Ubuntu 24.04 has 3.12) would have to install another one.

## Considered Options

- **Limited mode (agent web search only when Python is missing):** nothing to install, but results are unrepeatable, cost more tokens, and are unsourced in a way a Reader could mistake for verified. A wrong report can mislead a buying decision, so this was rejected.

## Consequences

Readers must install Python 3.12+ and the pinned requirements before first use. SKILL.md must say explicitly that a failed preflight means no report and no guessing, and an eval case must check this. CI must test the oldest supported Python and the latest.
