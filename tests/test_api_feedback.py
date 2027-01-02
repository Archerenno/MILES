"""Feedback notes over HTTP, against a fake ``gh`` run as a real child process.

Every note here is invented. ``conftest.py`` points the default ``gh`` at a
program that doesn't exist, so no test can create a real issue.
"""

import json
import logging
import subprocess
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from conftest import BASE_URL
from miles.api import create_app
from miles.config import Settings
from miles.db import base
from miles.db.migrate import migrate_to_head
from miles.feedback import github, notes

FAKE_GH = Path(__file__).resolve().parent / "fake_gh.py"
# Marks the invented text, so a test can look for it where it mustn't be.
MARKER = "zzmarker"
NOTE = f"The {MARKER} lamp flickers\nIt does so twice.\n\nThen it stops."


class FakeGitHub:
    """The folder the fake ``gh`` keeps its state in."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir()
        self.folder = folder
        self.command = (sys.executable, str(FAKE_GH), str(folder))

    def mode(self, mode: str) -> None:
        (self.folder / "mode").write_text(mode, encoding="utf-8")

    @property
    def state(self) -> dict:
        path = self.folder / "state.json"
        if not path.exists():
            return {"label": False, "issues": [], "calls": []}
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def issues(self) -> list[dict]:
        return self.state["issues"]


@pytest.fixture
def fake(tmp_path: Path) -> FakeGitHub:
    return FakeGitHub(tmp_path / "gh")


@pytest.fixture
def client(settings: Settings, fake: FakeGitHub) -> Iterator[TestClient]:
    app = create_app(settings, gh_command=fake.command)
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


def save(client: TestClient, note: str = NOTE, token: str = "t1", section="hours"):
    body = {"text": note, "section": section, "client_token": token}
    response = client.post("/api/feedback", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def send(client: TestClient, note_id: int) -> dict:
    response = client.post(f"/api/feedback/{note_id}/send", json={})
    assert response.status_code == 200, response.text
    return response.json()


def listed(client: TestClient) -> list[dict]:
    return client.get("/api/feedback").json()["notes"]


def test_saving_stores_the_note_and_sends_nothing(client, fake) -> None:
    note = save(client)
    assert note["text"] == NOTE
    assert note["section"] == "hours"
    assert note["sent_at"] is None and note["issue_number"] is None
    assert note["issue_url"] is None and note["failure_code"] is None
    assert fake.state["calls"] == []
    assert listed(client) == [note]


def test_a_sent_note_is_one_labelled_issue_with_only_section_and_date(
    client, fake
) -> None:
    note = send(client, save(client)["id"])
    day = datetime.now().astimezone().date().isoformat()
    [issue] = fake.issues
    assert issue["title"] == f"The {MARKER} lamp flickers"
    assert issue["body"].replace("\r\n", "\n") == (
        f"It does so twice.\n\nThen it stops.\n\nSection: hours\nDate: {day}"
    )
    assert issue["labels"] == ["feedback"]
    assert fake.state["label"] is True
    assert note["issue_number"] == issue["number"]
    assert note["issue_url"] == (
        f"https://github.com/Archerenno/MILES/issues/{issue['number']}"
    )
    assert note["sent_at"] is not None and note["failure_code"] is None


def test_the_note_is_only_on_standard_input_of_the_fixed_repository(
    client, fake
) -> None:
    hostile = f'--title=$(touch pwned) `id`; "{MARKER}" && echo\n@- -F x'
    send(client, save(client, hostile)["id"])
    calls = fake.state["calls"]
    assert [call["arguments"] for call in calls] == [
        [
            "api",
            "--method",
            "POST",
            f"repos/Archerenno/MILES/{what}",
            "--input",
            "-",
        ]
        for what in ("labels", "issues")
    ]
    assert fake.issues[0]["title"] == hostile.partition("\n")[0]
    assert fake.issues[0]["body"].startswith("@- -F x")


def test_the_label_already_there_is_not_a_failure(client, fake) -> None:
    send(client, save(client, token="a")["id"])
    second = send(client, save(client, "Another one", token="b")["id"])
    assert second["issue_number"] == 102
    assert second["failure_code"] is None


def test_saving_twice_with_one_token_stores_one_note(client) -> None:
    first = save(client)
    assert save(client) == first
    assert len(listed(client)) == 1


def test_sending_a_sent_note_again_makes_no_second_issue(client, fake) -> None:
    note = send(client, save(client)["id"])
    calls = len(fake.state["calls"])
    assert send(client, note["id"]) == note
    assert len(fake.state["calls"]) == calls
    assert len(fake.issues) == 1


def test_two_sends_at_once_make_one_issue(client, fake, monkeypatch) -> None:
    created = []
    original = github.GitHub.create_issue
    second_arrived = threading.Event()

    def slow_create(self, title, body):
        created.append(title)
        if len(created) > 1:
            second_arrived.set()
        # Held open long enough for the other send to get here, if it can.
        second_arrived.wait(2)
        return original(self, title, body)

    monkeypatch.setattr(github.GitHub, "create_issue", slow_create)
    note_id = save(client)["id"]
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.append(send(client, note_id)))
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(created) == 1
    assert len(fake.issues) == 1
    assert [answer["issue_number"] for answer in answers] == [101, 101]


@pytest.mark.parametrize("mode", ["lost", "garbled"])
def test_a_lost_reply_is_found_and_not_created_again(client, fake, mode) -> None:
    fake.mode(mode)
    note_id = save(client)["id"]
    failed = send(client, note_id)
    assert failed["failure_code"] == "failed" and failed["issue_number"] is None
    fake.mode("ok")

    note = send(client, note_id)

    assert len(fake.issues) == 1
    assert note["issue_number"] == fake.issues[0]["number"]
    assert note["failure_code"] is None


def test_gh_that_hangs_after_creating_times_out_and_is_found_later(
    settings, fake, monkeypatch
) -> None:
    monkeypatch.setattr(github.GitHub.__init__, "__kwdefaults__", {"timeout": 2.0})
    fake.mode("hang-after-create")
    app = create_app(settings, gh_command=fake.command)
    with TestClient(app, base_url=BASE_URL) as client:
        note_id = save(client)["id"]
        assert send(client, note_id)["failure_code"] == "timeout"
        assert send(client, note_id)["issue_number"] == 101
    assert len(fake.issues) == 1


def test_the_lookup_asks_for_everything_updated_since_the_day_before(
    client, fake, monkeypatch
) -> None:
    attempted = datetime(2031, 3, 10, 12, 30, tzinfo=UTC)
    monkeypatch.setattr(base, "utc_now", lambda: attempted)
    fake.mode("lost")
    note_id = save(client)["id"]
    send(client, note_id)
    send(client, note_id)
    lookup = fake.state["calls"][-1]["arguments"]
    assert lookup == [
        "api",
        "--method",
        "GET",
        "repos/Archerenno/MILES/issues",
        "-f",
        "state=all",
        "-f",
        "since=2031-03-09T12:30:00Z",
        "-f",
        "per_page=100",
        "--paginate",
    ]


def test_the_lookup_reads_every_page_and_leaves_other_issues_alone(
    client, fake
) -> None:
    fake.mode("lost")
    note_id = save(client)["id"]
    send(client, note_id)
    state = fake.state
    [own] = state["issues"]
    others = [
        {**own, "number": 1, "title": "Something else"},
        {**own, "number": 2, "body": "Something else"},
        {**own, "number": 3, "pull_request": {}},
    ]
    # The fake lists newest first, so the note's own issue is on the last page.
    state["issues"] = [own, *others]
    (fake.folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    assert send(client, note_id)["issue_number"] == own["number"]
    assert len(fake.issues) == 4


def test_an_identical_note_does_not_claim_another_notes_issue(client, fake) -> None:
    send(client, save(client, token="a")["id"])
    fake.mode("label-only")
    second = save(client, token="b")["id"]
    assert send(client, second)["failure_code"] == "offline"
    fake.mode("ok")

    note = send(client, second)

    assert note["issue_number"] == 102
    assert len(fake.issues) == 2


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("signed-out", "gh_signed_out"),
        ("offline", "offline"),
        ("refused", "refused"),
        ("broken", "failed"),
    ],
)
def test_a_failure_keeps_the_note_with_its_reason_and_it_sends_later(
    client, fake, mode, code
) -> None:
    fake.mode(mode)
    note_id = save(client)["id"]
    assert send(client, note_id)["failure_code"] == code
    [kept] = listed(client)
    assert kept["text"] == NOTE
    assert kept["failure_code"] == code and kept["issue_number"] is None
    assert fake.issues == []

    fake.mode("ok")
    note = send(client, note_id)
    assert note["issue_number"] == 101 and note["failure_code"] is None
    assert len(fake.issues) == 1


def test_a_missing_gh_keeps_the_note_and_says_so(settings, fake) -> None:
    # No gh_command: the suite's default is a program that doesn't exist.
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        note_id = save(client)["id"]
        assert send(client, note_id)["failure_code"] == "gh_missing"
        assert listed(client)[0]["text"] == NOTE
    app = create_app(settings, gh_command=fake.command)
    with TestClient(app, base_url=BASE_URL) as client:
        assert send(client, note_id)["issue_number"] == 101


def test_outside_tests_the_program_is_gh() -> None:
    # A new process, where conftest's stand-in isn't in place.
    code = "from miles.feedback import github; print(*github.DEFAULT_COMMAND)"
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout == "gh\n"


def test_a_lookup_that_fails_creates_nothing(client, fake) -> None:
    fake.mode("lost")
    note_id = save(client)["id"]
    send(client, note_id)
    fake.mode("offline")
    assert send(client, note_id)["failure_code"] == "offline"
    assert fake.state["calls"][-1]["arguments"][2] == "GET"
    assert len(fake.issues) == 1


def test_the_note_is_stored_before_gh_runs(client, fake, engine) -> None:
    seen = []
    note_id = save(client)["id"]
    original = github.GitHub.create_issue

    def check(self, title, body):
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT text, attempted_at FROM feedback_note")
            ).one()
        seen.append(row)
        return original(self, title, body)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(github.GitHub, "create_issue", check)
        send(client, note_id)
    [row] = seen
    assert row.text == NOTE
    assert row.attempted_at is not None


@pytest.mark.parametrize("mode", ["broken", "offline", "lost"])
def test_the_text_is_in_no_log_or_error(client, fake, caplog, capfd, mode) -> None:
    caplog.set_level(logging.DEBUG)
    fake.mode(mode)
    note = send(client, save(client)["id"])
    assert MARKER not in json.dumps({**note, "text": None})
    assert MARKER not in caplog.text
    output = capfd.readouterr()
    assert MARKER not in output.out + output.err


def test_an_unexpected_database_error_logs_no_text(client, monkeypatch, caplog) -> None:
    def broken(*args, **kwargs):
        raise OperationalError("INSERT", {"text": NOTE}, Exception("locked"))

    monkeypatch.setattr(notes, "save_note", broken)
    body = {"text": NOTE, "section": None, "client_token": "t"}
    response = client.post("/api/feedback", json=body)
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert MARKER not in response.text
    assert "post_note failed: OperationalError" in caplog.text
    assert MARKER not in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        {"text": "   \n  ", "client_token": "t"},
        {"text": MARKER * 1500, "client_token": "t"},
        {"text": f"{MARKER}\x00", "client_token": "t"},
        {"text": MARKER, "client_token": ""},
        {"text": MARKER, "client_token": "t", "section": f"/home/{MARKER}"},
        {"text": MARKER, "client_token": "t", "screen": "data"},
    ],
)
def test_a_bad_note_is_refused_without_repeating_it(client, body) -> None:
    response = client.post("/api/feedback", json=body)
    assert response.status_code == 422
    assert MARKER not in response.text
    assert listed(client) == []


def test_a_lone_surrogate_is_refused(client) -> None:
    response = client.post(
        "/api/feedback",
        content=b'{"text": "a\\ud800", "client_token": "t"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert listed(client) == []


def test_a_note_of_exactly_the_limit_is_kept(client) -> None:
    assert len(save(client, "a" * 10_000)["text"]) == 10_000


@pytest.mark.parametrize(
    "request_body",
    [{"data": {}}, {}, {"content": b"{}", "headers": {"Content-Type": "text/plain"}}],
)
def test_sending_takes_only_an_empty_json_object(client, fake, request_body) -> None:
    note_id = save(client)["id"]
    response = client.post(f"/api/feedback/{note_id}/send", **request_body)
    assert response.status_code == 422
    assert fake.state["calls"] == []


def test_sending_an_unknown_note_is_not_found(client, fake) -> None:
    assert client.post("/api/feedback/99/send", json={}).status_code == 404
    assert fake.state["calls"] == []


def test_notes_are_listed_newest_first(client) -> None:
    save(client, "first", token="a", section=None)
    save(client, "second", token="b")
    assert [note["text"] for note in listed(client)] == ["second", "first"]


def test_compose_splits_the_first_line_from_the_rest() -> None:
    day = datetime(2031, 1, 2).date()
    footer = "Section: none\nDate: 2031-01-02"
    assert notes.compose("Only a title", None, day) == ("Only a title", footer)
    title, body = notes.compose("Title  \n\n  indented\n", "chat", day)
    assert title == "Title"
    assert body == "  indented\n\nSection: chat\nDate: 2031-01-02"


def test_a_long_first_line_is_cut_in_the_title_and_whole_in_the_body() -> None:
    day = datetime(2031, 1, 2).date()
    exact = "a" * 256
    assert notes.compose(exact, None, day)[0] == exact
    long = "b" * 257
    title, body = notes.compose(long, None, day)
    assert title == "b" * 255 + "…"
    assert body.startswith(long)


def test_the_date_is_the_local_day(settings, engine, monkeypatch) -> None:
    migrate_to_head(settings)
    monkeypatch.setattr(
        base, "utc_now", lambda: datetime(2031, 1, 1, 13, 0, tzinfo=UTC)
    )
    zone = timezone(timedelta(hours=13))
    notes.save_note(engine, "x", section=None, client_token="t", zone=zone)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT day FROM feedback_note")) == "2031-01-02"


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO feedback_note (created_at, updated_at, text, day,"
        " client_token) VALUES ('x', 'x', '', 'x', 'a')",
        "INSERT INTO feedback_note (created_at, updated_at, text, day,"
        " client_token, issue_number) VALUES ('x', 'x', 'a', 'x', 'a', 1)",
    ],
)
def test_the_table_refuses_impossible_rows(
    settings: Settings, engine: Engine, sql: str
) -> None:
    migrate_to_head(settings)
    with pytest.raises(Exception, match="CHECK"), engine.begin() as connection:
        connection.execute(text(sql))
