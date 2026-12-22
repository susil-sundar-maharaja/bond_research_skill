"""setup_skill.py: one plan for the Python packages and the browser; --go does exactly it.

A fake machine stands in for every command (venv, pip, node, npm, codex, claude), so no test
starts one, and HOME is a temporary folder with a space in its name.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                                       "scripts"))
sys.path.insert(0, SCRIPTS)

import preflight  # noqa: E402
import setup_skill  # noqa: E402

NODE = "/opt/node/bin/node"
SERVER = "indian-bond-browser"
BIN = os.path.join("build", "src", "bin", "chrome-devtools-mcp.js")
ENV = {"CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS": "1"}


class Machine(object):
    """Fakes the commands and the tools found on PATH; records every command."""

    def __init__(self, home, scripts_layout=False):
        self.home = home
        self.scripts_layout = scripts_layout
        self.calls = []
        self.fails = set()      # "venv", "pip", "npm", "add", "remove" or "missing:<key>"
        self.tools = {"node": NODE, "npm": "/opt/node/bin/npm", "codex": "/bin/codex",
                      "claude": "/bin/claude", "google-chrome": "/usr/bin/google-chrome"}
        self.node_version = "v22.12.0"
        self.packages = False
        self.healthy = True
        self.mcp = {}           # codex / claude: tool name -> list of the registered command
        self.npm_env = None

    def which(self, name):
        return self.tools.get(name)

    def run(self, cmd, env=None, timeout=60):
        self.calls.append(list(cmd))
        text = " ".join(cmd)
        kind = None
        if cmd[1:3] == ["-m", "venv"]:
            kind = "venv"
        elif cmd[1:4] == ["-m", "pip", "install"]:
            kind = "pip"
        elif cmd[1] == "install" and os.path.basename(cmd[0]) == "npm":
            kind = "npm"
        elif cmd[1:3] == ["mcp", "add"]:
            kind = "add"
        elif cmd[1:3] == ["mcp", "remove"]:
            kind = "remove"
        if kind in self.fails:
            return 1, "first line\n{} went wrong\nlast line".format(kind)
        if "missing:" + os.path.basename(cmd[0]) in self.fails:
            return None, "cannot start {}".format(cmd[0])
        if kind == "venv":
            os.makedirs(cmd[-1], exist_ok=True)
            parts = ("Scripts", "python.exe") if self.scripts_layout else ("bin", "python")
            os.makedirs(os.path.join(cmd[-1], parts[0]), exist_ok=True)
            open(os.path.join(cmd[-1], *parts), "w").close()
            open(os.path.join(cmd[-1], "pyvenv.cfg"), "w").close()
        elif kind == "pip":
            self.packages = True
        elif kind == "npm":
            self.npm_env = env
            package = os.path.join(cmd[cmd.index("--prefix") + 1], "node_modules",
                                   "chrome-devtools-mcp")
            os.makedirs(os.path.join(package, "build", "src", "bin"))
            open(os.path.join(package, BIN), "w").close()
            with open(os.path.join(package, "package.json"), "w") as f:
                json.dump({"version": "1.17.0", "bin": {"chrome-devtools-mcp": BIN}}, f)
        elif kind in ("add", "remove") or cmd[1:3] == ["mcp", "get"]:
            return self.mcp_command(cmd, kind)
        elif cmd[1] == "--version":
            return 0, self.node_version if os.path.basename(cmd[0]) != "npm" else "10.0.0"
        elif "import sys, pip" in text:
            return (0 if self.healthy else 1), ""
        elif "preflight" in text:
            return (0 if self.packages else 1), ""
        return 0, ""

    def mcp_command(self, cmd, kind):
        tool = os.path.basename(cmd[0])
        if kind == "add":
            self.mcp[tool] = cmd
        elif kind == "remove":
            self.mcp.pop(tool, None)
        elif tool not in self.mcp:
            return 1, "No MCP server named {}".format(SERVER)
        else:
            return 0, " ".join(self.mcp[tool])
        return 0, ""

    def ran(self, word):
        return [c for c in self.calls if word in c]


def snapshot(folder):
    seen = {}
    for root, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = os.path.join(root, name)
            if os.path.isdir(path):
                seen[path] = None
            else:
                with open(path, "rb") as f:
                    seen[path] = f.read()
    return seen


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.home = os.path.join(self.root, "my home")
        os.mkdir(self.home)
        for name, value in (("HOME", self.home), ("USERPROFILE", self.home)):
            patcher = mock.patch.dict(os.environ, {name: value})
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(preflight.HANDED_OVER, None)
        self.machine = Machine(self.home)
        self.requirements = os.path.join(self.root, "requirements.txt")
        with open(self.requirements, "w") as f:
            f.write("fakepkg==1.2.3  # reads things\nother-pkg[x]==4.5\n")
        self.cache = os.path.join(self.home, ".cache", "indian-bond-analyzer")
        self.config = os.path.join(self.home, ".gemini", "config", "mcp_config.json")
        self.package = os.path.join(self.cache, "browser", "node_modules", "chrome-devtools-mcp")
        self.profile = os.path.join(self.cache, "chrome-profile")
        self.js = os.path.join(self.package, BIN)
        self.entry = {"command": NODE, "args": [self.js, "--userDataDir", self.profile,
                                                "--no-usage-statistics"], "env": ENV}

    def go(self, *argv, **kwargs):
        argv = list(argv)
        if "--agent" not in argv:
            argv = ["--agent", "antigravity"] + argv
        if "--browser" not in argv:
            argv = ["--browser", "no"] + argv
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_skill.main(
                argv, runner=self.machine.run, which=self.machine.which,
                platform=kwargs.get("platform", "linux"), requirements=self.requirements)
        return code, out.getvalue(), err.getvalue()

    def packages_ready(self):
        """Make the running Python pass the preflight (a requirements file with no packages)."""
        with open(self.requirements, "w") as f:
            f.write("# none\n")

    def write_config(self, text):
        os.makedirs(os.path.dirname(self.config), exist_ok=True)
        with open(self.config, "w") as f:
            f.write(text)

    def read_config(self):
        with open(self.config) as f:
            return json.load(f)

    def finished(self, *extra):
        code, out, err = self.go("--go", *extra)
        return code, out, err


class PlanTest(SetupTest):
    def test_without_go_nothing_changes_and_the_list_is_plain(self):
        before = snapshot(self.home)
        code, out, err = self.go()
        self.assertEqual(code, 3, err)
        self.assertEqual(snapshot(self.home), before)
        changing = [c for c in self.machine.calls
                    if c[1:3] in (["-m", "venv"], ["-m", "pip"], ["mcp", "add"],
                                  ["mcp", "remove"]) or c[1] == "install"]
        self.assertEqual(changing, [])
        lines = out.splitlines()
        self.assertEqual(lines[0], "Setup is needed. Nothing was changed.")
        self.assertIn("With your OK, these are done:", out)
        self.assertIn("1. ", out)
        self.assertIn('"{}"'.format(preflight.skill_environment()), out)
        self.assertIn("fakepkg==1.2.3", out)
        self.assertIn("other-pkg==4.5", out)
        self.assertIn("chrome-devtools-mcp 1.17.0", out)
        self.assertIn("11 MB", out)
        self.assertIn("npmjs.com", out)
        self.assertIn('"{}"'.format(self.config), out)
        self.assertIn("Other entries stay", out)
        self.assertIn("without asking for each file", out)
        self.assertIn("reports/downloads/<ISIN>", out)
        self.assertNotIn("pip install", out)
        self.assertNotIn("Missing, and this script cannot install it", out)

    def test_the_exact_commands_of_the_whole_plan(self):
        self.assertEqual(self.go("--go")[0], 4)
        python = os.path.join(preflight.skill_environment(), "bin", "python")
        commands = [c for c in self.machine.calls
                    if c[1:3] in (["-m", "venv"], ["-m", "pip"]) or c[1] == "install"]
        self.assertEqual(commands, [
            [sys.executable, "-m", "venv", preflight.skill_environment()],
            [python, "-m", "pip", "install", "-r", self.requirements],
            ["/opt/node/bin/npm", "install", "--prefix", os.path.join(self.cache, "browser"),
             "--ignore-scripts", "--no-audit", "--no-fund", "--no-save",
             "chrome-devtools-mcp@1.17.0"]])
        self.assertTrue(self.machine.npm_env["PATH"].startswith("/opt/node/bin" + os.pathsep))

    def test_go_does_the_listed_steps_and_a_second_run_has_none(self):
        code, out, err = self.go("--go")
        self.assertEqual(code, 4, err)
        self.assertIn("new chat", out)
        self.assertIn("restart the app", out)
        self.assertIn("no report can be made", out)
        self.assertEqual(self.read_config(), {"mcpServers": {SERVER: self.entry}})
        with open(os.path.join(self.profile, "Default", "Preferences")) as f:
            preferences = json.load(f)
        self.assertEqual(preferences["download"], {
            "default_directory": os.path.join(self.cache, "downloads"),
            "prompt_for_download": False, "directory_upgrade": True})
        self.assertTrue(preferences["plugins"]["always_open_pdf_externally"])
        self.assertTrue(os.path.isdir(os.path.join(self.cache, "downloads")))
        before, calls = snapshot(self.home), len(self.machine.calls)
        code, out, _ = self.go()
        self.assertEqual(code, 4)
        self.assertNotIn("With your OK", out)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual([c for c in self.machine.calls[calls:] if "install" in c], [])

    def test_with_a_browser_in_the_chat_go_ends_ready_with_the_python(self):
        del self.machine.tools["node"], self.machine.tools["npm"]  # not needed with a browser
        code, out, err = self.go("--browser", "yes", "--go")
        self.assertEqual(code, 0, err)
        python = os.path.join(preflight.skill_environment(), "bin", "python")
        first, second = out.splitlines()
        self.assertEqual(first, "Ready.")
        self.assertTrue(second.endswith('pypdf): "{}"'.format(python)), second)
        self.assertFalse(os.path.exists(self.config))
        self.assertFalse(os.path.exists(self.cache))

    def test_a_passing_running_python_needs_no_python_step(self):
        self.packages_ready()
        code, out, _ = self.go("--browser", "yes")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "Ready.")
        self.assertIn('"{}"'.format(sys.executable), out)
        self.assertEqual(self.machine.calls, [])

    def test_a_passing_skill_environment_needs_no_python_step(self):
        self.go("--browser", "yes", "--go")  # makes the environment; the fake now passes it
        calls = len(self.machine.calls)
        code, out, _ = self.go("--browser", "yes")
        self.assertEqual(code, 0)
        self.assertEqual([c for c in self.machine.calls[calls:] if "install" in c or "venv" in c],
                         [])

    def test_a_space_in_home_is_kept_whole(self):
        _, out, _ = self.go()
        self.assertIn(self.home, out)
        self.go("--go")
        self.assertIn(self.home, self.read_config()["mcpServers"][SERVER]["args"][0])

    def test_the_windows_layout_is_found(self):
        self.machine.scripts_layout = True
        chrome = os.path.join("C:\\pf", "Google", "Chrome", "Application", "chrome.exe")
        self.machine.tools[chrome] = chrome
        with mock.patch.dict(os.environ, {"PROGRAMFILES": "C:\\pf"}):
            self.go("--go", platform="win32")
        self.assertTrue(os.path.isfile(os.path.join(preflight.skill_environment(), "Scripts",
                                                    "python.exe")))
        self.assertEqual(self.machine.ran("install")[0][0],
                         os.path.join(preflight.skill_environment(), "Scripts", "python.exe"))


class UsageTest(SetupTest):
    def test_usage_errors_exit_2_and_change_nothing(self):
        before = snapshot(self.home)
        for argv in ([], ["--agent", "vim", "--browser", "no"], ["--agent", "codex"],
                     ["--agent", "codex", "--browser", "maybe"]):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = setup_skill.main(argv, runner=self.machine.run,
                                        which=self.machine.which)
            self.assertEqual(code, 2, argv)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.machine.calls, [])


class MissingTest(SetupTest):
    def assertMissing(self, text, *argv, **kwargs):
        before = snapshot(self.home)
        code, out, _ = self.go(*argv, **kwargs)
        self.assertEqual(code, 3, out)
        self.assertIn("Missing, and this script cannot install it:", out)
        self.assertIn(text, out)
        self.assertEqual(snapshot(self.home), before)
        return out

    def test_no_node(self):
        del self.machine.tools["node"]
        self.assertMissing("Node.js", "--go")
        self.assertEqual(self.machine.ran("install"), [])

    def test_node_versions(self):
        for version, fine in (("v20.18.9", False), ("v20.19.0", True), ("v21.0.0", False),
                              ("v22.11.0", False), ("v22.12.0", True), ("v23.0.0", True),
                              ("v24.1.0", True), ("garbage", False)):
            self.machine.node_version = version
            _, out, _ = self.go()
            self.assertEqual("Missing, and" in out, not fine, version)
            if not fine:
                self.assertIn("Node.js", out.split("Missing")[-1], version)

    def test_no_npm(self):
        del self.machine.tools["npm"]
        self.assertMissing("npm")

    def test_no_chrome_and_chromium_does_not_count(self):
        del self.machine.tools["google-chrome"]
        self.machine.tools["chromium"] = "/usr/bin/chromium"
        self.machine.tools["chromium-browser"] = "/usr/bin/chromium-browser"
        self.assertMissing("Google Chrome")

    def test_chrome_is_found_where_the_server_looks(self):
        windows = os.path.join("C:\\pf", "Google", "Chrome", "Application", "chrome.exe")
        for platform, key in (("linux", "/opt/google/chrome/chrome"),
                              ("linux", "google-chrome-stable"),
                              ("darwin", "/Applications/Google Chrome.app/Contents/MacOS/"
                                         "Google Chrome"),
                              ("win32", windows)):
            self.machine.tools = {"node": NODE, "npm": "/opt/node/bin/npm", key: key}
            with mock.patch.dict(os.environ, {"PROGRAMFILES": "C:\\pf"}):
                _, out, _ = self.go(platform=platform)
            self.assertNotIn("Google Chrome", out.split("Missing")[-1], (platform, key))
            self.assertIn("Setup is needed", out)

    def test_the_old_running_python_cannot_be_installed_over(self):
        with mock.patch.object(setup_skill, "running_version", return_value=(3, 9, 18)):
            out = self.assertMissing("3.9.18", "--go")
        self.assertIn("3.12", out)
        self.assertEqual(self.machine.ran("install"), [])

    def test_without_ensurepip_it_names_the_debian_package(self):
        with mock.patch.object(setup_skill, "has_ensurepip", return_value=False):
            self.assertMissing("python3-venv")

    def test_ensurepip_is_not_needed_when_no_environment_is_made(self):
        self.packages_ready()
        with mock.patch.object(setup_skill, "has_ensurepip", return_value=False):
            self.assertEqual(self.go("--browser", "yes")[0], 0)

    def test_both_parts_are_in_one_list(self):
        del self.machine.tools["npm"]
        code, out, _ = self.go()
        self.assertEqual(code, 3)
        self.assertIn("1. Make the virtual environment", out)
        self.assertIn("npm", out.split("Missing")[-1])

    def test_the_one_ok_covers_every_step_also_when_something_is_missing(self):
        # What the agent installs itself with that OK must not add steps nobody was shown.
        def steps(out):
            return [line.split(". ", 1)[1].split(" with the Python at")[0]
                    for line in out.splitlines() if line[:1].isdigit()]
        full = steps(self.go()[1])
        self.assertEqual(len(full), 5)
        chrome, node = self.machine.tools.pop("google-chrome"), self.machine.tools.pop("node")
        self.assertEqual(steps(self.go()[1]), full)
        self.machine.tools.update({"google-chrome": chrome, "node": node})
        with mock.patch.object(setup_skill, "running_version", return_value=(3, 9, 18)):
            self.assertEqual(steps(self.go()[1]), full)
        with mock.patch.object(setup_skill, "has_ensurepip", return_value=False):
            self.assertEqual(steps(self.go()[1]), full)

    def test_an_agent_that_cannot_be_set_up_is_not_offered_browser_steps_or_node(self):
        self.machine.tools = {}
        for agent in ("other", "codex", "claude-code"):
            out = self.assertMissing("browser", "--agent", agent)
            self.assertNotIn("npmjs", out)
            self.assertNotIn("Node.js", out)

    def test_go_with_a_missing_item_changes_nothing(self):
        del self.machine.tools["npm"]
        before = snapshot(self.home)
        code, out, _ = self.go("--go")
        self.assertEqual(code, 3)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.machine.ran("-m"), [])

    def test_the_other_agent_and_missing_codex_apps(self):
        out = self.assertMissing("browser", "--agent", "other")
        self.assertIn("antigravity", out)
        del self.machine.tools["codex"]
        out = self.assertMissing("settings", "--agent", "codex")
        self.assertIn("own browser", out)
        del self.machine.tools["claude"]
        self.assertMissing("own browser", "--agent", "claude-code")


class ConfigTest(SetupTest):
    def test_other_entries_and_keys_are_kept_in_order(self):
        text = json.dumps({"z": 1, "mcpServers": {"b": {"command": "x", "args": [3, 1]},
                                                  "a": {"url": "u"}}, "a": [2, 1]})
        self.write_config(text)
        self.assertEqual(self.go("--go")[0], 4)
        config = self.read_config()
        old = json.loads(text)
        self.assertEqual(list(config), list(old))
        self.assertEqual(list(config["mcpServers"]), ["b", "a", SERVER])
        for key in ("b", "a"):
            self.assertEqual(config["mcpServers"][key], old["mcpServers"][key])
        self.assertEqual(config["mcpServers"][SERVER], self.entry)

    def test_an_empty_config_counts_as_an_empty_object(self):
        for text in ("", "  \n"):
            self.write_config(text)
            self.go("--go")
            self.assertEqual(self.read_config(), {"mcpServers": {SERVER: self.entry}})

    def test_the_file_mode_and_a_link_are_kept(self):
        real = os.path.join(self.root, "dotfiles", "mcp.json")
        os.makedirs(os.path.dirname(real))
        os.makedirs(os.path.dirname(self.config))
        with open(real, "w") as f:
            f.write("{}")
        os.chmod(real, 0o640)
        os.symlink(real, self.config)
        self.go("--go")
        self.assertTrue(os.path.islink(self.config))
        self.assertEqual(os.stat(real).st_mode & 0o777, 0o640)
        self.assertEqual(self.read_config()["mcpServers"][SERVER], self.entry)
        self.assertEqual([n for n in os.listdir(os.path.dirname(real))], ["mcp.json"])

    def test_an_invalid_config_is_left_alone_and_reported(self):
        for text in ("{not json", "[]", '{"mcpServers": []}', '"x"'):
            self.write_config(text)
            before = snapshot(self.home)
            code, out, _ = self.go("--go")
            self.assertEqual(code, 3, text)
            self.assertIn(self.config, out)
            self.assertIn("Missing, and", out)
            self.assertEqual(snapshot(self.home), before)

    def test_a_config_that_cannot_be_read_is_never_taken_for_an_empty_one(self):
        self.write_config('{"mcpServers": {"mine": {"command": "x"}}}')
        real = open

        def refuse(path, *args, **kwargs):
            if path == self.config:
                raise PermissionError(13, "Permission denied", path)
            return real(path, *args, **kwargs)
        before = snapshot(self.home)
        with mock.patch("builtins.open", refuse), mock.patch("io.open", refuse):
            code, out, _ = self.go("--go")
        self.assertEqual(code, 3)
        self.assertIn("mcp_config.json", out.split("Missing")[-1])
        self.assertEqual(snapshot(self.home), before)

    def test_a_config_that_breaks_after_the_list_is_a_failed_step_and_left_alone(self):
        run = self.machine.run

        def runner(cmd, env=None, timeout=60):
            if "--prefix" in cmd:
                self.write_config("{broken")
            return run(cmd, env=env, timeout=timeout)
        self.machine.run = runner
        code, _, err = self.go("--go")
        self.assertEqual(code, 1)
        self.assertIn("mcp_config.json", err)
        with open(self.config) as f:
            self.assertEqual(f.read(), "{broken")

    def test_text_in_other_languages_and_a_byte_order_mark_are_kept(self):
        os.makedirs(os.path.dirname(self.config))
        with open(self.config, "wb") as f:
            f.write(b"\xef\xbb\xbf" + '{"mcpServers": {"à®¤": {"command": "é"}}}'.encode("utf-8"))
        self.assertEqual(self.go("--go")[0], 4)
        self.assertEqual(self.read_config()["mcpServers"]["à®¤"], {"command": "é"})

    def test_our_entry_right_means_no_step_and_wrong_means_an_update(self):
        self.write_config(json.dumps({"mcpServers": {SERVER: self.entry}}))
        self.go("--go")  # installs; the entry is right now
        _, out, _ = self.go()
        self.assertNotIn(self.config, out)
        stale = dict(self.entry, args=["old.js"])
        self.write_config(json.dumps({"mcpServers": {SERVER: stale, "keep": {}}}))
        code, out, _ = self.go()
        self.assertEqual(code, 3)
        self.assertIn("updates our own entry", out)
        self.go("--go")
        self.assertEqual(self.read_config()["mcpServers"], {SERVER: self.entry, "keep": {}})


class OtherAgentsTest(SetupTest):
    def setUp(self):
        SetupTest.setUp(self)
        self.args = [NODE, self.js, "--userDataDir", self.profile, "--no-usage-statistics"]

    def test_codex_adds_the_server(self):
        self.assertEqual(self.go("--agent", "codex", "--go")[0], 4)
        self.assertEqual(self.machine.mcp["codex"], [
            "/bin/codex", "mcp", "add", SERVER, "--env",
            "CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1", "--"] + self.args)
        self.assertFalse(os.path.exists(self.config))

    def test_claude_code_adds_the_server_for_the_user(self):
        self.assertEqual(self.go("--agent", "claude-code", "--go")[0], 4)
        self.assertEqual(self.machine.mcp["claude"], [
            "/bin/claude", "mcp", "add", "--scope", "user", SERVER, "-e",
            "CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1", "--"] + self.args)

    def test_a_server_that_is_right_is_left_and_a_different_one_is_removed_first(self):
        self.go("--agent", "codex", "--go")
        self.machine.calls[:] = []
        code, out, _ = self.go("--agent", "codex")
        self.assertEqual((code, self.machine.ran("add"), self.machine.ran("remove")),
                         (4, [], []))
        self.machine.mcp["codex"] = ["/bin/codex", "old"]
        code, out, _ = self.go("--agent", "codex")
        self.assertEqual(code, 3)
        self.assertEqual(self.machine.ran("remove"), [])  # the plan only looks
        self.go("--agent", "codex", "--go")
        mcp = [c[1:3] for c in self.machine.calls if c[1] == "mcp" and c[2] != "get"]
        self.assertEqual(mcp, [["mcp", "remove"], ["mcp", "add"]])
        self.go("--agent", "claude-code", "--go")
        self.machine.mcp["claude"] = ["/bin/claude", "old"]
        self.go("--agent", "claude-code", "--go")
        self.assertIn(["/bin/claude", "mcp", "remove", "--scope", "user", SERVER],
                      self.machine.calls)

    def test_the_other_agent_with_a_browser_is_ready(self):
        self.packages_ready()
        self.assertEqual(self.go("--agent", "other", "--browser", "yes")[0], 0)


class FailureTest(SetupTest):
    def test_each_failing_step_stops_at_once_and_says_so(self):
        for fail in ("venv", "pip", "npm", "add"):
            self.setUp()
            self.machine.fails.add(fail)
            agent = "codex" if fail == "add" else "antigravity"
            code, out, err = self.go("--agent", agent, "--go")
            self.assertEqual(code, 1, fail)
            self.assertIn("went wrong", err)
            self.assertIn("last line", err)
            self.assertIn("No report can be made", err)
            if fail == "venv":
                self.assertEqual(self.machine.ran("install"), [])
                self.assertFalse(os.path.exists(preflight.skill_environment()))
            if fail == "pip":
                self.assertEqual(self.machine.ran("npm"), [])

    def test_a_failed_new_environment_is_removed_but_an_old_one_is_not(self):
        env = preflight.skill_environment()
        self.machine.fails.add("venv")
        self.go("--go")
        self.assertFalse(os.path.exists(env))
        os.makedirs(env)
        open(os.path.join(env, "keep.txt"), "w").close()
        self.go("--go")  # no pyvenv.cfg: not touched
        self.assertTrue(os.path.exists(os.path.join(env, "keep.txt")))

    def test_a_missing_program_or_a_timeout_is_a_failed_step_not_a_traceback(self):
        self.packages_ready()
        self.machine.fails.add("missing:npm")
        code, _, err = self.go("--go")
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("No report can be made", err)

    def test_the_real_runner_turns_a_missing_program_and_a_timeout_into_a_result(self):
        code, output = setup_skill.run_command([os.path.join(self.root, "nope")])
        self.assertIsNone(code)
        self.assertIn("nope", output)
        code, output = setup_skill.run_command([sys.executable, "-c", "import time; time.sleep(5)"],
                                               timeout=0.2)
        self.assertIsNone(code)
        self.assertIn("did not finish", output)
        code, output = setup_skill.run_command([sys.executable, "-c", "print('hi')"])
        self.assertEqual((code, output.strip()), (0, "hi"))


class EnvironmentTest(SetupTest):
    def make_env(self, config=True, healthy=True):
        env = preflight.skill_environment()
        os.makedirs(os.path.join(env, "bin"))
        open(os.path.join(env, "bin", "python"), "w").close()
        if config:
            open(os.path.join(env, "pyvenv.cfg"), "w").close()
        self.machine.healthy = healthy

    def test_a_broken_environment_is_made_again(self):
        self.make_env(healthy=False)
        _, out, _ = self.go()
        self.assertIn("again", out)
        self.go("--go")
        self.assertIn([sys.executable, "-m", "venv", "--clear", preflight.skill_environment()],
                      self.machine.calls)

    def test_a_broken_folder_without_pyvenv_cfg_is_not_touched(self):
        self.make_env(config=False, healthy=False)
        before = snapshot(preflight.skill_environment())
        code, out, _ = self.go("--go")
        self.assertEqual(code, 3)
        self.assertIn("will not touch", out)
        self.assertEqual(snapshot(preflight.skill_environment()), before)

    def test_a_healthy_environment_only_gets_the_packages(self):
        self.make_env()
        self.go("--go")
        self.assertEqual(self.machine.ran("venv"), [])
        self.assertEqual(len(self.machine.ran("install")), 2)  # pip and npm


class ProfileTest(SetupTest):
    def test_an_existing_profile_keeps_every_other_key(self):
        path = os.path.join(self.profile, "Default", "Preferences")
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            json.dump({"download": {"default_directory": "/x", "other": 1}, "keep": [1]}, f)
        self.go("--go")
        with open(path) as f:
            preferences = json.load(f)
        self.assertEqual(preferences["keep"], [1])
        self.assertEqual(preferences["download"]["other"], 1)
        self.assertEqual(preferences["download"]["default_directory"],
                         os.path.join(self.cache, "downloads"))

    def test_a_profile_with_an_odd_section_is_repaired_not_a_crash(self):
        path = os.path.join(self.profile, "Default", "Preferences")
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write('{"download": 7, "plugins": null}')
        self.assertEqual(self.go("--go")[0], 4)
        with open(path) as f:
            self.assertTrue(json.load(f)["plugins"]["always_open_pdf_externally"])

    def test_a_right_profile_is_no_step(self):
        self.go("--go")
        _, out, _ = self.go()
        self.assertNotIn("Chrome profile", out)


if __name__ == "__main__":
    unittest.main()
