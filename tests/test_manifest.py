"""Tests for reading .claude-plugin/plugin.json."""

from plugin_inspector.manifest import load_manifest


def write_manifest(folder, text):
    (folder / ".claude-plugin").mkdir()
    (folder / ".claude-plugin" / "plugin.json").write_text(text, encoding="utf-8")


def test_reads_clean_fixture(fixtures):
    m = load_manifest(fixtures / "clean-plugin")
    assert m.found
    assert m.name == "fake-clean-example"
    assert m.version == "1.0.0"
    assert m.description.startswith("FAKE")
    assert m.notes == []
    assert m.source == ".claude-plugin/plugin.json"


def test_all_fixtures_have_fake_names(fixtures):
    for name in ("clean-plugin", "hook-and-mcp-plugin", "suspicious-plugin"):
        m = load_manifest(fixtures / name)
        assert m.name.startswith("fake-")
        assert "FAKE" in m.description


def test_missing_manifest_is_a_note_not_an_error(tmp_path):
    m = load_manifest(tmp_path)
    assert not m.found
    assert m.name is None
    assert "No .claude-plugin/plugin.json found" in m.notes[0]
    assert tmp_path.name in m.notes[0]


def test_invalid_json_gives_line_and_column(tmp_path):
    write_manifest(tmp_path, '{\n  "name": "x",\n}')
    m = load_manifest(tmp_path)
    assert m.found
    assert m.name is None
    assert "not valid JSON" in m.notes[0]
    assert "line 3" in m.notes[0]


def test_json_that_is_not_an_object(tmp_path):
    write_manifest(tmp_path, '["a", "b"]')
    m = load_manifest(tmp_path)
    assert "should contain a JSON object" in m.notes[0]
    assert "a list" in m.notes[0]


def test_empty_file(tmp_path):
    write_manifest(tmp_path, "")
    m = load_manifest(tmp_path)
    assert "not valid JSON" in m.notes[0]


def test_missing_name_is_noted(tmp_path):
    write_manifest(tmp_path, '{"version": "1.0"}')
    m = load_manifest(tmp_path)
    assert m.version == "1.0"
    assert any("no 'name' field" in note for note in m.notes)


def test_wrong_type_is_noted(tmp_path):
    write_manifest(tmp_path, '{"name": "x", "version": 2}')
    m = load_manifest(tmp_path)
    assert m.name == "x"
    assert m.version is None
    assert "'version' should be text but is a number" in m.notes[0]


def test_deeply_nested_json_does_not_crash(tmp_path):
    write_manifest(tmp_path, "[" * 100_000 + "]" * 100_000)
    m = load_manifest(tmp_path)
    assert m.name is None
    assert m.notes
