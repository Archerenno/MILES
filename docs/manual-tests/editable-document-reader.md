# Manual Editable Document Reader Testing (dev/test-only)

Covers finding the system documents that may be changed and loading one by its key: `src/miles/ai/editable_files.py`, and the title rule it shares with chat (PR #444, issue #419). Only the approval of a system change (`src/miles/ai/approval.py`) uses it, and no screen reaches that yet, so a small script calls the real code on invented files in a temporary folder. No row needs the app, a file of yours or Claude. How it works: "Editable documents" in [`architecture.md`](../architecture.md#editable-documents).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. Every row builds its files afresh. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr444"; rm -rf "$W"; mkdir -p "$W"
git show 68fbfc0:src/miles/ai/files.py > "$W/old_files.py"
cat > "$W/check.py" <<'EOF'
import random
import shutil
import sys
from pathlib import Path

import old_files
from miles.ai import files
from miles.ai.editable_files import load_editable_document, load_editable_documents
from miles.config import Settings, find_repo_root

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
SYSTEMS = PRIVATE / "systems"
SETTINGS = Settings(private_dir=PRIVATE)


def write(name, data=b"Invented rule.\n"):
    path = PRIVATE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def show(settings=SETTINGS):
    print([(d.key, d.title) for d in load_editable_documents(settings)])


def listing():
    write("systems/active-system.md", b"# Something else\n")
    write("systems/tea-rules.md", b"Intro\r\n## Kettle ##\r\n")
    write("systems/plain_old-list.txt")
    write("systems/designed/sleep.md", b"# Sleep\n")
    for name in (".hidden.md", "picture.png", "old/ferns.md", "designed/old/moss.md"):
        write("systems/" + name)
    write("goals.txt")
    show()


def damaged():
    write("systems/good.md")
    write("systems/latin.md", b"caf\xe9\n")
    write("systems/nul.md", b"a\x00b\n")
    write("systems/exact.md", b"a" * 1024 * 1024)
    write("systems/over.md", b"a" * (1024 * 1024 + 1))
    (SYSTEMS / "folder.md").mkdir()
    show()


def link():
    write("systems/one.md")
    write("elsewhere/hidden.md")
    target, designed = PRIVATE / "elsewhere", SYSTEMS / "designed"
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(designed))
    else:
        designed.symlink_to(target)
        (SYSTEMS / "linked.md").symlink_to(target / "hidden.md")
    print((designed / "hidden.md").exists())
    show()


def unsafe():
    write("systems/one.md")
    show()
    show(Settings(private_dir=find_repo_root()))
    show(Settings(private_dir=HERE / "missing"))


def key():
    write("systems/one.md", b"First.\n")
    write("systems/designed/two.md")
    write("goals.txt")
    print(load_editable_document(SETTINGS, "one.md").document.data)
    write("systems/one.md", b"Second.\n")
    print(load_editable_document(SETTINGS, "one.md").document.data)
    print(load_editable_document(SETTINGS, "designed/two.md").key)
    for bad in ("../goals.txt", "designed/../one.md", "designed\\two.md",
                "missing.md", str(SYSTEMS / "one.md")):
        print(load_editable_document(SETTINGS, bad))


def private():
    write("systems/zeppelin.md", b"# Walrus\nVelvet anchor.\n")
    print(load_editable_documents(SETTINGS))


def same():
    pieces = ["# A", "## B ##", "#  ", "    # no", "#no", "", "text", "\ufeff# C"]
    chooser = random.Random(444)
    different = 0
    for number in range(50_000):
        text = "\n".join(chooser.choices(pieces, k=chooser.randint(0, 8)))
        new = files._system_file(f"file_{number}.md", text)
        old = old_files._system_file(f"file_{number}.md", text)
        different += (new.title, new.lines) != (old.title, old.lines)
    print("different:", different)


if (SYSTEMS / "designed").is_junction():
    (SYSTEMS / "designed").rmdir()
shutil.rmtree(PRIVATE, ignore_errors=True)
globals()[sys.argv[1]]()
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Only the `.md` and `.txt` files directly in the two folders are listed, active document first, each with its key and title | `uv run python "$W/check.py" listing` | `[('active-system.md', 'Active system'), ('plain_old-list.txt', 'plain old list'), ('tea-rules.md', 'Kettle'), ('designed/sleep.md', 'Sleep')]`. No `hidden`, `picture`, `ferns`, `moss` or `goals` | cli |
| 2 | A file that isn't UTF-8 text, holds a NUL byte, is over 1 MiB or isn't a regular file is left out; one of exactly 1 MiB is kept | `uv run python "$W/check.py" damaged` | `[('exact.md', 'exact'), ('good.md', 'good')]` | cli |
| 3 | A linked folder isn't entered and a linked file is left out. On Windows this makes a real junction | `uv run python "$W/check.py" link` | `True` (the link works), then `[('one.md', 'one')]`. No `hidden` or `linked` | cli |
| 4 | A private folder that git could track, or that doesn't exist, gives no documents and no error | `uv run python "$W/check.py" unsafe` | `[('one.md', 'one')]` for the safe folder, then `[]` twice | cli |
| 5 | One document is read fresh by its key, and a key that names no listed file is refused | `uv run python "$W/check.py" key` | `b'First.\n'`, `b'Second.\n'`, `designed/two.md`, then `None` five times | cli |
| 6 | Printing a loaded document shows no file name, title, path or text | `uv run python "$W/check.py" private` | One line starting `[EditableDocument(document=RawDocument(sha256=`. No `zeppelin`, `Walrus`, `Velvet` or folder name | cli |
| 7 | Chat's titles and lines for system documents are the same as before this change | `uv run python "$W/check.py" same` | `different: 0`. It compares 50,000 invented documents with the code from before PR #444 | cli |
| 8 | The automated tests pass on Windows, where the linked-folder ones make real junctions | On Windows, `uv run pytest tests/test_ai_editable_files.py` | No failures. A few skips are normal: file links need extra rights, and one test needs a file name Windows can't hold | cli |

Afterwards, run `rm -rf "$W"`.
