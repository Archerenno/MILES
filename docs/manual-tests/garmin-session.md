# Manual Garmin Session Testing (dev/test-only)

Covers the only code that talks to Garmin, `GarminSession` in `src/miles/garmin/provider.py` (PR #510, issue #452). Nothing in the app uses it yet. Nothing here contacts Garmin or needs a key: the real `requests` session runs, but the part that opens connections is replaced with invented answers (`tests/test_garmin_provider.py`). So no row shows that the real Garmin answers this way; the field check (T4 of #411) is the first thing that can.

Run everything in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. No row needs the app running. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr510"
cat > "${TEMP:-/tmp}/miles-pr510/check.py" <<'EOF'
import logging
import sys
from datetime import timedelta

sys.path.insert(0, "tests")
import pytest
from test_garmin_provider import KEY, MARKERS, NOW, WINDOW, Garmin, lasting, page, run

from miles.db import base
from miles.garmin.model import GarminError

patch = pytest.MonkeyPatch()
garmin = Garmin(patch)
shown = []


def show(*parts):
    shown.append(" ".join(map(str, parts)))
    print(shown[-1])


def attempt(call):
    try:
        found = call()
        if hasattr(found, "items") and hasattr(found, "complete"):
            show(len(found.items), "runs,", "complete" if found.complete else "incomplete")
        else:
            show("found" if found else found)
    except (GarminError, ValueError) as error:
        show(error)


def pull(tokens=None, reads=None):
    garmin.tokens, garmin.reads = tokens or [lasting(86400)], reads or [[run(1)]]
    garmin.sent.clear()
    session = garmin.session()
    attempt(lambda: session.list_runs(WINDOW))
    show("sent:", *garmin.methods())
    return session


what = sys.argv[1]
if what == "pull":
    session = pull()
    garmin.reads = [run(1)]
    attempt(lambda: session.activity(1))
    for r in garmin.sent:
        show(r.method, r.url.split("?")[0], r.headers["Authorization"].split()[0])
    print("timeouts:", {o["timeout"] for o in garmin.options}, "proxies:", [dict(o["proxies"]) for o in garmin.options])
    print("key in headers:", [KEY in str(r.headers) for r in garmin.sent])
    text = " ".join(shown) + repr(session) + repr(vars(session)) + "".join(r.url for r in garmin.sent)
    print("loggers:", [logging.getLevelName(logging.getLogger(n).level) for n in ("requests", "urllib3")])
    print("private values shown:", [m for m in MARKERS if m in text])
elif what == "ids":
    session = garmin.session()
    for bad in ("5", "5/../x", 5.0, True, -1):
        attempt(lambda: session.activity(bad))
    garmin.reads = [(404, "")]
    attempt(lambda: session.activity(5))
elif what == "redirect":
    moved = (302, "", {"Location": "https://elsewhere.invalid/x"})
    pull(tokens=[moved])
    pull(reads=[moved])
elif what == "failures":
    for status in (400, 401, 403, 429, 503):
        print("token address", status)
        pull(tokens=[(status, "")])
    print("token address, unusable charset")
    pull(tokens=[(200, "x", {"Content-Type": "text/plain; charset=idna"})])
    for status in (400, 401, 403, 404, 429, 503):
        print("list", status)
        pull(reads=[(status, "")])
    print("list, not JSON")
    pull(reads=["<html>"])
elif what == "renew":
    session = pull(tokens=[lasting(1000), lasting(86400)])
    for seconds in (699, 700):
        patch.setattr(base, "utc_now", lambda: NOW + timedelta(seconds=seconds))
        garmin.sent.clear()
        session.list_runs(WINDOW)
        print(seconds, "seconds later, sent:", *garmin.methods())
elif what == "limits":
    pull(reads=[page(n * 50, 50) for n in range(11)])
    garmin.takes = 40.0
    pull(reads=[page(n * 50, 50) for n in range(11)])
EOF
echo ready
```

When finished, `rm -rf "${TEMP:-/tmp}/miles-pr510"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A pull sends only the token request and the reads, to one address, with time limits | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" pull` | `1 runs, complete`, `sent: POST GET`, `found`. Then one `POST` line ending `ApiKey` and two `GET` lines ending `Bearer`, all to `https://personal.connectapi.garmin.com`. Then `timeouts: {(10.0, 30.0)}` | cli |
| 2 | A proxy setting has no effect, the key goes only to the token address, and nothing private is shown | `HTTPS_PROXY=http://127.0.0.1:9 uv run python "${TEMP:-/tmp}/miles-pr510/check.py" pull` | `proxies: [{}, {}, {}]`, `key in headers: [True, False, False]`, `loggers: ['WARNING', 'WARNING']` and `private values shown: []` | cli |
| 3 | Only a whole-number activity id is sent, and a missing activity isn't an error | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" ids` | `an activity id is a whole number` five times, then `None` | cli |
| 4 | A redirect is refused and not followed | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" redirect` | `Garmin request failed (rejected: HTTPError)` twice, followed by `sent: POST` the first time and `sent: POST GET` the second | cli |
| 5 | Each kind of failure gets its category, and a 401 on a read gets one new token | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" failures` | Token address: 400 `rejected`, 401 and 403 `key_refused`, 429 and 503 `unreachable`, unusable charset `rejected: UnicodeError`, each with `sent: POST`. List: 400, 403 and 404 `rejected`; 401 `key_refused` with `sent: POST GET POST GET`; 429 and 503 `unreachable`; not JSON `rejected: JSONDecodeError`. Every list failure except 401 has `sent: POST GET` | cli |
| 6 | The token is used again until 5 minutes before its end | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" renew` | `1 runs, complete`, `sent: POST GET`, `699 seconds later, sent: GET`, `700 seconds later, sent: POST GET` | cli |
| 7 | Reading stops after 10 pages and says it isn't complete; nothing is sent after 120 seconds | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" limits` | `500 runs, incomplete`, `sent: POST` followed by `GET` ten times, `Garmin request failed (unreachable: TimeLimit)`, `sent: POST GET GET` | cli |
