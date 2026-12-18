"""Guards: no module imports ``webview`` at top level (it must be imported lazily).

One test reads the source, the other imports every ``miles`` module.
"""

import ast
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCANNED_DIRS = ("src", "tests")


def _is_webview(name: str | None) -> bool:
    return name is not None and (name == "webview" or name.startswith("webview."))


def _toplevel_webview_imports(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    lines = []
    for node in tree.body:
        if isinstance(node, ast.Import) and any(
            _is_webview(a.name) for a in node.names
        ):
            lines.append(node.lineno)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and _is_webview(node.module)
        ):
            lines.append(node.lineno)
    return lines


def test_no_module_imports_webview_at_top_level() -> None:
    offenders = []
    for directory in SCANNED_DIRS:
        for path in sorted((REPO_ROOT / directory).rglob("*.py")):
            for lineno in _toplevel_webview_imports(path):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}")
    assert offenders == [], f"top-level webview imports found: {offenders}"


def test_importing_any_miles_module_never_tries_to_import_webview() -> None:
    # This also sees an import inside a module-level "if" or "try". The skipped
    # modules run code when imported and work only inside their own command.
    code = """
import importlib
import pkgutil
import sys

attempts = []


class RefuseWebview:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "webview":
            attempts.append(name)
            raise ModuleNotFoundError(name)


sys.meta_path.insert(0, RefuseWebview())

import miles


def is_skipped(name):
    return (
        name == "miles.migrations.env"
        or name.startswith("miles.migrations.versions")
        or name.endswith(".__main__")
    )


imported = set()
for module in pkgutil.walk_packages(miles.__path__, "miles."):
    if not is_skipped(module.name):
        importlib.import_module(module.name)
        imported.add(module.name)

assert {"miles.cli", "miles.desktop", "miles.api.app"} <= imported, imported
assert attempts == []
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
