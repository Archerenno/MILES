"""The one place MILES runs the GitHub CLI, ``gh``, which the owner signed in to.

Every call is ``gh api`` with a list of fixed arguments and no shell. A note's
title and body go to ``gh`` as JSON on its standard input, never on a command
line. A failure is a :class:`GitHubError` holding only a fixed code: what ``gh``
printed is read to pick the code and then dropped, and nothing here logs.
"""

import json
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

# Fixed, so that a note can't become public anywhere else.
REPOSITORY = "Archerenno/MILES"
LABEL = "feedback"
# Looked up when a GitHub is built, so that tests can never run the real one.
DEFAULT_COMMAND: tuple[str, ...] = ("gh",)
TIMEOUT_SECONDS = 30.0

GH_MISSING = "gh_missing"
SIGNED_OUT = "gh_signed_out"
OFFLINE = "offline"
TIMEOUT = "timeout"
REFUSED = "refused"
FAILED = "failed"

# gh's own exit code for "not signed in".
_AUTH_EXIT_CODE = 4
_OFFLINE_SIGNS = (
    "error connecting to",
    "dial tcp",
    "connection refused",
    "no such host",
    "network is unreachable",
    "i/o timeout",
    "tls handshake timeout",
)


class GitHubError(Exception):
    """A call to GitHub failed. ``code`` is one of the fixed codes above."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def issue_url(number: int) -> str:
    """The address of an issue, built here rather than taken from a reply."""
    return f"https://github.com/{REPOSITORY}/issues/{number}"


def _same_text(value: object) -> str:
    """``value`` as GitHub may give it back: other line ends, trimmed."""
    if not isinstance(value, str):
        return ""
    return value.replace("\r\n", "\n").strip()


def _classify(returncode: int, stderr: str) -> str:
    if returncode == _AUTH_EXIT_CODE or "HTTP 401" in stderr:
        return SIGNED_OUT
    if any(sign in stderr.lower() for sign in _OFFLINE_SIGNS):
        return OFFLINE
    if "HTTP 403" in stderr or "HTTP 404" in stderr:
        return REFUSED
    return FAILED


class GitHub:
    """The calls MILES makes to GitHub, through ``command`` (``gh``)."""

    def __init__(
        self,
        command: Sequence[str] | None = None,
        *,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        self._command = tuple(DEFAULT_COMMAND if command is None else command)
        self._timeout = timeout

    def ensure_label(self) -> None:
        """Create the ``feedback`` label, unless it's there already."""
        self._api(
            "POST",
            f"repos/{REPOSITORY}/labels",
            payload={
                "name": LABEL,
                "color": "8cc4a0",
                "description": "A note the owner wrote in MILES",
            },
            allow="already_exists",
        )

    def create_issue(self, title: str, body: str) -> int:
        """Create one issue with the ``feedback`` label, and return its number."""
        reply = self._json_values(
            self._api(
                "POST",
                f"repos/{REPOSITORY}/issues",
                payload={"title": title, "body": body, "labels": [LABEL]},
            )
        )
        number = reply[0].get("number") if reply else None
        if type(number) is not int or number < 1:
            raise GitHubError(FAILED)
        return number

    def find_issue(
        self, title: str, body: str, *, since: datetime, taken: set[int]
    ) -> int | None:
        """The issue with this title and body, updated since ``since``, or None.

        Numbers in ``taken`` belong to other notes. This reads the issue list,
        not the search, which can be slow to include a new issue.
        """
        stamp = since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        output = self._api(
            "GET",
            f"repos/{REPOSITORY}/issues",
            fields=("state=all", f"since={stamp}", "per_page=100"),
        )
        found = [
            issue["number"]
            for issue in self._json_values(output)
            # The list holds pull requests too.
            if "pull_request" not in issue
            and type(issue.get("number")) is int
            and issue["number"] not in taken
            and _same_text(issue.get("title")) == _same_text(title)
            and _same_text(issue.get("body")) == _same_text(body)
        ]
        return min(found, default=None)

    def _json_values(self, output: str) -> list[dict[str, Any]]:
        """The objects in ``output``: one object, or one array for each page."""
        decoder = json.JSONDecoder()
        values: list[dict[str, Any]] = []
        position, end = 0, len(output.rstrip())
        try:
            while position < end:
                while output[position].isspace():
                    position += 1
                value, position = decoder.raw_decode(output, position)
                values += value if isinstance(value, list) else [value]
        except ValueError:
            values = [None]
        if not all(isinstance(value, dict) for value in values):
            raise GitHubError(FAILED)
        return values

    def _api(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        fields: Sequence[str] = (),
        allow: str | None = None,
    ) -> str:
        """Run ``gh api`` and return what it printed.

        ``allow`` is an error code of GitHub's that counts as success.
        """
        arguments = [*self._command, "api", "--method", method, path]
        for field in fields:
            arguments += ["-f", field]
        if fields:
            arguments.append("--paginate")
        data = None
        if payload is not None:
            arguments += ["--input", "-"]
            data = json.dumps(payload).encode("ascii")

        code = None
        try:
            done = subprocess.run(
                arguments,
                input=data,
                # With nothing to send, gh must not wait for anything typed.
                stdin=subprocess.DEVNULL if data is None else None,
                capture_output=True,
                timeout=self._timeout,
                shell=False,
                env={
                    **os.environ,
                    "GH_PROMPT_DISABLED": "1",
                    "GH_NO_UPDATE_NOTIFIER": "1",
                },
                # No console window flashing up beside the MILES window.
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError:
            code = GH_MISSING
        except subprocess.TimeoutExpired:
            code = TIMEOUT
        except OSError:
            code = FAILED
        # Raised out here, so the caught error isn't kept with this one.
        if code is not None:
            raise GitHubError(code)

        output = done.stdout.decode("utf-8", errors="replace")
        if done.returncode != 0 and not (allow and allow in output):
            raise GitHubError(
                _classify(done.returncode, done.stderr.decode("utf-8", "replace"))
            )
        return output
