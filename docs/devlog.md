# Devlog

## 2026-12-06: Session 1

**What we built**
- Read the official plugin docs and wrote a plan.
- Step 0: project setup. Git repo, `pyproject.toml`, `CLAUDE.md`, README, MIT license, and a command-line skeleton that checks the folder exists. Four tests.

**What broke**
- Python was not installed. Typing `python` only opened a Windows Store shortcut. Installed Python 3.12 with `winget`.
- Windows Application Control blocked the `plugin-inspector.exe` launcher that pip creates. We run the tool with `python -m plugin_inspector` instead, and left the Windows protection on.

**What I learned**
- A plugin's `plugin.json` is optional; only `name` is required if it exists.
- Hooks and MCP servers can be set up in three places (their own file, inside `plugin.json`, or a file `plugin.json` points to), so the inspector must read all three.
- A virtual environment (`.venv`) is a private copy of Python for one project, so its tools don't mix with other projects.
- The exit code must never depend on findings, or it becomes a hidden verdict.
