"""Tests for the safe text-only reader."""

import os

import pytest

from plugin_inspector.reader import MAX_BYTES, display_path, safe_read


def test_reads_normal_text(tmp_path):
    f = tmp_path / "a.md"
    f.write_text("hello", encoding="utf-8")
    result = safe_read(tmp_path, f)
    assert result.ok
    assert result.text == "hello"


def test_removes_windows_bom(tmp_path):
    f = tmp_path / "a.json"
    f.write_bytes(b"\xef\xbb\xbf{}")
    assert safe_read(tmp_path, f).text == "{}"


def test_broken_characters_do_not_crash(tmp_path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"ok \xff\xfe ok")
    result = safe_read(tmp_path, f)
    assert result.ok
    assert result.text.startswith("ok ")


def test_skips_large_file(tmp_path):
    f = tmp_path / "big.txt"
    f.write_bytes(b"a" * (MAX_BYTES + 1))
    result = safe_read(tmp_path, f)
    assert not result.ok
    assert "larger than" in result.skipped_reason


def test_skips_binary_file(tmp_path):
    f = tmp_path / "image.png"
    f.write_bytes(b"\x89PNG\x00\x00\x00")
    result = safe_read(tmp_path, f)
    assert not result.ok
    assert "binary" in result.skipped_reason


def test_refuses_path_outside_folder(tmp_path):
    inside = tmp_path / "plugin"
    inside.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("private", encoding="utf-8")
    result = safe_read(inside, inside / ".." / "secret.txt")
    assert not result.ok
    assert "outside" in result.skipped_reason


def test_refuses_symlink_leading_outside(tmp_path):
    inside = tmp_path / "plugin"
    inside.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("private", encoding="utf-8")
    link = inside / "innocent.md"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("this computer does not allow creating symlinks")
    result = safe_read(inside, link)
    assert not result.ok
    assert "outside" in result.skipped_reason


def test_folder_is_not_read(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    assert not safe_read(tmp_path, sub).ok


def test_display_path_is_short(tmp_path):
    assert display_path(tmp_path, tmp_path / "hooks" / "hooks.json") == "hooks/hooks.json"
