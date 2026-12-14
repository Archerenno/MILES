# The Apple Reminders importer

`miles.extract.reminders` turns a folder of exported Apple Reminders, one text file per open reminder, into the `apple_reminders` staging document (ML-03, epic #4). `import_reminders(folder)` returns a `RemindersDocument` and writes and prints nothing. The command that runs it and writes the file is #59. The shared rules for decoding, dates, file order and the staging file are in [`extract-package.md`](extract-package.md). (From PR #65, issue #56.)

## How a file is read

Every `.txt` file directly in the folder is read, in numeric file order. A missing folder, or one with no `.txt` file, raises `SourceFailed`. An `OSError` while reading a file propagates.

Invented example (there is a narrow no-break space, U+202F, before `AM` and `PM`, and no newline at the end of the file):

```
=== REMINDER
List: Example list
Title: Example task
Due: 20 Jan 2032 at 12:00 AM
Created: 5 Dec 2031 at 8:41 PM
Tags: exampletag
secondtag
Parent: Example category
Notes: First line of notes
second line of notes
```

Files are read by the fixed order of the labels, never by searching for them, because tags and notes can hold lines that look like labels:

1. Line 1 is exactly `=== REMINDER`.
2. Lines 2 to 6 start with `List:`, `Title:`, `Due:`, `Created:` and `Tags:`, in that order.
3. Tags continue, one per line, until the first line that starts with `Parent:`.
4. The next line starts with `Notes:`. Everything from there to the end of the file is notes.

A file that doesn't fit, including an empty one, gives no record and is listed in `skipped` as `bad_layout`. The other files are still read. Labels must match exactly, because a wrong guess would look like real data.

One newline at the end of the file is ignored. The label and one space after it are removed from a value, and the space may be missing.

## Record

The example above, given that `RemindersExport.txt` is titled `Example category` in the same list:

```json
{
  "id": "RemindersExport-2.txt",
  "position": 2,
  "list": "Example list",
  "list_position": 2,
  "title": "Example task",
  "due_date": "2032-01-20",
  "due_time": null,
  "created": "2031-12-05T20:41",
  "tags": ["exampletag", "secondtag"],
  "parent_title": "Example category",
  "parent_id": "RemindersExport.txt",
  "notes": "First line of notes\nsecond line of notes",
  "completed": false,
  "repeat": null,
  "repeat_unknown": false,
  "encoding_repaired": false
}
```

- `id` is the file name.
- `position` is the place among all records, and `list_position` the place among the records of the same list. Both start at 1 and follow file order. The export mixes the lists together, so use `list_position` for the order within a list. A skipped file takes no position.
- `list`, `title`, `parent_title` and `notes` are kept as written, including any extra spaces. A value of only whitespace is null, or `""` for `notes`.
- `tags` have surrounding whitespace removed, and blank ones are dropped. No tags gives `[]`.
- `due_time` is `HH:MM`, or null if the due time is 12:00 AM, which the export writes when there is no time.
- `due_date`, `due_time` and `created` are null if blank or unreadable. Only an unreadable value adds a warning.
- `completed` is always false, because only open reminders were exported.
- `repeat` is always null, because the export doesn't hold repeat settings. `repeat_unknown` is true for every record in the list named `recurring` (`RECURRING_LIST_NAME`), ignoring case and surrounding spaces. The due date plays no part, because other lists can have due dates too.
- `encoding_repaired` is true if the file had invalid bytes.

## Parent links

The export gives only the parent's title. Links are resolved after all files are read. `parent_id` is the id of another record in the same list whose title is exactly `parent_title`:

- One match is taken, wherever it is in the order.
- Of several, the nearest earlier one is taken, or the nearest later one if none is earlier, with a warning.
- With no match, `parent_id` is null, with a warning.

`parent_title` is always kept. Links aren't checked for loops or depth.

## Codes

| Kind | Code | `detail` |
|---|---|---|
| skip reason | `bad_layout` | (none) |
| warning | `encoding_repaired` | how many bytes were repaired, e.g. `"2"` |
| warning | `date_unparsed` | `Due` or `Created` |
| warning | `parent_ambiguous` | how many records matched, e.g. `"2"` |
| warning | `parent_not_found` | `""` |

Warnings about a file's own content come first, in file order, then the parent warnings. They never hold a title, list name or tag, so they are safe to print. A skipped file gets no `encoding_repaired` warning, unlike in the Notes importer.

## Known limits

- A reminder really due at 12:00 AM can't be told from one with no due time.
- A repeating reminder outside the `recurring` list isn't marked.
- The text of an unreadable date isn't kept. The warning names the file and field, and the original export still has it.
- `id` and the positions are stable when the same files are imported again, but not between two exports.
- Tested with invented data only. The first check against the real reminders is the owner's run of #59.

The record shape is cheap to change only until ML-04 (#10) reads it: edit this module and import again.

## Tests

`tests/synthetic_exports/reminders.py` builds reminder files as bytes in the real layout. `write_reminders(folder, exports)` names them as the real export does.
