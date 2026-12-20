"""No-advice wording check: python3 scripts/check_wording.py FILE...

Lists the line of any buy, sell or hold advice (or a "safe to buy" style phrase) in the given
files and exits 1; exits 0 when every file is clean, 2 on a usage error or an unreadable file.
It uses the advice screen of analyze/screen.py, so ordinary words in agency text ("the rating
should hold", "buy-back") are not flagged (rules.md rule 1).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    if not argv or any(arg in ("-h", "--help") for arg in argv):
        sys.stderr.write("usage: check_wording.py FILE...\n")
        return 2
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from analyze import screen

    found = False
    for path in argv:
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError) as error:
            sys.stderr.write("Could not read {}: {}\n".format(path, error))
            return 2
        for number, line in enumerate(lines, 1):
            for phrase in screen.advice_matches(line):
                found = True
                sys.stdout.write("{}:{}: advice wording {!r}\n".format(path, number, phrase))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
