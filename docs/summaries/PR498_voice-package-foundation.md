# PR #498: the voice package foundation

Issue #473, task T6 of epic #73. Plan: `plan/issue-473-voice-package-foundation.md`.

## 1. Criticality
Criticality: med
Conflict fix reviewed: 671a5b0481caa723432c64c6a726de24674e605a
Rated: 75565c8320351af15db2149bac44b53130c76982

- Technical risk: med. The change touches code everything else uses: the settings that every start reads, and the module that holds all the Windows calls, which moved. If the settings check were wrong, MILES could refuse to start. If the move were wrong, the desktop window could fail to open. It also took two review rounds, though the first was declined only for a settings count in the docs. Reverting the PR puts all of this right: it stores no data, sends nothing out and adds no dependency.
- Design decisions: low. Voice still does nothing, so the owner sees no change beyond two settings that have no effect yet (§3.1, §3.2).
- Considered higher: med for design, because a new setting usually counts as that. It didn't apply, because neither setting turns anything on yet. High was not close: nothing here is hard to undo, and voice first works end to end in a later task.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A shared contract for voice
Voice will need five things from the computer: notice the talk key, record the microphone, turn speech into text, speak, and show a notification. Different later tasks build each one, along with the logic that joins them. Without an agreed shape they would have to be built one after another. This PR fixes that shape: what each part must do, how it stops, and what the recorded audio looks like (`src/miles/voice/ports.py`).

### 2.2 What happens when a part is missing
MILES must keep working on a computer with no microphone, on Linux, and while the real parts don't exist. So every part has an "absent" stand-in (`absent.py`). If a real part fails to start, MILES swaps in the stand-in, notes a short code for what failed, and starts the rest (`factory.py`). Today every part is a stand-in, and nothing in the app starts them.

### 2.3 Two settings
`MILES_VOICE` turns voice on and is off by default. `MILES_VOICE_KEY` chooses the talk key, and is the Copilot key by default. A key MILES can't use stops it at start with a message that says what is allowed, even with voice off, so a typo is found straight away.

### 2.4 Room for the Windows pieces
`miles.win32` was one file. It is now a folder with the same content, so the keyboard and microphone tasks can each add a file without clashing. No line in it changed.

### 2.5 Compared with the plan
Built as planned, with no divergence. The issue's text and the epic's scope also describe holding the key and a `MILES_VOICE_KEY_MODE` setting. The owner's decision of 2027-01-02 on the issue dropped both, so they aren't built.

## 3. Design decisions

None of these can be felt yet. They shape how voice will behave once it runs.

### 3.1 The talk key is a toggle
It touches the talk key, which will be the main way into voice. Before, the scope said to hold the key while speaking. Now one press starts the recording and the next sends it. The owner chose this on the issue. The planner added (`ASSUMED:`) that the key part reports presses only, never a release.

### 3.2 Which talk keys are allowed
A custom key needs `ctrl`, `alt` or `win`, can add `shift`, and ends in a letter, a digit, `space` or `f1` to `f24`. The planner chose this (`ASSUMED:`), because a key like `shift+a` would take over ordinary typing. The cost is that some reasonable choices, such as `ctrl+enter`, are refused.

### 3.3 Recording without a microphone is an error, not silence
The planner chose this (`ASSUMED:`). The owner will be told that MILES can't hear, where an empty recording would look like MILES ignoring them. Missing speech or notifications stay quiet.

### 3.4 Speech can be cut off at once
Speaking runs in the background and can be cancelled from anywhere (`ASSUMED:` by the planner), so pressing the talk key can silence MILES mid-sentence.

## 4. Technical notes

### 4.1 Conventions
- Only `miles.voice.windows` may import the Windows calls, and it loads only on Windows with voice on. A test checks both. This keeps voice from breaking a start on any other computer.
- `miles.voice` may not import the database or any other service package. A later task that needs one must change that rule on purpose.
- The key is parsed in `miles.config`, because settings are checked before voice exists and can't import it.
- No new dependency, table or route.

