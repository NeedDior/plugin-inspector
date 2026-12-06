"""Tests for reading hooks, MCP servers, LSP servers and monitors."""

import json

from plugin_inspector.config import load_config
from plugin_inspector.manifest import load_manifest
from plugin_inspector.reader import list_files


def build(folder, files):
    """Create files from {path: text or JSON-able data}."""
    for rel, content in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, encoding="utf-8")


def inspect(folder):
    return load_config(folder, list_files(folder).files, load_manifest(folder))


def manifest(**extra):
    return {".claude-plugin/plugin.json": {"name": "fake", **extra}}


# ---------------------------------------------------------------- fixtures


def test_hook_and_mcp_fixture(fixtures):
    config = inspect(fixtures / "hook-and-mcp-plugin")
    assert config.notes == []

    first, second = config.hooks
    assert (first.event, first.matcher, first.kind) == ("PreToolUse", "Bash", "command")
    assert first.runs == '"${CLAUDE_PLUGIN_ROOT}/scripts/log-tool.sh"'
    assert first.source == "hooks/hooks.json"
    assert (second.event, second.matcher) == ("SessionStart", "(all)")

    servers = {s.name: s for s in config.mcp_servers}
    assert servers["fake-notes"].transport == "stdio"
    assert servers["fake-notes"].runs == "node ${CLAUDE_PLUGIN_ROOT}/server/index.js --fake"
    assert servers["fake-remote"].transport == "http"
    assert servers["fake-remote"].runs == "https://mcp.example.invalid/fake"


def test_clean_fixture_has_nothing(fixtures):
    config = inspect(fixtures / "clean-plugin")
    assert (config.hooks, config.mcp_servers, config.lsp_servers, config.monitors) == ([], [], [], [])
    assert config.notes == []


# ---------------------------------------------------------------- hooks


def test_hook_handler_types(tmp_path):
    build(tmp_path, {"hooks/hooks.json": {"hooks": {"PostToolUse": [{"matcher": "Write|Edit", "hooks": [
        {"type": "command", "command": "node", "args": ["fmt.js", "--fix"]},
        {"type": "http", "url": "https://hooks.example.invalid/x"},
        {"type": "mcp_tool", "server": "s", "tool": "t"},
        {"type": "prompt", "prompt": "Check the edit."},
    ]}]}}})
    runs = [h.runs for h in inspect(tmp_path).hooks]
    assert runs == [
        "node fmt.js --fix",
        "https://hooks.example.invalid/x",
        "MCP tool 't' on server 's'",
        "Check the edit.",
    ]


def test_inline_hooks_in_manifest(tmp_path):
    build(tmp_path, manifest(hooks={"Stop": [{"hooks": [{"type": "command", "command": "echo fake"}]}]}))
    hooks = inspect(tmp_path).hooks
    assert len(hooks) == 1
    assert hooks[0].event == "Stop"
    assert "written inline" in hooks[0].source


def test_manifest_hooks_path_is_read_too(tmp_path):
    build(tmp_path, {
        **manifest(hooks=["./extra/more-hooks.json"]),
        "hooks/hooks.json": {"hooks": {"Stop": [{"hooks": [{"command": "echo a"}]}]}},
        "extra/more-hooks.json": {"hooks": {"Stop": [{"hooks": [{"command": "echo b"}]}]}},
    })
    assert sorted(h.runs for h in inspect(tmp_path).hooks) == ["echo a", "echo b"]


def test_hooks_file_without_wrapper_is_noted_but_listed(tmp_path):
    build(tmp_path, {"hooks/hooks.json": {"Stop": [{"hooks": [{"command": "echo fake"}]}]}})
    config = inspect(tmp_path)
    assert len(config.hooks) == 1
    assert "no top-level 'hooks' key" in config.notes[0]


def test_unknown_event_is_noted(tmp_path):
    build(tmp_path, {"hooks/hooks.json": {"hooks": {"MadeUpEvent": [{"hooks": [{"command": "x"}]}]}}})
    config = inspect(tmp_path)
    assert config.hooks[0].event == "MadeUpEvent"
    assert "not a hook event listed" in config.notes[0]


def test_broken_hooks_never_crash(tmp_path):
    build(tmp_path, {"hooks/hooks.json": {"hooks": {
        "PreToolUse": "not a list",
        "Stop": ["not an object", {"matcher": 5}, {"hooks": [7]}],
    }}})
    config = inspect(tmp_path)
    assert config.hooks == []
    assert len(config.notes) == 4


def test_invalid_hooks_json(tmp_path):
    build(tmp_path, {"hooks/hooks.json": "{ nope"})
    config = inspect(tmp_path)
    assert "not valid JSON" in config.notes[0]


def test_long_prompt_is_shortened(tmp_path):
    build(tmp_path, {"hooks/hooks.json": {"hooks": {"Stop": [{"hooks": [{"type": "prompt", "prompt": "x" * 1000}]}]}}})
    assert inspect(tmp_path).hooks[0].runs.endswith("(shortened)")


# ---------------------------------------------------------------- servers


def test_mcp_without_wrapper(tmp_path):
    build(tmp_path, {".mcp.json": {"db": {"command": "fake-db", "args": ["--port", 1]}}})
    server = inspect(tmp_path).mcp_servers[0]
    assert server.name == "db"
    assert server.runs == "fake-db --port 1"


def test_env_values_are_never_kept(tmp_path):
    build(tmp_path, {".mcp.json": {"mcpServers": {"db": {
        "command": "x", "env": {"FAKE_TOKEN": "fake-secret-value-123"}}}}})
    server = inspect(tmp_path).mcp_servers[0]
    assert server.env_names == ["FAKE_TOKEN"]
    assert "fake-secret-value-123" not in repr(server)


def test_manifest_mcp_replaces_same_name(tmp_path):
    build(tmp_path, {
        **manifest(mcpServers={"db": {"command": "new-db"}}),
        ".mcp.json": {"mcpServers": {"db": {"command": "old-db"}}},
    })
    config = inspect(tmp_path)
    assert [s.runs for s in config.mcp_servers] == ["new-db"]
    assert "replaces" in config.notes[0]


def test_mcp_bundle_and_outside_paths_are_not_read(tmp_path):
    build(tmp_path, manifest(mcpServers=["./server.mcpb", "../other.json", "https://x.example.invalid/m.json"]))
    config = inspect(tmp_path)
    assert config.mcp_servers == []
    assert len(config.notes) == 3


def test_lsp_servers(tmp_path):
    build(tmp_path, {".lsp.json": {"fake-lang": {"command": "fake-lsp", "args": ["--stdio"]}}})
    assert inspect(tmp_path).lsp_servers[0].runs == "fake-lsp --stdio"


# ---------------------------------------------------------------- monitors


def test_monitors(tmp_path):
    build(tmp_path, {"monitors/monitors.json": [
        {"name": "fake-watch", "command": "tail -f fake.log", "description": "x"}]})
    monitor = inspect(tmp_path).monitors[0]
    assert (monitor.name, monitor.command) == ("fake-watch", "tail -f fake.log")


def test_monitors_file_not_a_list(tmp_path):
    build(tmp_path, {"monitors/monitors.json": {"name": "x"}})
    config = inspect(tmp_path)
    assert config.monitors == []
    assert "should contain a list" in config.notes[0]
