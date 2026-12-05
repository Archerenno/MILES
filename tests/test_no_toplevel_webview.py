"""Guard: no module imports ``webview`` at top level (it must be imported lazily)."""

import ast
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
