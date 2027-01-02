# Manual Voice Package Testing (dev/test-only)

Covers the two voice settings, and the parts voice is built on: `src/miles/voice/` and `src/miles/config.py` (PR #498, issue #473). Nothing in the app uses voice yet, so a small script calls the real code. No row needs a microphone, a key of yours or Claude. All values are invented. How it works: "Voice" in [`architecture.md`](../architecture.md#voice).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr498"; rm -rf "$W"; mkdir -p "$W/private"
export MILES_DB_PATH="$W/private/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8798
cat > "$W/check.py" <<'EOS'
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "tests")

from miles.config import load_settings, parse_voice_key
from miles.voice.factory import build_ports, start_ports
from miles.voice.ports import PortUnavailable, TranscriberUnavailable

NAMES = ("key_listener", "recorder", "transcriber", "speaker", "notifier")


def keys():
    for text in sys.argv[2:]:
        try:
            key = parse_voice_key(text)
            print(f"{text}: {'+'.join(sorted(key.modifiers))} and {key.key}")
        except ValueError:
            print(f"{text}: refused")


def settings():
    found = load_settings()
    print(found.voice, found.voice_key)


def ports():
    built, notices = start_ports(build_ports(load_settings()), lambda: None)
    print(*(type(getattr(built, name)).__name__ for name in NAMES))
    print("notices:", len(notices))
    print("speech recognition:", built.transcriber.status())
    try:
        built.recorder.begin()
    except PortUnavailable as error:
        print("record:", error.notice)
    try:
        built.transcriber.transcribe(b"")
    except TranscriberUnavailable as error:
        print("transcribe:", error.code)
    built.speaker.speak("invented words", lambda: print("speech ended"))


def broken():
    from fake_voice import fake_ports

    built = fake_ports()
    built.speaker.fail = OSError("invented private detail")
    used, notices = start_ports(built, lambda: print("key pressed"))
    print(*notices)
    print(type(used.speaker).__name__, type(used.recorder).__name__)
    used.key_listener.press()


def adapter():
    build_ports(load_settings())
    print("Windows:", sys.platform == "win32")
    print("adapter loaded:", "miles.voice.windows" in sys.modules)


def fake():
    from fake_claude_server import fake_settings

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        found = fake_settings(root / "private" / "miles.db", root / "private", port=8798)
        print(found.voice, found.voice_key)


globals()[sys.argv[1]]()
EOS
check() { uv run python "$W/check.py" "$@"; }
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Voice is off by default, with the Copilot key | `check settings` | `False copilot` | cli |
| 2 | Both settings are read | `MILES_VOICE=true MILES_VOICE_KEY=ctrl+alt+space check settings` | `True ctrl+alt+space` | cli |
| 3 | Good talk keys are understood, whatever the case and spaces | `check keys copilot ctrl+alt+space " Win + Z " ctrl+shift+f1` | Four lines: `copilot: shift+win and f23`, `ctrl+alt+space: alt+ctrl and space`, ` Win + Z : win and z` (starting with a space) and `ctrl+shift+f1: ctrl+shift and f1` | cli |
| 4 | Keys that would take over typing, or aren't one key with modifiers, are refused | `check keys space shift+a ctrl ctrl+ctrl+a ctrl+a+b ctrl+f25 ctrl+enter` | Seven lines, each ending `: refused` | cli |
| 5 | A bad key stops MILES at start, even with voice off | `MILES_VOICE_KEY=shift+a uv run miles serve; echo "exit $?"` | `MILES could not start: MILES_VOICE_KEY must be copilot, or ctrl, alt or win (shift can be added) and one key (a letter, a digit, space or f1 to f24), such as ctrl+alt+space.`, then `Fix it in .env or in the environment.`, then `exit 1`. No traceback | cli |
| 6 | A bad on/off value stops MILES at start | `MILES_VOICE=maybe uv run miles serve; echo "exit $?"` | A message starting `MILES could not start: MILES_VOICE: Input should be a valid boolean`, then `Fix it in .env or in the environment.`, then `exit 1`. No traceback | cli |
| 7 | With voice on, every part is absent for now and says so | `MILES_VOICE=true check ports` | `AbsentKeyListener AbsentRecorder AbsentTranscriber AbsentSpeaker AbsentNotifier`, `notices: 0`, `speech recognition: not_installed`, `record: microphone_unavailable`, `transcribe: not_installed`, `speech ended` | cli |
| 8 | A part that fails to start is swapped for its absent version, and the others still work | `check broken` | `speech_unavailable`, `AbsentSpeaker FakeRecorder`, `key pressed`. A log line `Voice: speech_unavailable (OSError)` may appear. `invented private detail` appears nowhere | cli |
| 9 | The Windows part loads only on Windows with voice on | `MILES_VOICE=true check adapter; MILES_VOICE=false check adapter` | On Windows: `Windows: True`, `adapter loaded: True`, `Windows: True`, `adapter loaded: False`. Elsewhere, `Windows: False` and `adapter loaded: False` twice | cli |
| 10 | The fake servers have voice off whatever is set | `MILES_VOICE=true MILES_VOICE_KEY=ctrl+alt+space check fake` | `False copilot` | cli |
| 11 | The Windows calls still load from their new place | `uv run python -c "from miles import win32; print(win32.APP_ID)"` | `MILES` | cli |

Clean up with `rm -rf "$W"; unset MILES_DB_PATH MILES_PRIVATE_DIR MILES_PORT`.
