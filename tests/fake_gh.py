"""A stand-in for ``gh api``, run as a real child process. Nothing leaves it.

Usage: ``python fake_gh.py FOLDER api ...``. ``FOLDER`` holds ``state.json``
(made-up issues, the label, every call) and ``mode``, a file naming how to
behave. No ``mode`` file means ``ok``.

Modes: ``ok``; ``signed-out``; ``offline``; ``refused``; ``broken`` (an unknown
failure that echoes what it was sent); ``lost`` (the issue is made and the reply
is lost, once); ``hang-after-create`` (made, then no answer); ``slow`` (ok after
a short wait); ``garbled`` (a reply that isn't JSON); ``label-only`` (the label
works, creating the issue finds no network).
"""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path


def fail(message: str, code: int = 1, body: object = None) -> None:
    if body is not None:
        print(json.dumps(body))
    print(message, file=sys.stderr)
    sys.exit(code)


def offline() -> None:
    fail(
        "error connecting to api.github.com\n"
        "check your internet connection or https://githubstatus.com"
    )


def main() -> None:
    folder = Path(sys.argv[1])
    arguments = sys.argv[2:]
    state_file = folder / "state.json"
    state = (
        json.loads(state_file.read_text(encoding="utf-8"))
        if state_file.exists()
        else {"label": False, "issues": [], "calls": []}
    )
    mode_file = folder / "mode"
    mode = mode_file.read_text(encoding="utf-8").strip() if mode_file.exists() else "ok"

    method, path = arguments[2], arguments[3]
    payload = None
    if "--input" in arguments:
        payload = json.loads(sys.stdin.buffer.read())
    state["calls"].append({"arguments": arguments, "payload": payload})

    def save() -> None:
        state_file.write_text(json.dumps(state), encoding="utf-8")

    save()
    if mode == "signed-out":
        fail("To get started with GitHub CLI, please run:  gh auth login", 4)
    if mode == "offline":
        offline()
    if mode == "refused":
        fail("gh: Resource not accessible (HTTP 403)")
    if mode == "broken":
        fail(f"gh: something odd happened with {json.dumps(payload)}")
    if mode == "slow":
        time.sleep(0.3)

    if path.endswith("/labels"):
        if state["label"]:
            fail(
                "gh: Validation Failed (HTTP 422)",
                body={"errors": [{"code": "already_exists"}]},
            )
        state["label"] = True
        save()
        print(json.dumps({"name": payload["name"]}))
    elif method == "GET":
        # Newest first, two to a page, as --paginate prints them: array after array.
        issues = state["issues"][::-1]
        for start in range(0, max(len(issues), 1), 2):
            print(json.dumps(issues[start : start + 2]), end="")
    else:
        if mode == "label-only":
            offline()
        issue = {
            "number": 101 + len(state["issues"]),
            "title": payload["title"],
            # GitHub can give line ends back as CRLF.
            "body": payload["body"].replace("\n", "\r\n"),
            "labels": payload["labels"],
            "created_at": datetime.now(UTC).isoformat(),
        }
        state["issues"].append(issue)
        save()
        if mode == "lost":
            mode_file.write_text("ok", encoding="utf-8")
            fail('Post "https://api.github.com/": unexpected EOF')
        if mode == "hang-after-create":
            mode_file.write_text("ok", encoding="utf-8")
            time.sleep(30)
        if mode == "garbled":
            print("<html>")
            return
        print(json.dumps(issue))


if __name__ == "__main__":
    main()
