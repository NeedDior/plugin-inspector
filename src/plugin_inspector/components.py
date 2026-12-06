"""Find what a plugin adds: skills, commands, agents, and bin/ programs.

This works only on the list of file names from `reader.list_files`.
It never opens a file.

Where Claude Code looks (from the plugins reference docs):
- skills:   skills/<name>/SKILL.md. The manifest key "skills" ADDS folders.
- commands: commands/**/*.md. The manifest key "commands" REPLACES the folder,
            and may also be a map of command names.
- agents:   agents/**/*.md. The manifest key "agents" REPLACES the folder.
- bin/:     every file in it is added to the command path while the plugin is on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from plugin_inspector.manifest import Manifest

# Files that set up things which run on your computer. Step 3 reads them.
CONFIG_FILES = ("hooks/hooks.json", ".mcp.json", ".lsp.json", "monitors/monitors.json")


@dataclass
class Component:
    kind: str     # "skill", "command", "agent" or "bin program"
    name: str
    source: str   # the file it came from


@dataclass
class Components:
    skills: list[Component] = field(default_factory=list)
    commands: list[Component] = field(default_factory=list)
    agents: list[Component] = field(default_factory=list)
    bin_programs: list[Component] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def normalize_path(raw: Any) -> str | None:
    """Turn a manifest path like "./skills/extra" into "skills/extra".

    Returns None if it is not text, or if it leads outside the plugin folder.
    The plugin root itself becomes "".
    """
    if not isinstance(raw, str):
        return None
    text = raw.replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    text = text.rstrip("/")
    if text in ("", "."):
        return ""
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
        return None
    return path.as_posix()


def is_under(rel: str, base: str) -> bool:
    return base == "" or rel == base or rel.startswith(base + "/")


def strip_base(rel: str, base: str) -> str:
    return rel if base == "" else rel[len(base) + 1:]


def manifest_paths(manifest: Manifest, key: str, default: list[str],
                   notes: list[str], replaces: bool) -> list[str]:
    """Folders to scan for one kind of component, following the manifest."""
    if key not in manifest.data:
        return list(default)
    value = manifest.data[key]
    raw_list = value if isinstance(value, list) else [value]
    paths = []
    for raw in raw_list:
        if isinstance(raw, dict) and key == "commands":
            continue  # handled separately as a map of commands
        path = normalize_path(raw)
        if path is None:
            notes.append(
                f"In {manifest.source}, '{key}' contains {raw!r}, which is not a path "
                "inside the plugin folder. It was not followed."
            )
            continue
        paths.append(path)
    return paths if replaces else list(default) + paths


def find_components(files: list[str], manifest: Manifest) -> Components:
    found = Components()
    file_set = set(files)
    notes = found.notes

    # --- skills ---
    skill_bases = manifest_paths(manifest, "skills", ["skills"], notes, replaces=False)
    seen: set[str] = set()
    if "SKILL.md" in file_set:  # a single skill folder, or a plugin-root skill
        found.skills.append(Component("skill", manifest.name or "(this folder)", "SKILL.md"))
        seen.add("SKILL.md")
    for base in skill_bases:
        for rel in files:
            if rel in seen or not rel.endswith("/SKILL.md") or not is_under(rel, base):
                continue
            parts = strip_base(rel, base).split("/")
            if len(parts) in (1, 2):  # base/SKILL.md or base/<name>/SKILL.md
                name = parts[0] if len(parts) == 2 else PurePosixPath(rel).parent.name
                found.skills.append(Component("skill", name, rel))
                seen.add(rel)

    # --- commands ---
    command_map = manifest.data.get("commands")
    if isinstance(command_map, dict):
        for name, entry in command_map.items():
            source = f"{manifest.source} (written inside it)"
            if isinstance(entry, dict) and "source" in entry:
                path = normalize_path(entry["source"])
                if path is None:
                    notes.append(f"Command '{name}' points outside the plugin folder. It was not followed.")
                elif path not in file_set:
                    notes.append(f"Command '{name}' points to {path}, which does not exist.")
                else:
                    source = path
            found.commands.append(Component("command", str(name), source))
    else:
        command_bases = manifest_paths(manifest, "commands", ["commands"], notes, replaces=True)
        found.commands = _markdown_components(files, command_bases, "command", nested_names=True)

    # --- agents ---
    agent_bases = manifest_paths(manifest, "agents", ["agents"], notes, replaces=True)
    found.agents = _markdown_components(files, agent_bases, "agent", nested_names=False)

    # --- bin/ programs ---
    found.bin_programs = [
        Component("bin program", PurePosixPath(rel).name, rel)
        for rel in files if rel.startswith("bin/")
    ]

    found.config_files = [path for path in CONFIG_FILES if path in file_set]
    return found


def _markdown_components(files: list[str], bases: list[str], kind: str,
                         nested_names: bool) -> list[Component]:
    """Every .md file in the given folders (or the given .md files themselves)."""
    result: list[Component] = []
    seen: set[str] = set()
    for base in bases:
        for rel in files:
            if rel in seen or not rel.endswith(".md"):
                continue
            if rel == base:  # the manifest named the file directly
                name = PurePosixPath(rel).stem
            elif is_under(rel, base):
                inner = strip_base(rel, base)[: -len(".md")]
                # commands/db/migrate.md becomes the command "db:migrate"
                name = inner.replace("/", ":") if nested_names else PurePosixPath(inner).name
            else:
                continue
            result.append(Component(kind, name, rel))
            seen.add(rel)
    return result
