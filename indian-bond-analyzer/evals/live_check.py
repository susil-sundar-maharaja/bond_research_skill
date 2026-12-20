"""Weekly live-source check: does each script source still look the way the parsers expect?

    python evals/live_check.py [--pages evals/live_pages.json]

For each page in live_pages.json (one known public page per script-allowed source: Acuite,
Infomerics, SEBI, Wayback; CDSL is left out, it is behind a reCAPTCHA) it fetches the page once with
the skill's own Fetcher (honest User-Agent, robots.txt, delays) into a throwaway cache, then:
Acuite and Infomerics pages are read with the skill's parser and every listed field must be read;
other pages must hold the expected text. Prints one line per source: ok, changed (the page was
read but no longer looks as expected) or not_checked (the page could not be fetched). Exit 1 when
any source is changed, 3 when no source could be checked at all (nothing was learned), 2 when the
pages file is unusable, else 0. Run it by hand about once a week; see evals/README.md. Tests use a
fake transport only.
"""

import argparse
import datetime
import json
import os
import sys
import tempfile

import paths

DEFAULT_PAGES = os.path.join(paths.EVALS, "live_pages.json")


def _parse(check, body, fetched_at):
    """Return the reasons the page no longer looks as expected (empty when it does)."""
    if "contains" in check:
        text = body.decode("utf-8", "replace")
        return [] if check["contains"] in text else [
            "the text {!r} is no longer on the page".format(check["contains"])]
    if check["parser"] == "acuite":
        from parse import acuite
        fields = acuite.parse_press_release(body.decode("utf-8", "replace"), check["isin"],
                                            check["page_url"], fetched_at)
    else:
        from parse import infomerics
        fields = infomerics.parse_press_release(body, check["isin"], check["page_url"],
                                                fetched_at)
    return ["field {} is {}".format(name, fields.get(name, {}).get("status", "missing"))
            for name in check["fields"] if fields.get(name, {}).get("status") != "ok"]


PARSERS = ("acuite", "infomerics")
EXIT_NONE_CHECKED = 3


def validate(pages):
    """The faults of a pages list (empty when it is usable)."""
    from fetch.sources import SOURCES
    faults = []
    if not isinstance(pages, list) or not pages:
        return ["pages must be a non-empty list"]
    for number, one in enumerate(pages, 1):
        where = "page {}".format(number)
        if not isinstance(one, dict):
            faults.append("{} must be an object".format(where))
            continue
        name = one.get("name")
        if not (isinstance(name, str) and name):
            faults.append("{} needs a name".format(where))
        else:
            where = "page {}".format(name)
        source = SOURCES.get(one.get("source"))
        if source is None or not source.script or source.memory_only:
            faults.append("{}: source must be a script source that may be stored (not cdsl)"
                          .format(where))
        if not (isinstance(one.get("url"), str) and one["url"].startswith("https://")):
            faults.append("{}: url must be an https address".format(where))
        check = one.get("check")
        if not isinstance(check, dict):
            faults.append("{}: check is missing".format(where))
        elif "contains" in check:
            if not (isinstance(check["contains"], str) and check["contains"]):
                faults.append("{}: check.contains must be text".format(where))
        elif (check.get("parser") not in PARSERS
              or not all(isinstance(check.get(k), str) and check[k] for k in ("isin", "page_url"))
              or not (isinstance(check.get("fields"), list) and check["fields"])):
            faults.append("{}: check needs contains, or parser (acuite or infomerics), isin, "
                          "page_url and fields".format(where))
    return faults


def check_all(pages, fetcher):
    """[(status, name, detail)] in the order of pages."""
    found = []
    for one in pages:
        result = fetcher.get(one["source"], one["url"])
        if result.status != "ok":
            found.append(("not_checked", one["name"], result.reason))
            continue
        reasons = _parse(one["check"], result.body, result.fetched_at)
        found.append(("changed", one["name"], "; ".join(reasons)) if reasons
                     else ("ok", one["name"], "fetched {}".format(result.fetched_at[:10])))
    return found


def main(argv, fetcher=None):
    parser = argparse.ArgumentParser(prog="live_check.py", allow_abbrev=False)
    parser.add_argument("--pages", default=DEFAULT_PAGES)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 2
    try:
        with open(args.pages, encoding="utf-8") as f:
            pages = json.load(f)["pages"]
    except (OSError, ValueError, KeyError) as error:
        sys.stderr.write("Cannot read {}: {}\n".format(args.pages, error))
        return 2
    faults = validate(pages)
    if faults:
        sys.stderr.write("{} is not usable: {}\n".format(args.pages, "; ".join(faults)))
        return 2
    with tempfile.TemporaryDirectory(prefix="bond-live-check-") as cache:
        if fetcher is None:
            from fetch import Fetcher
            fetcher = Fetcher(cache_dir=cache)
        found = check_all(pages, fetcher)
    sys.stdout.write("Live-source check {}\n".format(
        datetime.datetime.now(datetime.timezone.utc).date().isoformat()))
    for status, name, detail in found:
        sys.stdout.write("{:<12} {:<11} {}\n".format(status, name, detail))
    if any(status == "changed" for status, _, _ in found):
        return 1
    return 0 if any(status == "ok" for status, _, _ in found) else EXIT_NONE_CHECKED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
