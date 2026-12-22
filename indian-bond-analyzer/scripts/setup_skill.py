"""Set up the skill once: its Python packages and, for an agent with no browser, a browser.

    python3 setup_skill.py --agent {antigravity,codex,claude-code,other} --browser {yes,no} [--go]

--browser says whether the agent sees browser tools in its own chat (a script cannot see that).
Without --go nothing is changed: a plain list of what would be done is printed. With --go
exactly the steps of that same list are done, and nothing else. Never installs into the system
Python, never uses npx or @latest. Must parse on old Pythons, like preflight.py.

Exit codes: 0 ready, go on; 1 a step failed; 2 usage error; 3 setup is needed (list printed,
nothing changed) or something this script cannot install is missing; 4 everything is set up but
this chat has no browser tools yet, so a new chat is needed.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import downloads  # noqa: E402
import preflight  # noqa: E402

DEFAULT_REQUIREMENTS = os.path.join(os.path.dirname(HERE), "requirements.txt")
BROWSER_PACKAGE = "chrome-devtools-mcp"
BROWSER_VERSION = "1.17.0"
SERVER_NAME = "indian-bond-browser"
SERVER_ENV = {"CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS": "1"}
EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_NEEDED, EXIT_NEW_CHAT = 0, 1, 2, 3, 4
INSTALL_SECONDS = 600
PREFERENCES = (("download", "default_directory"), ("download", "prompt_for_download"),
               ("download", "directory_upgrade"), ("plugins", "always_open_pdf_externally"))
NEW_CHAT = (
    "Everything is installed, but this chat has no browser tools yet. Open a new chat and type "
    "the same line again. If the browser is still missing there, restart the app once and type "
    "it again. If it is missing after that, the browser could not start and no report can be "
    "made."
)


def running_version():
    return tuple(sys.version_info)[:3]


def has_ensurepip():
    return importlib.util.find_spec("ensurepip") is not None


def run_command(cmd, env=None, timeout=60):
    """Run a command: (exit code, output). Exit code None when it cannot start or times out."""
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True,
                              errors="replace", env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "{} did not finish in {} seconds".format(cmd[0], timeout)
    except (OSError, ValueError) as error:
        return None, "{}: {}".format(cmd[0], error)
    return done.returncode, done.stdout


class Tools(object):
    """The things this script uses outside itself; tests replace them."""

    def __init__(self, runner, which, platform, requirements):
        self.runner = runner or run_command
        self.which = which or shutil.which
        self.platform = platform or sys.platform
        self.requirements = requirements or DEFAULT_REQUIREMENTS


class Plan(object):
    def __init__(self):
        self.steps = []    # (plain-English text, action: returns None or the failure output)
        self.missing = []  # what this script cannot install
        self.python = None


def browser_folder():
    return os.path.join(downloads.cache_folder(), "browser")


def profile_folder():
    return os.path.join(downloads.cache_folder(), "chrome-profile")


def _package_folder():
    return os.path.join(browser_folder(), "node_modules", BROWSER_PACKAGE)


def _json_file(path):
    """(data, problem). A missing or empty file is an empty object; one that is there but
    cannot be read is a problem, so that it is never written over."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        data = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        return {}, None
    except OSError as error:
        return None, "cannot be read ({})".format(error.strerror or error)
    except ValueError:
        return None, "is not valid JSON"
    return (data, None) if isinstance(data, dict) else (None, "does not hold a JSON object")


def _write_json(path, data):
    """Write atomically, through a link to the real file, keeping the file mode."""
    real = os.path.realpath(path)
    folder = os.path.dirname(real)
    os.makedirs(folder, exist_ok=True)
    mode = os.stat(real).st_mode & 0o777 if os.path.exists(real) else None
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".setup-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        if mode is not None:
            os.chmod(temp, mode)
        os.replace(temp, real)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise


def _attempt(function):
    """Run an action that writes files: None when it worked, else what went wrong."""
    try:
        function()
    except (IOError, OSError) as error:
        return str(error)
    return None


# Python part

def _env_python(tools):
    return preflight.skill_python() or os.path.join(
        preflight.skill_environment(), *(("Scripts", "python.exe") if tools.platform == "win32"
                                         else ("bin", "python")))


def _passes(python, tools):
    code = ("import sys; sys.path.insert(0, {!r}); import preflight; "
            "sys.exit(1 if preflight.check(sys.version_info, {!r}) else 0)")
    return tools.runner([python, "-c", code.format(HERE, tools.requirements)])[0] == 0


