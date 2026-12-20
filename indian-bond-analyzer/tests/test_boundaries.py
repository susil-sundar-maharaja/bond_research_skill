"""Which module may import which: the field contract (bundle.py) imports nothing from analyze/,
so every section can use it; fetch/ imports neither analyze/ nor the bundle; analyze/ never
imports the section list (sections.py) or the run (run.py), which sit above it; only the Rating
reader (analyze/rating_reader.py) reads the hidden scale; the text screen (analyze/screen.py)
imports nothing of the skill."""

import ast
import glob
import os
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts"))


def imported(path):
    """The top-level module names a file imports (a relative import counts as its own package)."""
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def analyze_used(path):
    """The analyze/ modules a file imports, as "analyze.X" ("from analyze import X",
    "from analyze.X import ...", "import analyze.X")."""
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "analyze":
            used |= {"analyze." + alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("analyze."):
            used.add(".".join(node.module.split(".")[:2]))
        elif isinstance(node, ast.Import):
            used |= {".".join(alias.name.split(".")[:2]) for alias in node.names
                     if alias.name.startswith("analyze.")}
    return used


def top_level_names(path):
    """The names a module defines or imports at its top level (what a caller could reach)."""
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names |= {target.id for target in node.targets if isinstance(target, ast.Name)}
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(alias.asname or alias.name).split(".")[0] for alias in node.names}
    return names


def attributes_of(path, module):
    """The attributes used on a name module in a file (module.X)."""
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    return {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name) and node.value.id == module}


