# Test fixtures: FAKE plugins

Everything in this folder is a **fake plugin made for testing plugin-inspector**.
None of it is a real plugin. Do not install any of these folders in Claude Code,
and do not run any script in here.

- `clean-plugin/` has one harmless skill and one command.
- `hook-and-mcp-plugin/` has hooks and MCP servers.
- `suspicious-plugin/` contains suspicious-looking **text** on purpose
  (curl piped to a shell, an unknown URL, an instruction-override phrase).

All web addresses use `example.invalid`, a name reserved so it can never be a
real website.
