# Data export and import (ML-03)

How to get Apple Notes, Apple Reminders, the course checklist and the Structured export into the private folder, then import them once.

Everything goes in the gitignored `private/` folder of the main MILES folder. Never paste an export, a staging file or their content into chat, issues, PRs, code or tests.

**Check the two Shortcut recipes first.** They were written from the project's planning notes and weren't tested on a phone. Compare them with the Shortcuts you actually used, and correct this page if they differ.

| What | Where |
|---|---|
| Notes, one `.txt` per note | `private/notes/` |
| Open reminders, one `.txt` per reminder | `private/reminders/` |
| Checklist, one `.csv` per tab | `private/sheets/` |
| Structured export, as it is | `private/archive/structured/` |
| Staging files (written by the import) | `private/staging/` |

This page assumes the default folder. If `.env` sets `MILES_PRIVATE_DIR`, the plain import command reads and writes there instead.

## Notes (iPhone Shortcut)

1. In the Shortcuts app, make a new Shortcut. Add **Find Notes** with no filter and the limit off.
2. Add **Repeat with Each** over the found notes.
3. Inside the repeat, add a **Text** action with this content. Each `<...>` is the note's variable of that name, not text to type:

   ```
   # <Name>
   Folder: <Folder>
   Created: <Creation Date>
   Modified: <Last Modified Date>

   <Body>
   ```

4. Still inside the repeat, add **Save File**. Save the text to a new iCloud Drive folder as `NotesExport.txt`, with "Ask Where to Save" and "Overwrite If File Exists" off. Shortcuts then numbers the files itself (`NotesExport-2.txt` and so on).
5. Run it. Copy all the `.txt` files from iCloud Drive into `private/notes/` on the PC, without renaming them.

Line 1 must start with `# `, or the file is skipped. Dates must look like `3 Jun 2031 at 7:02 PM`. Any other form is left out, with a `date_unparsed` warning. A note with no body is fine.

