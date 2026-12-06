# Changelog

## 0.1.0 (2026-12-07)

First release.

- Reads a Claude Code plugin or skill folder as text and prints a plain-English report. Nothing in the folder is run, and nothing is downloaded.
- Reports the plugin's name, version and description from `.claude-plugin/plugin.json`.
- Lists skills, commands, agents and `bin/` programs, following any extra paths in `plugin.json`.
- Lists every hook (event, matcher, type, and what it runs), MCP server, LSP server and background monitor, from their default files and from `plugin.json`.
- Finds shell commands (`curl`, `wget`, `rm`, `sudo`, `chmod`, `ssh`, `eval`, `base64`, download-then-run chains), web addresses, secret-looking files and environment variable names, and unusual phrasing that tries to change how Claude follows instructions. Each finding lists its file and line.
- `--json` prints the same facts for other programs.
- Never gives a verdict. Every report ends with: "This report lists what was found. It is not a security guarantee."
