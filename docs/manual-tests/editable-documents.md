# Manual Editable Documents Testing (dev/test-only)

Covers reading a system document without losing anything, and changing one range of its lines: `src/miles/ai/editable.py`, and the heading rules it shares with `split_document` (PR #431, issue #418). Only the check of Claude's drafted edits (`src/miles/ai/drafted_edit.py`) and the approval of a change (`src/miles/ai/approval.py`) use it, and no screen reaches either yet, so a small script calls the real code. No row needs the app, a file of yours or Claude. All text is invented. How it works: "Editable documents" in [`architecture.md`](../architecture.md#editable-documents).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr431"; rm -rf "$W"; mkdir -p "$W"
git show a318bba:src/miles/ai/documents.py > "$W/old_documents.py"
cat > "$W/check.py" <<'EOF'
import random
import sys

import old_documents
from miles.ai.documents import split_document
from miles.ai.editable import (
    EditError,
    lines_to_text,
    read_document,
    replace_lines,
    sections,
    text_to_lines,
)

BOM = b"\xef\xbb\xbf"
DOC = BOM + b"Intro\r\n# Work\r\none\ntwo\r\n```\r\n# not a heading\r\n```\r\n# Work\r\nlast"


def edit(*args):
    try:
        print(replace_lines(*args))
    except EditError as error:
        print("EditError:", error)


def read():
    document = read_document(DOC)
    print(document.data == DOC, len(document.sha256), document.has_bom)
    print([(line.text, line.ending) for line in document.lines[:4]])
    print(document)


def invalid():
    document = read_document(b"# A\nbad \xff\n")
    print(document.editable, document.lines, document.data)
    edit(b"# A\nbad \xff\n", 1, 1, ["x"])


def headings():
    for s in sections(read_document(DOC), "Sample"):
        print(s.heading_path, s.title, s.first_line, s.last_line)


def change():
    data = BOM + b"a\r\nb\nc\r\n"
    edit(data, 2, 1, ["X"])
    edit(data, 3, 0, ["X"])
    edit(data, 2, 1, [])


def end():
    edit(b"a\r\nb", 2, 1, ["X"])
    edit(b"a\r\nb", 3, 0, ["X"])
    edit(b"a\r\nb", 2, 1, [])
    edit(b"a\r\nb\r\n", 3, 0, ["X"])


def refused():
    edit(b"a\nb\n", 3, 1, ["secret"])
    edit(b"a\nb\n", 1, 1, ["secret\nmore"])
    edit(b"secret\rb\n\n", 2, 1, [])


def text():
    print([lines_to_text(lines) for lines in ([], [""], ["a", "b"])])
    print([text_to_lines(t) for t in ("", "\n", "a\nb", "a\r\nb\r\n", "a\n\n")])


def same():
    pieces = ["# A", "## B ##", "#", "```", "~~~", "- ```", "  ```", "", "  ", "text"]
    chooser = random.Random(431)
    different = 0
    for _ in range(50_000):
        doc = "\n".join(chooser.choices(pieces, k=chooser.randint(0, 12)))
        new = [(p.heading_path, p.text) for p in split_document(doc)]
        old = [(p.heading_path, p.text) for p in old_documents.split_document(doc)]
        different += new != old
    print("different:", different)


globals()[sys.argv[1]]()
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A document is read with its byte order mark and each line's own ending, and printing it shows no text | `uv run python "$W/check.py" read` | `True 64 True`, then `[('Intro', '\r\n'), ('# Work', '\r\n'), ('one', '\n'), ('two', '\r\n')]`, then a line starting `RawDocument(sha256=` with `has_bom=True, editable=True` and none of the words above | cli |
| 2 | A file that isn't valid UTF-8 can't be edited, and its bytes are kept | `uv run python "$W/check.py" invalid` | `False () b'# A\nbad \xff\n'`, then `EditError: the document isn't valid UTF-8` | cli |
| 3 | Sections have the right line numbers. A repeated heading is a separate section, and a heading inside a code block isn't one | `uv run python "$W/check.py" headings` | Three lines: `('Sample',) Sample 1 1`, `('Work',) Work 2 7`, `('Work',) Work 8 9` | cli |
| 4 | Replacing, inserting and removing a line leave the other bytes alone, and a new line takes the ending of the line before it | `uv run python "$W/check.py" change` | `b'\xef\xbb\xbfa\r\nX\r\nc\r\n'`, `b'\xef\xbb\xbfa\r\nb\nX\nc\r\n'`, `b'\xef\xbb\xbfa\r\nc\r\n'` | cli |
| 5 | A file with no final newline still has none after its end is changed, and one with a final newline keeps it | `uv run python "$W/check.py" end` | `b'a\r\nX'`, `b'a\r\nb\r\nX'`, `b'a'`, `b'a\r\nb\r\nX\r\n'` | cli |
| 6 | An edit that can't be made exactly is refused, without showing the document's text | `uv run python "$W/check.py" refused` | `EditError: the line range is outside the document`, then `EditError: the lines can't be written as given` twice. The word `secret` doesn't appear | cli |
| 7 | The stored text tells no lines from one blank line, and a final newline is optional when it is read back | `uv run python "$W/check.py" text` | `['', '\n', 'a\nb\n']`, then `[(), ('',), ('a', 'b'), ('a', 'b'), ('a', '')]` | cli |
| 8 | Chat's splitting of the system document is the same as before this change | `uv run python "$W/check.py" same` | `different: 0`. It compares 50,000 invented documents with the code from before PR #431 | cli |

Afterwards, run `rm -rf "$W"`.
