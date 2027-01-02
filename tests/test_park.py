"""``/park`` and the parked tasks in the chat (synthetic data only).

Everything goes through the routes, as the Chat screen does.
"""

import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, select

from fake_claude import FakeClaudeClient
from miles import privatefiles
from miles.ai import journal
from miles.ai.documents import MAX_DOCUMENT_BYTES
from miles.api import create_app
from miles.config import Settings
from miles.db.ai_call import AICall
from miles.db.conversation import Message

PARK = "/api/chat/park"
NOW = datetime(2031, 6, 3, 12, 0, tzinfo=UTC)
TODAY = NOW.astimezone().date()
NEXT = TODAY.replace(day=TODAY.day + 1)

OLD = (
    "- **OLD-1**\n"
    "  - Parked: 2031-06-01\n"
    "  - Why: boring\n"
    "  - Comes back: 2031-06-02, 15 min at the start of the first work block\n"
)
BEFORE = "# Journal\n\nZQ typed by hand,  two spaces \t\n\n## Currently parked\n\n"
AFTER = "\n## Later\n\n- **Not parked**\nlast line"
JOURNAL = BEFORE + OLD + AFTER


def entry(task: str = "ABC-123", reason: str = "tiring") -> str:
    return (
        f"- **{task}**\n"
        f"  - Parked: {TODAY}\n"
        f"  - Why: {reason}\n"
        f"  - Comes back: {NEXT}, 15 min at the start of the first work block\n"
    )


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miles.db.base.utc_now", lambda: NOW)


def path_of(settings: Settings) -> Path:
    return settings.private_dir / "journal.md"


def write(settings: Settings, data: str | bytes) -> Path:
    path = path_of(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def park(client: TestClient, text: str = "/park ABC-123 tiring"):
    return client.post(PARK, json={"text": text})


def refused(response, code: str) -> None:
    assert response.status_code == 409
    assert response.json() == {"detail": journal.REFUSALS[code], "code": code}


def ask(client: TestClient, claude: FakeClaudeClient, question: str) -> str:
    """The data and question that Claude was sent."""
    sent = len(claude.requests)
    body = {"text": question, "client_token": f"token-{sent}"}
    assert client.post("/api/chat/messages", json=body).json()["failure_code"] is None
    return claude.requests[-1].messages[-1].text


def journal_sent(final: str) -> list[str]:
    """The text of each part of the journal that was sent, in order."""
    return [
        block.split(">\n", 1)[1].split("\n</miles-data-")[0]
        for block in final.split("<miles-data-")
        if 'kind="journal"' in block
    ]


def section_sent(final: str) -> str:
    """The first part, which is the section when the question is about parking."""
    return journal_sent(final)[0]


def test_park_adds_exactly_one_entry_with_no_claude_call(
    ai_client: TestClient,
    fake_claude: FakeClaudeClient,
    settings: Settings,
    engine: Engine,
) -> None:
    path = write(settings, JOURNAL)
    response = park(ai_client)

    assert response.status_code == 200
    assert response.json() == {
        "task": "ABC-123",
        "reason": "tiring",
        "parked": str(TODAY),
        "comes_back": str(NEXT),
    }
    assert path.read_bytes() == (BEFORE + OLD + entry() + AFTER).encode()
    assert fake_claude.requests == []
    with Session(engine) as session:
        assert session.exec(select(AICall)).all() == []
        assert session.exec(select(Message)).all() == []


@pytest.mark.parametrize("eol", ["\n", "\r\n", "\r"])
@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"])
def test_every_other_byte_stays(
    client: TestClient, settings: Settings, eol: str, bom: bytes
) -> None:
    def encode(text: str) -> bytes:
        return text.replace("\n", eol).encode()

    path = write(settings, bom + encode(JOURNAL))
    assert park(client).status_code == 200
    assert path.read_bytes() == bom + encode(BEFORE + OLD + entry() + AFTER)


def test_the_task_can_have_spaces(client: TestClient, settings: Settings) -> None:
    response = park(client, "  /PARK  Fix the  gantry   tiring  ")
    assert response.json()["task"] == "Fix the  gantry"
    assert "- **Fix the  gantry**\n" in path_of(settings).read_text()
    assert response.json()["reason"] == "tiring"


@pytest.mark.parametrize(
    "text",
    [
        "/park",
        "/park ABC-123",
        "/park    ",
        "/park ABC-123\ntiring",
        "/park ABC-123 very\u2028tiring",
        "/park AB\0C tiring",
        "/parking ABC-123 tiring",
        "park ABC-123 tiring",
    ],
)
def test_a_wrong_command_saves_nothing_and_says_how(
    client: TestClient, settings: Settings, text: str
) -> None:
    refused(park(client, text), "park_usage")
    assert not path_of(settings).exists()
    assert "/park ABC-123 tiring" in journal.REFUSALS["park_usage"]


def test_a_missing_file_is_created(client: TestClient, settings: Settings) -> None:
    assert park(client).status_code == 200
    assert path_of(settings).read_text() == "## Currently parked\n\n" + entry()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("# Journal\n\nZQ note", "# Journal\n\nZQ note\n\n## Currently parked\n\n{e}"),
        ("ZQ\r\n\r\n", "ZQ\r\n\r\n## Currently parked\r\n\r\n{r}"),
        ("## Currently parked\n\nNone yet.\n", "## Currently parked\n\n{e}"),
        (
            "## Currently parked\r\nNone yet.\r\n\r\n## Next\r\n",
            "## Currently parked\r\n{r}\r\n## Next\r\n",
        ),
        ("## Currently parked\n- _None yet_\n", "## Currently parked\n{e}"),
        ("## Currently parked\n", "## Currently parked\n\n{e}"),
        ("## Currently parked", "## Currently parked\n\n{e}"),
        ("## Currently parked\n## Next\n", "## Currently parked\n\n{e}\n## Next\n"),
        ("## Currently parked\n\n## Next\n", "## Currently parked\n\n{e}\n## Next\n"),
        (f"## Currently parked\n{OLD}", f"## Currently parked\n{OLD}{{e}}"),
        (f"## Currently parked\n{OLD[:-1]}", f"## Currently parked\n{OLD}{{e}}"),
        (
            f"## Currently parked\n\n{OLD}\n- **OLD-2**\n\n---\n",
            f"## Currently parked\n\n{OLD}\n- **OLD-2**\n\n{{e}}\n---\n",
        ),
        (
            "## Currently parked\nOne at a time.\n",
            "## Currently parked\nOne at a time.\n\n{e}",
        ),
        (
            f"## Currently parked\n{OLD}### Returned\n- done\n",
            f"## Currently parked\n{OLD}{{e}}### Returned\n- done\n",
        ),
        (
            "```\n## Currently parked\n```\n",
            "```\n## Currently parked\n```\n\n## Currently parked\n\n{e}",
        ),
        # A code block holds an example, not an entry.
        (
            "## Currently parked\n```\n- **ABC-123**\n```\nNone yet.\n",
            "## Currently parked\n```\n- **ABC-123**\n```\n{e}",
        ),
        (
            "## Currently parked\n~~~\nNone yet.\n~~~\n",
            "## Currently parked\n~~~\nNone yet.\n~~~\n\n{e}",
        ),
    ],
)
def test_where_the_entry_goes(
    client: TestClient, settings: Settings, before: str, after: str
) -> None:
    path = write(settings, before)
    assert park(client).status_code == 200
    expected = after.format(e=entry(), r=entry().replace("\n", "\r\n"))
    assert path.read_bytes() == expected.encode()


