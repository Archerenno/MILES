# Share the private-folder check and load and split the active system document

Issue #94, task T9 of epic #17 (MILES chat core). Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §3.7 ("The document", "Splitting"), §4.1 items 3 and 8, §6.1 items 7 and 8, §6.2 items 9 and 11, §6.7 item 47.

## Problem statement

MILES chat has to answer from the owner's system document, `systems/active-system.md` in the private folder. Nothing in the app reads that folder yet. Two things are missing:

1. The safety check that keeps personal files out of the public repo (`check_private_dir`) lives in `miles.extract.__main__`, where `miles.ai` may not import it. `docs/TODO.md` says any second reader of the private folder needs the same check.
2. There is no code that loads the document, reports why it can't be loaded, or splits it into parts that the selector (T10, #95) and the prompt builder (T11, #96) can use.

This task delivers both. Nothing is sent anywhere and no route or UI is added.

## Requirements

### Functional

1. `check_private_dir` and its constant `IGNORED_FOLDER` move from `src/miles/extract/__main__.py` to `src/miles/config.py`. The function body, signature, docstring and returned text are unchanged.
2. The importer imports `check_private_dir` from `miles.config`. Its behaviour, output and exit codes are unchanged.
3. A new module `src/miles/ai/documents.py` has one loader, `load_system_document(settings)`. It reads exactly one file, `systems/active-system.md` under `settings.private_dir`. It opens no other file and lists no folder.
4. The file is read from disk on every call. Nothing is cached, so an edit between two calls is seen by the second.
5. The loader returns a document with a state, one of `loaded`, `missing`, `empty`, `unreadable`, `too_large` or `unsafe_location`. It never raises for a problem with the file or the folder.
6. Bytes are decoded as UTF-8. A leading BOM is dropped. Each invalid byte sequence becomes U+FFFD.
7. Text is split into lines on line feeds only, never with `str.splitlines()`. U+2028, U+2029, U+0085, form feed and the like stay inside their line.
8. A loaded document is split at Markdown headings into parts. Each part has a heading path (for example `Work > Gears`) and its text.
9. Text before the first heading is a part whose heading path is the fixed document name. A document with no headings is one such part.
10. A heading line inside a fenced code block does not split the document.
11. No state, part, error value or `repr` holds a file path, a folder name from the machine, or an exception message.

### Non-functional

- **Privacy.** The real `private/` folder is never read by tests or by the pipeline. Every test document is invented and built in `tmp_path`. No synthetic document is committed as a file. The loader logs nothing and prints nothing.
- **Layering.** `miles.ai.documents` imports only the standard library and `miles.config`. It doesn't call `load_settings()`. `tests/test_ai_imports.py` must stay green without changes.
- **`miles.config` stays import-safe.** Importing it still reads nothing. `check_private_dir` touches the disk only when called.
- **Memory.** The loader never reads more than the size limit plus one byte.
- **Determinism.** Splitting is plain code over text. The same bytes always give the same parts in the same order.
- **Manual steps (hard rule 7).** None. The owner does nothing new; edits to the document apply on the next load with no restart.
- **Accessibility and design.** Not applicable: no UI.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/config.py` | Gains `import os`, `IGNORED_FOLDER` and `check_private_dir`, moved verbatim. Module docstring gains one sentence on the check. |
| `src/miles/extract/__main__.py` | Drops the function, the constant and `import os`. Imports `check_private_dir` from `miles.config` beside `find_repo_root` and `load_settings`. Nothing else changes. |
| `src/miles/ai/documents.py` | New: state, part and document types, the loader and the splitter. |
| `tests/test_extract_command.py` | Imports `check_private_dir` from `miles.config`. `command.os.path.samefile` patches become `config.os.path.samefile`. `command.IGNORED_FOLDER` becomes `config.IGNORED_FOLDER`. Patches of `command.find_repo_root` stay, because `main` still calls that name in its own module. No assertion text changes. |
| `tests/test_ai_documents.py` | New: loader and splitter tests. |
| `tests/test_ai_imports.py` | One edit only: the subprocess test also imports `miles.ai.documents`. |
| `docs/architecture.md`, `docs/extract-package.md`, `docs/TODO.md` | See "Documentation". |

`tests/test_extract_guard.py` needs no change: `__main__` is already allowed to import `miles.config`. Run it to confirm.

### Moving the check

Cut `IGNORED_FOLDER` (with its docstring) and `check_private_dir` and paste them into `miles.config` below `default_env_file`. Don't reword the docstring or the message. The importer's tests are the proof that nothing changed: apart from the three mechanical edits in the table, they must pass as they are.

The check tests stay in `tests/test_extract_command.py`. Moving them to `tests/test_config.py` would make the diff larger and hide whether any assertion changed.

Rejected: leaving the function in `miles.extract` and re-exporting it (the layer rule forbids `miles.ai` importing `miles.extract`); a new `miles.paths` module (the scope names `miles.config`, and a new bottom-layer module would need its own rule in `docs/architecture.md`).

### `miles.ai.documents`

Public names:

```python
DOCUMENT_NAME = "Active system"          # heading of text before the first heading
MAX_DOCUMENT_BYTES = 1024 * 1024         # starting value

