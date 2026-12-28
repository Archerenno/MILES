"""A commit that fails leaves nothing behind, for every caller that commits.

Synthetic data only. Each test makes one chosen commit fail by having another
connection read at that moment, then checks that the database is as it was just
before that commit, that no lock is held and that a new write goes through.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from conftest import head_revision, write_revision
from fake_calendar import FakeCalendarProvider
from fake_claude import FakeClaudeClient
from miles.activity.recorder import record
from miles.ai.ask import answer_question, pending_questions, raise_question
from miles.ai.client import AIUnavailable
from miles.ai.conversation import (
    delete_conversation,
    retry_message,
    send_message,
    sweep_pending_messages,
)
from miles.ai.service import AIService, build_ai_service, sweep_started_calls
from miles.calendar.model import Window
from miles.calendar.store import pull_source, record_failure
from miles.config import Settings
from miles.db import base, create_db_engine, migrate
from miles.db import engine as engine_module

WAIT_MS = 50


def _wait_briefly(dbapi_connection: Any, *_: Any) -> None:
    dbapi_connection.execute(f"PRAGMA busy_timeout = {WAIT_MS}")


def _dump(path: Path) -> list[str]:
    """Everything committed, read over a connection of its own."""
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def _start_reading(path: Path) -> sqlite3.Connection:
    """Another connection in the middle of a read, so no commit can go through."""
    reader = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM activity_entry").fetchall()
    return reader


class Failure:
    before: list[str] | None = None
    """The database just before the commit that failed."""


@contextmanager
def failing_commit(engine: Engine, path: Path, nth: int = 1) -> Iterator[Failure]:
    """From the ``nth`` commit on ``engine`` inside the block, no commit succeeds."""
    failure = Failure()
    readers: list[sqlite3.Connection] = []
    commits = 0

    def on_commit(connection: Any) -> None:
        nonlocal commits
        commits += 1
        if commits == nth:
            failure.before = _dump(path)
            readers.append(_start_reading(path))

    event.listen(engine, "checkout", _wait_briefly)
    event.listen(engine, "commit", on_commit)
    try:
        yield failure
    finally:
        event.remove(engine, "commit", on_commit)
        event.remove(engine, "checkout", _wait_briefly)
        for reader in readers:
            reader.close()


def _assert_unlocked(path: Path) -> None:
    other = sqlite3.connect(path, timeout=0, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.execute("ROLLBACK")
    finally:
        other.close()


def assert_nothing_left(engine: Engine, path: Path, failure: Failure) -> None:
    assert failure.before is not None, "the chosen commit was never reached"
    _assert_unlocked(path)
    assert _dump(path) == failure.before
    # A new write succeeds, and takes nothing of the failed one with it.
    assert record(engine, "section_opened", item=("section", "afterwards"))
    added = [
        line
        for line in _dump(path)
        if line not in failure.before and "sqlite_sequence" not in line
    ]
    assert [line for line in added if "afterwards" not in line] == []
    assert len(added) == 1


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate.migrate_to_head(settings)
    return engine


@pytest.fixture
def claude() -> FakeClaudeClient:
    return FakeClaudeClient()


@pytest.fixture
def ai(settings: Settings, db: Engine, claude: FakeClaudeClient) -> AIService:
    return build_ai_service(settings, db, claude)


def _run(engine: Engine, statement: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(statement))


def _failed_message(settings: Settings, db: Engine, ai: AIService) -> int:
    ai._client.queue(AIUnavailable("unreachable", "Synthetic", False))
    sent = send_message(settings, db, ai, "a made-up message", client_token="t1")
    assert sent.failure_code is not None
    return sent.owner_message.id


@pytest.mark.parametrize("nth", [1, 2, 3, 4])
def test_sending_a_message(
    settings: Settings, db: Engine, ai: AIService, nth: int
) -> None:
    # The commits: the claim, the call's start, the call's end, the reply.
    with failing_commit(db, settings.db_path, nth) as failure:
        with pytest.raises(OperationalError):
            send_message(settings, db, ai, "a made-up message", client_token="t1")
    assert_nothing_left(db, settings.db_path, failure)


def test_marking_a_message_failed(
    settings: Settings, db: Engine, ai: AIService, claude: FakeClaudeClient
) -> None:
    claude.queue(AIUnavailable("unreachable", "Synthetic", False))
    with failing_commit(db, settings.db_path, 4) as failure:
        with pytest.raises(OperationalError):
            send_message(settings, db, ai, "a made-up message", client_token="t1")
    assert_nothing_left(db, settings.db_path, failure)


def test_retrying_a_message(settings: Settings, db: Engine, ai: AIService) -> None:
    message_id = _failed_message(settings, db, ai)
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            retry_message(settings, db, ai, message_id)
    assert_nothing_left(db, settings.db_path, failure)


def test_deleting_a_conversation(settings: Settings, db: Engine, ai: AIService) -> None:
    sent = send_message(settings, db, ai, "a made-up message", client_token="t1")
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            delete_conversation(db, sent.owner_message.conversation_id)
    assert_nothing_left(db, settings.db_path, failure)


def test_the_pending_message_sweep(
    settings: Settings, db: Engine, ai: AIService
) -> None:
    _failed_message(settings, db, ai)
    _run(db, "UPDATE message SET reply_status = 'pending', failure_code = NULL")
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            sweep_pending_messages(db)
    assert_nothing_left(db, settings.db_path, failure)


def test_the_started_call_sweep(settings: Settings, db: Engine, ai: AIService) -> None:
    send_message(settings, db, ai, "a made-up message", client_token="t1")
    _run(db, "UPDATE ai_call SET outcome = 'started'")
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            sweep_started_calls(db)
    assert_nothing_left(db, settings.db_path, failure)


def test_raising_a_question(settings: Settings, db: Engine) -> None:
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            raise_question(db, source="synthetic", prompt="A made-up question?")
    assert_nothing_left(db, settings.db_path, failure)


def test_answering_a_question(settings: Settings, db: Engine) -> None:
    question = raise_question(db, source="synthetic", prompt="A made-up question?")
    # The first commit is the look for overdue questions.
    with failing_commit(db, settings.db_path, 2) as failure:
        with pytest.raises(OperationalError):
            answer_question(db, question.id, "a made-up answer")
    assert_nothing_left(db, settings.db_path, failure)


def test_timing_out_a_question(
    settings: Settings, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    raise_question(
        db,
        source="synthetic",
        prompt="A made-up question?",
        timeout=timedelta(hours=1),
        default="none",
    )
    later = base.utc_now() + timedelta(hours=2)
    monkeypatch.setattr(base, "utc_now", lambda: later)
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            pending_questions(db)
    assert_nothing_left(db, settings.db_path, failure)


def _window() -> Window:
    now = base.utc_now()
    return Window(now.date(), now.date() + timedelta(days=7))


def test_storing_a_calendar_pull(settings: Settings, db: Engine) -> None:
    provider = FakeCalendarProvider("google")
    with failing_commit(db, settings.db_path) as failure:
        result = pull_source(db, provider, _window(), None)
    assert result is not None
    assert result.outcome == "storage_failed"
    assert_nothing_left(db, settings.db_path, failure)


def test_recording_a_calendar_failure(settings: Settings, db: Engine) -> None:
    with failing_commit(db, settings.db_path) as failure:
        record_failure(db, "google", base.utc_now(), "storage_failed")
    assert_nothing_left(db, settings.db_path, failure)


def test_recording_an_entry(settings: Settings, db: Engine) -> None:
    with failing_commit(db, settings.db_path) as failure:
        assert record(db, "section_opened", item=("section", "synthetic")) is None
    assert_nothing_left(db, settings.db_path, failure)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/activity/section-opens", {"section": "synthetic"}),
        ("/api/activity/lapses", {"cause": "tired"}),
    ],
    ids=["section_open", "lapse"],
)
def test_a_route(
    client: TestClient,
    app: FastAPI,
    settings: Settings,
    path: str,
    body: dict[str, str],
) -> None:
    engine = app.state.engine
    # So the pool's next connection is a new one, with the short wait.
    engine.dispose()
    with failing_commit(engine, settings.db_path) as failure:
        with pytest.raises(OperationalError):
            client.post(path, json=body)
    assert_nothing_left(engine, settings.db_path, failure)


def test_a_plain_engine_transaction(settings: Settings, db: Engine) -> None:
    with failing_commit(db, settings.db_path) as failure:
        with pytest.raises(OperationalError, match="database is locked"):
            _run(
                db,
                "INSERT INTO conversation (created_at, updated_at) "
                "VALUES ('2030-01-01', '2030-01-01')",
            )
    assert_nothing_left(db, settings.db_path, failure)


def test_a_failed_rollback_closes_the_connection(
    settings: Settings, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    roll_back = engine_module._Connection.rollback

    def fail_once(self: sqlite3.Connection) -> None:
        calls.append(self)
        if len(calls) == 1:
            raise sqlite3.OperationalError("made-up rollback failure")
        roll_back(self)

    with failing_commit(db, settings.db_path) as failure:
        with Session(db) as session:
            session.execute(
                text(
                    "INSERT INTO conversation (created_at, updated_at) "
                    "VALUES ('2030-01-01', '2030-01-01')"
                )
            )
            driver = session.connection().connection.driver_connection
            with monkeypatch.context() as patch:
                patch.setattr(engine_module._Connection, "rollback", fail_once)
                with pytest.raises(OperationalError, match="database is locked"):
                    session.commit()
            with pytest.raises(sqlite3.ProgrammingError):
                driver.execute("SELECT 1")
    assert_nothing_left(db, settings.db_path, failure)


def test_an_interrupted_commit_is_rolled_back(
    settings: Settings, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Interrupted:
        def commit(self) -> None:
            raise KeyboardInterrupt

    connection = sqlite3.connect(settings.db_path, factory=engine_module._Connection)
    try:
        connection.execute(
            "INSERT INTO conversation (created_at, updated_at) "
            "VALUES ('2030-01-01', '2030-01-01')"
        )
        with monkeypatch.context() as patch:
            # Shadows the builtin, so the commit underneath is the one interrupted.
            patch.setattr(engine_module, "super", Interrupted, raising=False)
            with pytest.raises(KeyboardInterrupt):
                connection.commit()
        assert not connection.in_transaction
    finally:
        connection.close()
    _assert_unlocked(settings.db_path)


def test_a_failed_migration_commit_leaves_nothing(
    settings: Settings,
    migrations_copy: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    migrate.migrate_to_head(settings)
    write_revision(
        migrations_copy,
        "synthetic_revision",
        head_revision(settings),
        "op.create_table('synthetic', sa.Column('id', sa.Integer(), primary_key=True))",
    )
    before = _dump(settings.db_path)
    build = migrate.create_migration_engine

    def brief(settings: Settings):
        engine = build(settings)
        event.listen(engine, "connect", _wait_briefly)
        return engine

    monkeypatch.setattr(migrate, "create_migration_engine", brief)
    reader = _start_reading(settings.db_path)
    try:
        with pytest.raises(migrate.DatabaseSetupError, match="is locked, so close"):
            migrate.migrate_to_head(settings)
    finally:
        reader.close()
    _assert_unlocked(settings.db_path)
    assert _dump(settings.db_path) == before

    engine = create_db_engine(settings)
    try:
        assert record(engine, "section_opened", item=("section", "afterwards"))
    finally:
        engine.dispose()
