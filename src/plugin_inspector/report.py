"""Turn an Inspection into a report: plain-English text, or JSON.

Rules this module keeps:
- It states facts and where they came from. It never says "safe",
  "unsafe", "malicious" or gives a score.
- Every report ends with FOOTER.
- Every piece of text that came from the plugin goes through `clean()`
  first. Plugin files could contain invisible terminal codes that
  recolor, hide or overwrite lines on screen, or invisible Unicode
  characters that reorder text. `clean()` turns them into visible
  codes like \\u001b, so what you see is what is in the file.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict

from plugin_inspector import __version__
from plugin_inspector.inspection import Inspection
from plugin_inspector.patterns import Finding

FOOTER = "This report lists what was found. It is not a security guarantee."
EMPTY_SECTION_NOTE = (
    "An empty section means nothing matched. It does not prove the plugin is harmless."
)
PHRASE_EXPLANATION = (
    "Text in skills, commands or agents that tries to change how Claude follows "
    "instructions. The same words can appear in harmless text: read the line and decide."
)
MAX_LOCATIONS_PER_URL = 5
JSON_SCHEMA_VERSION = 1  # raise this if the JSON shape ever changes

# Control characters (except tab and newline, handled separately), zero-width
# characters, and Unicode direction overrides.
_HIDDEN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f​-‏‪-‮⁦-⁩﻿]")


def clean(text: object) -> str:
    """Make plugin text safe to print: one line, no hidden characters."""
    value = str(text).replace("\r\n", "\n").replace("\t", " ").replace("\n", "\\n")
    return _HIDDEN.sub(lambda m: f"\\u{ord(m.group()):04x}", value)


def heading(lines: list[str], title: str) -> None:
    lines.append("")
    lines.append(f"== {title} ==")


def none_found(lines: list[str]) -> None:
    lines.append("  None found.")


def group_by_line(items: list[Finding]) -> dict[str, dict[int, tuple[str, list[str]]]]:
    """{file: {line number: (line text, [what was found])}}, in the order found."""
    grouped: dict[str, dict[int, tuple[str, list[str]]]] = {}
    for item in items:
        lines = grouped.setdefault(item.source, {})
        text, labels = lines.setdefault(item.line, (item.text, []))
        if item.label not in labels:
            labels.append(item.label)
    return grouped


def finding_section(lines: list[str], items: list[Finding]) -> None:
    if not items:
        none_found(lines)
        return
    for source, by_line in group_by_line(items).items():
        lines.append(f"  {clean(source)}")
        for number, (text, labels) in by_line.items():
            lines.append(f"    line {number}: {clean(text)}")
            lines.append(f"      found: {clean('; '.join(labels))}")


def url_section(lines: list[str], items: list[Finding]) -> None:
    if not items:
        none_found(lines)
        return
    places: dict[str, list[str]] = {}
    for item in items:
        places.setdefault(item.label, []).append(f"{item.source}:{item.line}")
    for url, where in places.items():
        shown = ", ".join(where[:MAX_LOCATIONS_PER_URL])
        more = len(where) - MAX_LOCATIONS_PER_URL
        if more > 0:
            shown += f" and {more} more"
        lines.append(f"  {clean(url)}")
        lines.append(f"    in {clean(shown)}")


def format_text(result: Inspection) -> str:
    m, comp, cfg, found = result.manifest, result.components, result.config, result.findings
    lines: list[str] = [
        "PLUGIN INSPECTOR REPORT",
        f"Folder: {clean(result.folder)}",
        "Files were read as text only. Nothing in the folder was run.",
    ]

    heading(lines, "About this plugin")
    lines.append(f"  Name:         {clean(m.name) if m.name else '(not set)'}")
    lines.append(f"  Version:      {clean(m.version) if m.version else '(not set)'}")
    lines.append(f"  Description:  {clean(m.description) if m.description else '(not set)'}")
    lines.append(f"  From:         {m.source if m.found else 'no manifest file found'}")

    heading(lines, "At a glance")
    counts = [
        ("Skills", len(comp.skills)),
        ("Commands", len(comp.commands)),
        ("Agents", len(comp.agents)),
        ("Programs in bin/", len(comp.bin_programs)),
        ("Hooks", len(cfg.hooks)),
        ("MCP servers", len(cfg.mcp_servers)),
    ]
    if cfg.lsp_servers:
        counts.append(("LSP servers", len(cfg.lsp_servers)))
    if cfg.monitors:
        counts.append(("Background monitors", len(cfg.monitors)))
    counts += [
        ("Shell commands found", found.totals.get("shell", 0)),
        ("Web addresses found", found.totals.get("urls", 0)),
        ("Secret-looking references", found.totals.get("secrets", 0)),
        ("Unusual phrasing found", found.totals.get("phrases", 0)),
    ]
    for label, number in counts:
        lines.append(f"  {label + ' ':.<30} {number}")

    heading(lines, "What it adds")
    everything = comp.skills + comp.commands + comp.agents + comp.bin_programs
    if not result.listing.files:
        lines.append("  The folder has no files, so the plugin adds nothing.")
    elif not everything:
        none_found(lines)
    for item in everything:
        lines.append(f"  {item.kind.capitalize():<12} {clean(item.name):<24} {clean(item.source)}")
    if comp.bin_programs:
        lines.append("  Programs in bin/ can be run by name while the plugin is on.")

    heading(lines, "Hooks (run automatically when an event happens)")
    if not cfg.hooks:
        none_found(lines)
    for number, hook in enumerate(cfg.hooks, start=1):
        lines.append(f"  {number}. Event: {clean(hook.event)}   Matcher: {clean(hook.matcher)}   Type: {clean(hook.kind)}")
        lines.append(f"     Runs: {clean(hook.runs)}")
        lines.append(f"     From: {clean(hook.source)}")

    servers = [("MCP servers (programs it starts, or web services it connects to)", cfg.mcp_servers)]
    if cfg.lsp_servers:
        servers.append(("LSP servers (language tools it starts)", cfg.lsp_servers))
    for title, items in servers:
        heading(lines, title)
        if not items:
            none_found(lines)
        for number, server in enumerate(items, start=1):
            lines.append(f"  {number}. {clean(server.name)}   Type: {clean(server.transport)}")
            lines.append(f"     Runs: {clean(server.runs)}")
            if server.env_names:
                lines.append(f"     Sets environment variables: {clean(', '.join(server.env_names))}")
            lines.append(f"     From: {clean(server.source)}")

    if cfg.monitors:
        heading(lines, "Background monitors (commands that keep running)")
        for number, monitor in enumerate(cfg.monitors, start=1):
            lines.append(f"  {number}. {clean(monitor.name)}")
            lines.append(f"     Runs: {clean(monitor.command)}")
            lines.append(f"     From: {clean(monitor.source)}")

    heading(lines, "Shell commands found")
    finding_section(lines, found.shell)

    heading(lines, "Web addresses found")
    url_section(lines, found.urls)

    heading(lines, "Secret-looking files and environment variables")
    finding_section(lines, found.secrets)

    heading(lines, "Unusual phrasing found")
    lines.append(f"  {PHRASE_EXPLANATION}")
    finding_section(lines, found.phrases)

    if result.notes:
        heading(lines, "Notes")
        lines.extend(f"  - {clean(note)}" for note in result.notes)

    if result.not_read:
        heading(lines, "Not read")
        lines.extend(f"  - {clean(path)} {clean(reason)}." for path, reason in result.not_read)

    lines += ["", "-" * 72, FOOTER, EMPTY_SECTION_NOTE]
    return "\n".join(lines) + "\n"


def format_json(result: Inspection) -> str:
    """The same facts as the text report, as JSON for other programs.

    `ensure_ascii=True` writes every non-ASCII or control character as an
    escape like \\u001b, so the JSON can be printed to any terminal safely,
    and a program reading it gets the exact original text back.
    """
    m, comp, cfg, found = result.manifest, result.components, result.config, result.findings

    def server_dict(server) -> dict:
        return {**asdict(server), "runs": server.runs}

    data = {
        "schema_version": JSON_SCHEMA_VERSION,
        "tool": {"name": "plugin-inspector", "version": __version__},
        "folder": str(result.folder),
        "plugin": {
            "name": m.name,
            "version": m.version,
            "description": m.description,
            "manifest_found": m.found,
            "manifest_file": m.source if m.found else None,
        },
        "summary": {
            "skills": len(comp.skills),
            "commands": len(comp.commands),
            "agents": len(comp.agents),
            "bin_programs": len(comp.bin_programs),
            "hooks": len(cfg.hooks),
            "mcp_servers": len(cfg.mcp_servers),
            "lsp_servers": len(cfg.lsp_servers),
            "monitors": len(cfg.monitors),
            "shell_commands": found.totals.get("shell", 0),
            "web_addresses": found.totals.get("urls", 0),
            "secret_references": found.totals.get("secrets", 0),
            "unusual_phrasing": found.totals.get("phrases", 0),
        },
        "components": {
            "skills": [asdict(c) for c in comp.skills],
            "commands": [asdict(c) for c in comp.commands],
            "agents": [asdict(c) for c in comp.agents],
            "bin_programs": [asdict(c) for c in comp.bin_programs],
        },
        "hooks": [asdict(h) for h in cfg.hooks],
        "mcp_servers": [server_dict(s) for s in cfg.mcp_servers],
        "lsp_servers": [server_dict(s) for s in cfg.lsp_servers],
        "monitors": [asdict(x) for x in cfg.monitors],
        "findings": {
            "shell_commands": [asdict(f) for f in found.shell],
            "web_addresses": [asdict(f) for f in found.urls],
            "secret_references": [asdict(f) for f in found.secrets],
            "unusual_phrasing": [asdict(f) for f in found.phrases],
        },
        "notes": result.notes,
        "not_read": [{"path": path, "reason": reason} for path, reason in result.not_read],
        "disclaimer": f"{FOOTER} {EMPTY_SECTION_NOTE}",
    }
    return json.dumps(data, indent=2, ensure_ascii=True) + "\n"
