"""Command-line entry point.

This module turns what the user typed into options, checks the input,
and prints either a report or a friendly error message.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plugin_inspector import __version__
from plugin_inspector.components import find_components
from plugin_inspector.config import load_config
from plugin_inspector.manifest import load_manifest
from plugin_inspector.patterns import find_patterns
from plugin_inspector.reader import list_files

# Exit codes. They describe whether the tool could do its job,
# never what it found. A finding must never change the exit code,
# because that would be a hidden "safe/unsafe" verdict.
EXIT_OK = 0
EXIT_BAD_INPUT = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plugin-inspector",
        description=(
            "Read a Claude Code plugin or skill folder and list what it would do "
            "on your computer. Files are read as text only; nothing is run."
        ),
    )
    parser.add_argument("path", help="path to the plugin or skill folder to inspect")
    parser.add_argument(
        "--json", action="store_true", help="print the report as JSON instead of text"
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    folder = Path(args.path)

    if not folder.exists():
        print(f"Could not find '{folder}'. Check the path and try again.", file=sys.stderr)
        return EXIT_BAD_INPUT
    if not folder.is_dir():
        print(
            f"'{folder}' is a file, not a folder. Give the plugin's folder instead.",
            file=sys.stderr,
        )
        return EXIT_BAD_INPUT

    manifest = load_manifest(folder)

    # Temporary output. Step 5 replaces this with the full report.
    print(f"Inspecting: {folder.resolve()}")
    print()
    print(f"Plugin details (from {manifest.source}):")
    print(f"  Name:        {manifest.name or '(not set)'}")
    print(f"  Version:     {manifest.version or '(not set)'}")
    print(f"  Description: {manifest.description or '(not set)'}")
    for note in manifest.notes:
        print(f"  Note: {note}")

    listing = list_files(folder)
    components = find_components(listing.files, manifest)
    config = load_config(folder, listing.files, manifest)

    print()
    if not listing.files:
        print("This folder has no files, so the plugin adds nothing.")
    print("What it adds:")
    for label, items in (
        ("Skills", components.skills),
        ("Commands", components.commands),
        ("Agents", components.agents),
        ("Programs in bin/ (added to the command path)", components.bin_programs),
    ):
        print(f"  {label}: {len(items)}")
        for item in items:
            print(f"    - {item.name}  ({item.source})")
    print(f"  Hooks: {len(config.hooks)}")
    print(f"  MCP servers: {len(config.mcp_servers)}")
    if config.lsp_servers:
        print(f"  LSP servers: {len(config.lsp_servers)}")
    if config.monitors:
        print(f"  Background monitors: {len(config.monitors)}")
    for note in components.notes:
        print(f"  Note: {note}")

    if config.hooks:
        print()
        print("Hooks (run automatically when the event happens):")
        for hook in config.hooks:
            print(f"  - Event: {hook.event}   Matcher: {hook.matcher}   Type: {hook.kind}")
            print(f"    Runs: {hook.runs}")
            print(f"    From: {hook.source}")
    for title, servers in (("MCP servers", config.mcp_servers), ("LSP servers", config.lsp_servers)):
        if not servers:
            continue
        print()
        print(f"{title} (started or connected to while the plugin is on):")
        for server in servers:
            print(f"  - {server.name}   Type: {server.transport}")
            print(f"    Runs: {server.runs}")
            if server.env_names:
                print(f"    Sets environment variables: {', '.join(server.env_names)}")
            print(f"    From: {server.source}")
    if config.monitors:
        print()
        print("Background monitors (commands that keep running in the background):")
        for monitor in config.monitors:
            print(f"  - {monitor.name}")
            print(f"    Runs: {monitor.command}")
            print(f"    From: {monitor.source}")
    if config.notes:
        print()
        for note in config.notes:
            print(f"Note: {note}")

    findings = find_patterns(folder, listing.files)
    for title, kind in (
        ("Shell commands found", "shell"),
        ("Web addresses found", "urls"),
        ("Secret-looking files and environment variables referenced", "secrets"),
        ("Unusual phrasing found (text that tries to change how Claude follows instructions)", "phrases"),
    ):
        items = getattr(findings, kind)
        print()
        print(f"{title}: {findings.totals[kind]}")
        for item in items:
            print(f"  - {item.label}")
            print(f"    {item.source}:{item.line}  {item.text}")
    for note in findings.notes:
        print(f"Note: {note}")
    for path, reason in findings.skipped:
        print(f"  Skipped: {path} {reason}.")
    for path, reason in listing.skipped:
        print(f"  Skipped: {path} {reason}.")
    if listing.truncated:
        print(f"  Note: the folder has more than {len(listing.files):,} files; only the first were listed.")
    return EXIT_OK