### 4.2 Gotchas for later tasks
- A speech engine that raises "model missing" while starting would be reported as "not installed", and the owner would follow the wrong advice. T22 (#489) should report it through `status()`.
- `ctrl+c` is accepted as a talk key. Once the real listener exists, that could stop copying from working in every program. Nothing happens today. The setup guide (#488) should warn about it, or a later task could refuse it.

### 4.3 Test state
The PR reports 5601 tests passed, 7 skipped and 2 failed. It puts both failures down to the cloud session's proxy and says they fail the same way on unchanged `main`. This summary didn't rerun the suite.

## 5. Check before merging
- Run `npm run check` on the laptop: the two failures in §4.3 should be gone there.
- On Windows, run rows 9 and 11 and open MILES once. The moved Windows calls and the adapter have only been run on Linux.
- Confirm the allowed talk keys (§3.2). They are easy to widen later.

## 6. Docs updated
- `docs/setup/local-setup.md`: the two settings and the new count.
- `docs/architecture.md`: a "Voice" section, a "Where code goes" row, and `miles.voice` in the service package rule.
- `docs/conventions/backend.md`: `miles.voice` in the two lists of packages that can't import `miles.activity`.
- `docs/TODO.md`: a "Voice (ML-35)" section with the follow-ups from this PR.
- `docs/TESTING_AND_EVALUATION.md`: section 74, which links the new `docs/manual-tests/voice-package.md`.

## 7. Manual testing for this branch

First run the setup block at the top of [`docs/manual-tests/voice-package.md`](../manual-tests/voice-package.md). It defines `check` and points MILES at a temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Voice is off by default, with the Copilot key | `check settings` | `False copilot` | cli | pending |
| 2 | Both settings are read | `MILES_VOICE=true MILES_VOICE_KEY=ctrl+alt+space check settings` | `True ctrl+alt+space` | cli | pending |
| 3 | Good talk keys are understood, whatever the case and spaces | `check keys copilot ctrl+alt+space " Win + Z " ctrl+shift+f1` | Four lines: `copilot: shift+win and f23`, `ctrl+alt+space: alt+ctrl and space`, ` Win + Z : win and z` (starting with a space) and `ctrl+shift+f1: ctrl+shift and f1` | cli | pending |
| 4 | Keys that would take over typing, or aren't one key with modifiers, are refused | `check keys space shift+a ctrl ctrl+ctrl+a ctrl+a+b ctrl+f25 ctrl+enter` | Seven lines, each ending `: refused` | cli | pending |
| 5 | A bad key stops MILES at start, even with voice off | `MILES_VOICE_KEY=shift+a uv run miles serve; echo "exit $?"` | `MILES could not start: MILES_VOICE_KEY must be copilot, or ctrl, alt or win (shift can be added) and one key (a letter, a digit, space or f1 to f24), such as ctrl+alt+space.`, then `Fix it in .env or in the environment.`, then `exit 1`. No traceback | cli | pending |
| 6 | A bad on/off value stops MILES at start | `MILES_VOICE=maybe uv run miles serve; echo "exit $?"` | A message starting `MILES could not start: MILES_VOICE: Input should be a valid boolean`, then `Fix it in .env or in the environment.`, then `exit 1`. No traceback | cli | pending |
| 7 | With voice on, every part is absent for now and says so | `MILES_VOICE=true check ports` | `AbsentKeyListener AbsentRecorder AbsentTranscriber AbsentSpeaker AbsentNotifier`, `notices: 0`, `speech recognition: not_installed`, `record: microphone_unavailable`, `transcribe: not_installed`, `speech ended` | cli | pending |
| 8 | A part that fails to start is swapped for its absent version, and the others still work | `check broken` | `speech_unavailable`, `AbsentSpeaker FakeRecorder`, `key pressed`. A log line `Voice: speech_unavailable (OSError)` may appear. `invented private detail` appears nowhere | cli | pending |
| 9 | The Windows part loads only on Windows with voice on | `MILES_VOICE=true check adapter; MILES_VOICE=false check adapter` | On Windows: `Windows: True`, `adapter loaded: True`, `Windows: True`, `adapter loaded: False`. Elsewhere, `Windows: False` and `adapter loaded: False` twice | cli | pending |
| 10 | The fake servers have voice off whatever is set | `MILES_VOICE=true MILES_VOICE_KEY=ctrl+alt+space check fake` | `False copilot` | cli | pending |
| 11 | The Windows calls still load from their new place | `uv run python -c "from miles import win32; print(win32.APP_ID)"` | `MILES` | cli | pending |

### Verification run
- Skipped (--skip-verify: this is a cloud run, and the laptop's /autoship-land does the testing later)

## 8. Recommendation
Ready to merge once the checks in §5 pass on the laptop. No further changes are needed in this PR.

## Cloud handoff
Issue: #473
PR: #498
Branch: feat/issue-473-voice-package-foundation
Base: main
Plan: plan/issue-473-voice-package-foundation.md
Reviewed: 671a5b0481caa723432c64c6a726de24674e605a
Needs Verify: none