def test_an_entry_named_none_yet_is_not_the_placeholder(
    client: TestClient, settings: Settings
) -> None:
    path = write(settings, "## Currently parked\n\nNone yet.\n")
    assert park(client, "/park None yet tiring").status_code == 200
    assert park(client).status_code == 200
    assert path.read_text() == ("## Currently parked\n\n" + entry("None yet") + entry())


@pytest.mark.parametrize(
    "listed",
    [
        "- **ABC-123**\n  - Why: x\n",
        "-  **  abc-123 **\n",
        "* ABC-123\n",
        "- **Abc-123** (waiting)\n",
        "### Blocked\n- **ABC-123**\n",
    ],
)
def test_a_repeated_task_adds_nothing(
    client: TestClient, settings: Settings, listed: str
) -> None:
    text = f"## Currently parked\n{listed}"
    path = write(settings, text)
    refused(park(client, "/park   aBc-123 dull"), "park_already_parked")
    assert path.read_text() == text


def test_a_task_that_holds_stars_is_found_again(client: TestClient) -> None:
    assert park(client, "/park a**b dull").status_code == 200
    refused(park(client, "/park A**B dull"), "park_already_parked")


@pytest.mark.parametrize(
    "other", ["  - ABC-123\n", "## Returned\n- **ABC-123**\n", "- **ABC-1234**\n"]
)
def test_only_entries_under_the_heading_count(
    client: TestClient, settings: Settings, other: str
) -> None:
    write(settings, f"## Currently parked\n- **X**\n{other}")
    assert park(client).status_code == 200


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"ZQ\0", "park_damaged"),
        (b"ZQ \x92\n", "park_damaged"),
        (b"## Currently parked\n```\nZQ\n", "park_damaged"),
        (b"```\nZQ\n", "park_damaged"),
        (b"x" * (MAX_DOCUMENT_BYTES + 1), "park_too_large"),
        # It fits now, and wouldn't with the entry, so Chat could no longer read it.
        (b"x" * (MAX_DOCUMENT_BYTES - 10), "park_too_large"),
    ],
)
def test_a_file_that_cant_be_read_safely_is_left_alone(
    client: TestClient,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
    data: bytes,
    code: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    path = write(settings, data)
    refused(park(client, "/park ZQtask ZQreason"), code)
    assert path.read_bytes() == data
    assert list(path.parent.glob("journal.md*")) == [path]
    assert "ZQ" not in caplog.text


def test_a_folder_in_its_place_is_unreadable(
    client: TestClient, settings: Settings
) -> None:
    path_of(settings).mkdir(parents=True)
    refused(park(client), "park_unreadable")


def test_a_link_is_never_written_through(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    target = tmp_path / "elsewhere.md"
    target.write_text("ZQ\n")
    settings.private_dir.mkdir(parents=True, exist_ok=True)
    try:
        path_of(settings).symlink_to(target)
    except OSError:
        pytest.skip("symlinks need a privilege on this computer")
    refused(park(client), "park_unsafe_location")
    assert target.read_text() == "ZQ\n"
    assert path_of(settings).is_symlink()


@pytest.mark.parametrize("unsafe", ["private folder", "journal.md"])
def test_an_unsafe_folder_is_never_written(
    client: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    unsafe: str,
) -> None:
    def check(path: Path, repo_root: Path) -> str | None:
        name = "private folder" if path.name != "journal.md" else "journal.md"
        return "no" if name == unsafe else None

    monkeypatch.setattr(journal, "check_private_dir", check)
    refused(park(client), "park_unsafe_location")
    assert not path_of(settings).exists()


def test_a_failed_write_keeps_the_file_and_the_task_out_of_the_error(
    client: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    path = write(settings, JOURNAL)

    def fail(*_args: object) -> None:
        raise PermissionError("ZQ")

    monkeypatch.setattr(os, "replace", fail)
    refused(park(client, "/park ZQtask ZQreason"), "park_not_saved")
    assert path.read_text() == JOURNAL
    assert list(path.parent.glob("journal.md*")) == [path]
    assert "ZQ" not in caplog.text


def _changes(
    monkeypatch: pytest.MonkeyPatch, path: Path, additions: Iterator[str]
) -> None:
    """Have another program add to the file while the new one is being written."""
    real = os.fsync

    def save_meanwhile(handle: int) -> None:
        real(handle)
        if addition := next(additions, None):
            with open(path, "ab") as file:
                file.write(addition.encode())

    monkeypatch.setattr(privatefiles.os, "fsync", save_meanwhile)


@pytest.mark.parametrize("existing", [True, False])
def test_a_change_during_the_write_is_not_lost(
    client: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    existing: bool,
) -> None:
    path = path_of(settings)
    settings.private_dir.mkdir(parents=True, exist_ok=True)
    if existing:
        write(settings, JOURNAL)
    _changes(monkeypatch, path, iter(["\nZQ typed meanwhile"]))

    assert park(client).status_code == 200

    expected = (
        BEFORE + OLD + entry() + AFTER + "\nZQ typed meanwhile"
        if existing
        else "\nZQ typed meanwhile\n\n## Currently parked\n\n" + entry()
    )
    assert path.read_text() == expected
    assert list(path.parent.glob("journal.md*")) == [path]


def test_a_file_that_keeps_changing_is_left_to_the_other_program(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(settings, JOURNAL)
    _changes(monkeypatch, path, iter(["x"] * 100))
    refused(park(client), "park_changing")
    assert path.read_text() == JOURNAL + "xxxxx"
    assert list(path.parent.glob("journal.md*")) == [path]


def test_park_works_with_no_key_and_a_used_up_budget(
    settings: Settings, engine: Engine
) -> None:
    capped = settings.model_copy(update={"ai_hard_stop": True})
    with TestClient(create_app(capped), base_url="http://127.0.0.1") as client:
        with Session(engine) as session:
            session.add(
                AICall(
                    created_at=NOW,
                    request_type="chat",
                    origin="owner",
                    model="claude-haiku-4-5",
                    essential=True,
                    outcome="ok",
                    cost_usd_micros=10**9,
                    cost_nzd_micros=10**9,
                    cost_is_estimate=False,
                    nzd_per_usd=Decimal("1.7"),
                )
            )
            session.commit()
        assert client.get("/api/chat/status").json()["budget"]["state"] == "stopped"
        assert park(client).status_code == 200


# What Chat sends Claude


@pytest.mark.parametrize(
    "question",
    [
        "what are my parked tasks?",
        "what have I parked?",
        "What are my parked tasks for today?",
        "anything in parking?",
    ],
)
def test_a_question_about_parked_tasks_gets_the_whole_section(
    ai_client: TestClient,
    fake_claude: FakeClaudeClient,
    settings: Settings,
    question: str,
) -> None:
    write(settings, JOURNAL)
    assert park(ai_client).status_code == 200

    final = ask(ai_client, fake_claude, question)

    assert section_sent(final) == f"## Currently parked\n\n{OLD}{entry()}".rstrip()
    # The section is cut out of the rest, so nothing of it is sent twice.
    assert final.count("## Currently parked") == 1
    assert final.count("OLD-1") == 1
    system = fake_claude.requests[-1].system
    assert '"journal" is the owner\'s journal' in system
    assert "not in a paper journal" in system
    assert "the date it comes back" in system


def test_the_section_comes_before_other_files_within_the_limit(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    entries = "".join(
        f"- **Job {n}**\n  - Comes back: 2031-06-04\n" for n in range(150)
    )
    write(settings, f"## Currently parked\n{entries}## Other\nZQ\n")
    notes = settings.private_dir / "notes"
    notes.mkdir()
    for number in range(8):
        (notes / f"{number}.txt").write_text(
            f"# Parked tasks {number}\n\n" + "- parked tasks\n" * 500
        )

    final = ask(ai_client, fake_claude, "what are my parked tasks?")

    # Whole, though it is longer than half the room that one file may otherwise take.
    assert len(entries) > 6_000
    assert section_sent(final) == f"## Currently parked\n{entries}".rstrip()
    assert len(final) < 12_000 + 2_000
    assert final.index('kind="journal"') < final.index('kind="owner_list"')


def test_a_section_over_the_limit_keeps_the_oldest_entries(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    entries = "".join(f"- **Job {n:05d}**\n" for n in range(2_000))
    write(settings, f"## Currently parked\n{entries}")

    text = section_sent(ask(ai_client, fake_claude, "what have I parked?"))

    assert 11_000 < len(text) <= 12_000
    assert text.startswith("## Currently parked\n- **Job 00000**\n")
    assert text.endswith("**\n[...]")


@pytest.mark.parametrize(
    ("question", "found"),
    [
        ("where did I park the car?", "I parked the car on level 3."),
        ("when did I last park OLD-9?", "- **OLD-9**"),
    ],
)
def test_a_park_word_doesnt_hide_the_rest_of_the_journal(
    ai_client: TestClient,
    fake_claude: FakeClaudeClient,
    settings: Settings,
    question: str,
    found: str,
) -> None:
    write(
        settings,
        "# Journal\nI parked the car on level 3.\n\n## Currently parked\n\n"
        "None yet.\n\n## Returned\n\n- **OLD-9**\n",
    )

    final = ask(ai_client, fake_claude, question)

    section, rest = journal_sent(final)
    assert section == "## Currently parked\n\nNone yet."
    assert found in rest
    assert final.count("## Currently parked") == 1
    assert final.count("None yet.") == 1
    reply = ai_client.get("/api/chat/conversations/current").json()["messages"][-1]
    assert reply["context_headings"].count("Journal") == 1


def test_the_rest_of_the_journal_shares_what_the_section_leaves(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    entries = "".join(f"- **Job {n}**\n" for n in range(600))
    returned = "- parked the car\n" * 2_000
    write(settings, f"## Currently parked\n{entries}## Returned\n{returned}")

    section, rest = journal_sent(
        ask(ai_client, fake_claude, "where did I park the car?")
    )

    assert section == f"## Currently parked\n{entries}".rstrip()
    assert "parked the car" in rest
    assert len(section) + len(rest) <= 12_000


def test_other_questions_find_the_journal_by_its_words(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    write(settings, JOURNAL)
    assert "ZQ typed by hand" in section_sent(
        ask(ai_client, fake_claude, "what was typed by hand?")
    )
    assert 'kind="journal"' not in ask(ai_client, fake_claude, "quartz violin")


def test_a_journal_without_the_section_is_searched_as_usual(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    write(settings, "# Journal\nI parked the car.\n")
    final = ask(ai_client, fake_claude, "where is it parked?")
    assert section_sent(final) == "# Journal\nI parked the car."


def test_a_damaged_journal_is_named_and_not_sent(
    ai_client: TestClient, fake_claude: FakeClaudeClient, settings: Settings
) -> None:
    write(settings, b"## Currently parked\n- **ZQ**\0\n")
    final = ask(ai_client, fake_claude, "what have I parked?")
    assert "ZQ" not in final
    (reply,) = ai_client.get("/api/chat/conversations/current").json()["messages"][1:]
    assert reply["skipped_files"] == ["journal.md"]
