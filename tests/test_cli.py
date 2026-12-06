"""Tests for the command-line entry point."""

import pytest

from plugin_inspector.cli import EXIT_BAD_INPUT, EXIT_OK, main


def test_existing_folder_returns_ok(tmp_path, capsys):
    assert main([str(tmp_path)]) == EXIT_OK
    assert "Inspecting" in capsys.readouterr().out


def test_missing_folder_gives_friendly_message(tmp_path, capsys):
    missing = tmp_path / "does-not-exist"
    assert main([str(missing)]) == EXIT_BAD_INPUT
    err = capsys.readouterr().err
    assert "Could not find" in err
    assert "Traceback" not in err


def test_file_instead_of_folder_gives_friendly_message(tmp_path, capsys):
    a_file = tmp_path / "plugin.json"
    a_file.write_text("{}", encoding="utf-8")
    assert main([str(a_file)]) == EXIT_BAD_INPUT
    assert "not a folder" in capsys.readouterr().err


def test_shows_manifest_details(fixtures, capsys):
    assert main([str(fixtures / "clean-plugin")]) == EXIT_OK
    out = capsys.readouterr().out
    assert "fake-clean-example" in out
    assert "1.0.0" in out


def test_shows_components(fixtures, capsys):
    main([str(fixtures / "clean-plugin")])
    out = capsys.readouterr().out
    assert "Skills: 1" in out
    assert "say-hello  (skills/say-hello/SKILL.md)" in out


def test_shows_hooks_and_servers(fixtures, capsys):
    main([str(fixtures / "hook-and-mcp-plugin")])
    out = capsys.readouterr().out
    assert "Hooks: 2" in out
    assert "MCP servers: 2" in out
    assert "Event: PreToolUse   Matcher: Bash" in out
    assert "Runs: node ${CLAUDE_PLUGIN_ROOT}/server/index.js --fake" in out


def test_shows_findings_with_neutral_labels(fixtures, capsys):
    main([str(fixtures / "suspicious-plugin")])
    out = capsys.readouterr().out
    assert "Unusual phrasing found" in out
    assert "scripts/install.sh:3" in out
    for verdict in ("malicious", "dangerous", "unsafe", "safe to install"):
        assert verdict not in out.lower()


def test_empty_folder_message(tmp_path, capsys):
    assert main([str(tmp_path)]) == EXIT_OK
    assert "has no files" in capsys.readouterr().out


def test_broken_manifest_still_exits_ok(tmp_path, capsys):
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text("{oops", encoding="utf-8")
    assert main([str(tmp_path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "not valid JSON" in out
    assert "Traceback" not in out


def test_help_works(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "plugin-inspector" in capsys.readouterr().out
