"""Gather the public documents a browser saved for one ISIN. Must parse on old Pythons.

    python3 downloads.py <ISIN> [FILE ...] [--report-dir DIR]

Moves every finished file from the skill's browser downloads folder, and each FILE named (a PDF or
zip another browser saved elsewhere in the last two hours), into DIR/downloads/<ISIN>/ (default DIR: reports), then prints
the full path of each document in that folder, one per line. Files still being saved are left
where they are and named on stderr. Exit codes: 0 ok, 1 a FILE could not be moved, 2 usage error.

clear() deletes that folder after the report was saved (run.py calls it).
"""

import argparse
import filecmp
import os
import re
import shutil
import sys
import time

ISIN_FORM = re.compile(r"[A-Za-z0-9]{12}")
UNFINISHED = (".crdownload", ".tmp", ".part")
OLDEST_SECONDS = 2 * 3600  # a file older than this was not saved by this run
DOCUMENTS = (".pdf", ".zip")


def cache_folder():
    """The skill's own folder for its browser helper, Chrome profile and downloads."""
    return os.path.join(os.path.expanduser("~"), ".cache", "indian-bond-analyzer")


def browser_downloads():
    """Where the skill's own Chrome saves documents."""
    return os.path.join(cache_folder(), "downloads")


def _is_file(path):
    return os.path.isfile(path) and not os.path.islink(path)


def _old(path):
    return time.time() - os.path.getmtime(path) > OLDEST_SECONDS


def _move(source, folder):
    """Move source into folder; the same bytes already there mean the new copy is dropped, other
    bytes under the same name are kept as "name (2).ext"."""
    name = os.path.basename(source)
    stem, extension = os.path.splitext(name)
    path = os.path.join(folder, name)
    number = 1
    while os.path.lexists(path):
        if _is_file(path) and filecmp.cmp(path, source, shallow=False):
            os.remove(source)
            return
        number += 1
        path = os.path.join(folder, "{} ({}){}".format(stem, number, extension))
    shutil.move(source, path)


def _safe_isin(isin):
    return isin.upper() if ISIN_FORM.fullmatch(isin) else None


def _folder_problem(report_dir, isin):
    """A message when downloads or the ISIN folder is a link, else None."""
    for path in (os.path.join(report_dir, "downloads"),
                 os.path.join(report_dir, "downloads", isin)):
        if os.path.islink(path):
            return "{} is a link; leaving it alone".format(path)
    return None


def main(argv):
    parser = argparse.ArgumentParser(prog="downloads.py", allow_abbrev=False,
                                     description="Gather the documents saved for one ISIN.")
    parser.add_argument("isin")
    parser.add_argument("files", nargs="*")
    parser.add_argument("--report-dir", default="reports")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 2
    isin = _safe_isin(args.isin)
    if isin is None:
        sys.stderr.write("An ISIN is 12 letters and digits: {!r}\n".format(args.isin))
        return 2
    problem = _folder_problem(args.report_dir, isin)
    if problem:
        sys.stderr.write(problem + "\n")
        return 1

    code = 0
    names = []
    unfinished = []
    source = browser_downloads()
    for name in sorted(os.listdir(source)) if os.path.isdir(source) else ():
        path = os.path.join(source, name)
        if name.startswith(".") or not _is_file(path):
            continue
        if _old(path):  # left by an earlier run, perhaps about another Bond
            os.remove(path)
        elif name.lower().endswith(UNFINISHED):
            unfinished.append(name)
        else:
            names.append(path)
    folder = os.path.join(os.path.abspath(args.report_dir), "downloads", isin)
    for path in args.files:
        if not _is_file(path):
            sys.stderr.write("Not a file, so not moved: {}\n".format(path))
            code = 1
        elif os.path.realpath(os.path.dirname(os.path.abspath(path))) == os.path.realpath(folder):
            continue  # it is there already
        elif _old(path) or not path.lower().endswith(DOCUMENTS):
            # What is moved here is deleted after the report: never a file of the Reader's own.
            sys.stderr.write("Not a PDF or zip saved in the last two hours, so not moved: "
                             "{}\n".format(path))
            code = 1
        else:
            names.append(path)
    if names:
        os.makedirs(folder, exist_ok=True)
    for path in names:
        _move(path, folder)
    if unfinished:
        sys.stderr.write("Still being saved, so left where they are: {}\n".format(
            ", ".join(unfinished)))
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        if not name.startswith(".") and _is_file(os.path.join(folder, name)):
            sys.stdout.write(os.path.join(folder, name) + "\n")
    return code


def clear(report_dir, isin):
    """Delete DIR/downloads/<ISIN> only (never through a link), then DIR/downloads if it is
    empty. Return an error message, or None."""
    isin = _safe_isin(isin)
    if isin is None:
        return "Not an ISIN, so nothing was deleted"
    problem = _folder_problem(report_dir, isin)
    if problem:
        return problem
    parent = os.path.join(report_dir, "downloads")
    try:
        if os.path.isdir(os.path.join(parent, isin)):
            shutil.rmtree(os.path.join(parent, isin))
        if os.path.isdir(parent) and not os.listdir(parent):
            os.rmdir(parent)
    except OSError as error:
        return "Could not delete the saved documents in {}: {}".format(parent, error)
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
