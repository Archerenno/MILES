# Manual Drafted Edit Testing (dev/test-only)

Covers reading Claude's reply to a request for a system change, and refusing any reply that isn't a certain edit: `src/miles/ai/drafted_edit.py` (PR #445, issue #420). Nothing in the app uses it yet, so a small script calls the real code. No row needs the app, a file of yours or Claude. All text is invented. How it works: "Drafted edits" in [`architecture.md`](../architecture.md#drafted-edits).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr445"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import sys

from miles.ai.drafted_edit import DraftedEdit, SentSection, parse_drafted_edit
from miles.ai.editable import read_document, replace_lines, sections, text_to_lines

DOC = b"# Study\r\nRead ten pages.\r\nWrite notes.\r\nWalk.\r\nWalk.\r\n# Sleep\r\nLights out at ten."
KEYWORD = b"# Odd\nkeep\nREPLACE:\nold\n"


def run(reply, data=DOC):
    document = read_document(data)
    sent = {
        n: SentSection("sample.md", "Sample", document, section)
        for n, section in enumerate(sections(document, "Sample"), 1)
    }
    result = parse_drafted_edit(reply, sent)
    if not isinstance(result, DraftedEdit):
        print(result.value)
        return None
    print(result.heading_path, result.start_line, result.before_line_count)
    print([result.before_text, result.after_text])
    for c in result.conflicts:
        print(c.document_title, c.heading_path, c.line, c.found)
    after = text_to_lines(result.after_text)
    print(replace_lines(data, result.start_line, result.before_line_count, after))
    return result


def edit(find, replace, section=1, more=""):
    return f"SECTION: {section}\nFIND:\n{find}\nREPLACE:\n{replace}{more}"


def change():
    run(edit("Read ten pages.\nWrite notes.", "Read two pages.\nWrite notes."))


def add():
    run(edit("Lights out at ten.", "Lights out at ten.\nNo phone.", 2))


def remove():
    run("SECTION: 1\nFIND:\nWrite notes.\nREPLACE:")


def none():
    run("NONE")


def nomatch():
    for find in ("Read 10 pages.", "Read ten pages. ", "Lights out at ten.", "Walk."):
        run(edit(find, "New."))


def same():
    run(edit("Write notes.", "Write notes."))


def malformed():
    good = edit("Write notes.", "Write more.")
    for reply in (
        "",
        "Here is the edit.\n" + good,
        good.replace("SECTION: 1", "SECTION: 9"),
        good.replace("REPLACE:\n", ""),
        good + "\nFIND:\nWalk.",
        good + "\nCONFLICT: 2",
        good + "\nCONFLICT: 2 | Lights out at ten.\nDone.",
    ):
        run(reply)


def conflicts():
    more = "\nCONFLICT: 2 | Lights out at ten.\nCONFLICT: 2 | Lights out late.\nCONFLICT: 9 | Walk."
    run(edit("Write notes.", "Write more.", more=more))


def keyword():
    run(edit("old", "new"), KEYWORD)


def private():
    print(run(edit("Write notes.", "Write more.")))


globals()[sys.argv[1]]()
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Changing one line gives only the line that differs, with its line number in the file, and applying it leaves every other byte alone | `uv run python "$W/check.py" change` | `('Study',) 2 1`, `['Read ten pages.\n', 'Read two pages.\n']`, then the whole file as bytes, with `Read two pages.` as the only difference and every `\r\n` kept | cli |
| 2 | An added line has an empty "before" and the position it goes in | `uv run python "$W/check.py" add` | `('Sleep',) 8 0`, `['', 'No phone.\n']`, then bytes ending `Lights out at ten.\r\nNo phone.'` | cli |
| 3 | An empty `REPLACE` removes the line | `uv run python "$W/check.py" remove` | `('Study',) 3 1`, `['Write notes.\n', '']`, then bytes without `Write notes.` | cli |
| 4 | `NONE` means no section fits | `uv run python "$W/check.py" none` | `change_no_section` | cli |
| 5 | Text that isn't in the section exactly once is refused: reworded, with an extra space, from another section, or there twice | `uv run python "$W/check.py" nomatch` | `change_unusable` four times, and nothing else | cli |
| 6 | A reply that changes nothing is refused | `uv run python "$W/check.py" same` | `change_unusable` | cli |
| 7 | A malformed reply is refused without an error: empty, text before it, an unknown section, no `REPLACE`, a second edit, an incomplete conflict, text after a conflict | `uv run python "$W/check.py" malformed` | `change_unusable` seven times, with no traceback | cli |
| 8 | Each conflict shows its document, section and line, and whether that line really is there. One that names an unknown section is dropped | `uv run python "$W/check.py" conflicts` | After the first two lines, exactly two conflict lines: `Sample ('Sleep',) Lights out at ten. True` and `Sample ('Sleep',) Lights out late. False` | cli |
| 9 | A section holding a line that looks like the reply format can't be edited | `uv run python "$W/check.py" keyword` | `change_unusable` | cli |
| 10 | Printing a draft shows none of its text | `uv run python "$W/check.py" private` | The last line is `DraftedEdit(base_sha256='...', start_line=3, before_line_count=1)`, with a 64-character hash and no title, heading or document text | cli |

Afterwards, run `rm -rf "$W"`.
