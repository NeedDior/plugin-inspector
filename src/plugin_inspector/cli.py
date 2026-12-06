"""Command-line entry point.

This module turns what the user typed into options, checks the input,
and prints either a report or a friendly error message.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plugin_inspector import __version__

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

    # The inspection itself is built in later steps.
    print(f"Inspecting: {folder.resolve()}")
    print("(Nothing is checked yet. This is the version 0.1 skeleton.)")
    return EXIT_OK
