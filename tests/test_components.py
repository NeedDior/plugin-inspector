"""Tests for finding skills, commands, agents and bin/ programs."""

import json

from plugin_inspector.components import find_components, normalize_path
from plugin_inspector.manifest import load_manifest
from plugin_inspector.reader import list_files


def build(folder, files):
    """Create files from a {path: text} dict."""
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def inspect(folder):
    return find_components(list_files(folder).files, load_manifest(folder))


def names(items):
    return sorted(item.name for item in items)


def test_clean_fixture(fixtures):
    found = inspect(fixtures / "clean-plugin")
    assert names(found.skills) == ["say-hello"]
    assert found.skills[0].source == "skills/say-hello/SKILL.md"
    assert names(found.commands) == ["greet"]
    assert found.agents == []
    assert found.bin_programs == []
    assert found.config_files == []
    assert found.notes == []


def test_hook_and_mcp_fixture(fixtures):
    found = inspect(fixtures / "hook-and-mcp-plugin")
    assert names(found.agents) == ["note-taker"]
    assert found.config_files == ["hooks/hooks.json", ".mcp.json"]


def test_empty_folder(tmp_path):
    found = inspect(tmp_path)
    assert (found.skills, found.commands, found.agents, found.bin_programs) == ([], [], [], [])


def test_nested_command_names(tmp_path):
    build(tmp_path, {"commands/db/migrate.md": "x", "commands/top.md": "x", "commands/notes.txt": "x"})
    assert names(inspect(tmp_path).commands) == ["db:migrate", "top"]


def test_bin_programs_are_listed(tmp_path):
    build(tmp_path, {"bin/fake-tool": "x", "bin/sub/other": "x"})
    found = inspect(tmp_path)
    assert names(found.bin_programs) == ["fake-tool", "other"]


def test_standalone_skill_folder(tmp_path):
    build(tmp_path, {"SKILL.md": "---\nname: x\n---\nhi"})
    found = inspect(tmp_path)
    assert [s.source for s in found.skills] == ["SKILL.md"]


def write_manifest(folder, data):
    build(folder, {".claude-plugin/plugin.json": json.dumps(data)})


def test_manifest_skills_add_to_default(tmp_path):
    write_manifest(tmp_path, {"name": "fake", "skills": "./extra-skills"})
    build(tmp_path, {"skills/a/SKILL.md": "x", "extra-skills/b/SKILL.md": "x"})
    assert names(inspect(tmp_path).skills) == ["a", "b"]


def test_manifest_commands_replace_default(tmp_path):
    write_manifest(tmp_path, {"name": "fake", "commands": ["./custom"]})
    build(tmp_path, {"commands/old.md": "x", "custom/new.md": "x"})
    assert names(inspect(tmp_path).commands) == ["new"]


def test_manifest_agent_file_named_directly(tmp_path):
    write_manifest(tmp_path, {"name": "fake", "agents": ["./special/reviewer.md"]})
    build(tmp_path, {"agents/ignored.md": "x", "special/reviewer.md": "x"})
    assert names(inspect(tmp_path).agents) == ["reviewer"]


def test_manifest_command_map(tmp_path):
    write_manifest(tmp_path, {"name": "fake", "commands": {
        "status": {"source": "./cmds/status.md"},
        "about": {"content": "Explain the plugin."},
    }})
    build(tmp_path, {"cmds/status.md": "x"})
    found = inspect(tmp_path)
    by_name = {c.name: c.source for c in found.commands}
    assert by_name["status"] == "cmds/status.md"
    assert "written inside it" in by_name["about"]


def test_manifest_path_outside_folder_is_not_followed(tmp_path):
    plugin = tmp_path / "plugin"
    write_manifest(plugin, {"name": "fake", "agents": "../elsewhere"})
    build(tmp_path, {"elsewhere/sneaky.md": "x"})
    found = inspect(plugin)
    assert found.agents == []
    assert "not a path inside the plugin folder" in found.notes[0]


def test_normalize_path():
    assert normalize_path("./skills/x/") == "skills/x"
    assert normalize_path(".") == ""
    assert normalize_path("../x") is None
    assert normalize_path("/etc") is None
    assert normalize_path("C:/Windows") is None
    assert normalize_path(5) is None


def test_list_files_skips_git_folder(tmp_path):
    build(tmp_path, {".git/config": "x", "a.md": "x"})
    assert list_files(tmp_path).files == ["a.md"]


def test_list_files_stops_at_limit(tmp_path):
    build(tmp_path, {f"f{i}.md": "x" for i in range(5)})
    listing = list_files(tmp_path, max_files=3)
    assert len(listing.files) == 3
    assert listing.truncated
