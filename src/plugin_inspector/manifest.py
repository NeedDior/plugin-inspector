"""Read the plugin manifest: `.claude-plugin/plugin.json`.

The manifest is the plugin's "ID card": name, version, description.
Per the Claude Code docs, the manifest is optional, and if it exists only
`name` is required. So a missing or broken manifest is reported as a
fact in `notes`, never as a crash.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from plugin_inspector.reader import safe_read

MANIFEST_PATH = Path(".claude-plugin") / "plugin.json"


@dataclass
class Manifest:
    source: str                   # where the facts came from, e.g. ".claude-plugin/plugin.json"
    found: bool                   # did the file exist?
    name: str | None = None
    version: str | None = None
    description: str | None = None
    data: dict[str, Any] = field(default_factory=dict)  # the whole file, for later steps
    notes: list[str] = field(default_factory=list)      # plain-English facts about problems


def json_type_name(value: Any) -> str:
    """Describe a value using JSON's words (object, array, ...) instead of Python's."""
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, (int, float)):
        return "a number"
    if value is None:
        return "null"
    return "text"


def load_manifest(root: Path) -> Manifest:
    path = root / MANIFEST_PATH
    manifest = Manifest(source=MANIFEST_PATH.as_posix(), found=False)

    if not path.exists() and not path.is_symlink():
        manifest.notes.append(
            f"No {manifest.source} found. Claude Code would name this plugin after "
            f"its folder: '{root.resolve().name}'."
        )
        return manifest

    manifest.found = True
    result = safe_read(root, path)
    if not result.ok:
        manifest.notes.append(f"{manifest.source} {result.skipped_reason}.")
        return manifest

    try:
        data = json.loads(result.text)
    except json.JSONDecodeError as error:
        manifest.notes.append(
            f"{manifest.source} is not valid JSON (line {error.lineno}, column "
            f"{error.colno}: {error.msg}). Its contents were not used."
        )
        return manifest
    except (ValueError, RecursionError):
        manifest.notes.append(f"{manifest.source} could not be parsed. Its contents were not used.")
        return manifest

    if not isinstance(data, dict):
        manifest.notes.append(
            f"{manifest.source} should contain a JSON object ({{ ... }}) but contains "
            f"{json_type_name(data)}. Its contents were not used."
        )
        return manifest

    manifest.data = data
    for key in ("name", "version", "description"):
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, str):
            setattr(manifest, key, value)
        else:
            manifest.notes.append(
                f"In {manifest.source}, '{key}' should be text but is {json_type_name(value)}."
            )

    if "name" not in data:
        manifest.notes.append(
            f"{manifest.source} has no 'name' field. Claude Code requires one."
        )
    return manifest
