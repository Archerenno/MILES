# Copy the database before an upgrade changes it (#218)

## Source
Issue #218 (T30). Background only: `plan/epics/issue-6-tasks-core/scope.md`; this
task was decided after it and isn't in it.

## Acceptance criteria
- Tests with synthetic databases cover: an upgrade pending, nothing pending, first start, a copy that fails, and pruning.
- The copy opens and holds the same rows as before the upgrade.
- Copies stay next to the database and can't be committed.
- `npm run check` passes.
- Delivers: when an upgrade is pending on an existing database, MILES first makes a consistent copy of it beside the original. With nothing pending, or no database yet, it makes no copy.
- Delivers: if the copy fails, the upgrade doesn't run and MILES says why.
- Delivers: the last few copies are kept (`ASSUMED:` 3) and older ones are deleted. Only copies MILES made this way are ever deleted.
- Delivers: the docs say how to go back to a copy (drafted at Summarize, committed at Finish, as the pipeline does for all permanent docs).

## Approach
- New `src/miles/db/upgrade_copy.py`, called by `migrate_to_head`, so both start
  paths are covered and `cli.py` needs no change (it already shows
  `DatabaseSetupError`).
- SQLite's online backup into a `.partial.db` file, renamed when complete, so a
  half-written file is never taken for a copy. A locked database gives up after a
  few seconds rather than hanging the start.
- Name: `<database file name>.before-upgrade-<UTC time>.db`. The `.db` ending is
  already gitignored, so `.gitignore` needs no change. Only files matching that
  exact pattern for this database are ever deleted.
- Old copies are pruned only after an upgrade succeeds. A new copy replaces any
  identical earlier one, so repeated failed starts can't push out older copies.
- A database stamped with a revision the code doesn't know is refused before any
  copy, as the upgrade would change nothing.

## Assumptions
- ASSUMED: 3 copies are kept, counting the newest (because the issue says so).
- ASSUMED: only MILES's own start copies; `npm run alembic -- upgrade` does not (because the issue is about the upgrade at start, and that command is a developer's).
- ASSUMED: an empty (0-byte) database file counts as no database (because it holds nothing, and a failed first start leaves one).
- ASSUMED: a copy that is byte-for-byte the same as a new one is deleted at once (because nothing is lost, and retries would otherwise use up all 3 places).
- ASSUMED: an old copy that can't be deleted is left and the start goes on (because the upgrade already succeeded).
