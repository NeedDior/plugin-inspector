# plugin-inspector

An "ingredients label" for Claude Code plugins.

`plugin-inspector` reads a Claude Code plugin or skill folder **before you install it** and prints a plain-English list of what it would do on your computer: which hooks it runs, which MCP servers it starts, which shell commands and web addresses appear in its files, and more. Each item names the file it came from.

> **Status:** early development (version 0.1 in progress). Not ready for use yet.

## What it does not do
- It does **not** say whether a plugin is safe. It lists facts; you decide.
- It does **not** run, import, or execute anything from the folder. It reads files as text.
- It does **not** connect to the internet.
- It can miss things. Code can hide what it does in ways a text reader cannot see. A short report does not mean a plugin is harmless.

## Usage
```
plugin-inspector <path-to-plugin-folder>
plugin-inspector <path-to-plugin-folder> --json
```
If your system blocks the `plugin-inspector` launcher, `python -m plugin_inspector <path>` works the same way.

## Development
Requires Python 3.10 or newer.
```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

## License
MIT. See [LICENSE](LICENSE).
