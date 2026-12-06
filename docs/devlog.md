# Devlog

## 2026-12-06: Session 1

**What we built**
- Read the official plugin docs and wrote a plan.
- Step 0: project setup. Git repo, `pyproject.toml`, README, MIT license, and a command-line skeleton that checks the folder exists. Four tests.
- Created a private GitHub repo and pushed the first commit.
- Step 1: reading `plugin.json`. Added `reader.py` (the only code allowed to open plugin files: skips big, binary and outside-the-folder files), `manifest.py` (name, version, description, with friendly notes for missing or broken files), three fake test plugins in `tests/fixtures/`, and `test_safety.py`, which checks our own code never imports or calls anything that could run programs or use the network. 26 tests pass, 1 skipped.

**What broke**
- The new safety test failed on its first run. It flagged our own function `read_text`, because Python's built-in file-opening method has the same name. We renamed ours to `safe_read`. The test did its job.
- The symlink test is skipped on this computer: Windows only lets normal users create symlinks in Developer Mode. The "outside the folder" check is still tested with a `..` path.
- Python was not installed. Typing `python` only opened a Windows Store shortcut. Installed Python 3.12 with `winget`.
- Windows Application Control blocked the `plugin-inspector.exe` launcher that pip creates. We run the tool with `python -m plugin_inspector` instead, and left the Windows protection on.

**What I learned**
- A plugin's `plugin.json` is optional; only `name` is required if it exists.
- Hooks and MCP servers can be set up in three places (their own file, inside `plugin.json`, or a file `plugin.json` points to), so the inspector must read all three.
- A virtual environment (`.venv`) is a private copy of Python for one project, so its tools don't mix with other projects.
- The exit code must never depend on findings, or it becomes a hidden verdict.
- Putting all file reading in one module means the safety rules live in one place, and a test can check that no other module opens files.
- `ast` lets a test read code's structure, so it can tell the difference between the text "eval" and actually calling `eval()`.

## 2026-12-07: Session 2

**What we built**
- Cleaned up the commit history and kept local-only notes out of the repo.
- Step 2: listing what a plugin adds. `reader.list_files` walks the folder once, by name only, without following links that leave the folder and without entering `.git`. `components.py` sorts the files into skills, commands, agents and `bin/` programs, and notes which setup files (hooks, MCP, LSP, monitors) exist. It follows the manifest's own `skills`, `commands` and `agents` paths, but refuses paths that leave the folder. 42 tests pass, 1 skipped.
- Step 3: reading what runs. `config.py` lists every hook (event, matcher, type, what it runs), every MCP and LSP server (command and arguments, or web address), and background monitors, each with its source file. It reads `hooks/hooks.json`, `.mcp.json`, `.lsp.json`, `monitors/monitors.json`, and whatever `plugin.json` adds inline or by path. 60 tests pass, 1 skipped.

**What broke**
- Nothing failed this step. The design choice that prevented trouble: a manifest path like `../elsewhere` is refused, so a plugin cannot make the inspector list files outside its own folder.
- Step 3 tests all passed on the first run, because each broken-input case (wrong types, missing keys, invalid JSON) was written as a test alongside the code.

**What I learned**
- In `plugin.json`, `skills` adds folders to the default one, but `commands` and `agents` replace it. A tool that only looked in `commands/` could miss a plugin's real commands.
- Files in `bin/` matter: while the plugin is on, Claude can run them by name, like any installed program.
- Sorting files by their path (text) is easier to test than looking at the disk again and again: the tests can build a tiny fake folder and check the result.
- Environment variable values in MCP settings can be secrets, so the report shows only their names.
- Commands are shown exactly as written, placeholders like `${CLAUDE_PLUGIN_ROOT}` included. Filling them in would mean guessing, and the report must only state facts.
