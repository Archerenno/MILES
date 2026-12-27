# PR #381: encrypted container for backups

Issue #363, task T1 of epic #40. Plan: `plan/issue-363-backup-container.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. It adds a declared third-party dependency (`cryptography`) and new encryption code. If that code were wrong, a later backup could be unreadable or readable by others. Nothing in the app calls it yet and no real backup exists, so reverting the PR puts everything right.
- Design decisions: low. Users experience nothing yet (§3).
- Considered higher: high, because this file format is meant to last for years and handles a passphrase. It didn't apply because the format holds no real data yet, and the passphrase isn't stored, logged or sent anywhere. The first task that makes real backups is where a format mistake becomes costly.
- Criteria resting only on testing-table rows: none

## 2. What shipped

### 2.1 Turning content into a sealed file

A backup will hold the owner's whole database and private folder, and will sit in a synced cloud folder. It must be unreadable without the passphrase, and too large a backup must not fill the computer's memory. This part takes content piece by piece, encrypts it in 1 MiB chunks and passes each one on, so only a few MiB are held at a time (`EncryptingWriter` in `src/miles/backup/encryption.py`).

The passphrase is first put through scrypt, a deliberately slow and memory-hungry calculation, so that guessing passphrases is expensive. Random values in each file mean that two backups of the same content look unrelated.

The last chunk is specially marked, and only when the work finished normally. If a backup is interrupted, the mark is missing and the file can never pass as complete.

### 2.2 Opening it again, and saying why it failed

The reader (`DecryptingReader`) checks the passphrase before anything else, then releases each chunk only after its check has passed. Changed, reordered, missing or added chunks are all caught. It signals the end only once the last chunk has passed, and after a failure it keeps failing, so a caller can't mistake half a backup for a whole one.

A failure has one of four fixed reasons: not a backup, an unsupported version, a wrong passphrase, or damaged. They live in one list (`src/miles/backup/errors.py`) that later tasks extend. None holds a path, a passphrase or file content. A header can also ask for only a limited amount of memory, so a crafted file can't freeze the computer.

### 2.3 Opening a backup without MILES

A backup is most needed when MILES itself doesn't run. `docs/backup-format.md` describes every byte and includes a short script that needs only Python and `cryptography`. A test runs that script from the page, so the page can't drift from the code. Two other tests pin the exact bytes of version 1, so a later change can't quietly make old backups unreadable.

### 2.4 Compared with the plan

Built as planned, with no divergence. The first build was approved in review round 1 and in a thorough review. Packing the files, settings, retention and the actual backup run are later tasks.

The owner then asked for three changes, approved in round 1 of a new count. They touch documents only, not the encryption code or its tests:

- `main` is merged in, with both sides' notes in `docs/TODO.md` under one ML-21 heading.
- `docs/TESTING_AND_EVALUATION.md` has a section 64 that points to the manual tests.
- The owner's approval of the package is recorded: "use of new crypto library is approved for 363".

After the merge, `npm run check` passes: 4373 backend tests (7 skipped) and 771 frontend tests.

## 3. Design decisions

None that users experience: no screen, command or setting uses this yet. The choices that will matter later are in §4.

## 4. Technical notes

