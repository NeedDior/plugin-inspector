"""Run every check on one folder and keep all the results together.

This is the "pipeline": manifest, then file list, then components,
then setup files, then patterns. The report (text or JSON) is made
from the Inspection object, never by looking at the folder again.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from plugin_inspector.components import Components, find_components
from plugin_inspector.config import Config, load_config
from plugin_inspector.manifest import Manifest, load_manifest
from plugin_inspector.patterns import Findings, find_patterns
from plugin_inspector.reader import FileList, list_files


@dataclass
class Inspection:
    folder: Path
    manifest: Manifest
    listing: FileList
    components: Components
    config: Config
    findings: Findings

    @property
    def notes(self) -> list[str]:
        """Every note from every step, in order, without repeats."""
        all_notes = (self.manifest.notes + self.components.notes
                     + self.config.notes + self.findings.notes)
        if self.listing.truncated:
            all_notes.append(
                f"The folder has more than {len(self.listing.files):,} files. "
                "Only the first ones were checked."
            )
        return list(dict.fromkeys(all_notes))

    @property
    def not_read(self) -> list[tuple[str, str]]:
        """Every file or folder that was skipped, with the reason."""
        return list(dict.fromkeys(self.listing.skipped + self.findings.skipped))


def inspect_folder(folder: Path) -> Inspection:
    manifest = load_manifest(folder)
    listing = list_files(folder)
    return Inspection(
        folder=folder.resolve(),
        manifest=manifest,
        listing=listing,
        components=find_components(listing.files, manifest),
        config=load_config(folder, listing.files, manifest),
        findings=find_patterns(folder, listing.files),
    )
