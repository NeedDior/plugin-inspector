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
- Step 4: pattern finders. `patterns.py` reads every text file through the safe reader and lists, with file and line: shell commands (curl, wget, rm, sudo, chmod, ssh, eval, base64, and download-then-run chains like `curl ... | sh`), web addresses, secret-looking files (`~/.ssh`, `.env`, `~/.aws`, ...) and secret-looking environment variable names, and "unusual phrasing" in markdown that tries to change how Claude follows instructions. 101 tests pass, 1 skipped.
- Step 5: the finished report. `inspection.py` runs every check once and keeps the results together; `report.py` turns them into sections (about, at a glance, what it adds, hooks, MCP servers, shell commands, web addresses, secret-looking references, unusual phrasing, notes, not read) and ends with the footer. Findings are grouped by file and line, so one line with three findings is shown once. Hidden terminal codes and invisible Unicode characters in plugin text are shown as visible codes. The CLI is now a few lines long. 111 tests pass, 1 skipped.
- Step 6: `--json`. `report.format_json` writes the same facts as the text report, plus a `schema_version` so other programs can tell if the shape ever changes, and the disclaimer as a field. No verdict fields. 123 tests pass, 1 skipped.
- Final step for version 0.1: rewrote the README. It has a centered header with an original "Plugin Facts" label image, badges, jump links, a before/after table (a real `hooks.json` next to the real report), one main command, tables of what it reports and what it does not do, real example output, the JSON keys, exit codes, and how the code is organized.
- Released version 0.1.0: set the version number, added `CHANGELOG.md` and a "Using it with Claude Code" README section, tagged the commit `v0.1.0`, and published a GitHub release.

**What broke**
- Nothing failed this step. The design choice that prevented trouble: a manifest path like `../elsewhere` is refused, so a plugin cannot make the inspector list files outside its own folder.
- Step 3 tests all passed on the first run, because each broken-input case (wrong types, missing keys, invalid JSON) was written as a test alongside the code.
- Running the tool on its own project folder showed that each list stops at 200 findings, so the header said "200" when the real count was 1,424. That number was not a lie, but it was not the truth either. The report now shows the real total and says the list was shortened.
- Two Step 5 tests guessed how many dots the "At a glance" lines would have, and guessed wrong. The tests now check the label and the number, which is what matters, instead of the exact spacing.
- In Step 6 a backslash got lost while editing (`"
"` turned into a real line break), so the file would not even load. Running the tool right after the edit showed the error at once, before any test.

**What I learned**
- In `plugin.json`, `skills` adds folders to the default one, but `commands` and `agents` replace it. A tool that only looked in `commands/` could miss a plugin's real commands.
- Files in `bin/` matter: while the plugin is on, Claude can run them by name, like any installed program.
- Sorting files by their path (text) is easier to test than looking at the disk again and again: the tests can build a tiny fake folder and check the result.
- Environment variable values in MCP settings can be secrets, so the report shows only their names.
- Commands are shown exactly as written, placeholders like `${CLAUDE_PLUGIN_ROOT}` included. Filling them in would mean guessing, and the report must only state facts.
- Every pattern needs tests for what it must NOT match too, like `~/.ssh` (a folder) versus `ssh` (a command), or `process.env` versus a `.env` file. A finder that flags everything is as useless as one that flags nothing.
- A regex works on text, so it cannot know intent. That is why the report says "found", never "dangerous".
- A report printed to a terminal is itself an attack surface. Text like `[2K` can erase a line on screen, so a plugin could hide a finding. Every piece of plugin text goes through `clean()` before it is printed.
- Keeping "finding things" and "printing things" in separate modules means the next step (`--json`) only needs a new printer, not new checks.
- JSON with `ensure_ascii=True` writes hidden characters as escapes like ``. A terminal shows them harmlessly, and a program reading the JSON still gets the exact original text.
- A missing value is written as `null`, not left out, so programs can rely on every key being there.
- A README is a promise. Every example in ours is copied from real output, and the "What it does not do" table is as important as the feature list.
- A version number has rules: Python accepts `0.1.0` or `0.1.0a1` (alpha), but not `0.a`. A git tag marks the exact commit that is version 0.1.0, so anyone can get that version back later.
- Rewriting history and force-pushing changes the branch, but GitHub still keeps a log of earlier pushes, and old commits stay reachable by their ID for a while. Before making the repository public, it was recreated on GitHub and the clean history pushed again, so the public log starts at version 0.1.0.
