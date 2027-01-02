"""Guard: ``miles.activity`` changes a stored entry in one place, and deletes none.

One update is in ``reasons.py`` and sets only ``reason`` and ``note``. The other
is in ``corrections.py`` and sets only a work block's day, start and length. This
reads the source, so it catches a mistake, not a determined way round it. The
database itself doesn't stop a change.
"""

import ast
import re
from pathlib import Path

import pytest

from conftest import SRC

ACTIVITY_PACKAGE = SRC / "miles" / "activity"
THE_ONE_UPDATE = "reasons.py"
# The columns each module's one update may set.
ALLOWED = {
    THE_ONE_UPDATE: ["note", "reason"],
    "corrections.py": ["day", "duration_seconds", "occurred_at"],
}
BANNED = {"update", "delete", "merge", "text", "setattr"}
SQL_WRITE = re.compile(r"\s*(update|delete|replace|insert)\b", re.IGNORECASE)


def _is_banned(name: str) -> bool:
    return name in BANNED or name.startswith("bulk_")


def _allowed_update(tree: ast.Module, columns: list[str]) -> set[ast.AST]:
    """The nodes of the one update, if the module holds exactly that."""
    imports = [
        alias
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == "update" and alias.asname is None
    ]
    names = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "update"]
    values = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "values"
    ]
    if not len(imports) == len(names) == len(values) == 1:
        return set()
    [call] = values
    if call.args or sorted(str(k.arg) for k in call.keywords) != columns:
        return set()
    # Down the chain update(...).where(...).values(...), to the call it starts with.
    start: ast.expr = call
    while isinstance(start, ast.Call) and isinstance(start.func, ast.Attribute):
        start = start.func.value
    if not isinstance(start, ast.Call) or start.func is not names[0]:
        return set()
    return {imports[0], names[0]}


def _offenders(package: Path) -> list[str]:
    found = []
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = path.relative_to(package).as_posix()
        columns = ALLOWED.get(relative)
        allowed = set() if columns is None else _allowed_update(tree, columns)
        # A string that is a whole statement does nothing: it's a docstring.
        docstrings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Expr)}
        for node in ast.walk(tree):
            if node in allowed:
                continue
            match node:
                case ast.alias(name=name):
                    bad = _is_banned(name.split(".")[-1])
                case ast.Name(id=name):
                    bad = _is_banned(name)
                case ast.Attribute(attr=name, ctx=ctx):
                    bad = _is_banned(name) or not isinstance(ctx, ast.Load)
                case ast.Constant(value=str(value)):
                    bad = node not in docstrings and bool(SQL_WRITE.match(value))
                case _:
                    bad = False
            if bad:
                line = getattr(node, "lineno", 0)
                found.append(f"{relative}:{line}: {ast.unparse(node)}")
    return found


ONE_UPDATE = """
from sqlmodel import update
def f(session, reason, note):
    session.exec(update(Entry).where(Entry.id == 1).values(reason=reason, note=note))
"""


def _package(tmp_path: Path, name: str, source: str) -> Path:
    (tmp_path / name).write_text(source, encoding="utf-8")
    return tmp_path


def test_the_package_holds_one_update_and_no_delete() -> None:
    assert (ACTIVITY_PACKAGE / THE_ONE_UPDATE).is_file()
    assert _offenders(ACTIVITY_PACKAGE) == []


@pytest.mark.parametrize("name", ["_tmp.py", THE_ONE_UPDATE])
@pytest.mark.parametrize(
    "source",
    [
        "from sqlalchemy import update as change",
        "from sqlalchemy import delete",
        "from sqlalchemy import delete as drop",
        "from sqlalchemy import text as words",
        "import made_up.delete",
        "sqlalchemy.update(Entry)",
        "table.delete()",
        "session.delete(entry)",
        "session.merge(entry)",
        "text('SELECT 1')",
        "setattr(entry, 'day', day)",
        "session.bulk_save_objects(rows)",
        "session.bulk_update_mappings(Entry, rows)",
        "entry.note = 'x'",
        "entry.count += 1",
        "entry.note: str = 'x'",
        "entry.note, other = 'x', 1",
        "for entry.note in notes: pass",
        "del entry.note",
        "run('UPDATE activity_entry SET note = 1')",
        "run('delete from activity_entry')",
        "run('''\n  Replace INTO activity_entry VALUES (1)''')",
        "run('INSERT INTO activity_entry VALUES (1)')",
        "run(f'DELETE FROM {table}')",
        "run(f'{comment} DELETE FROM activity_entry')",
        "getattr(session, 'delete')(entry)",
    ],
)
def test_the_guard_reports_a_forbidden_form(
    tmp_path: Path, name: str, source: str
) -> None:
    assert _offenders(_package(tmp_path, name, source))


@pytest.mark.parametrize(
    "source",
    [
        ONE_UPDATE.replace("note=note", "note=note, day=1"),
        ONE_UPDATE.replace(", note=note", ""),
        ONE_UPDATE.replace("reason=reason, note=note", "**both"),
        ONE_UPDATE.replace("values(", "values({'day': 1}, "),
        ONE_UPDATE.replace(".values(", ".values(day=1).values("),
        ONE_UPDATE.replace(".values(reason=reason, note=note)", ""),
        ONE_UPDATE + "    session.exec(update(Entry))\n",
        ONE_UPDATE + "    change = update\n",
        ONE_UPDATE + "    session.delete(Entry)\n",
        ONE_UPDATE.replace("import update", "import update as update"),
    ],
)
def test_the_guard_reports_any_other_update_in_reasons(
    tmp_path: Path, source: str
) -> None:
    assert source != ONE_UPDATE
    assert _offenders(_package(tmp_path, THE_ONE_UPDATE, source))


def test_the_one_update_is_allowed_only_in_reasons(tmp_path: Path) -> None:
    assert _offenders(_package(tmp_path, THE_ONE_UPDATE, ONE_UPDATE)) == []
    assert _offenders(_package(tmp_path, "_tmp.py", ONE_UPDATE))


def test_a_correction_may_set_only_its_own_columns(tmp_path: Path) -> None:
    good = ONE_UPDATE.replace(
        "reason=reason, note=note", "day=1, occurred_at=2, duration_seconds=3"
    )
    assert _offenders(_package(tmp_path, "corrections.py", good)) == []
    bad = good.replace("day=1", "day=1, note=4")
    assert _offenders(_package(tmp_path, "corrections.py", bad))
    assert _offenders(_package(tmp_path, "corrections.py", ONE_UPDATE))


def test_the_guard_allows_adding_and_reading(tmp_path: Path) -> None:
    source = '''
"""Update nothing here."""
from sqlmodel import select
class Page:
    """Delete nothing here."""
    size: int = 1
    """Insert nothing here."""
def f(session, entry, updated):
    session.add(entry)
    kind = entry.kind
    return session.exec(select(entry)), "Updated", f"{updated} rows"
'''
    assert _offenders(_package(tmp_path, "_tmp.py", source)) == []
