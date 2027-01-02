"""Guards: what ``miles.feedback`` may import.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db``,
``miles.activity`` and ``miles.feedback`` itself. Never ``fastapi``,
``starlette`` or ``webview``. And only ``miles.feedback.github`` runs a program.
"""

from pathlib import Path

import pytest

from conftest import SRC, imported_names

PACKAGE = SRC / "miles" / "feedback"
ALLOWED_MILES = (
    "miles.config",
    "miles.privatefiles",
    "miles.db",
    "miles.activity",
    "miles.feedback",
)
FORBIDDEN_OUTSIDE = ("fastapi", "starlette", "webview")


def _is_allowed(name: str) -> bool:
    top = name.split(".")[0]
    if top != "miles":
        return top not in FORBIDDEN_OUTSIDE
    return any(
        name == allowed or name.startswith(f"{allowed}.") for allowed in ALLOWED_MILES
    )


def _offenders(package: Path, root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in sorted(package.rglob("*.py"))
        for name in imported_names(path, root)
        if not _is_allowed(name)
    ]


def test_feedback_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(PACKAGE.rglob("*.py"))
    assert _offenders(PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    ["import fastapi", "from miles.ai import service", "from miles import api"],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "feedback"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    assert len(_offenders(package, tmp_path)) == 1


def test_only_the_github_module_runs_a_program_in_feedback() -> None:
    importers = [
        path.name
        for path in sorted(PACKAGE.rglob("*.py"))
        if "subprocess" in imported_names(path)
    ]
    assert importers == ["github.py"]
