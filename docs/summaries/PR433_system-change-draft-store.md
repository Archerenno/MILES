# PR #433: the record of system changes, and its draft store

Issue #422, task T5 of epic #146 (changing system documents by asking in chat). Plan: `plan/issue-422-system-change-draft-store.md`. Every review round approved it: one on the first build, a thorough pass, and one after the owner asked for `main` to be merged in (§2.6).

## 1. Criticality
Criticality: med
Rated: 714c79917d8bc06d5953e06fde9947d8dfb79e60

- Technical risk: med. It adds a migration that runs on the real database at the next start. The migration only creates one new, empty table and its indexes, and touches no existing row. If it failed, MILES would not start, but nothing would be lost: a failed migration changes nothing, and MILES copies the database first. Undoing the PR takes a downgrade before the revert (§4.1). No data would be lost, because nothing in the app writes to the table yet.
- Design decisions: low. Nothing the owner can see or do changes (§3).
- Considered higher: high for technical risk, because this table will hold private text for a long time. It doesn't apply yet, because the table holds no real data and its format can still change freely.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A lasting record of each change
Epic #146 will let the owner ask MILES in chat to change a system document, review a draft and approve it. That needs a reliable record of what was asked, what the text was before and after, and what became of it. This PR adds that record: one row per change in the new `system_change` table (`src/miles/db/system_change.py`, revision `c67db60c36c0`). Deleting the chat message behind a change only clears the link to it, so the record survives.

The database itself refuses an unknown status, a negative line position, and an approved change that lacks what undo and crash recovery need.

### 2.2 One draft at a time
Two unfinished changes could overwrite each other's work on a document. So the database allows one open change in total, and a second gets a clear "already open" refusal, even when two arrive at the same moment. Adding a draft doesn't commit by itself, so later work can save it together with the chat message it belongs to. If either fails, neither is stored.

### 2.3 Discarding, and the list of past changes
Discarding works only while a change is still a draft. If it has already moved on, or doesn't exist, the caller gets a separate error for each. Discarded drafts stay stored but never appear in the list.

The list shows applied, undone and "needs a check" changes, newest first, 50 at a time. It also says which one can be undone: only the most recent, and only while no other change is open. The reason is that undoing an older change could remove later work. That answer and the rows come from one database read, so they can't disagree. The code for §2.2 and §2.3 is in `src/miles/ai/changes.py`.

### 2.4 Private text stays out of errors
A database error normally carries the values it was given, which here is the owner's private text. The store replaces every such error with one that names only its type.

### 2.5 Compared with the plan
Built as planned. Two existing tests that list every table were updated too, which the plan didn't mention.

### 2.6 Revision: caught up with `main`
The first attempt to land this PR stopped because #409 had merged first. Both PRs added a migration after the same older one, and MILES won't start with two newest migrations. The branch now includes `main`, and this PR's migration `c67db60c36c0` follows #409's `688671996607`, so there is one newest migration again. Two docs conflicts were resolved by keeping both sides. What the store does hasn't changed.

## 3. Design decisions

None. The owner experiences nothing new until later tasks of the epic use this store. The rules in §2.2 and §2.3 come from the epic's scope, and the planner's assumptions (§4.4) only fill in details.

## 4. Technical notes

1. **Undoing this PR needs a downgrade first.** Older code refuses to start on a database that newer code has upgraded, so after a plain revert MILES wouldn't open. Run `npm run alembic -- downgrade 688671996607` with the newer code, then revert.
2. **Two open PRs may clash.** The clash with #409 is settled (§2.6), but #342 and #406 may each add a migration on an older parent than this one. If one is merged as it is, MILES won't start. Whichever merges later must point its `down_revision` at the newest revision on `main`.
3. **Later tasks need a new session per request.** The list and the "open change" read don't refresh a row that the session has already loaded. A long-lived session could show an old status beside a fresh undo answer, so the owner might see a wrong state. Nothing is affected today.
4. **Planner assumptions:**
   - ASSUMED: the table also has `updated_at`, as every table does.
   - ASSUMED: the only checks besides the status are the two in §2.1, because tighter ones could block approve and undo (T6 and T7).
   - ASSUMED: discarding sets `decided_at`, because it is the owner's decision on the draft.
   - ASSUMED: reading the open change also returns one that is being applied or undone, because crash recovery needs to see it.
   - ASSUMED: "newest" means the highest id, and pages are asked for by id, so a clock change can't reorder them.
