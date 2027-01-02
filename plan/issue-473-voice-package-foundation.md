# The voice package: settings, the five ports and their "absent" versions (#473)

## Source

Issue #473 (task T6 of `plan/epics/issue-73-voice-and-calendar/tasks.md`, part of #73). Scope sections 2.8 to 2.10, 2.12, 3.1, 3.2, 3.5, 3.9, 3.10 and hazards 9, 10 and 29 of `plan/epics/issue-73-voice-and-calendar/scope.md`.

The owner's decision of 2027-01-02 on the issue overrides the scope: the talk key is a toggle. There is no `hold` mode and no `MILES_VOICE_KEY_MODE`.

## Acceptance criteria

- A copied import guard test for `miles.voice`. Only its adapter module may import `miles.win32`, and it's loaded only on Windows with voice on.
- `tests/test_no_toplevel_webview.py` and all the tests that fake `win32` pass.
- Key parsing is tested for `copilot`, modifiers plus a key, and bad values.
- The fake servers have voice off whatever `.env` says.
- `.env.example`, the settings count, and the dependency table and rule in `docs/architecture.md` are updated.
- Added: a bad key stops MILES at start with the existing settings message.
- Added: a port that fails to start becomes absent with a notice code, and the other ports still start.

## Approach

- `src/miles/config.py`: `voice`, `voice_key`, `VoiceKey` and `parse_voice_key`. The parser lives here because `miles.config` can't import `miles.voice`, and the later hook takes the parsed value.
- `src/miles/win32.py` becomes `src/miles/win32/__init__.py`, moved unchanged.
- `src/miles/voice/`: `ports.py` (interfaces, errors, audio format), `absent.py`, `factory.py` (`build_ports`, `start_ports`), `windows.py` (the adapter, all absent for now).
- Building and starting are separate: `build_ports` only picks, so nothing starts yet; `start_ports` swaps a port that fails for its absent version.
- `tests/fake_voice.py` for later tasks; `fake_settings` pins voice off.
- `docs/architecture.md`: the dependency rule and table.

## Assumptions

- ASSUMED: the key listener reports presses only, with no "up" (because of the owner's decision that nothing depends on seeing the key released; held-key repeats are filtered inside the listener).
- ASSUMED: a custom key needs `ctrl`, `alt` or `win`, and `shift` can only be added to them (because `shift+a` would take over ordinary typing).
- ASSUMED: the one key is a letter, a digit, `space` or `f1` to `f24` (because it is the narrowest set that covers the scope's examples).
- ASSUMED: the absent recorder raises `microphone_unavailable` when asked to record, and the other absent ports do nothing (because a silent empty recording would hide that nothing can be heard).
- ASSUMED: `Speaker.speak` returns at once and reports the end through a callback, with `cancel` to cut it off (because a key press on another thread must stop speech at once).
