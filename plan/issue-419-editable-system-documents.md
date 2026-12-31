# Read the editable system documents safely (#419)

## Source
Issue #419, task T2 of epic #146. Scope `plan/epics/issue-146-system-changes-by-request/scope.md`, sections 2.2 to 2.4, 3.3 and 4, risks 7, 24, 25 and 34. Builds on the T1 model in `miles.ai.editable`.

## Acceptance criteria
- Lists `active-system.md`, the other `.md` and `.txt` files directly in `<private_dir>/systems/`, and the same in `systems/designed/` if it exists. No other subfolder, and no name starting with `.`.
- Each document has a key (path relative to `systems/`, forward slashes) and a title: "Active system" for the active document, otherwise worked out as `load_owner_files` does.
- Leaves out links, junctions, non-regular files, files over 1 MiB and invalid UTF-8.
- An unsafe private folder, or an `OSError` while checking it, gives no documents.
- One document can be read again by its key. A key that points outside the two folders is refused.
- Tests cover each of these with synthetic files.

## Approach
- New module `src/miles/ai/editable_files.py`. `miles.ai.editable` stays pure (no file access).
- `load_editable_documents(settings)` returns the documents; `load_editable_document(settings, key)` returns one or `None`.
- A key is only compared with the keys the listing produces. No path is ever built from it, so no spelling of a key can leave the two folders.
- Each document carries its checked path (hidden from `repr`), so the later writer doesn't rebuild one from the key.
- `miles.ai.files` gets `system_title(name, lines)`, taken out of `_system_file`, so there is one title rule. What chat reads is unchanged.
- A link is refused because its resolved path differs from the path itself, and a junction also by `isjunction`. `check_private_dir` runs on every resolved folder and file before it is read.

## Assumptions
- ASSUMED: all documents in the two folders are listed, including the ARRO work document (because the issue says so and scope assumption 5 records it).
- ASSUMED: a file holding a NUL byte is left out (because chat already treats it as damaged, and it may be UTF-16 that a write would corrupt).
- ASSUMED: an empty or blank file is listed (because the issue doesn't exclude it).
- ASSUMED: a file name that isn't valid text is left out (because its key couldn't be stored or shown).
- ASSUMED: a name in `systems/` that differs from `active-system.md` only in case is the active document where the system ignores case, and is left out otherwise (because that is what the chat's two readers do).