5. **The one-open rule is an index that Alembic can't see.** It was written into the migration by hand. A later migration that rebuilds the table must create it again, or two drafts could be open at once.
6. There is no new dependency, setting or route.

## 5. Check before deciding to merge

1. **The merge order with #342 and #406** (§4.2). If one of them has merged first, this branch needs its `down_revision` changed.
2. **Two tests fail in the cloud sandbox:** `test_without_the_stand_in_the_suite_guard_stops_the_real_client` and `test_configured_icloud_is_pulled_by_the_real_provider`. The reviewer confirmed that both also fail on unmodified `main` there, because the proxy blocks iCloud. The other 5171 passed and 7 were skipped. CI's backend and frontend jobs pass.
3. **Verify hasn't run on the merged code.** The laptop's Verify passed, but before `main` was merged in, so the rows in §7 are `pending` again. After the merge, a reviewer reran all five in the cloud sandbox and got the documented output.

## 6. Docs updated

- `docs/architecture.md`: the new table in the model registry, and where the store's code is.
- `docs/conventions/backend.md`: the rules for the table, including privacy and the index in §4.5.
- `docs/TODO.md`: how to undo the migration, the session note for T6 to T8, and the possible clash.
- `docs/TESTING_AND_EVALUATION.md`: section 68, and the newest revision and table lists in the older migration rows.
- `docs/manual-tests/system-change-store.md`: new, with the rows of §7 and their setup.
- `docs/manual-tests/focus-timer-tables.md`: the newest revision.

## 7. Manual testing for this branch

First run the setup block in [`docs/manual-tests/system-change-store.md`](../manual-tests/system-change-store.md). It must print `ready`.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. Only one draft can be open, and a draft is stored only when the caller commits | `uv run python "$W/check.py" one` | Three lines: `added 1 \| after no commit: None`, `added 1 \| open 1 draft`, `DraftAlreadyOpen: a system change draft is already open` | cli | ✅ auto: the three expected lines, exit 0 |
| 2. Discarding closes a draft and hides it from the list. A second discard and an unknown id give different errors, and a new draft can follow | `uv run python "$W/check.py" discard` | Four lines: `discarded 1 \| None \| ([], None)`, `StaleChange: system change 1 has already moved on`, `ChangeNotFound: no system change with id 99`, `added 2` | cli | ✅ auto: the four expected lines, exit 0 |
| 3. The list is newest first without discarded changes. Undo is offered on the newest applied change only, and not while a draft is open or when the newest change was undone | `uv run python "$W/check.py" list` | Four lines: `([(5, 'applied', True), (4, 'needs_check', False), (3, 'undone', False), (1, 'applied', False)], None)`, `with a draft open: (5, 'applied', False)`, `discarded 6 \| (5, 'applied', True)`, `newest undone: []` | cli | ✅ auto: the four expected lines, exit 0 |
| 4. The list comes 50 at a time, and the next page carries on where the first stopped | `uv run python "$W/check.py" pages` | Two lines: `50 (52, 'applied', True) 3 next 3` and `([(2, 'applied', False), (1, 'applied', False)], None)` | cli | ✅ auto: the two expected lines, exit 0 |
| 5. A draft the database refuses gives an error without any of its text, and stores nothing | `uv run python "$W/check.py" errors` | Three lines: `ChangeStoreFailed: the system change store failed: IntegrityError` twice, then `None`. `SHOWS THE TEXT` appears nowhere | cli | ✅ auto: `ChangeStoreFailed` with `IntegrityError` twice then `None`, no `SHOWS THE TEXT`, exit 0 |

### Verification run
- Commit: 4e2f6be · Date: 2026-12-31 · Result: PASS
- ✅ 5 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Run on the laptop, after `main` was merged in. It covers the merged code.

## 8. Recommendation

Ready to merge, once the merge order in §5.1 has been checked. No further changes are suggested on this branch.

## Cloud handoff
Issue: #422
PR: #433
Branch: feat/issue-422-system-change-draft-store
Base: main
Plan: plan/issue-422-system-change-draft-store.md
Reviewed: 99fb42740a2ea4d73c4358bcfc3c84134190b8c1
Needs Verify: none
