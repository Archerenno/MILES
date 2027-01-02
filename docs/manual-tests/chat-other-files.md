# Manual Chat From All Files Testing (dev/test-only)

Covers how Chat finds answers in the owner's other systems, lists, notes, reminders, goals and copied work tickets (PR #353, issue #326), and how it says which files it left out (PR #409, issue #377, rows 21 to 27). Extends §25, §31 and §51 of `docs/TESTING_AND_EVALUATION.md` and replaces none of their rows. How it works: "Other files" in [`architecture.md`](../architecture.md#other-files).

Run everything in Git Bash from the worktree root, after `npm run setup`. All files are invented and live in the temporary folder. Nothing calls Claude or costs money, except the `human` rows. Never point the script at `private/`. Create the script once:

```bash
mkdir -p "$TEMP/miles-issue326" && cat > "$TEMP/miles-issue326/probe.py" <<'EOF'
# Writes invented files to a new temporary folder, searches them as the chat
# does and prints what would be sent. Nothing calls Claude.
# Usage: python probe.py FILES QUESTION [LIMIT]
#   FILES is one of the names in SETS below.
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from miles.ai.files import load_owner_files
from miles.ai.search import find_matches
from miles.config import Settings

NOW = datetime(2031, 6, 3, 12, 0)
things = [f"Widget {n:03d}" for n in range(1, 401)]
things[199:202] = ["Purple zeppelin", "Copper walrus", "Velvet anchor"]
BULLETS = "\n".join(f"- {t}" for t in things)


def note(title, body):
    return f"# {title}\nFolder: Example\nModified: 7 Mar 2031 at 9:15 AM\n\n{body}\n"


def reminder(n, title):
    return {f"reminders/r-{n}.txt": f"=== REMINDER\nList: Hangar\nTitle: {title}\n"
            "Due: \nCreated: \nTags: \nParent: \nNotes: \n"}


def tickets(copied, extra=0):
    return {"orbit/tickets.md": f"{copied}\n## Done\n" + "- old ticket\n" * extra
            + "## Next\n- Fix the gantry\n- Paint the hull\n## Later\n"
            + "- some ticket\n" * extra}


SETS = {
    "note": {"notes/a.txt": note("Hangar", BULLETS)},
    "system": {"systems/a.md": f"# Hangar\n{BULLETS}"},
    "onenote": {"onenote/lists.md": f"## Pantry\n- flour\n## Hangar\n{BULLETS}"},
    "reminders": {k: v for n, t in enumerate(things, 1) for k, v in reminder(n, t).items()},
    "spelling": {"notes/a.txt": note("To-Do: Café Trips", "- Alpha\n- Beta")},
    "disagree": {"notes/a.txt": note("Walrus feeding", "- Walrus feeding is at six"),
                 "systems/a.md": "# Animal care\n- Walrus feeding is at nine"},
    "many": {f"notes/n{n}.txt": note(f"Walrus {n}", "- walrus food\n" * 3000) for n in range(20)},
    "thousand": {f"notes/n{n}.txt": note(f"Note {n}", "- entry\n" * 30) for n in range(1000)}
                | {"notes/t.txt": note("Hangar", "- Copper walrus")},
    "old": tickets("Copied 2031-06-01 09:00"),
    "fresh": tickets("Copied 2031-06-03 08:00"),
    "undated": tickets("No date"),
    "long": tickets("Copied 2031-06-03 08:00", 2000),
    "places": {name: "walrus" for name in (
        "goals.txt", "secrets.txt", "systems/a.md", "systems/exports/b.md",
        "notes/c.txt", "notes/sub/d.txt", "orbit/other.md", "planning/e.txt")},
    "broken": {"notes/big.txt": "walrus " * 200_000, "notes/blank.txt": "\n",
               "notes/good.txt": note("Good", "- walrus")},
}

name, question = sys.argv[1:3]
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 12_000
with tempfile.TemporaryDirectory() as folder:
    private = Path(folder) / "private"
    for path, text in SETS[name].items():
        (private / path).parent.mkdir(parents=True, exist_ok=True)
        (private / path).write_text(text, encoding="utf-8")
    # The first read of newly written files is slow on some computers, so read
    # them once before timing starts.
    for path in private.rglob("*"):
        if path.is_file():
            path.read_bytes()
    if name == "broken":
        (private / "notes" / "folder.txt").mkdir()
    settings = Settings(private_dir=private, db_path=Path(folder) / "x.db")
    started = time.perf_counter()
    found = find_matches(question, load_owner_files(settings), limit, NOW)
    took = time.perf_counter() - started
print("matches:", len(found), "| within limit:",
      sum(len(m.section.label) + len(m.section.text) for m in found) <= limit,
      "| under 5 s:", took < 5)
for match in found:
    lines = match.section.text.split("\n")
    at = next((i for i, line in enumerate(lines) if "Copper walrus" in line), 0)
    print(f'{match.section.kind} "{match.section.label}"')
    print("   ", " | ".join(lines[max(at - 1, 0) : at + 4]))
EOF
probe() { uv run --frozen python "$TEMP/miles-issue326/probe.py" "$@"; }
```

