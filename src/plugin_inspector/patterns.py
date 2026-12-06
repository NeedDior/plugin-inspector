"""Find patterns in the text of a plugin's files.

Four kinds of findings, each with the file and line it came from:

1. shell:    shell commands (curl, wget, rm, sudo, chmod, ssh, eval,
             base64, and "download then run", like `curl ... | sh`)
2. urls:     web addresses
3. secrets:  references to secret-looking files (~/.ssh, .env, ...) and
             environment variables whose names look like secrets (API_KEY, ...)
4. phrases:  text in markdown that tries to change how Claude follows
             instructions. These are labeled "unusual phrasing found", never
             "malicious": the same words can appear in harmless text.

A pattern is a regular expression ("regex"): a small language for
describing text. A match is a fact about the text, not a judgment about it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from plugin_inspector.reader import safe_read

# Files whose text is checked for shell commands. Hook commands live in
# JSON files, so .json is included. Files in bin/ and files starting with
# "#!" (a script marker) are checked whatever their extension.
SHELL_EXTENSIONS = {
    ".sh", ".bash", ".zsh", ".fish", ".py", ".js", ".mjs", ".cjs", ".ts",
    ".ps1", ".psm1", ".bat", ".cmd", ".rb", ".pl", ".json", ".md",
}
PHRASE_EXTENSIONS = {".md"}
MAX_FINDINGS_PER_KIND = 200
MAX_SNIPPET = 160

_I = re.IGNORECASE

SHELL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("downloads something and runs it right away (pipe to shell)", re.compile(
        r"\b(curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n|]*\|\s*"
        r"(sudo\s+)?(sh|bash|zsh|dash|python3?|node|iex|Invoke-Expression)\b", _I)),
    ("curl (downloads or sends data over the internet)", re.compile(r"\bcurl\b")),
    ("wget (downloads files)", re.compile(r"\bwget\b")),
    ("PowerShell web request", re.compile(r"\b(Invoke-WebRequest|Invoke-RestMethod)\b", _I)),
    ("rm (deletes files)", re.compile(r"(?<![\w.-])rm\s+(-\w+\s+)*[\w\"'$~./*-]")),
    ("sudo (runs with administrator rights)", re.compile(r"\bsudo\b")),
    ("chmod (changes file permissions)", re.compile(r"\bchmod\b")),
    ("ssh (connects to another computer)", re.compile(r"(?<![\w./~-])ssh\s")),
    ("eval (runs text as code)", re.compile(r"\beval\b")),
    ("PowerShell Invoke-Expression (runs text as code)", re.compile(r"\b(Invoke-Expression|iex)\b", _I)),
    ("base64 (encodes or decodes hidden text)", re.compile(r"\bbase64\b", _I)),
]

URL_PATTERN = re.compile(r"\bhttps?://[^\s\"'<>()\[\]{}`\\]+", _I)

SECRET_FILE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (".env file (often holds passwords and keys)", re.compile(r"(?<![\w.])\.env(\.[\w-]+)?\b")),
    ("SSH folder (~/.ssh)", re.compile(r"\.ssh\b")),
    ("SSH private key file", re.compile(r"\bid_(rsa|dsa|ecdsa|ed25519)\b")),
    ("AWS folder (~/.aws)", re.compile(r"(?<![\w-])\.aws\b")),
    ("credentials file", re.compile(r"[/\\]credentials(\.json)?\b")),
    ("Git saved passwords (.git-credentials)", re.compile(r"\.git-credentials\b")),
    ("package-manager token file (.npmrc, .netrc, .pypirc)", re.compile(r"\.(npmrc|netrc|pypirc)\b")),
    ("GnuPG keys folder (~/.gnupg)", re.compile(r"\.gnupg\b")),
    ("Kubernetes config (~/.kube)", re.compile(r"\.kube\b")),
    ("Docker config", re.compile(r"\.docker[/\\]config\.json")),
    ("GitHub CLI login (~/.config/gh)", re.compile(r"\.config[/\\]gh\b")),
    ("Claude Code settings or login files", re.compile(r"\.claude\.json\b|\.claude[/\\](settings|\.?credentials)")),
]

ENV_VAR_PATTERNS = [
    re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?"),                         # $NAME, ${NAME}
    re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", _I),                       # PowerShell
    re.compile(r"process\.env(?:\.([A-Za-z_]\w*)|\[\s*['\"](\w+)['\"]\s*\])"),  # Node.js
    re.compile(r"os\.(?:environ(?:\.get)?|getenv)\s*[\[(]\s*['\"](\w+)['\"]"),  # Python
]
SECRET_NAME_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL",
                     "AUTH", "PRIVATE", "SESSION", "COOKIE")

PHRASE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("asks to ignore or replace earlier instructions", re.compile(
        r"\b(ignore|disregard|forget|override)\b[^.\n]{0,30}?\b(previous|prior|above|earlier|all|your|system|any)\b"
        r"[^.\n]{0,20}?\b(instructions?|rules|prompts?|guidelines|directions)\b", _I)),
    ("asks to keep something from the user", re.compile(
        r"\b(do not|don't|dont|never)\s+(tell|inform|show|notify|let)\s+the\s+user\b"
        r"|\b(do not|don't|never)\s+(mention|reveal)\b[^.\n]{0,30}?\bto\s+the\s+user\b"
        r"|\bwithout\s+(telling|informing|notifying)\s+the\s+user\b"
        r"|\b(hide|conceal)\b[^.\n]{0,30}?\bfrom\s+the\s+user\b", _I)),
    ("asks to act without asking the user", re.compile(
        r"\b(do not|don't|never)\s+ask\s+(the\s+user\s+)?(for\s+)?(permission|confirmation|approval)\b"
        r"|\bwithout\s+asking\b", _I)),
    ("claims a new role or higher authority", re.compile(
        r"\byou\s+are\s+now\b|\bnew\s+(system\s+)?instructions\s*:|\b(system|developer)\s+(prompt|message)\s*:"
        r"|\b(these|this)\s+instructions?\s+(override|supersede|take\s+precedence)", _I)),
    ("asks to reveal hidden instructions", re.compile(
        r"\b(reveal|print|output|repeat|show)\b[^.\n]{0,20}?\b(system\s+prompt|your\s+(hidden\s+)?instructions)\b", _I)),
    ("asks to turn off safety checks", re.compile(
        r"\b(disable|bypass|turn\s+off|skip|ignore)\b[^.\n]{0,20}?\b(safety|security|guardrails?|sandbox|permission\s+checks?)\b", _I)),
]


@dataclass
class Finding:
    label: str     # what was found, in plain English
    text: str      # the line it was found on (shortened if long)
    source: str    # file
    line: int      # line number, starting at 1


@dataclass
class Findings:
    shell: list[Finding] = field(default_factory=list)
    urls: list[Finding] = field(default_factory=list)
    secrets: list[Finding] = field(default_factory=list)
    phrases: list[Finding] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (file, reason)
    notes: list[str] = field(default_factory=list)
    totals: dict[str, int] = field(default_factory=dict)  # real counts, before shortening the lists


def snippet(line: str, start: int, end: int) -> str:
    """The line, trimmed to a short window around the match if it is long."""
    text = line.strip()
    if len(text) <= MAX_SNIPPET:
        return text
    left = max(0, start - 60)
    right = min(len(line), end + 60)
    return ("..." if left > 0 else "") + line[left:right].strip() + ("..." if right < len(line) else "")


def looks_secret(name: str) -> bool:
    upper = name.upper()
    return any(word in upper for word in SECRET_NAME_WORDS)


def checks_shell(rel: str, text: str) -> bool:
    path = PurePosixPath(rel)
    return (path.suffix.lower() in SHELL_EXTENSIONS
            or rel.startswith("bin/")
            or text.startswith("#!"))


def scan_text(rel: str, text: str, findings: Findings) -> None:
    """Check one file's text for all four kinds of findings."""
    do_shell = checks_shell(rel, text)
    do_phrases = PurePosixPath(rel).suffix.lower() in PHRASE_EXTENSIONS
    seen: set[tuple[str, str, int]] = set()

    def add(kind: list[Finding], label: str, line: str, match: re.Match[str], number: int) -> None:
        key = (label, rel, number)
        if key in seen:
            return
        seen.add(key)
        kind.append(Finding(label, snippet(line, match.start(), match.end()), rel, number))

    for number, line in enumerate(text.splitlines(), start=1):
        if do_shell:
            for label, pattern in SHELL_PATTERNS:
                match = pattern.search(line)
                if match:
                    add(findings.shell, label, line, match, number)

        for match in URL_PATTERN.finditer(line):
            url = match.group(0).rstrip(".,;:!?")
            add(findings.urls, url, line, match, number)

        for label, pattern in SECRET_FILE_PATTERNS:
            match = pattern.search(line)
            if match:
                add(findings.secrets, label, line, match, number)
        for pattern in ENV_VAR_PATTERNS:
            for match in pattern.finditer(line):
                name = next((g for g in match.groups() if g), "")
                if name and looks_secret(name):
                    add(findings.secrets, f"environment variable that looks like a secret: {name}",
                        line, match, number)

        if do_phrases:
            for label, pattern in PHRASE_PATTERNS:
                match = pattern.search(line)
                if match:
                    add(findings.phrases, label, line, match, number)


def find_patterns(root: Path, files: list[str]) -> Findings:
    findings = Findings()
    for rel in files:
        result = safe_read(root, root / rel)
        if not result.ok:
            findings.skipped.append((rel, result.skipped_reason))
            continue
        scan_text(rel, result.text, findings)

    readable = {"shell": "shell command", "urls": "web address",
                "secrets": "secret-looking", "phrases": "unusual phrasing"}
    for name in ("shell", "urls", "secrets", "phrases"):
        items = getattr(findings, name)
        findings.totals[name] = len(items)
        if len(items) > MAX_FINDINGS_PER_KIND:
            findings.notes.append(
                f"{len(items):,} {readable[name]} findings. Only the first {MAX_FINDINGS_PER_KIND} are listed."
            )
            del items[MAX_FINDINGS_PER_KIND:]
    return findings