class DocumentState(StrEnum):
    LOADED = "loaded"
    MISSING = "missing"
    EMPTY = "empty"
    UNREADABLE = "unreadable"
    TOO_LARGE = "too_large"
    UNSAFE_LOCATION = "unsafe_location"

@dataclass(frozen=True, slots=True)
class DocumentPart:
    heading_path: tuple[str, ...]        # never empty
    text: str                            # may be ""

    @property
    def heading(self) -> str: ...        # " > ".join(heading_path)

@dataclass(frozen=True, slots=True)
class SystemDocument:
    state: DocumentState
    parts: tuple[DocumentPart, ...]      # () unless state is LOADED

def load_system_document(settings: Settings) -> SystemDocument: ...
def split_document(text: str) -> tuple[DocumentPart, ...]: ...
```

The relative location (`systems`, `active-system.md`) is a private constant. `split_document` is public so that T10 and T11 can build parts from synthetic text in their tests without a file.

**Loader steps, in order:**

1. Build the path: `settings.private_dir / "systems" / "active-system.md"`.
2. Safety check. Resolve the private folder and the document path, call `find_repo_root()`, then `check_private_dir` on both resolved paths. The second call covers a link that leads out of the private folder, as the importer does for `staging`. If either returns a reason, or if resolving, `find_repo_root` or the check raises `OSError` or `RuntimeError`, return `unsafe_location`. A check that can't be made must not count as safe. The returned reason text holds a path, so it is dropped, not stored.
3. Open the document in binary mode and read at most `MAX_DOCUMENT_BYTES + 1` bytes. `FileNotFoundError` or `NotADirectoryError` gives `missing`. Any other `OSError` gives `unreadable` (a folder with that name, no permission, a locked file).
4. More than `MAX_DOCUMENT_BYTES` bytes read gives `too_large`. Exactly the limit is accepted.
5. Decode: drop a leading UTF-8 BOM, then `decode("utf-8", errors="replace")`. Turn CRLF and lone CR into LF.
6. Text that is empty or only whitespace gives `empty`.
7. Otherwise return `loaded` with `split_document(text)`.

`find_repo_root` and `check_private_dir` are imported by name, so tests patch `documents.find_repo_root`, as the importer's tests patch `command.find_repo_root`.

**Splitter rules:**

- Lines come from `text.split("\n")`.
- A heading is an ATX heading: up to three spaces, one to six `#`, then at least one space or tab and some text. A closing run of `#` and surrounding whitespace are removed from the heading text. Other inline Markdown in the heading is kept as typed.
- A `#` line with no text is not a heading; it stays in the text.
- A line indented four or more spaces is not a heading.
- A fenced code block opens with up to three spaces and at least three backticks or three tildes. It closes at a line of the same character, at least as long, with nothing after it but whitespace. An unclosed fence runs to the end of the document. Lines inside a fence are never headings.
- Heading path: keep a stack of (level, text). A heading of level *n* removes every entry of level *n* or deeper, then is pushed. The path is the texts on the stack. A skipped level (`#` then `###`) just gives a two-item path.
- A part's text is the lines after its heading up to the next heading of any level, without the heading line. Blank lines at the start and end are removed; everything between is kept exactly. A parent's text doesn't include its children's.
- Every heading gives a part, even with empty text, so that T11 can build the full outline from the parts.
- Text before the first heading gives a first part with heading path `(DOCUMENT_NAME,)`, unless it is only whitespace. Parts under headings are not prefixed with the document name.
- Parts are in document order. Repeated heading paths are kept as separate parts.

### Alternatives rejected

- **Reusing `miles.extract.text`.** `miles.ai` can't import it, and it repairs bad bytes as cp1252, where the scope says "replaced".
- **A Markdown library.** A new dependency for a few dozen lines of line rules, and its line handling would need checking for U+2028.
- **`stat()` for the size.** A second call that can disagree with the read; a bounded read needs no stat.
- **Raising exceptions for file problems.** Messages from `OSError` hold the path, and callers would each have to map them. One state value keeps paths out by construction.
- **Caching with a modification-time check.** The scope says read fresh for each message; a file of at most 1 MB costs nothing to reread.
- **Returning the reason text for `unsafe_location`.** It contains the folder path, which must never reach Claude or the UI.

