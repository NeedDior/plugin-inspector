"""Guard tests for the project's hard rules.

These tests read OUR OWN source code (not plugins) and fail if anyone
adds code that could run programs, use the network, or open files
outside reader.py. They look at the code's structure with Python's
`ast` module, so a pattern *string* like "eval" (which the pattern
finders will need) does not trigger them, but an actual call does.
"""

import ast
from pathlib import Path

import plugin_inspector

SOURCE_DIR = Path(plugin_inspector.__file__).parent

FORBIDDEN_MODULES = {
    "subprocess", "socket", "http", "urllib", "ftplib", "smtplib", "ssl",
    "importlib", "runpy", "ctypes", "multiprocessing", "asyncio", "shutil",
    "webbrowser", "pty", "pickle", "marshal",
}
FORBIDDEN_BUILTIN_CALLS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_OS_CALLS = {"system", "popen", "startfile", "remove", "unlink", "rmdir"}
FILE_OPENING_CALLS = {"open", "read_text", "read_bytes", "write_text", "write_bytes"}


def source_files():
    files = sorted(SOURCE_DIR.glob("*.py"))
    assert files, "no source files found"
    return files


def test_no_forbidden_imports():
    for file in source_files():
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top not in FORBIDDEN_MODULES, f"{file.name} imports {name}"


def test_no_code_running_calls():
    for file in source_files():
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                assert func.id not in FORBIDDEN_BUILTIN_CALLS, f"{file.name} calls {func.id}()"
            if isinstance(func, ast.Attribute):
                is_os_call = isinstance(func.value, ast.Name) and func.value.id == "os"
                if is_os_call:
                    assert func.attr not in FORBIDDEN_OS_CALLS, f"{file.name} calls os.{func.attr}()"
                assert not func.attr.startswith(("exec", "spawn")), f"{file.name} calls .{func.attr}()"


def test_only_reader_opens_files():
    for file in source_files():
        if file.name == "reader.py":
            continue
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            assert name not in FILE_OPENING_CALLS, (
                f"{file.name} calls {name}(); only reader.py may open files"
            )
