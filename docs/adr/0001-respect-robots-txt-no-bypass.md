# Scripts respect robots.txt; the agent reads only public pages and never bypasses blocks

Fetch scripts obey each site's robots.txt and terms of use and skip any source that forbids automated access. When a script cannot use a source, the agent may read the public page it finds by normal web search and report the value as Agent-found, with its source link and a short exact quote. The agent never bypasses CAPTCHAs, login walls or access-denied blocks, never crawls or mirrors a site, and never copies more than short quotes. A source the agent cannot reach shows as "Not checked (source blocked)".

## Amendment (2026-12-16, user decision, ticket 07)

The first version also said the agent "never reads a site whose terms forbid automated reading". That would have ruled out CRISIL, ICRA and India Ratings, the agencies that rate most large Bonds. The user decided the agent may read their public rating pages found by normal web search, one page at a time, as a person would, and quote briefly with a link. Scripts still never fetch those sites.

## Considered Options

- **Override robots.txt in scripts:** more coverage, but risks IP blocks for every Reader who runs the skill, terms-of-use and possible legal claims (unauthorised access, copyright on rating rationales), and a takedown of the public repo. Rejected as unsafe for both the author and the Reader.
- **Forbid the agent from reading blocked sites too:** safest, but loses data the Reader could legitimately see in a browser. Rejected in favour of labelled Agent-found values.

## Consequences

Coverage is lower for some agencies and exchanges. The report must distinguish "Not checked" (source unavailable) from "Not found" (checked, nothing exists) so a Reader never reads a gap as "unrated".