### Tests (`tests/test_ai_documents.py`)

All documents are invented strings written under `tmp_path`. A small helper writes bytes to `<private>/systems/active-system.md`. Content must be plainly synthetic (for example headings such as "Example area" and "Sample rule"), never a copy or imitation of the owner's document.

Loader:

- `loaded`: a small document, parts returned.
- `missing`: no file; no `systems` folder; `systems` is a file.
- `empty`: zero bytes; only a BOM; only whitespace and newlines.
- `unreadable`: `active-system.md` is a folder. Also a patched open that raises `PermissionError` with a path in its message.
- `too_large`: limit plus one byte. Exactly the limit is `loaded`. Patch `MAX_DOCUMENT_BYTES` to a small number so no megabyte file is written.
- `unsafe_location`: a made-up repo root in `tmp_path` (patch `documents.find_repo_root`) with the private folder at `repo/data`; the same root with `repo/private` is `loaded`. Also: the document is a link from `repo/private/systems/` to a file under `repo/data` (skip where links can't be made); `find_repo_root` raises `RuntimeError`; `os.path.samefile` raises `OSError`.
- No path leaks: for every state above, neither `repr()` of the result nor any field contains `str(tmp_path)`, `active-system` or `systems`.
- Only one file is opened: put a second Markdown file and a subfolder beside the document, then load while recording file opens and folder listings. A `sys.addaudithook` hook that is switched on only during the call is the most direct way (events `open`, `os.listdir`, `os.scandir`, filtered to paths under the private folder). The recorded set must be exactly the document path, with no listing.
- An edit is seen: write, load, rewrite with different text, load again; the second result has the new text.
- The loader accepts the `settings` fixture and never calls `load_settings` (patch it to fail).

Splitter:

- Nested headings: `# Work`, `## Gears`, `### Low`, `## Breaks`, `# Rest` give paths `Work`, `Work > Gears`, `Work > Gears > Low`, `Work > Breaks`, `Rest`.
- A skipped level, a closing `###` run, and a heading with leading spaces.
- Text before the first heading is the first part, headed `DOCUMENT_NAME`. Whitespace-only text before the first heading gives no such part.
- No headings: one part, headed `DOCUMENT_NAME`, with the whole text.
- A heading with no text of its own still gives a part with `text == ""`.
- A BOM before a first-line heading: the heading is recognised and the BOM isn't in any text.
- Bad bytes (`b"\xff"`, a cut-off multi-byte sequence): loaded, with U+FFFD in the text and the rest intact.
- U+2028 inside a line stays in that line, and `\u2028# Not a heading` after it doesn't start a part. The same for U+0085 and form feed.
- CRLF line endings give the same parts as LF.
- Headings inside backtick and tilde fences don't split; a shorter fence inside a longer one doesn't close it; an unclosed fence runs to the end; a heading after a closed fence does split.
- `#` alone, `#hashtag` with no space, and a line indented four spaces are text.
- Source guard: `src/miles/ai/documents.py` has no `splitlines` attribute anywhere (AST walk, as `tests/test_extract_guard.py` does).

### Documentation

- `docs/architecture.md`: a short "System document" subsection under "Conventions for later epics" (the one file, the states, fresh on every call, the splitting rules in brief, no paths in any value). A sentence in "Settings" that `check_private_dir` lives in `miles.config` and every reader or writer of `private_dir` calls it.
- `docs/extract-package.md`: "Folder check" says where the function now lives.
- `docs/TODO.md`: the `MILES_PRIVATE_DIR` entry is reworded. The check is now shared and the document loader calls it; `Settings` still accepts an unsafe value and the desktop window still doesn't call the check.
- `README.md`: only if its "Backend conventions" text names the check's old location; otherwise unchanged.
- `docs/TESTING_AND_EVALUATION.md`: no new rows, because nothing here can be reached from a command, a route or the UI. The existing import-command rows still apply and cover the moved check.

## Acceptance criteria

- [ ] `check_private_dir` and `IGNORED_FOLDER` are defined in `miles.config` and nowhere else; `git diff` shows the function body moved without edits.
- [ ] `python -m miles.extract` behaves as before: `tests/test_extract_command.py` passes with only the import and patch-target edits listed above, and no expected message changed.
- [ ] `tests/test_extract_guard.py` and `tests/test_ai_imports.py` pass; `miles.ai.documents` imports only the standard library and `miles.config`.
- [ ] Each of the six states is produced by a test from a synthetic file or folder in `tmp_path`.
- [ ] A test proves a second file in the same folder is never opened and the folder is never listed.
- [ ] Splitting tests cover nested headings, text before the first heading, no headings, a BOM, bad bytes, U+2028 inside a line, and headings inside fenced code blocks.
- [ ] A test proves an edit between two loads is seen by the second.
- [ ] A test proves no state or value holds a file path.
- [ ] `str.splitlines` is not used in `miles.ai.documents`, checked by a test.
- [ ] No test reads the real `private/` folder, and no synthetic document is committed as a file.
- [ ] Tests written and passing; `npm run check` passes locally; CI green.
- [ ] Permanent documentation updated: `docs/architecture.md`, `docs/extract-package.md`, `docs/TODO.md`.

## Design notes

**What T10 and T11 get.** T10 takes `tuple[DocumentPart, ...]` and scores `heading_path` and `text` separately. T11 takes the chosen parts, every `part.heading` for the outline, and `SystemDocument.state` for its wording of each non-loaded state.

**Example.**

```text
Intro line.            -> ("Active system",)        "Intro line."
# Work                 -> ("Work",)                 ""
## Gears               -> ("Work", "Gears")         "Gear text."
Gear text.
# Rest                 -> ("Rest",)                 "Rest text."
Rest text.
```

**Edge cases.**

- The private folder doesn't exist: the check passes (missing ancestors are skipped), then the open fails: `missing`.
- The made-up repo root doesn't exist: `check_private_dir` raises `FileNotFoundError` from `repo_root.stat()`: `unsafe_location`.
- A heading text that itself contains ` > `: the tuple keeps it apart; only the joined `heading` is ambiguous. Not handled further.
- A document made only of headings is `loaded`, with every part's text empty.
- A NUL byte or other control character is kept as it is.
- On Windows, opening a folder raises `PermissionError`; on Linux, `IsADirectoryError`. Both are `OSError`: `unreadable`.
- The file changes while being read: the read is one call, so the result is whatever the system returned. No lock is taken.
- Order of checks matters: safety first, so an unsafe location is never opened at all.

**Hazards for the executor.**

- Tests in `tests/test_extract_command.py` patch `command.os.path.samefile`. After the move, `command` has no `os`; patch `config.os.path.samefile`.
- pytest's `tmp_path` is outside the repo, so the default private folder passes the check. The unsafe cases need the made-up root.
- An audit hook can't be removed once added. Install it once at module level and gate it with a flag.
- Don't name any folder `state` (ignored by `.gitignore`).

## Open Questions

None block the work. Assumptions made in pipeline mode:

- ASSUMED: the size limit is 1,048,576 bytes and a file of exactly that size is accepted (because the issue says "over 1 MB, starting value" without naming a byte count).
- ASSUMED: the fixed document name is "Active system" (because the issue asks for a fixed name and a label must not hold a file name or path).
- ASSUMED: only ATX headings (`#` to `######`) split the document; underlined (setext) headings don't (because `---` is also a rule or a front-matter line, and a wrong split is worse than a larger part).
- ASSUMED: a part's text leaves out its heading line and its sub-headings' text, and a heading with no text of its own still gives a part (because T10 weighs heading and body matches separately and T11 needs every heading for the outline).
- ASSUMED: CRLF and lone CR are turned into LF before splitting (because the owner's machine is Windows, the importer's `decode_export` does the same, and a trailing CR would break heading matching).
- ASSUMED: a `#` line with no text is ordinary text, not a heading (because an empty heading would give an empty path item).
- ASSUMED: a safety check that can't be completed (`OSError`, or no repo root) gives `unsafe_location` (because the check's own docstring says a failed comparison must not count as safe).
- ASSUMED: the resolved document path is checked as well as the private folder (because the importer checks its resolved `staging` folder for the same reason: a link can lead elsewhere).
- ASSUMED: `systems` being a file, or missing, gives `missing`, and the document path being a folder gives `unreadable` (because the issue names the states but not these cases).
- ASSUMED: `IGNORED_FOLDER` moves with the function, and the check's tests stay in `tests/test_extract_command.py` (because the function needs the constant, and leaving the tests in place shows that no assertion changed).
- ASSUMED: `split_document` is public (because T10 and T11 need parts from synthetic text in their own tests without writing files).
- ASSUMED: no rows are added to `docs/TESTING_AND_EVALUATION.md` (because nothing in this task can be reached by a command, route or UI).
