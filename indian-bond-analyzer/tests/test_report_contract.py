"""The bundle contract is the report's contract: any bundle that sections.validate accepts can be
rendered. report.py BUNDLE.json may be given a saved, hand-edited bundle, so a bundle that
passes the check must never make render or summary fail with anything but ReportError or
ContractError (a KeyError or TypeError would be a traceback for the Reader).

Property-style: the report test bundles (tests/reportcases.py), each mutated many times (a key
dropped, a list item dropped or repeated, a value swapped for one of another type), with a
fixed seed so a failure can be repeated."""

import json
import random
import unittest

import tests.reportcases as cases  # noqa: E402  (also puts scripts/ on sys.path)
import bundle  # noqa: E402
import report  # noqa: E402
import sections  # noqa: E402

SWAPS = (None, 0, -1, 2, True, False, 1.5, "", "x", "icra", "found", [], {}, ["x"], {"x": 1},
         [{}])
PER_CASE = 60
SEED = 20261218
_CACHE = {}


def bundle_of(name):
    if name not in _CACHE:
        _CACHE[name] = json.dumps(cases.build(name))
    return json.loads(_CACHE[name])


def _paths(node, path=()):
    found = [path]
    if isinstance(node, dict):
        for key, value in node.items():
            found += _paths(value, path + (key,))
    elif isinstance(node, list):
        for at, value in enumerate(node):
            found += _paths(value, path + (at,))
    return found


def _at(data, path):
    for key in path:
        data = data[key]
    return data


def _mutations(data, path):
    """Every mutation of the node at path, as (description, function that applies it)."""
    parent, key = _at(data, path[:-1]), path[-1]
    out = []

    def drop(d):
        p = _at(d, path[:-1])
        del p[key]
    out.append(("drop", drop))
    if isinstance(parent, list):
        def repeat(d):
            p = _at(d, path[:-1])
            p.insert(key, json.loads(json.dumps(p[key])))
        out.append(("repeat", repeat))
    for swap in SWAPS:
        def put(d, swap=swap):
            _at(d, path[:-1])[key] = json.loads(json.dumps(swap))
        out.append(("swap {!r}".format(swap), put))
    return out


def _crashes(data):
    """The unexpected exception the check, render or summary raises, or None (also None when
    the check refuses the bundle with a ContractError)."""
    try:
        sections.validate(data)
    except bundle.ContractError:
        return None
    except Exception as error:  # noqa: BLE001 - the check itself must not fail either
        return "the check: {}: {}".format(type(error).__name__, error)
    for make in (report.render, report.summary):
        try:
            make(data)
        except (bundle.ContractError, report.ReportError):
            pass
        except Exception as error:  # noqa: BLE001 - any other one is the failure looked for
            return "{}: {}".format(type(error).__name__, error)
    return None


class ValidBundleAlwaysRendersTest(unittest.TestCase):
    def check(self, name, changes):
        """changes: (path, description, apply) to try one by one on a fresh copy."""
        failures = []
        for path, what, apply in changes:
            data = bundle_of(name)
            apply(data)
            crash = _crashes(data)
            if crash:
                failures.append("{} {} {}: {}".format(name, list(path), what, crash))
        return failures

    def test_every_single_change_to_the_rating_comparison_is_refused_or_renders(self):
        failures = []
        for name in ("nbfc_everything", "conflict"):
            paths = [path for path in _paths(bundle_of(name))
                     if path[:1] == ("rating_comparison",) and len(path) > 1]
            self.assertTrue(paths)
            failures += self.check(name, [(path, what, apply) for path in paths
                                          for what, apply in _mutations(bundle_of(name), path)])
        self.assertEqual(failures, [], "\n".join(failures[:20]))

    def test_random_changes_anywhere_in_a_valid_bundle_are_refused_or_render(self):
        rng = random.Random(SEED)
        failures, tried = [], 0
        for name in sorted(cases.CASES):
            paths = _paths(bundle_of(name))[1:]
            data, picked = bundle_of(name), []
            for _ in range(PER_CASE):
                path = rng.choice(paths)
                picked.append((path,) + rng.choice(_mutations(data, path)))
            tried += len(picked)
            failures += self.check(name, picked)
        self.assertGreater(tried, 1000)
        self.assertEqual(failures, [], "\n".join(failures[:20]))


if __name__ == "__main__":
    unittest.main()
