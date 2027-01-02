# Manual System Change Store Testing (dev/test-only)

Covers the `system_change` table and the store in `src/miles/ai/changes.py` (#422, PR #433): add a draft, read the open one, discard it and list past changes. Only `src/miles/ai/approval.py` uses them, and no screen reaches that yet, so these rows call the real code from a script. No backend, Claude key or network is needed. Every run makes its own new database in a temporary folder, with invented text. The general migration checks stay in [section 10](../TESTING_AND_EVALUATION.md#10-manual-migration-testing-devtest-only).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="$(uv run python -c 'import pathlib, tempfile; print(pathlib.Path(tempfile.gettempdir()).as_posix())')/miles-pr433"
rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOS'
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

HERE = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
os.environ.update(MILES_DB_PATH=str(HERE / "miles.db"), MILES_PRIVATE_DIR=str(HERE / "private"))

from sqlalchemy import text
from sqlmodel import Session

from miles.ai import changes
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head

SECRET = "invented private words"
DRAFT = changes.Draft(
    request_text=SECRET, message_id=None, document_key="invented", document_title="Invented",
    heading_path=["Invented"], start_line=1, before_line_count=1, before_text=SECRET, after_text=SECRET,
    conflicts=[], checked_headings=[["Invented"]], downgraded=False, base_sha256="a" * 64,
)
migrate_to_head(load_settings())
engine = create_db_engine(load_settings())


def run(work, commit=True):
    """Do one thing in its own session, as a request would."""
    with Session(engine) as session:
        try:
            result = work(session)
        except Exception as error:
            shown = f"{type(error).__name__}: {error}"
            return shown + (" | SHOWS THE TEXT" if SECRET in shown + repr(vars(error)) else "")
        if commit:
            session.commit()
        return result


def add(draft=DRAFT, commit=True):
    return run(lambda s: f"added {changes.add_draft(s, draft).id}", commit)


def discard(change_id):
    return run(lambda s: f"{changes.discard(s, change_id).status} {change_id}")


def opened():
    return run(lambda s: (row := changes.read_open(s)) and f"open {row.id} {row.status}")


def finish(change_id, status):
    """Move a change on, as approving does and undoing will."""
    with engine.begin() as c:
        c.execute(text("UPDATE system_change SET status = :s, after_sha256 = 'h', copy_name = 'c' WHERE id = :i"),
                  {"s": status, "i": change_id})


def listed(before=None):
    def read(s):
        page = changes.list_changes(s, before=before)
        return [(c.change.id, c.change.status, c.can_undo) for c in page.changes], page.next_before
    return run(read)


match sys.argv[1]:
    case "one":
        print(add(commit=False), "| after no commit:", opened())
        print(add(), "|", opened())
        print(add())
    case "discard":
        add()
        print(discard(1), "|", opened(), "|", listed())
        print(discard(1))
        print(discard(99))
        print(add())
    case "list":
        for number, status in enumerate(("applied", "discarded", "undone", "needs_check", "applied"), 1):
            add()
            finish(number, status)
        print(listed())
        add()
        print("with a draft open:", listed()[0][0])
        print(discard(6), "|", listed()[0][0])
        finish(5, "undone")
        print("newest undone:", [row for row in listed()[0] if row[2]])
    case "pages":
        for number in range(1, 53):
            add()
            finish(number, "applied")
        rows, older = listed()
        print(len(rows), rows[0], rows[-1][0], "next", older)
        print(listed(older))
    case "errors":
        print(add(replace(DRAFT, message_id=999)))
        print(add(replace(DRAFT, start_line=-1)))
        print(opened())
engine.dispose()
EOS
echo ready
```

When finished: `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Only one draft can be open, and a draft is stored only when the caller commits | `uv run python "$W/check.py" one` | Three lines: `added 1 \| after no commit: None`, `added 1 \| open 1 draft`, `DraftAlreadyOpen: a system change draft is already open` | cli |
| 2 | Discarding closes a draft and hides it from the list. A second discard and an unknown id give different errors, and a new draft can follow | `uv run python "$W/check.py" discard` | Four lines: `discarded 1 \| None \| ([], None)`, `StaleChange: system change 1 has already moved on`, `ChangeNotFound: no system change with id 99`, `added 2` | cli |
| 3 | The list is newest first without discarded changes. Undo is offered on the newest applied change only, and not while a draft is open or when the newest change was undone | `uv run python "$W/check.py" list` | Four lines: `([(5, 'applied', True), (4, 'needs_check', False), (3, 'undone', False), (1, 'applied', False)], None)`, `with a draft open: (5, 'applied', False)`, `discarded 6 \| (5, 'applied', True)`, `newest undone: []` | cli |
| 4 | The list comes 50 at a time, and the next page carries on where the first stopped | `uv run python "$W/check.py" pages` | Two lines: `50 (52, 'applied', True) 3 next 3` and `([(2, 'applied', False), (1, 'applied', False)], None)` | cli |
| 5 | A draft the database refuses gives an error without any of its text, and stores nothing | `uv run python "$W/check.py" errors` | Three lines: `ChangeStoreFailed: the system change store failed: IntegrityError` twice, then `None`. `SHOWS THE TEXT` appears nowhere | cli |