def _make_environment(clear, tools):
    folder = preflight.skill_environment()
    new = not os.path.exists(folder)
    cmd = [sys.executable, "-m", "venv"] + (["--clear"] if clear else []) + [folder]
    code, output = tools.runner(cmd, timeout=INSTALL_SECONDS)
    if code != 0 and new and os.path.isdir(folder):
        shutil.rmtree(folder, True)  # only the half-made folder this run created
    return None if code == 0 else output


def _install_packages(tools):
    cmd = [_env_python(tools), "-m", "pip", "install", "-r", tools.requirements]
    code, output = tools.runner(cmd, timeout=INSTALL_SECONDS)
    return None if code == 0 else output


def _plan_python(plan, tools):
    if not preflight.check(running_version(), tools.requirements):
        plan.python = sys.executable
        return
    folder = preflight.skill_environment()
    python = preflight.skill_python()
    if python and _passes(python, tools):
        plan.python = python
        return
    try:
        pins = preflight._read_pins(tools.requirements)[0]
    except (IOError, OSError) as error:
        plan.missing.append("The requirements file cannot be read: {}".format(error))
        return
    healthy = python and tools.runner([python, "-c", "import sys, pip; sys.exit(0 if "
                                       "sys.version_info[:2] >= {!r} else 1)".format(
                                           preflight.MIN_PYTHON)])[0] == 0
    make = None  # None, "new" or "again"
    if not healthy:
        if not os.path.exists(folder):
            make = "new"
        elif os.path.isfile(os.path.join(folder, "pyvenv.cfg")):
            make = "again"
        else:
            plan.missing.append('"{}" exists and is not a virtual environment made by Python, '
                                "so this script will not touch it.".format(folder))
            return
    if make:
        if running_version()[:2] < preflight.MIN_PYTHON:
            plan.missing.append(
                "Python {} or newer: this one is {} at \"{}\". Install it from "
                "https://www.python.org/downloads/ and run again.".format(
                    ".".join(str(n) for n in preflight.MIN_PYTHON),
                    ".".join(str(n) for n in running_version()), sys.executable))
        if not has_ensurepip():
            plan.missing.append("The ensurepip module of this Python. On Debian and Ubuntu "
                                "install the package python3-venv.")
        plan.steps.append((
            'Make the virtual environment "{}"{} with the Python at "{}".'.format(
                folder, " again, because its Python is too old or broken" if make == "again"
                else "", sys.executable),
            lambda: _make_environment(make == "again", tools)))
    plan.steps.append((
        'Install the packages {} from "{}" into that environment ("{}"), and only there.'.format(
            ", ".join("{}=={}".format(*pin) for pin in pins) or "(none)", tools.requirements,
            folder),
        lambda: _install_packages(tools)))


# Browser part

def _node_fine(version):
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", version)
    if not found:
        return False
    major, minor = int(found.group(1)), int(found.group(2))
    return (major, minor) >= (23, 0) or (major == 20 and minor >= 19) or \
        (major == 22 and minor >= 12)


def _chrome_found(tools):
    if tools.platform == "win32":
        bases = [os.environ.get(name) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)",
                                                   "LOCALAPPDATA")]
        paths = [os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
                 for base in bases if base]
    elif tools.platform == "darwin":
        paths = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    else:
        paths = ["/opt/google/chrome/chrome", "google-chrome", "google-chrome-stable"]
    return any(tools.which(path) for path in paths)


def _installed_script():
    """The server's script when the right version is installed, else None."""
    data, problem = _json_file(os.path.join(_package_folder(), "package.json"))
    bin_ = data.get("bin") if data else None
    if not data or data.get("version") != BROWSER_VERSION or not isinstance(bin_, dict):
        return None
    script = bin_.get(BROWSER_PACKAGE)
    path = os.path.join(_package_folder(), script) if isinstance(script, str) else None
    return path if path and os.path.isfile(path) else None


def _install_browser(node, npm, tools):
    env = dict(os.environ)
    env["PATH"] = os.path.dirname(node) + os.pathsep + env.get("PATH", "")
    cmd = [npm, "install", "--prefix", browser_folder(), "--ignore-scripts", "--no-audit",
           "--no-fund", "--no-save", "{}@{}".format(BROWSER_PACKAGE, BROWSER_VERSION)]
    code, output = tools.runner(cmd, env=env, timeout=INSTALL_SECONDS)
    if code == 0 and not _installed_script():
        return "The browser helper is not in {} after the install.".format(browser_folder())
    return None if code == 0 else output


