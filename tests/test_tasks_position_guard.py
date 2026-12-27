"""Guard: only ``miles.tasks.ordering`` writes ``position``.

Reports an assignment to a ``.position`` attribute, ``setattr`` with that name,
``position`` passed to a table model with positions or to ``values``, and a
``"position"`` dictionary key. It doesn't follow import aliases or hand-written
SQL.
"""

import ast
from pathlib import Path

import pytest

from conftest import SRC

ORDERING = Path("miles", "tasks", "ordering.py")
# Orders the pre-session checklist, a table of its own.
EXEMPT = (ORDERING, Path("miles", "timer", "items.py"))
ORDERED_MODELS = {
    "Task",
    "TaskList",
    "ChecklistSection",
    "ChecklistItem",
    "ChecklistOccurrenceTask",
}


def _name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def _is_position(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value == "position"


def writes(source: str) -> list[int]:
    """The line of each write of a position in ``source``."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute):
            if node.attr == "position" and not isinstance(node.ctx, ast.Load):
                lines.append(node.lineno)
        elif isinstance(node, ast.Call):
            called = _name(node.func)
            if called in ORDERED_MODELS | {"values"}:
                if any(keyword.arg == "position" for keyword in node.keywords):
                    lines.append(node.lineno)
            if called == "setattr" and any(map(_is_position, node.args)):
                lines.append(node.lineno)
        elif isinstance(node, ast.Dict) and any(map(_is_position, node.keys)):
            lines.append(node.lineno)
    return lines


def offenders(root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}:{line}"
        for path in sorted(root.rglob("*.py"))
        if path.relative_to(root) not in EXEMPT
        for line in writes(path.read_text(encoding="utf-8"))
    ]


def test_only_ordering_writes_a_position() -> None:
    assert offenders(SRC) == []


def test_ordering_exists_and_does_write_positions() -> None:
    assert writes((SRC / ORDERING).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "source",
    [
        "task.position = 1",
        "task.position += 1",
        "task.position: int = 1",
        "a, task.position = 1, 2",
        "for task.position in range(3): pass",
        "setattr(task, 'position', 1)",
        "Task(title='x', position=1)",
        "tasks.TaskList(position=1)",
        "ChecklistItem(position=1)",
        "update(Task).values(position=1)",
        "update(Task).values({'position': 1})",
    ],
)
def test_guard_reports_a_write(tmp_path: Path, source: str) -> None:
    path = tmp_path / "miles" / "api" / "_tmp.py"
    path.parent.mkdir(parents=True)
    path.write_text(source + "\n", encoding="utf-8")
    assert offenders(tmp_path) == ["miles/api/_tmp.py:1"]


def test_guard_allows_reading_and_declaring(tmp_path: Path) -> None:
    (tmp_path / "_tmp.py").write_text(
        "class Row:\n"
        "    position: int\n"
        "x = task.position\n"
        "rows.sort(key=lambda row: row.position)\n"
        "Answer(position=task.position)\n",
        encoding="utf-8",
    )
    assert offenders(tmp_path) == []