1. **Package: `cryptography`** (approved by the owner). The approval covers the package; using it for scrypt and AES-256-GCM in MILES's own container is still `ASSUMED:`. It was already installed through Google sign-in and is now declared directly, so a calendar change can't remove it. The alternative was `pyrage`, which writes the standard `age` format with stand-alone tools, but would be another new package and wasn't tried on Python 3.15. If this choice were wrong, a replacement after real backups exist would mean supporting both formats.
2. **Damaged header or wrong passphrase** (planner, `ASSUMED:`). Damage to most of the first 51 bytes shows as `wrong_passphrase`, because the header has no other check. The owner could doubt a correct passphrase when the file is the problem. Settings outside the allowed bounds show as `damaged`.
3. **Cost of opening a file** (planner, `ASSUMED:`). scrypt uses N = 2^17, r = 8, p = 1, about 128 MiB of memory for each file. Each file records its own values, so this can be raised later.
4. **Empty or invalid passphrase** (planner, `ASSUMED:`). It is refused with an error that doesn't show it.
5. **Risk for the next tasks.** `tarfile` can stop before the last chunk is checked. If the restore task didn't read on to the end, it could accept a damaged or cut-off backup as good. Recorded in `docs/TODO.md`.
6. **Risk: unusual write targets.** Writing to a non-blocking stream that accepts nothing would hang. Ordinary files don't do this.
7. **Accented passphrases.** The passphrase is used exactly as typed. If another computer encodes an accent differently, the right passphrase is refused.
8. **Import guards.** Tests pin that only the encryption module imports `cryptography`, and what the new package may import.

## 5. Check before merging

1. The `cryptography` package (§4 item 1) is approved by the owner. The planner's choices in §4 items 1 to 4 are still assumptions. The format is cheap to change only until the first real backup.
2. The code and tests have run on Linux only, not on the owner's Windows PC.

## 6. Docs updated

- `docs/manual-tests/backup-container.md`: new page with the script and rows of §7.
- `docs/TESTING_AND_EVALUATION.md`: new section 64 and its Contents line, which point to that page.
- `docs/TODO.md`: the notes for later tasks, under "Encrypted backups (ML-21)".
- `docs/architecture.md`: the scrypt cost and why, on top of what the build added.
- `docs/backup-format.md`: says that an empty passphrase is refused.

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/backup-container.md` first. It creates `$W/check.py`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Content of every size comes back unchanged | `uv run python "$W/check.py" sizes` | Five lines: `0 67 True`, `1 68 True`, `1048576 1048643 True`, `1048577 1048660 True`, `3145735 3145850 True` | cli | ✅ auto: all five lines matched |
| 2 | The header is as documented, and two files of the same content share nothing | `uv run python "$W/check.py" header` | `MILESBAK 1 17 8 1`, then `True True True` | cli | ✅ auto: `MILESBAK 1 17 8 1`, then `True True True` |
| 3 | Each kind of failure has its own result | `uv run python "$W/check.py" results` | Four lines: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged` | cli | ✅ auto: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged` |
| 4 | A file that was changed is never accepted | `uv run python "$W/check.py" tamper` | Seven lines. All end in `: damaged`, except `salt changed: wrong_passphrase` | cli | ✅ auto: seven lines, six `damaged` and `salt changed: wrong_passphrase` |
| 5 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `200 True` (200 MiB written and read back, with a peak under 6 MiB of Python memory) | cli | ✅ auto: `200 True` |
| 6 | A backup that stopped halfway can't pass as complete | `uv run python "$W/check.py" stopped` | `invented failure`, then `damaged` | cli | ✅ auto: `invented failure`, then `damaged` |
| 7 | The script in the format document opens a file without MILES's own code | `uv run python "$W/check.py" document` | `invented content` | cli | ✅ auto: `invented content` |
| 8 | An empty passphrase is refused | `uv run python "$W/check.py" empty` | `the passphrase is empty or isn't valid text` | cli | ✅ auto: `the passphrase is empty or isn't valid text` |
| 9 | The automated cases pass, including the pinned version 1 file, the passphrase checks and the import guards | `uv run pytest -q tests/test_backup_encryption.py tests/test_backup_imports.py tests/test_api_imports.py` | Every test passes | cli | ✅ auto: 155 passed, 1 deprecation warning from FastAPI telemetry |

### Verification run
- Commit: fe8722c · Date: 2026-12-27 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge. The follow-ups are in `docs/TODO.md`.

## Cloud handoff
Issue: #363
PR: #381
Branch: feat/issue-363-backup-container
Base: main
Plan: plan/issue-363-backup-container.md
Reviewed: 4ed49b7616aecb29ccecc5cc1e1d1ad9eec950a3
Needs Verify: none
