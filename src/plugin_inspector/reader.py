"""Safe, text-only file reading.

This is the ONLY module that opens files from the inspected folder.
Every other module asks this one for a file's text. That way, all the
safety rules live in one place:

- files are read as bytes and turned into text; nothing is ever run;
- files larger than MAX_BYTES are skipped;
- files that look binary (contain a zero byte) are skipped;
- paths that lead outside the inspected folder (for example through a
  symlink, a shortcut-like link) are refused.

Skipped files are not silently ignored: the caller gets a reason it can
show in the report.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 1_000_000
_BINARY_SNIFF_BYTES = 8192


@dataclass(frozen=True)
class ReadResult:
    """The text of a file, or the reason it was not read."""

    text: str | None
    skipped_reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.text is not None


def is_inside(root: Path, path: Path) -> bool:
    """True if `path`, after following any links, is inside `root`."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def display_path(root: Path, path: Path) -> str:
    """A short path for the report, like `hooks/hooks.json`."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def safe_read(root: Path, path: Path) -> ReadResult:
    """Read one file from the inspected folder as text, if it is safe to do so."""
    if not is_inside(root, path):
        return ReadResult(None, "points outside the plugin folder, so it was not read")
    try:
        if not path.is_file():
            return ReadResult(None, "is not a regular file, so it was not read")
        with path.open("rb") as handle:
            # Read one byte more than the limit, so we can tell if the file is too big
            # even if it grew after we looked at it.
            data = handle.read(MAX_BYTES + 1)
    except PermissionError:
        return ReadResult(None, "could not be read (permission denied)")
    except OSError as error:
        return ReadResult(None, f"could not be read ({error.strerror or error})")

    if len(data) > MAX_BYTES:
        return ReadResult(None, f"is larger than {MAX_BYTES:,} bytes, so it was not read")
    if b"\x00" in data[:_BINARY_SNIFF_BYTES]:
        return ReadResult(None, "looks like a binary (non-text) file, so it was not read")

    # "utf-8-sig" also removes an invisible marker some Windows editors add at the start.
    # errors="replace" turns any broken characters into a placeholder instead of crashing.
    return ReadResult(data.decode("utf-8-sig", errors="replace"))
