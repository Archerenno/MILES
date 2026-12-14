"""Guard: ``miles.extract`` modules take explicit paths and never ``splitlines()``.

Only ``__main__`` may look up settings or the repo root.
"""

import ast
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "src" / "miles" / "extract"
SETTINGS_NAMES = {"load_settings", "find_repo_root"}


def _imported(node: ast.Import | ast.ImportFrom) -> set[str]:
    """Absolute dotted names an import statement in ``miles.extract`` refers to."""
    if isinstance(node, ast.Import):
        return {alias.name for alias in node.names}
    module = node.module or ""
    if node.level:
        package = ["miles", "extract"][: 3 - node.level]
        module = ".".join([*package, *filter(None, [module])])
    return {module} | {f"{module}.{alias.name}" for alias in node.names}


def _is_module(name: str, module: str) -> bool:
    return name == module or name.startswith(module + ".")


def find_offences(source: str, *, is_main: bool = False) -> list[str]:
    """Return what ``source``, a module of ``miles.extract``, isn't allowed to use."""
    offences = []
    for node in ast.walk(ast.parse(source)):
        names: set[str] = set()
        if isinstance(node, ast.Name):
            names = {node.id}
        elif isinstance(node, ast.Attribute):
            names = {node.attr}
            if node.attr == "splitlines":
                offences.append(f"{node.lineno}: splitlines")
        elif isinstance(node, ast.Import | ast.ImportFrom):
            names = {alias.name for alias in node.names}
            imported = _imported(node)
            if any(_is_module(name, "miles.db") for name in imported):
                offences.append(f"{node.lineno}: miles.db")
            if not is_main and any(_is_module(n, "miles.config") for n in imported):
                offences.append(f"{node.lineno}: miles.config")
        if not is_main:
            for name in sorted(names & SETTINGS_NAMES):
                offences.append(f"{node.lineno}: {name}")
    return offences


def test_package_has_no_offences() -> None:
    paths = sorted(PACKAGE_DIR.rglob("*.py"))
    assert {"__main__.py", "text.py", "staging.py"} <= {path.name for path in paths}
    offences = [
        f"{path.name}:{offence}"
        for path in paths
        for offence in find_offences(
            path.read_text(encoding="utf-8"), is_main=path.name == "__main__.py"
        )
    ]
    assert offences == []


@pytest.mark.parametrize(
    ("source", "offence"),
    [
        ("def f():\n    return load_settings()", "2: load_settings"),
        ("root = config.find_repo_root()", "1: find_repo_root"),
        ("from somewhere import load_settings as ls", "1: load_settings"),
        ("import miles.config", "1: miles.config"),
        ("from miles.config import Settings", "1: miles.config"),
        ("from miles import config", "1: miles.config"),
        ("from .. import config", "1: miles.config"),
        ("from ..config import Settings", "1: miles.config"),
        ("import miles.db.models", "1: miles.db"),
        ("from miles import db", "1: miles.db"),
        ("from ..db import models", "1: miles.db"),
        ("lines = 'a'.splitlines()", "1: splitlines"),
    ],
)
def test_guard_finds_each_offence(source: str, offence: str) -> None:
    assert find_offences(source) == [offence]


def test_guard_accepts_a_clean_module() -> None:
    source = "from miles.extract import staging\nfrom . import text\nx = 'a'.split()"
    assert find_offences(source) == []


def test_guard_lets_main_use_settings_only() -> None:
    allowed = "from miles.config import load_settings\nload_settings()"
    assert find_offences(allowed, is_main=True) == []
    assert find_offences("import miles.db", is_main=True) == ["1: miles.db"]
    assert find_offences("'a'.splitlines()", is_main=True) == ["1: splitlines"]
