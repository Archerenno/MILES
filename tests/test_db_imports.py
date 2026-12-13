"""Guards: what ``miles.db`` may import, and no ``create_all`` in ``src/``."""

import ast
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
DB_PACKAGE = SRC / "miles" / "db"


def _imported_names(path: Path) -> list[str]:
    """Absolute dotted names of everything ``path`` imports, at any depth."""
    package = path.relative_to(SRC).parent.parts
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            parts = package[: len(package) - node.level + 1] if node.level else ()
            module = ".".join([*parts, *([node.module] if node.module else [])])
            names += [f"{module}.{alias.name}" for alias in node.names]
    return names


def _is_allowed(name: str) -> bool:
    if name.split(".")[0] != "miles":
        return True
    return any(
        name == allowed or name.startswith(f"{allowed}.")
        for allowed in ("miles.config", "miles.db")
    )


def test_importing_db_loads_no_higher_layer() -> None:
    code = (
        "import sys, miles.db, miles.db.models\n"
        "banned = ('miles.api', 'miles.desktop', 'miles.cli', 'webview')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_db_imports_only_config_from_miles() -> None:
    paths = sorted(DB_PACKAGE.rglob("*.py"))
    assert paths
    offenders = [
        f"{path.relative_to(SRC)}: {name}"
        for path in paths
        for name in _imported_names(path)
        if not _is_allowed(name)
    ]
    assert offenders == []


def test_no_create_all_call_in_src() -> None:
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", None))
                if name == "create_all":
                    offenders.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert offenders == []