def _object(path):
    """The JSON object in path, read again just before it is changed."""
    data, problem = _json_file(path)
    if data is None:
        raise OSError('The file "{}" {}; it was left as it is.'.format(path, problem))
    return data


def _wanted_preferences():
    return {"download": {"default_directory": downloads.browser_downloads(),
                         "prompt_for_download": False, "directory_upgrade": True},
            "plugins": {"always_open_pdf_externally": True}}


def _profile_right(preferences):
    wanted = _wanted_preferences()
    return all(isinstance(preferences.get(a), dict) and preferences[a].get(b) == wanted[a][b]
               for a, b in PREFERENCES)


def _set_up_profile(path):
    preferences = _object(path)
    for section, values in _wanted_preferences().items():
        if not isinstance(preferences.get(section), dict):
            preferences[section] = {}
        preferences[section].update(values)
    os.makedirs(downloads.browser_downloads(), exist_ok=True)
    _write_json(path, preferences)


def _server_command(node, script):
    return [node, script, "--userDataDir", profile_folder(), "--no-usage-statistics"]


def _register_in_file(path, node):
    data = _object(path)
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise OSError('The file "{}" has an mcpServers entry that is not an object.'.format(path))
    command = _server_command(node, _installed_script())
    servers[SERVER_NAME] = {"command": command[0], "args": command[1:], "env": dict(SERVER_ENV)}
    data["mcpServers"] = servers
    _write_json(path, data)


def _cli_state(tool, node, script, tools):
    """"ok", "add" (not registered) or "update" (registered differently)."""
    code, output = tools.runner([tool, "mcp", "get", SERVER_NAME])
    if code != 0:
        return "add"
    wanted = (node, script, profile_folder())
    return "ok" if all(wanted) and all(part in output for part in wanted) else "update"


def _register_with_cli(agent, tool, node, tools):
    script = _installed_script()
    state = _cli_state(tool, node, script, tools)
    if state == "ok":
        return None
    scope = ["--scope", "user"] if agent == "claude-code" else []
    env = ["{}={}".format(k, v) for k, v in sorted(SERVER_ENV.items())]
    commands = []
    if state == "update":
        commands.append([tool, "mcp", "remove"] + scope + [SERVER_NAME])
    flag = "-e" if agent == "claude-code" else "--env"
    commands.append([tool, "mcp", "add"] + scope + [SERVER_NAME] + [flag] + env + ["--"] +
                    _server_command(node, script))
    for command in commands:
        code, output = tools.runner(command)
        if code != 0:
            return output
    return None


def _registration(args, node, tools):
    """(steps, problem): the step that registers the server for this agent, if it needs one, or
    why this script cannot do that."""
    script = _installed_script()
    agent = args.agent
    if agent == "other":
        return [], ("A browser. This skill needs an agent with a browser; this script can set "
                    "one up for antigravity, codex and claude-code.")
    if agent == "antigravity":
        path = os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json")
        data, problem = _json_file(path)
        servers = data.get("mcpServers", {}) if data is not None else None
        if data is None or not isinstance(servers, dict):
            return [], ('The file "{}" {}; it was left as it is. Fix or move it and run '
                        "again.".format(path, problem or "has an mcpServers entry that is not "
                                        "an object"))
        command = _server_command(node, script)
        right = {"command": command[0], "args": command[1:], "env": SERVER_ENV}
        if script and servers.get(SERVER_NAME) == right:
            return [], None
        what = ("updates our own entry \"{}\" in".format(SERVER_NAME) if SERVER_NAME in servers
                else "adds the entry \"{}\" to".format(SERVER_NAME))
        return [(
            'Register the browser helper for antigravity: {} "{}". Other entries stay.'.format(
                what, path), lambda: _attempt(lambda: _register_in_file(path, node)))], None
    tool = tools.which("codex" if agent == "codex" else "claude")
    if not tool:
        return [], ("The {} command. If you use the {} desktop app, it has its own browser: "
                    "turn it on in the app's settings.".format(agent, agent))
    if script and _cli_state(tool, node, script, tools) == "ok":
        return [], None
    return [(
        "Register the browser helper with {}: runs \"{} mcp add {}\" (user scope), and first "
        "removes our own older entry of that name if there is one.".format(agent, tool,
                                                                          SERVER_NAME),
        lambda: _register_with_cli(agent, tool, node, tools))], None


