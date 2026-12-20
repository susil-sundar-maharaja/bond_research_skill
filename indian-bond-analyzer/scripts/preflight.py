"""Step 0: check Python and required packages. Must parse on old Pythons."""

import re
import sys

MIN_PYTHON = (3, 12)
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[A-Za-z0-9._,-]+\])?==([A-Za-z0-9._!+]+)$")


def _read_pins(requirements_path):
    """Return (pins, unsupported_lines). Only name==version lines are supported."""
    pins = []
    unsupported = []
    with open(requirements_path) as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            match = PIN.match(line)
            if match:
                pins.append((match.group(1), match.group(3)))
            else:
                unsupported.append(line)
    return pins, unsupported


def _interpreter():
    """Describe the running Python, quoted, or say plainly that its path is unknown."""
    if sys.executable:
        return 'at "{}"'.format(sys.executable)
    return "(its path could not be found)"


def check(version_info, requirements_path):
    """Return a list of problem messages. Empty list means pass."""
    found = tuple(version_info)[:3]
    if found[:2] < MIN_PYTHON:
        return [
            "Python {} was found {}. This skill needs Python {} or newer. "
            "Install it from https://www.python.org/downloads/ and run again.".format(
                ".".join(str(n) for n in found), _interpreter(),
                ".".join(str(n) for n in MIN_PYTHON)
            )
        ]

    from importlib import metadata  # only after the version check passes

    try:
        pins, unsupported = _read_pins(requirements_path)
    except (IOError, OSError) as error:
        return ["Cannot read the requirements file {}: {}".format(requirements_path, error)]

    problems = ["requirements.txt line not supported: {}".format(line) for line in unsupported]
    package_problems = []
    # Facts, not a shell command: the agent builds the command for the Reader's OS.
    if sys.executable:
        install = (
            'Install the packages in "{}" into the Python {}, then run again. '
            "Run pip through that exact interpreter, not a pip or python found on PATH."
        ).format(requirements_path, _interpreter())
    else:
        install = (
            'Install the packages in "{}" into the Python that runs this skill '
            "(its path could not be found), then run again."
        ).format(requirements_path)
    for name, wanted in pins:
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            package_problems.append(
                "Required package {}=={} is not installed.".format(name, wanted)
            )
            continue
        if installed != wanted:
            package_problems.append(
                "Package {} is version {} but {} is required.".format(name, installed, wanted)
            )
    if package_problems:  # install advice once, after the package list
        problems.extend(package_problems)
        problems.append(install)
    return problems
