# Setting up the browser

Read this when `setup_skill.py` prints a list, or when the browser does not appear afterwards. SKILL.md, Step 0, has the order of work. The skill works with any browser the agent already has; this setup is only for an agent with none.

## What the setup makes

| What | Where | Why |
|---|---|---|
| Python environment with the packages | `.venvs/indian-bond-analyzer` in the home folder | Every project and agent finds it there |
| The browser helper `chrome-devtools-mcp`, one fixed version | `.cache/indian-bond-analyzer/browser` in the home folder | It lets the agent drive Google Chrome |
| A Chrome profile of its own | `.cache/indian-bond-analyzer/chrome-profile` | The Reader's own Chrome, sign-ins and history are never used. PDFs are saved without a question for each file |
| A folder for documents on their way to the project | `.cache/indian-bond-analyzer/downloads` | `downloads.py` empties it into the project |
| One entry, `indian-bond-browser`, in the agent's own configuration | See each agent below | Other entries stay as they are |

The helper is started with its usage statistics switched off. Never replace the fixed version with the newest one.

## What the script cannot install

Offer these in the same single question. Work out the operating system yourself. If an installer needs the computer's password, the Reader types it: never ask for it in the chat.

- **Python 3.12 or newer:** python.org, or the system's package manager. If there is no Python at all, the setup check cannot start either: say so, look for a browser and the other items yourself, and put everything in the one question. On Debian and Ubuntu the package `python3-venv` is needed too.
- **Node.js** (20.19 or newer in version 20, 22.12 or newer in version 22, or 23 and newer): nodejs.org, or the package manager (`brew install node`, `winget install OpenJS.NodeJS.LTS`). The version in an older Linux system may be too old: check it with `node --version`.
- **Google Chrome:** google.com/chrome, or the package manager (`brew install --cask google-chrome`, `winget install Google.Chrome`). Chromium is not enough.

Then run the setup command again with `--go`.

## Antigravity

`--agent antigravity`. The entry goes in `.gemini/config/mcp_config.json` in the home folder. The tools do not appear in the chat that is open: the Reader opens a new chat, and restarts the app if they are missing there. If they are still missing, open **Additional Options (...) > MCP Servers** and look for `indian-bond-browser` and its error.

If the setup says that the configuration file cannot be read, do not repair it yourself: show the Reader the message.

## Codex

`--agent codex`. The ChatGPT desktop app has a browser of its own, the Browser plugin: if its tools are missing, ask the Reader to turn the plugin on in the app's settings, then open a new chat. In the terminal, the setup uses `codex mcp add`.

## Claude Code

`--agent claude-code`. The desktop app has a browser of its own (the Browser pane), and Claude in Chrome counts too: if neither is there, ask the Reader to turn one on in the app, then open a new chat. In the terminal, the setup uses `claude mcp add`; `claude --chrome` also gives a browser.

## Any other agent

`--agent other`. It must bring its own browser: the setup knows only the three agents above. Without one, stop: no report.

## If Chrome still asks where to save a file

Then the agent is using another browser helper that was there before, not the one from this setup. The report can still be made. To avoid the question, the Reader can remove that helper from the agent's configuration, and the next run offers this setup.

## Undoing it

Delete the `indian-bond-browser` entry from the agent's configuration, and the folders `.cache/indian-bond-analyzer` and `.venvs/indian-bond-analyzer` in the home folder.