def _plan_browser(plan, args, tools):
    node, npm = tools.which("node"), tools.which("npm")
    registration, problem = _registration(args, node, tools)
    if problem:
        plan.missing.append(problem)
        return
    if not node:
        plan.missing.append("Node.js 20.19 or newer (22.12 or newer on version 22). Install it "
                            "from https://nodejs.org/ and run again.")
    else:
        code, version = tools.runner([node, "--version"])
        if code != 0 or not _node_fine(version):
            plan.missing.append(
                "Node.js 20.19 or newer (22.12 or newer on version 22): found {} at \"{}\". "
                "Install it from https://nodejs.org/ and run again.".format(
                    version.strip() if code == 0 else "one that does not start", node))
    if not npm:
        plan.missing.append("npm (it comes with Node.js).")
    if not _chrome_found(tools):
        plan.missing.append("Google Chrome (Chromium does not count). Install it from "
                            "https://www.google.com/chrome/ and run again.")
    path = os.path.join(profile_folder(), "Default", "Preferences")
    preferences, problem = _json_file(path)
    if preferences is None:
        plan.missing.append('The Chrome profile file "{}" {}; it was left as it is.'.format(
            path, problem))
        return
    # The steps are listed also when something above is missing: the Reader is asked once, and
    # that one OK has to cover all of them.
    if not _installed_script():
        plan.steps.append((
            "Install the browser helper {} {} from npmjs.com (about 11 MB) into \"{}\", with "
            "install scripts switched off.".format(BROWSER_PACKAGE, BROWSER_VERSION,
                                                   browser_folder()),
            lambda: _install_browser(node, npm, tools)))
    if not (_profile_right(preferences) and os.path.isdir(downloads.browser_downloads())):
        plan.steps.append((
            'Make the skill\'s own Chrome profile "{}" save documents in "{}" without asking '
            "for each file (your own Chrome is not touched).".format(
                profile_folder(), downloads.browser_downloads()),
            lambda: _attempt(lambda: _set_up_profile(path))))
    plan.steps.extend(registration)


def make_plan(args, tools):
    """The one plan that the list shows and --go does."""
    plan = Plan()
    _plan_python(plan, tools)
    if args.browser == "no":
        _plan_browser(plan, args, tools)
    return plan


def _show(plan):
    lines = ["Setup is needed. Nothing was changed."]
    if plan.steps:
        lines.append("With your OK, these are done:")
        lines.extend("{}. {}".format(n, text) for n, (text, _) in enumerate(plan.steps, 1))
    lines.append("Public documents a run needs are saved in reports/downloads/<ISIN> of the "
                 "project and deleted after the report.")
    if plan.missing:
        lines.append("Missing, and this script cannot install it:")
        lines.extend("- " + item for item in plan.missing)
    return "\n".join(lines) + "\n"


def main(argv, runner=None, which=None, platform=None, requirements=None):
    parser = argparse.ArgumentParser(prog="setup_skill.py", allow_abbrev=False,
                                     description="Set up the skill once.")
    parser.add_argument("--agent", required=True,
                        choices=["antigravity", "codex", "claude-code", "other"])
    parser.add_argument("--browser", required=True, choices=["yes", "no"])
    parser.add_argument("--go", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else EXIT_USAGE
    tools = Tools(runner, which, platform, requirements)
    plan = make_plan(args, tools)
    if plan.missing or (plan.steps and not args.go):
        sys.stdout.write(_show(plan))
        return EXIT_NEEDED
    for text, action in plan.steps:
        problem = action()
        if problem is not None:
            sys.stderr.write("A setup step failed: {}\nLast lines of its output:\n{}\n"
                             "No report can be made.\n".format(
                                 text, "\n".join(str(problem).strip().splitlines()[-5:])))
            return EXIT_FAILED
    if args.browser == "no":
        sys.stdout.write(NEW_CHAT + "\n")
        return EXIT_NEW_CHAT
    python = plan.python or preflight.skill_python() or _env_python(tools)
    sys.stdout.write('Ready.\nPython with the packages (use it to read saved PDFs with '
                     'pypdf): "{}"\n'.format(python))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