**To redo this export**, check that the previous files are in `private/notes/`, and only then empty the iCloud Drive folder and run the Shortcut again. Replace all the files in `private/notes/` with the new ones instead of adding to them, or old and new notes get mixed. For a later catch-up, follow [the last section](#a-later-catch-up-export-51) instead.

## Reminders (iPhone Shortcut)

1. Make a new Shortcut. Add **Find Reminders** where **Is Completed** is false, with the limit off.
2. Add **Repeat with Each** over the found reminders.
3. Inside the repeat, add one **Text** action with exactly these eight lines, in this order. Each `<...>` is again a variable:

   ```
   === REMINDER
   List: <List>
   Title: <Title>
   Due: <Due Date>
   Created: <Creation Date>
   Tags: <Tags>
   Parent: <Parent Reminder>
   Notes: <Notes>
   ```

4. Still inside the repeat, add **Save File**. Save the text to a new iCloud Drive folder as `RemindersExport.txt`, with "Ask Where to Save" and "Overwrite If File Exists" off, so each reminder gets its own numbered file.
5. Run it. Copy all the `.txt` files into `private/reminders/` on the PC, without renaming them.

The first line and the order of the seven labels are fixed. A file that differs is skipped (`bad_layout`). A label stays even when its value is blank. The number in each file name carries the order of the reminders, so don't rename the files. Repeat settings, priority, flags and due times aren't in the export.

**To redo this export**, do the same as for the notes: check that the previous files are in `private/reminders/`, only then empty the iCloud Drive folder, run the Shortcut again, and replace all the files in `private/reminders/` instead of adding to them.

## Course checklist (Google Sheets)

1. Open the sheet and select a tab.
2. Choose **File → Download → Comma-separated values (.csv)**. It downloads the current tab only.
3. Repeat for each tab.
4. Move the files into `private/sheets/`, keeping the names Google gave them, such as `Example checklist - 31S2 - Example.csv`.

The import reads only the file with the latest semester code, the part of the name like `31S2`. The older files are kept as an archive. If you download a tab twice, delete the extra copy (for example, one ending in ` (1).csv`), because two files with the latest code make the checklist fail.

## Structured

1. Export the history from the Structured app.
2. Put the file, unchanged, in `private/archive/structured/`.

MILES doesn't read it. It is kept for later.

## Run the import

1. Open PowerShell in the main MILES folder, with `main` checked out and up to date.
2. Run:

   ```powershell
   uv run python -m miles.extract
   ```

3. Read the summary. There is one line per source, then one line per kind of warning. Invented example:

   ```
   notes: 12 files, 12 records, 0 skipped, 1 warning -> C:\...\private\staging\notes.json (written)
     encoding_repaired: 1
   reminders: 8 files, 8 records, 0 skipped, 0 warnings -> C:\...\private\staging\reminders.json (written)
   checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings -> C:\...\private\staging\checklist.json (written)
   ```

4. Run `git status`. It must list nothing from `private/`.

**Keep the original exports.** Staging has no backup. If every notes file, or every reminders file, is skipped, that staging file is replaced by one with no records. Put the right exports back and run again.

- **Staging** is `notes.json`, `reminders.json` and `checklist.json` in `private/staging/`. `(written)` means the file was created or replaced. `(unchanged)` means it already held exactly this. Running again is safe.
- **`<name>: FAILED <reason> in <folder>`** means that source wasn't imported. Its old staging file is kept, and the other sources still run. For example, `input folder not found` and `no input files` mean the export isn't where the table above says.
- **A skipped file** is one the import couldn't understand. The console shows only the count. The names are in the `skipped` list of the staging file.
- **To run one source again**, name it: `uv run python -m miles.extract notes`. The names are `notes`, `reminders` and `checklist`.
- **The summary is safe to paste into an issue**, apart from the paths, which include the Windows user name. It holds no text from the exports.
- **For the first import only**, [`docs/TODO.md`](../TODO.md) ("Data extraction (ML-03)") lists what to check in the results.

To see the exit code in PowerShell, run `$LASTEXITCODE` straight after the command:

| Exit code | Meaning |
|---|---|
| 0 | Every source was imported and no file was skipped. Warnings are allowed |
| 1 | A source failed, or a file was skipped |
| 2 | Refused: wrong arguments, settings, `.env` or folder. Nothing was read or written |

[`extract-package.md`](../extract-package.md) has the technical details.

## A later catch-up export (#51)

The first staging files are the baseline that later steps compare against. Running the plain command on a new export would overwrite them, so a later export gets its own dated folder.

1. Check that all the files of the previous exports are safely under `private/`. The first ones belong in `private/notes/` and `private/reminders/`.
2. Only then, empty the two iCloud Drive export folders. Otherwise the new files land beside the old ones, and the import doesn't warn about the mix.
3. Run both Shortcuts again.
4. Put the new files in a new dated folder under `private/`, with `notes` and `reminders` folders inside. For example, `private/catch-up-2032-05-20/notes/` and `private/catch-up-2032-05-20/reminders/`. Leave `private/notes/` and `private/reminders/` as they are.
5. In the main MILES folder, run the import on that folder, naming the two sources:

   ```powershell
   uv run python -m miles.extract notes reminders --private-dir private/catch-up-2032-05-20
   ```

6. Find the new staging files in `private/catch-up-2032-05-20/staging/`. `private/staging/` is untouched.

- **Run it from the main MILES folder**, because a relative `--private-dir` starts from the current folder.
- **Name both sources, together, before `--private-dir`**, which takes one folder. `notes --private-dir <folder> reminders` is refused. Without the names, the checklist is reported as failed, because the dated folder has no `sheets`.
- **Keep the folder under `private/`.** A folder elsewhere in the repo is refused, because git wouldn't ignore the personal files written there. A folder outside the repo is accepted without any check, so nothing protects it. Don't point it into another checkout or worktree of this repo, because the check doesn't recognise those.
