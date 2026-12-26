"""Guard: task code reads the time only through ``miles.tasks.clock``.

Covers every file in ``miles.tasks`` except ``clock.py``, and the task routes
``miles/api/tasks.py`` and ``miles/api/checklists.py`` once they exist. It
follows import aliases, but not assignments (``d = date``) or ``getattr``.
"""

import ast
from pathlib import Path

import pytest

from conftest import SRC

CLOCK = Path("miles", "tasks", "clock.py")
ROUTES = (Path("miles", "api", "tasks.py"), Path("miles", "api", "checklists.py"))
TIME_READS = {
    "datetime.date.today",
    "datetime.datetime.today",
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
}


def guarded_files(root: Path) -> list[Path]:
    package = sorted((root / "miles" / "tasks").rglob("*.py"))
    routes = [root / route for route in ROUTES if (root / route).exists()]
    return [path for path in package if path != root / CLOCK] + routes


def _datetime_names(tree: ast.AST) -> dict[str, str]:
    """What each name imported from ``datetime`` stands for, as a dotted name."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "datetime":
                    names[alias.asname or alias.name] = "datetime"
        elif isinstance(node, ast.ImportFrom) and node.module == "datetime":
            for alias in node.names:
                names[alias.asname or alias.name] = f"datetime.{alias.name}"
    return names


def _dotted(node: ast.AST, names: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.Attribute):
        owner = _dotted(node.value, names)
        return owner and f"{owner}.{node.attr}"
    return None


def time_reads(path: Path, root: Path) -> list[str]:
    """Each direct read of the time in ``path``, called or not."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = _datetime_names(tree)
    reads = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            reads += ["utc_now" for alias in node.names if alias.name == "utc_now"]
        elif isinstance(node, ast.Name) and node.id == "utc_now":
            reads.append("utc_now")
        elif isinstance(node, ast.Attribute):
            if node.attr == "utc_now":
                reads.append("utc_now")
            elif (dotted := _dotted(node, names)) in TIME_READS:
                reads.append(dotted)
    return [f"{path.relative_to(root).as_posix()}: {read}" for read in reads]


def _plant(root: Path, relative: str, source: str = "") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source + "\n", encoding="utf-8")
    return path


def test_no_guarded_file_reads_the_time() -> None:
    paths = guarded_files(SRC)
    assert paths
    assert [read for path in paths for read in time_reads(path, SRC)] == []


def test_the_clock_is_exempt_and_does_read_the_time() -> None:
    clock = SRC / CLOCK
    assert clock.exists()
    assert clock not in guarded_files(SRC)
    assert time_reads(clock, SRC) == ["miles/tasks/clock.py: utc_now"]


@pytest.mark.parametrize(
    ("source", "read"),
    [
        ("from datetime import date\ndate.today()", "datetime.date.today"),
        (
            "from datetime import UTC, datetime\ndatetime.now(UTC)",
            "datetime.datetime.now",
        ),
        (
            "from datetime import datetime\ndatetime.utcnow()",
            "datetime.datetime.utcnow",
        ),
        ("from datetime import datetime\ndatetime.today()", "datetime.datetime.today"),
        ("import datetime\ndatetime.datetime.now()", "datetime.datetime.now"),
        ("import datetime as dt\ndt.date.today()", "datetime.date.today"),
        ("from datetime import datetime as D\nD.now()", "datetime.datetime.now"),
        ("from miles.db.base import utc_now", "utc_now"),
        ("from miles.db import utc_now", "utc_now"),
        ("from miles.db import base\nbase.utc_now()", "utc_now"),
        (
            "from datetime import date\ndef f():\n    return date.today()",
            "datetime.date.today",
        ),
        (
            "from datetime import date\nfield(default_factory=date.today)",
            "datetime.date.today",
        ),
    ],
)
def test_guard_reports_a_time_read(tmp_path: Path, source: str, read: str) -> None:
    path = _plant(tmp_path, "miles/tasks/_tmp.py", source)
    assert guarded_files(tmp_path) == [path]
    assert time_reads(path, tmp_path) == [f"miles/tasks/_tmp.py: {read}"]


def test_guard_reports_every_read(tmp_path: Path) -> None:
    source = "from datetime import date\ndate.today()\ndate.today()"
    path = _plant(tmp_path, "miles/tasks/_tmp.py", source)
    assert len(time_reads(path, tmp_path)) == 2


def test_guard_allows_the_clock_and_date_arithmetic(tmp_path: Path) -> None:
    path = _plant(
        tmp_path,
        "miles/tasks/_tmp.py",
        "from datetime import UTC, date, datetime, time, timedelta\n"
        "clock.today()\n"
        "runtime.clock.now()\n"
        "date(2031, 6, 3) + timedelta(days=1)\n"
        "datetime.combine(date(2031, 6, 3), time(12), UTC)\n"
        "'date.today()'  # datetime.now()",
    )
    assert time_reads(path, tmp_path) == []


def test_guard_covers_the_package_and_the_task_routes(tmp_path: Path) -> None:
    guarded = [
        _plant(tmp_path, relative)
        for relative in (
            "miles/tasks/rules.py",
            "miles/tasks/sub/clock.py",
            "miles/api/tasks.py",
            "miles/api/checklists.py",
        )
    ]
    _plant(tmp_path, "miles/tasks/clock.py")
    _plant(tmp_path, "miles/api/health.py")
    assert sorted(guarded_files(tmp_path)) == sorted(guarded)
