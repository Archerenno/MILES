# Manual System Change Approval Testing (dev/test-only)

Covers approving a system change and recovering from a crash halfway: `src/miles/ai/approval.py`, and `create_bytes_atomic` in `src/miles/privatefiles.py` (PR #502, issue #423). No route or screen uses approval yet, so a small script calls the real code. No row needs the app, a file of yours or Claude. Every run makes its own database and private folder in a temporary folder, with invented text. How it works: "Approving a change" in [`architecture.md`](../architecture.md#approving-a-change).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="$(uv run python -c 'import pathlib, tempfile; print(pathlib.Path(tempfile.gettempdir()).as_posix())')/miles-pr502"
rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOS'
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent))
os.environ.update(MILES_DB_PATH=str(HERE / "miles.db"), MILES_PRIVATE_DIR=str(HERE / "private"))

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from miles.ai import approval, changes
from miles.api import create_app
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

SETTINGS = load_settings()
OLD = b"\xef\xbb\xbf# Lamps\r\n\r\nFirst rule.\r\nOld rule.\r\nLast rule."
NEW = OLD.replace(b"Old rule.", b"New rule.")
DOCUMENT = SETTINGS.private_dir / "systems" / "lamps.md"
HISTORY = SETTINGS.private_dir / "system-history"
DOCUMENT.parent.mkdir(parents=True)
DOCUMENT.write_bytes(OLD)
migrate_to_head(SETTINGS)
engine = create_db_engine(SETTINGS)
with Session(engine) as session:
    changes.add_draft(session, changes.Draft(
        request_text="Invented request", message_id=None, document_key="lamps.md", document_title="Lamps",
        heading_path=["Lamps"], start_line=4, before_line_count=1, before_text="Old rule.\n",
        after_text="New rule.\n", conflicts=[], checked_headings=[["Lamps"]], downgraded=False,
        base_sha256=hashlib.sha256(OLD).hexdigest(),
    ))
    session.commit()


def approve(after_text="New rule.\n"):
    try:
        print(approval.approve(SETTINGS, engine, 1, after_text).status)
    except Exception as error:
        print(getattr(error, "code", type(error).__name__))


def show():
    data = DOCUMENT.read_bytes() if DOCUMENT.exists() else None
    state = {OLD: "old", NEW: "new", None: "gone"}.get(data, "other")
    copies = sorted(HISTORY.iterdir()) if HISTORY.is_dir() else []
    with Session(engine) as session:
        row = changes.get_change(session, 1)
        entries = [(e.kind, e.item_id) for e in session.exec(select(ActivityEntry))]
        print(f"document {state} | row {row.status} | edited {row.owner_edited} | copies {len(copies)} | {entries}")
    return copies


def crash(step):
    """Stop the process's work just before or after one step."""
    work = getattr(approval, step)

    def run(*args):
        if step == "write_bytes_atomic":
            work(*args)
        raise KeyboardInterrupt

    setattr(approval, step, run)
    try:
        approval.approve(SETTINGS, engine, 1, "New rule.\n")
    except KeyboardInterrupt:
        print("stopped")
    setattr(approval, step, work)


match sys.argv[1]:
    case "approve":
        approve()
        [copy] = show()
        print("copy is the old bytes:", copy.read_bytes() == OLD)
        print("copy name fits:", bool(re.fullmatch(r"\d{8}T\d{12}Z-1-apply\.bak", copy.name)))
        approve()
    case "edited":
        approve("Owner rule.\n")
        show()
        print(DOCUMENT.read_bytes() == OLD.replace(b"Old rule.", b"Owner rule."))
    case "changed":
        DOCUMENT.write_bytes(OLD + b" More.")
        approve()
        show()
        DOCUMENT.unlink()
        approve()
        show()
    case "invalid":
        approve("Old rule.\n")
        approve("a\0b\n")
        approve("a" * 1024 * 1024)
        show()
    case "busy":
        HISTORY.write_bytes(b"a file where the folder should be")
        approve()
        show()
        HISTORY.unlink()
        approve()
        show()
    case "crash":
        crash("write_bytes_atomic" if sys.argv[2] == "after" else "create_bytes_atomic")
        show()
        if sys.argv[2] == "unknown":
            DOCUMENT.write_bytes(OLD + b" More.")
        for _ in range(2):
            with TestClient(create_app(SETTINGS, calendar_auto_pull=False)):
                show()
    case "locked":
        import ctypes
        from ctypes import wintypes

        create = ctypes.windll.kernel32.CreateFileW
        create.restype = wintypes.HANDLE
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        # Others may read and write the file but not replace it, as many editors do.
        handle = create(str(DOCUMENT), 0x80000000, 3, None, 3, 0, None)
        approve()
        show()
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(handle))
        approve()
        show()
engine.dispose()
EOS
echo ready
```

When finished: `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Approving writes only the approved line, keeps the exact old bytes in a copy and records one activity entry. A second approval is refused | `uv run python "$W/check.py" approve` | `applied`, `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]`, `copy is the old bytes: True`, `copy name fits: True`, `stale_write` | cli |
| 2 | The owner's own wording is written in place of the draft's, and the row says so | `uv run python "$W/check.py" edited` | `applied`, `document other \| row applied \| edited True \| copies 1 \| [('system_change_applied', '1')]`, `True` | cli |
| 3 | A document that was edited or removed after the draft was made isn't written, and the draft stays | `uv run python "$W/check.py" changed` | `document_changed`, `document other \| row draft \| edited False \| copies 0 \| []`, `document_changed`, `document gone \| row draft \| edited False \| copies 0 \| []` | cli |
| 4 | New text that changes nothing, holds a NUL or makes the document too large is refused before anything changes | `uv run python "$W/check.py" invalid` | `validation_failed` three times, then `document old \| row draft \| edited False \| copies 0 \| []` | cli |
| 5 | When the copy can't be made, the document isn't touched and the draft can be approved again | `uv run python "$W/check.py" busy` | `document_busy`, `document old \| row draft \| edited False \| copies 0 \| []`, `applied`, `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]` | cli |
| 6 | After a crash before the write, starting MILES makes the change a draft again. A second start changes nothing | `uv run python "$W/check.py" crash before` | `stopped`, `document old \| row applying \| edited False \| copies 0 \| []`, then `document old \| row draft \| edited False \| copies 0 \| []` twice | cli |
| 7 | After a crash just after the write, starting MILES marks the change applied and adds its activity entry, once only | `uv run python "$W/check.py" crash after` | `stopped`, `document new \| row applying \| edited False \| copies 1 \| []`, then `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]` twice | cli |
| 8 | After a crash, a document that matches neither version is left alone and the change is marked for a check | `uv run python "$W/check.py" crash unknown` | `stopped`, `document old \| row applying \| edited False \| copies 0 \| []`, then `document other \| row needs_check \| edited False \| copies 0 \| []` twice | cli |
| 9 | On Windows, a document another program holds open isn't damaged, and can be approved once it is closed | On Windows only: `uv run python "$W/check.py" locked` | `document_busy`, `document old \| row draft \| edited False \| copies 1 \| []`, `applied`, `document new \| row applied \| edited False \| copies 2 \| [('system_change_applied', '1')]`. The copy from the failed try stays | cli |
| 10 | The automated tests pass on Windows | On Windows, `uv run pytest -q tests/test_ai_approval.py tests/test_privatefiles.py` | The last line contains `passed` and no `failed` or `error`. Skips are normal, because file links need extra rights | cli |