A `VIRTUAL_ENV` warning from `uv` can be ignored. The script prints up to five lines of each match, joined with ` | `, starting one line before the walrus if it is there. When finished: `rm -rf "$TEMP/miles-issue326"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The item after a named one in a 400-line exported note is sent in order | `probe note "what comes after copper walrus on my hangar list?"` | `matches: 1`, `within limit: True`, `owner_list "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` | cli |
| 2 | The same works in another system document | `probe system "what comes after copper walrus on my hangar list?"` | `other_system_document "Hangar"`, then the same line as row 1 | cli |
| 3 | The same works for reminders, although each is a file of its own | `probe reminders "what comes after copper walrus on my hangar list?"` | `owner_list "Hangar reminders"`, then the same line as row 1 | cli |
| 4 | The same works in the OneNote lists, below another list | `probe onenote "what comes after copper walrus on my hangar list?"` | `owner_list "OneNote lists"`, then the same line as row 1 | cli |
| 5 | Past the monthly cap (3,000 characters) the item is still found | `probe note "what comes after copper walrus on my hangar list?" 3000` | `within limit: True`, then the same label and line as row 1 | cli |
| 6 | Spelling, capitals, accents and punctuation in a title don't hide it | `probe spelling "what's on my todo cafe tripps?"` | `matches: 1` and `owner_list "To-Do: Café Trips"`, then `- Alpha \| - Beta` | cli |
| 7 | Nothing matching sends nothing | `probe note "quartz violin"` | Only the first line, starting `matches: 0` | cli |
| 8 | A note and a system document that disagree are both sent, with different kinds | `probe disagree "when is walrus feeding?"` | `matches: 2`. `owner_list "Walrus feeding"` with `at six`, and `other_system_document "Animal care"` with `at nine` | cli |
| 9 | Twenty long matching files stay within both limits | `probe many "walrus food"`, then `probe many "walrus food" 3000` | Both times `matches: 2` and `within limit: True` | cli |
| 10 | A thousand files are searched quickly | `probe thousand "what comes after copper walrus on my hangar list?"` | `matches: 1`, `under 5 s: True`, then the label of `Hangar` and `- Copper walrus` | cli |
| 11 | The tickets' label says how old the copy is | `for s in old fresh undated; do probe $s "what's next at ARRO?"; done` | Labels in this order: `Work tickets (copied 2 days ago, more than a day old)`, `Work tickets (copied within the last day)`, `Work tickets (copy date unknown)`. Each is followed by a line ending `## Next \| - Fix the gantry` | cli |
| 12 | Long tickets are answered from their Next part, not the top | `probe long "what's next at ARRO?"` | `[...] \| ## Next \| - Fix the gantry \| - Paint the hull`. No `old ticket` | cli |
| 13 | Only the listed places are searched | `probe places walrus` | `matches: 3`: `other_system_document "a"`, `owner_file "Goals"` and `owner_list "c"`. Nothing named secrets, b, d, other or e | cli |
| 14 | A file over 1 MiB, a blank one and a folder named like a note are skipped without an error | `probe broken walrus` | `matches: 1` and `owner_list "Good"`. No traceback | cli |
| 15 | Links are never followed, unsafe folders are refused and nothing private is logged | `uv run --frozen pytest -q tests/test_ai_files.py; echo "exit $?"` | Nothing failed and the last line is `exit 0`. The link tests may be skipped on Windows without the right to make links | cli |
| 16 | The guide and the README describe the same places, limits and order | Read the output of `sed -n '/^### Other files/,/^### Prompt assembly/p' docs/architecture.md; grep 'When I chat' README.md; grep -n 'file_chars=' src/miles/ai/budget.py` | The guide lists `systems/` (except `active-system.md`), `notes/`, `reminders/`, `onenote/lists.md`, `goals.txt` and `orbit/tickets.md`, and limits of 12,000 and 3,000. The README names other systems, notes and reminders, lists, goals and copied work tickets. The code shows `12_000` and `3_000` | cli |
| 17 | The sources under a reply name the file's title, never its path | In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue326/app"` (the folder must not exist yet) and start the UI dev server. In another: `mkdir -p "$TEMP/miles-issue326/app/private/notes" && printf '# Hangar list\n\n- Copper walrus\n- Velvet anchor\n' > "$TEMP/miles-issue326/app/private/notes/a.txt"`. Open `/chat`, type `what comes after copper walrus?` and press Ctrl+Enter | The canned reply appears. Click `more` on its `from:` line if it has one: the full list ends with `Hangar list` and shows no `notes`, `a.txt` or folder | browser |
| 18 | A message that matches no file adds no source, without a restart | With row 17 still running, send `quartz violin` in `/chat` | Click `more` on the new reply's `from:` line if it has one: the full list names only parts of `The lighthouse keeper's handbook (invented)`, not `Hangar list` | browser |
| 19 | The real Claude answers from a list | In your own MILES with a Claude key, ask what comes after an item you know on one of your lists. Pick one you have never asked about in Chat: earlier replies can be sent again, even after clearing the chat, so an old answer could be repeated. Costs a few cents. Don't copy the reply anywhere public | The right next item, in one to three short sentences, and the list's title in the `from:` line (click `more` if it is cut). It fails if the reply mentions an export date or says the list may be outdated | human |
| 20 | The real Claude follows the order of precedence and says when tickets are old | In your own MILES, ask about something where a note disagrees with your active system document. Then, with a tickets copy more than a day old, ask `What's next at ARRO?` | The active system document's version is given. The second reply gives the first ticket of the Next part and says how old the copy is | human |
| 21 | A reply names no file when none was left out | In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue326/left"` (the folder must not exist yet) and start the UI dev server. In another: `N="$TEMP/miles-issue326/left/private/notes"; mkdir -p "$N"; printf '# Good list\n\n- Copper walrus\n' > "$N/good.txt"`. Open `/chat` and send `copper walrus` | The reply's `from:` line is cut and ends in `more`. Opened, it ends with `Good list`. The words `left out` appear nowhere | browser |
| 22 | One damaged file is named, without a restart | After row 21, in the same second window: `printf 'copper walrus\0' > "$N/damaged.txt"`. Send `copper walrus` again | Directly under the new reply's `from:` line, in the same small muted text: `1 file left out: damaged.txt`. The `from:` line, opened with `more`, still ends with `Good list`. No folder shows. The first reply still has no such line | browser |
| 23 | A file over 1 MiB is named too, and the good file is still used | After row 22: `head -c 1100000 /dev/zero \| tr '\0' 'a' > "$N/huge.txt"`. Send `copper walrus` again | Under the new reply: `2 files left out: damaged.txt, huge.txt`. Its `from:` line, opened with `more`, still ends with `Good list` | browser |
| 24 | The note stays with the reply it belongs to, and stops once the files are gone | After row 23: `rm "$N/damaged.txt" "$N/huge.txt"`. Send `copper walrus` again, then reload the page | The newest reply has no `left out` line. After the reload the second reply still says `1 file left out: damaged.txt`, the third `2 files left out: damaged.txt, huge.txt`, and the first and fourth nothing | browser |
| 25 | A file Windows refuses to open is named (Windows only) | After row 24: `printf 'copper walrus' > "$N/locked.txt"; MSYS_NO_PATHCONV=1 icacls "$(cygpath -w "$N/locked.txt")" /deny "*S-1-1-0:(RD)"`. Send `copper walrus`. Then undo it: `MSYS_NO_PATHCONV=1 icacls "$(cygpath -w "$N/locked.txt")" /remove:d "*S-1-1-0"` | Under the new reply: `1 file left out: locked.txt`, and its `from:` line, opened with `more`, still ends with `Good list` | browser |
| 26 | Damaged, over the limit and unreadable files are named in every place that is searched; blank ones and folders aren't; names reach neither Claude nor the log | `uv run --frozen pytest -q tests/test_ai_files.py -k "left_out or leaves_out or broken_is_not_named"; echo "exit $?"` | `3 passed` and `exit 0` | cli |
| 27 | A reply stored before the update has no note, and the update keeps every message | `uv run --frozen pytest -q tests/test_db_conversation.py -k skipped_files; echo "exit $?"` | `1 passed` and `exit 0` | cli |
