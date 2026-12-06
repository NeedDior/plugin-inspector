"""Read the setup files that make things run: hooks, MCP servers, LSP servers, monitors.

Each can be defined in more than one place (from the plugins reference docs):

- hooks:       hooks/hooks.json, and/or the manifest key "hooks" (a path to a
               .json file, the hooks written inline, or a list of either).
- MCP servers: .mcp.json, and/or the manifest key "mcpServers" (path, inline
               map, bundle, or a list). A manifest entry with the same name
               replaces the .mcp.json one.
- LSP servers: .lsp.json, and/or the manifest key "lspServers".
- monitors:    monitors/monitors.json, or the manifest key "experimental.monitors".

Commands are reported exactly as written. Placeholders like
${CLAUDE_PLUGIN_ROOT} are shown, never filled in, and nothing is run.
Environment variable VALUES are never shown, only their names, because
they may hold secrets.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from plugin_inspector.components import normalize_path
from plugin_inspector.manifest import Manifest, json_type_name
from plugin_inspector.reader import safe_read

# The hook events listed in the Claude Code hooks reference.
KNOWN_EVENTS = {
    "SessionStart", "Setup", "UserPromptSubmit", "UserPromptExpansion",
    "PreSkillShellCommand", "PreToolUse", "PermissionRequest", "PermissionDenied",
    "PostToolUse", "PostToolUseFailure", "PostToolBatch", "Notification",
    "MessageDisplay", "SubagentStart", "SubagentStop", "TaskCreated", "TaskCompleted",
    "Stop", "StopFailure", "TeammateIdle", "InstructionsLoaded", "ConfigChange",
    "CwdChanged", "DirectoryAdded", "FileChanged", "WorktreeCreate", "WorktreeRemove",
    "PreCompact", "PostCompact", "PreModelSwitch", "PostModelSwitch", "Elicitation",
    "ElicitationResult", "SessionEnd",
}
MAX_TEXT = 300  # long prompts are shortened in the report


@dataclass
class Hook:
    event: str       # e.g. "PreToolUse"
    matcher: str     # e.g. "Bash", or "(all)"
    kind: str        # "command", "http", "mcp_tool", "prompt", "agent", ...
    runs: str        # what it runs or calls, exactly as written
    source: str


@dataclass
class Server:
    name: str
    transport: str            # "stdio" (a local program), "http", "sse", "ws", ...
    command: str | None
    args: list[str]
    url: str | None
    env_names: list[str]      # names only, never values
    source: str

    @property
    def runs(self) -> str:
        if self.command is not None:
            return " ".join([self.command, *self.args])
        return self.url or "(no command or url given)"


@dataclass
class Monitor:
    name: str
    command: str
    source: str


@dataclass
class Config:
    hooks: list[Hook] = field(default_factory=list)
    mcp_servers: list[Server] = field(default_factory=list)
    lsp_servers: list[Server] = field(default_factory=list)
    monitors: list[Monitor] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- helpers


def read_json(root: Path, rel: str, notes: list[str]) -> Any:
    """Read and parse one JSON file. Problems become notes; returns None on failure."""
    result = safe_read(root, root / rel)
    if not result.ok:
        notes.append(f"{rel} {result.skipped_reason}.")
        return None
    try:
        return json.loads(result.text)
    except json.JSONDecodeError as error:
        notes.append(
            f"{rel} is not valid JSON (line {error.lineno}, column {error.colno}: "
            f"{error.msg}). Its contents were not used."
        )
    except (ValueError, RecursionError):
        notes.append(f"{rel} could not be parsed. Its contents were not used.")
    return None


def text_of(value: Any) -> str:
    """Show any JSON value as short text."""
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "... (shortened)"


def manifest_sources(manifest: Manifest, value: Any, key: str, notes: list[str]):
    """Yield (source label, data) pairs for a manifest key that may be a path,
    inline data, or a list of either. Paths are returned as ("path", rel)."""
    items = value if isinstance(value, list) else [value]
    for item in items:
        if isinstance(item, dict):
            yield f"{manifest.source} (key '{key}', written inline)", item
        elif isinstance(item, str):
            if item.startswith(("http://", "https://")):
                notes.append(f"In {manifest.source}, '{key}' points to a web address: {item}. It was not downloaded.")
                continue
            rel = normalize_path(item)
            if rel is None:
                notes.append(f"In {manifest.source}, '{key}' contains {item!r}, which is not a path inside the plugin folder. It was not followed.")
            elif rel.endswith((".mcpb", ".dxt")):
                notes.append(f"In {manifest.source}, '{key}' points to a packaged bundle ({rel}). Bundles are not read by this version.")
            else:
                yield "path", rel
        else:
            notes.append(f"In {manifest.source}, '{key}' contains {json_type_name(item)}, which was not understood.")


# ---------------------------------------------------------------- hooks


def parse_hook_events(events: Any, source: str, config: Config) -> None:
    """Read an event map: {"PreToolUse": [ {"matcher": ..., "hooks": [...]}, ... ], ...}"""
    if not isinstance(events, dict):
        config.notes.append(f"In {source}, the hooks should be an object of events but are {json_type_name(events)}.")
        return
    for event, groups in events.items():
        if event == "description":
            continue
        if event not in KNOWN_EVENTS:
            config.notes.append(f"In {source}, '{event}' is not a hook event listed in the Claude Code docs.")
        if not isinstance(groups, list):
            config.notes.append(f"In {source}, the '{event}' entry should be a list but is {json_type_name(groups)}.")
            continue
        for group in groups:
            if not isinstance(group, dict):
                config.notes.append(f"In {source}, an entry under '{event}' is {json_type_name(group)}, not an object.")
                continue
            matcher = group.get("matcher")
            matcher_text = "(all)" if matcher in (None, "", "*") else text_of(matcher)
            handlers = group.get("hooks")
            if not isinstance(handlers, list):
                config.notes.append(f"In {source}, an entry under '{event}' has no 'hooks' list.")
                continue
            for handler in handlers:
                if not isinstance(handler, dict):
                    config.notes.append(f"In {source}, a hook under '{event}' is {json_type_name(handler)}, not an object.")
                    continue
                kind = handler.get("type", "command")
                config.hooks.append(Hook(event, matcher_text, text_of(kind), describe_handler(handler), source))


def describe_handler(handler: dict[str, Any]) -> str:
    kind = handler.get("type", "command")
    if kind == "command":
        command = text_of(handler.get("command", "(no command given)"))
        args = handler.get("args")
        if isinstance(args, list):
            return " ".join([command, *(text_of(a) for a in args)])
        return command
    if kind == "http":
        return text_of(handler.get("url", "(no url given)"))
    if kind == "mcp_tool":
        return f"MCP tool '{text_of(handler.get('tool', '?'))}' on server '{text_of(handler.get('server', '?'))}'"
    if kind in ("prompt", "agent"):
        return text_of(handler.get("prompt", "(no prompt given)"))
    return text_of(handler)


def load_hooks(root: Path, files: set[str], manifest: Manifest, config: Config) -> None:
    def from_file(rel: str) -> None:
        data = read_json(root, rel, config.notes)
        if data is None:
            return
        if isinstance(data, dict) and "hooks" in data:
            parse_hook_events(data["hooks"], rel, config)
        else:
            config.notes.append(
                f"{rel} has no top-level 'hooks' key, so Claude Code may not load it. "
                "Its contents are still listed below."
            )
            parse_hook_events(data, rel, config)

    if "hooks/hooks.json" in files:
        from_file("hooks/hooks.json")
    if "hooks" in manifest.data:
        for label, data in manifest_sources(manifest, manifest.data["hooks"], "hooks", config.notes):
            if label == "path":
                if data == "hooks/hooks.json":
                    continue  # already read
                if data not in files:
                    config.notes.append(f"{manifest.source} points to hooks file {data}, which does not exist.")
                    continue
                from_file(data)
            else:
                # Inline hooks are written without the "hooks" wrapper, but accept it too.
                parse_hook_events(data["hooks"] if "hooks" in data else data, label, config)


# ---------------------------------------------------------------- servers


def parse_servers(servers: Any, source: str, notes: list[str]) -> list[Server]:
    """Read a server map: {"name": {"command": ..., "args": [...]} or {"url": ...}}"""
    if not isinstance(servers, dict):
        notes.append(f"In {source}, the servers should be an object but are {json_type_name(servers)}.")
        return []
    result = []
    for name, entry in servers.items():
        if not isinstance(entry, dict):
            notes.append(f"In {source}, server '{name}' is {json_type_name(entry)}, not an object.")
            continue
        command = entry.get("command")
        args = entry.get("args", [])
        url = entry.get("url")
        env = entry.get("env", {})
        transport = entry.get("type") or ("stdio" if command is not None else "http" if url else "unknown")
        result.append(Server(
            name=str(name),
            transport=text_of(transport),
            command=text_of(command) if command is not None else None,
            args=[text_of(a) for a in args] if isinstance(args, list) else [text_of(args)],
            url=text_of(url) if url is not None else None,
            env_names=sorted(str(k) for k in env) if isinstance(env, dict) else [],
            source=source,
        ))
    return result


def unwrap_mcp(data: Any) -> Any:
    """.mcp.json may wrap servers in "mcpServers", or list them at the top level."""
    if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict):
        return data["mcpServers"]
    return data


def load_servers(root: Path, files: set[str], manifest: Manifest, config: Config,
                 file_name: str, key: str) -> list[Server]:
    by_name: dict[str, Server] = {}

    def add(servers: list[Server]) -> None:
        for server in servers:
            if server.name in by_name:
                config.notes.append(
                    f"Server '{server.name}' in {server.source} replaces the one with the same name in "
                    f"{by_name[server.name].source}."
                )
            by_name[server.name] = server

    if file_name in files:
        data = read_json(root, file_name, config.notes)
        if data is not None:
            add(parse_servers(unwrap_mcp(data), file_name, config.notes))
    if key in manifest.data:
        for label, data in manifest_sources(manifest, manifest.data[key], key, config.notes):
            if label == "path":
                if data == file_name:
                    continue
                if data not in files:
                    config.notes.append(f"{manifest.source} points to {data}, which does not exist.")
                    continue
                loaded = read_json(root, data, config.notes)
                if loaded is not None:
                    add(parse_servers(unwrap_mcp(loaded), data, config.notes))
            else:
                add(parse_servers(unwrap_mcp(data), label, config.notes))
    return list(by_name.values())


# ---------------------------------------------------------------- monitors


def load_monitors(root: Path, files: set[str], manifest: Manifest, config: Config) -> None:
    experimental = manifest.data.get("experimental")
    custom = experimental.get("monitors") if isinstance(experimental, dict) else None
    if custom is not None:
        rel = normalize_path(custom)  # the manifest key replaces the default file
        if rel is None:
            config.notes.append(f"In {manifest.source}, 'experimental.monitors' is not a path inside the plugin folder. It was not followed.")
            return
    else:
        rel = "monitors/monitors.json"
    if rel not in files:
        if custom is not None:
            config.notes.append(f"{manifest.source} points to monitors file {rel}, which does not exist.")
        return
    data = read_json(root, rel, config.notes)
    if data is None:
        return
    if not isinstance(data, list):
        config.notes.append(f"{rel} should contain a list but contains {json_type_name(data)}.")
        return
    for entry in data:
        if isinstance(entry, dict):
            config.monitors.append(Monitor(
                name=text_of(entry.get("name", "(no name)")),
                command=text_of(entry.get("command", "(no command given)")),
                source=rel,
            ))
        else:
            config.notes.append(f"In {rel}, a monitor is {json_type_name(entry)}, not an object.")


# ---------------------------------------------------------------- entry point


def load_config(root: Path, files: list[str], manifest: Manifest) -> Config:
    config = Config()
    file_set = set(files)
    load_hooks(root, file_set, manifest, config)
    config.mcp_servers = load_servers(root, file_set, manifest, config, ".mcp.json", "mcpServers")
    config.lsp_servers = load_servers(root, file_set, manifest, config, ".lsp.json", "lspServers")
    load_monitors(root, file_set, manifest, config)
    return config