def reads_scale(source):
    """True when the source imports the scale in any form."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(alias.name in ("scale", "analyze.scale") for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module in ("scale", "analyze.scale"):
                return True
            if node.module in (None, "analyze") and any(
                    alias.name == "scale" for alias in node.names):
                return True
    return False


class ImportBoundaryTest(unittest.TestCase):
    def test_the_field_contract_imports_nothing_from_analyze(self):
        self.assertNotIn("analyze", imported(os.path.join(SCRIPTS, "bundle.py")))

    def test_fetch_imports_neither_analyze_nor_the_bundle(self):
        files = glob.glob(os.path.join(SCRIPTS, "fetch", "*.py"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                self.assertFalse(imported(path) & {"analyze", "bundle", "sections"})

    def test_the_run_clock_imports_nothing_of_the_skill(self):
        local = {os.path.splitext(name)[0] for name in os.listdir(SCRIPTS)} | {
            "analyze", "fetch", "parse"}
        self.assertEqual(imported(os.path.join(SCRIPTS, "clock.py")) & local, set())

    def test_fetch_keeps_its_own_cache_clock_and_never_uses_the_run_clock(self):
        for path in glob.glob(os.path.join(SCRIPTS, "fetch", "*.py")):
            with self.subTest(path=os.path.basename(path)):
                self.assertNotIn("clock", imported(path))

    def test_no_analyze_module_imports_the_section_list_or_the_run(self):
        files = glob.glob(os.path.join(SCRIPTS, "analyze", "*.py"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                self.assertFalse(imported(path) & {"sections", "run"})

    def test_the_report_sits_above_the_bundle_and_the_analyzers_and_nothing_below_imports_it(self):
        own = {"bundle", "sections", "analyze"}
        local = {os.path.splitext(name)[0] for name in os.listdir(SCRIPTS)} | {"fetch", "parse"}
        self.assertLessEqual(imported(os.path.join(SCRIPTS, "report.py")) & local, own)
        below = (glob.glob(os.path.join(SCRIPTS, "analyze", "*.py"))
                 + glob.glob(os.path.join(SCRIPTS, "fetch", "*.py"))
                 + glob.glob(os.path.join(SCRIPTS, "parse", "*.py"))
                 + [os.path.join(SCRIPTS, name) for name in ("bundle.py", "sections.py")])
        self.assertGreater(len(below), 10)
        for path in below:
            with self.subTest(path=os.path.relpath(path, SCRIPTS)):
                self.assertNotIn("report", imported(path))

    def test_the_agent_found_checks_sit_below_the_sections_the_run_and_the_report(self):
        # analyze/facts.py: the host sets and the field, item and group checks every section
        # uses. It may use the field contract (bundle.py), the agencies, the text screen and the
        # run clock.
        self.assertLessEqual(imported(os.path.join(SCRIPTS, "analyze", "facts.py")) & {
            "report", "sections", "run", "fetch", "parse", "bundle", "clock", "analyze"},
            {"bundle", "clock", "analyze"})
        local = {"analyze." + os.path.splitext(name)[0]
                 for name in os.listdir(os.path.join(SCRIPTS, "analyze"))}
        used = analyze_used(os.path.join(SCRIPTS, "analyze", "facts.py"))
        self.assertLessEqual(used & local, {"analyze.agencies", "analyze.screen"})

    def test_the_text_screen_imports_nothing_of_the_skill(self):
        # analyze/screen.py: the advice and accusation screen of agent text and report text.
        local = {os.path.splitext(name)[0] for name in os.listdir(SCRIPTS)} | {
            "analyze", "fetch", "parse"}
        self.assertEqual(imported(os.path.join(SCRIPTS, "analyze", "screen.py")) & local, set())

    def test_the_agent_found_checker_holds_neither_the_screen_nor_the_rating_checks(self):
        # No re-export: callers import the text screen from analyze/screen.py and the Rating
        # fact checks from analyze/ratings.py.
        moved = {"advice_matches", "screen_message", "ADVICE_PHRASES", "OBJECT_PHRASES",
                 "EXEMPT_OBJECTS", "ACCUSING_WORDS", "ACCUSING_STEMS", "ACCUSING_PHRASES",
                 "check_ratings", "check_rating_history", "one_action_word"}
        facts = os.path.join(SCRIPTS, "analyze", "facts.py")
        self.assertEqual(top_level_names(facts) & moved, set())
        files = (glob.glob(os.path.join(SCRIPTS, "**", "*.py"), recursive=True)
                 + glob.glob(os.path.join(SCRIPTS, os.pardir, "tests", "*.py")))
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(attributes_of(path, "facts") & moved, set())

    def test_the_figure_reader_uses_only_the_agent_found_checker_and_the_field_contract(self):
        # analyze/figures.py: one Agent-found figure with its quote, crore and per cent.
        path = os.path.join(SCRIPTS, "analyze", "figures.py")
        self.assertLessEqual(imported(path) & {
            "report", "sections", "run", "fetch", "parse", "bundle", "clock", "analyze"},
            {"bundle", "analyze"})
        self.assertEqual(analyze_used(path), {"analyze.facts"})

    def test_the_issue_purpose_check_reads_figures_without_the_financials_section(self):
        path = os.path.join(SCRIPTS, "analyze", "purpose.py")
        self.assertIn("analyze.figures", analyze_used(path))
        self.assertNotIn("analyze.financials", analyze_used(path))

    def test_financials_holds_no_figure_reader(self):
        # No re-export: callers import the figure reader from analyze/figures.py.
        moved = {"check_figure", "amount_in_crore", "is_percentage"}
        self.assertEqual(top_level_names(os.path.join(SCRIPTS, "analyze", "financials.py"))
                         & moved, set())
        files = (glob.glob(os.path.join(SCRIPTS, "**", "*.py"), recursive=True)
                 + glob.glob(os.path.join(SCRIPTS, os.pardir, "tests", "*.py")))
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(attributes_of(path, "financials") & moved, set())

    def test_the_wording_check_uses_only_the_advice_screen(self):
        path = os.path.join(SCRIPTS, "check_wording.py")
        self.assertLessEqual(imported(path) & {
            "bundle", "sections", "report", "run", "fetch", "parse"}, set())
        self.assertEqual(analyze_used(path), {"analyze.screen"})

    def test_only_the_rating_reader_reads_the_scale(self):
        for path in glob.glob(os.path.join(SCRIPTS, "**", "*.py"), recursive=True):
            name = os.path.relpath(path, SCRIPTS)
            if name in (os.path.join("analyze", "rating_reader.py"),
                        os.path.join("analyze", "scale.py")):
                continue
            with self.subTest(path=name):
                with open(path) as f:
                    self.assertFalse(reads_scale(f.read()))

    def test_every_form_of_importing_the_scale_is_caught(self):
        for source in ("import scale", "import analyze.scale", "from analyze import scale",
                       "from analyze.scale import parse_symbol", "from scale import parse_symbol",
                       "from . import scale", "from .scale import parse_symbol"):
            with self.subTest(source=source):
                self.assertTrue(reads_scale(source))
        self.assertFalse(reads_scale("from analyze import rating_reader"))


def part_names_used(source):
    """The names of analyze/part.py that source uses, in any import form: part.X after
    "from analyze import part [as y]" or "import analyze.part [as y]", and
    "from analyze.part import X"."""
    tree = ast.parse(source)
    aliases, used = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in ("analyze", None):
            aliases |= {a.asname or a.name for a in node.names if a.name == "part"}
        elif isinstance(node, ast.ImportFrom) and node.module in ("analyze.part", "part"):
            used |= {a.name for a in node.names}
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name in ("analyze.part", "part"):
                    aliases.add(a.asname or a.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            target = node.value
            name = (target.id if isinstance(target, ast.Name) else
                    "{}.{}".format(target.value.id, target.attr)
                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                    else None)
            if name in aliases:
                used.add(node.attr)
    return used


class PartReadingInterfaceTest(unittest.TestCase):
    """The report and Data coverage read parts through a small interface; the builders of
    analyze/part.py are for the sections' parts() functions only."""
    PUBLIC = {"Part", "STATES", "ROLES", "usable", "field_sources", "reader_name"}

    def test_the_report_and_the_scorer_use_only_the_public_part_names(self):
        for path in ("report.py", os.path.join("analyze", "risk.py")):
            with open(os.path.join(SCRIPTS, path)) as f:
                used = part_names_used(f.read())
            with self.subTest(path=path):
                self.assertLessEqual(used, self.PUBLIC)

    def test_every_import_form_of_a_builder_is_caught(self):
        for source in ("from analyze import part\npart.of_state('found')",
                       "from analyze import part as p\np.of_state('found')",
                       "from analyze.part import of_state",
                       "import analyze.part as x\nx.of_state('found')",
                       "import analyze.part\nanalyze.part.of_state('found')"):
            with self.subTest(source=source):
                self.assertIn("of_state", part_names_used(source))
        self.assertEqual(part_names_used("from analyze import part\npart.usable(one)"),
                         {"usable"})


if __name__ == "__main__":
    unittest.main()
