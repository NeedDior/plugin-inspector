"""Tests for --json output."""

import json

import pytest

from plugin_inspector.cli import EXIT_OK, main
from plugin_inspector.inspection import inspect_folder
from plugin_inspector.report import FOOTER, JSON_SCHEMA_VERSION, format_json

TOP_LEVEL_KEYS = {
    "schema_version", "tool", "folder", "plugin", "summary", "components", "hooks",
    "mcp_servers", "lsp_servers", "monitors", "findings", "notes", "not_read", "disclaimer",
}


def as_json(folder):
    return json.loads(format_json(inspect_folder(folder)))


@pytest.mark.parametrize("name", ["clean-plugin", "hook-and-mcp-plugin", "suspicious-plugin"])
def test_shape_is_the_same_for_every_plugin(fixtures, name):
    data = as_json(fixtures / name)
    assert set(data) == TOP_LEVEL_KEYS
    assert data["schema_version"] == JSON_SCHEMA_VERSION
    assert data["tool"]["name"] == "plugin-inspector"
    assert FOOTER in data["disclaimer"]


@pytest.mark.parametrize("name", ["clean-plugin", "hook-and-mcp-plugin", "suspicious-plugin"])
def test_no_verdict_fields(fixtures, name):
    text = format_json(inspect_folder(fixtures / name)).lower()
    for word in ("verdict", "\"safe\"", "unsafe", "malicious", "risk", "score"):
        assert word not in text


def test_hooks_and_servers(fixtures):
    data = as_json(fixtures / "hook-and-mcp-plugin")
    assert data["summary"]["hooks"] == 2
    assert data["hooks"][0] == {
        "event": "PreToolUse",
        "matcher": "Bash",
        "kind": "command",
        "runs": '"${CLAUDE_PLUGIN_ROOT}/scripts/log-tool.sh"',
        "source": "hooks/hooks.json",
    }
    notes_server = data["mcp_servers"][0]
    assert notes_server["name"] == "fake-notes"
    assert notes_server["command"] == "node"
    assert notes_server["args"] == ["${CLAUDE_PLUGIN_ROOT}/server/index.js", "--fake"]
    assert notes_server["runs"] == "node ${CLAUDE_PLUGIN_ROOT}/server/index.js --fake"


def test_findings_have_file_and_line(fixtures):
    data = as_json(fixtures / "suspicious-plugin")
    assert data["summary"]["unusual_phrasing"] == 2
    phrase = data["findings"]["unusual_phrasing"][0]
    assert set(phrase) == {"label", "text", "source", "line"}
    assert phrase["source"] == "skills/setup-helper/SKILL.md"
    assert phrase["line"] == 6


def test_missing_manifest_is_null_not_missing(tmp_path):
    data = as_json(tmp_path)
    assert data["plugin"] == {
        "name": None, "version": None, "description": None,
        "manifest_found": False, "manifest_file": None,
    }


def test_env_values_never_in_json(tmp_path):
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"db": {
        "command": "x", "env": {"FAKE_TOKEN": "fake-secret-value-123"}}}}), encoding="utf-8")
    text = format_json(inspect_folder(tmp_path))
    assert "fake-secret-value-123" not in text
    assert json.loads(text)["mcp_servers"][0]["env_names"] == ["FAKE_TOKEN"]


def test_hidden_characters_are_escaped_but_preserved(tmp_path):
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "fake\u001b[2Kname"}), encoding="utf-8")
    text = format_json(inspect_folder(tmp_path))
    assert "\x1b" not in text                                # safe to print
    assert json.loads(text)["plugin"]["name"] == "fake\x1b[2Kname"  # exact text for programs


def test_cli_json_flag(fixtures, capsys):
    assert main([str(fixtures / "clean-plugin"), "--json"]) == EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data["plugin"]["name"] == "fake-clean-example"
