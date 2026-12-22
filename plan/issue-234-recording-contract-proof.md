# Issue #234: Prove the recording contract, and document how and when to record

## Source

Issue #234 (task T12 of epic #68). Scope:
[`plan/epics/issue-68-activity-history/scope.md`](epics/issue-68-activity-history/scope.md)
§1 ("observed by" table), §3.3, §3.9, §4, hazards 30, 32 and 34, assumptions
1 to 3 and 8.

## Acceptance criteria

From the issue, word for word:

- The tests above pass and use synthetic values only.
- The guide states the order (commit, then `record`), that free text goes only in `note`, that the entry id is returned when the UI should offer the reason prompt, and that the lapse log is never opened for the owner.
- No kind beyond `section_opened` and `lapse` is added to the shipped `KINDS`.

"The tests above":

- A backend test adds a synthetic route to the app. The route commits a synthetic action, then calls `record`, once with a reason and once without, and both entries are read back through `GET /api/activity` filtered by kind and by day. The synthetic kind is added to `KINDS` for the test only.
- Failure cases through the same route: with the recorder made to fail (a broken table, a write lock held by another connection, an unknown kind) the synthetic action still commits and answers 2xx within the time bound.
- A test of the wrong order: recording before the commit loses the entry after the bound and the action still succeeds (hazard 32).

## Approach

- `tests/test_activity_contract.py` (new): synthetic routes on the real app, a
  `system` row as the action. The kind is patched into the three modules that
  bind `KINDS` (`entries`, `reads`, `api.activity`), because two import the name.
- The write lock is taken by a hook between the action's commit and `record`.
  Held from before the request, it would fail the action itself.
- `docs/architecture.md`: "how" and "when" lists inside the existing "Activity
  history" section. `README.md`: extend the existing "Activity history" bullet.
- No production code changes.

## Assumptions

- ASSUMED: the guide says the reason prompt and the write routes aren't built
  yet (because #227 to #229 and the prompt had not merged when this started).
- ASSUMED: the time bound asserted over HTTP is 1.5 s for the whole request
  (because it matches the recorder's own lock test and is far below the 5 s an
  unbounded wait takes).
