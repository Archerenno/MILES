"""The stored conversation: say something to MILES, retry it, read the messages a
page at a time, clear the chat, and delete a conversation.

:func:`send_message` is the one operation every input uses. It stores the owner's
message, makes at most one Claude call with no session open, and stores the reply
or a failure code. Each step opens its own short session. Message text is the
owner's private words: never log it or put it in an error.

One message never pays for two calls. A message is claimed (made ``pending``)
under one process-wide lock, which is never held during a call, and the messages
being answered are remembered so that the sweep leaves them alone.
"""

import contextlib
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import tzinfo
from types import MappingProxyType
from typing import NamedTuple

from sqlalchemy import Engine, delete, func, update
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select

from miles.ai.budget import BudgetStatus, budget_status, limits_for
from miles.ai.client import Category, Turn
from miles.ai.context import (
    KIND_OLDER_MESSAGE,
    KIND_OUTLINE,
    KIND_OWNER_FILE,
    KIND_OWNER_LIST,
    KIND_SYSTEM_DOCUMENT,
    KIND_SYSTEM_FILE,
    KIND_WORK_TICKETS,
    DataSection,
    build_prompt,
    check_section,
    document_sections,
    newest_turns,
    older_message_section,
)
from miles.ai.documents import load_system_document
from miles.ai.files import load_owner_files
from miles.ai.recall import OlderMessage, select_messages
from miles.ai.search import find_matches
from miles.ai.selection import parts_to_send, select_parts
from miles.ai.service import (
    AIRequest,
    AIResult,
    AIService,
    AIUnavailable,
    BudgetRefused,
    NoApiKey,
)
from miles.config import Settings
from miles.db import base
from miles.db.conversation import Conversation, Message

PAGE_SIZE = 50
"""Messages in a page. A starting value."""

MAX_MESSAGE_CHARS = 4_000
"""Longest message the owner can send. A starting value."""

MAX_EXTRA_SECTION_CHARS = 8_000
"""Most characters of label and text in a caller's extra sections together."""

MAX_EXTRA_SECTIONS = 20
"""Most extra sections, because each one's tags add about 130 characters."""

MAX_CLIENT_TOKEN_CHARS = 200

_OWN_KINDS = frozenset(
    {
        KIND_OUTLINE,
        KIND_SYSTEM_DOCUMENT,
        KIND_SYSTEM_FILE,
        KIND_OWNER_FILE,
        KIND_OWNER_LIST,
        KIND_WORK_TICKETS,
        KIND_OLDER_MESSAGE,
    }
)
"""Section kinds that only this service may send."""

CODE_NO_API_KEY = "no_api_key"
CODE_BUDGET_HARD_STOP = "budget_hard_stop"
CODE_REPLY_IN_PROGRESS = "reply_in_progress"
CODE_INTERRUPTED = "interrupted"
CODE_INTERNAL_ERROR = "internal_error"
AI_FAILURE_CODES: Mapping[Category, str] = MappingProxyType(
    {
        "auth": "ai_auth_failed",
        "rate_limited": "ai_rate_limited",
        "unreachable": "ai_unreachable",
        "rejected": "ai_rejected",
    }
)
"""The code for each ``AIUnavailable`` category."""

FAILURE_CODES = frozenset(
    {
        CODE_NO_API_KEY,
        CODE_BUDGET_HARD_STOP,
        CODE_INTERRUPTED,
        CODE_INTERNAL_ERROR,
        *AI_FAILURE_CODES.values(),
    }
)
"""Every value that may be stored in ``message.failure_code``."""


class SendRefused(Exception):
    """This request made no call. ``code`` says why.

    With ``reply_in_progress`` the message may already be stored: a retry can
    overtake the send whose call just failed. Read the conversation again.
    """

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InvalidMessage(ValueError):
    """The text is ``empty`` or ``too_long`` (``reason``). Never holds the text."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"the message is not valid: {reason}")
        self.reason = reason


class MessageNotFound(LookupError):
    """No owner message has this id. Holds the id only."""

    def __init__(self, message_id: int) -> None:
        super().__init__(f"no owner message with id {message_id}")
        self.message_id = message_id


@dataclass(frozen=True)
class SendResult:
    """What is stored for an owner message, once it is answered or failed."""

    owner_message: Message = field(repr=False)

    reply: Message | None = field(repr=False)
    """Set when the owner message is ``answered``."""

    failure_code: str | None
    """Set when the owner message is ``failed``."""

    budget: BudgetStatus
    """Read after the call, so it includes the call's cost."""


@dataclass(frozen=True, eq=False)
class _Claim:
    """One attempt to answer an owner message that this process made ``pending``.

    Compared by identity: a retry can claim a message again before the attempt
    that just failed has let go of it, and each must release only its own claim.
    """

    message_id: int
    conversation_id: int
    text: str = field(repr=False)


_CLAIM_LOCK = threading.Lock()
"""Held for each short claim transaction and the sweep, never during a call."""

_in_flight: set[_Claim] = set()
"""The attempts under way. Read and changed only under the lock."""


class ConversationNotFound(LookupError):
    """No conversation has this id. Holds the id only."""

    def __init__(self, conversation_id: int) -> None:
        super().__init__(f"no conversation with id {conversation_id}")
        self.conversation_id = conversation_id


@dataclass(frozen=True)
class MessagePage:
    """One page of a conversation."""

    messages: list[Message]
    """Oldest first."""

    older_before: int | None
    """Pass as ``before`` to read the page before this one; ``None`` when there is
    none."""


def current_conversation_id(engine: Engine) -> int | None:
    """The highest conversation id, or ``None`` when there is no conversation."""
    with Session(engine) as session:
        return session.exec(select(func.max(Conversation.id))).one()


def read_messages(
    engine: Engine,
    conversation_id: int,
    *,
    before: int | None = None,
    limit: int = PAGE_SIZE,
) -> MessagePage:
    """The newest messages, or the newest with an id below ``before``.

    Every stored message is returned, whatever its role, status or outcome.
    Raises ``ValueError`` for a ``limit`` outside 1 to ``PAGE_SIZE`` or a
    ``before`` below 1, and :class:`ConversationNotFound` for an unknown id.
    """
    if not 1 <= limit <= PAGE_SIZE:
        raise ValueError(f"limit must be 1 to {PAGE_SIZE}, not {limit}")
    if before is not None and before < 1:
        raise ValueError(f"before must be at least 1, not {before}")

    # By id, never by time: ids are unique and only grow, so a message added
    # between two reads can't move any other message to a different page.
    query = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(col(Message.id).desc())
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(col(Message.id) < before)

    with Session(engine) as session:
        if session.get(Conversation, conversation_id) is None:
            raise ConversationNotFound(conversation_id)
        newest_first = list(session.exec(query))

    # The extra row only shows that an older page exists.
    messages = newest_first[:limit][::-1]
    has_older = len(newest_first) > limit
    return MessagePage(messages, messages[0].id if has_older else None)


def clear_conversation(engine: Engine) -> None:
    """Start a new, empty conversation. The old one and its messages stay stored.

    Does nothing when there is no conversation or the current one is empty. Raises
    :class:`SendRefused` while one of its messages is being answered.
    """
    # Under the lock, no message can be claimed between the checks and the insert.
    with _CLAIM_LOCK, Session(engine) as session:
        current = session.exec(select(func.max(Conversation.id))).one()
        if current is None:
            return
        _refuse_if_pending(session, current)
        stored = select(Message.id).where(Message.conversation_id == current)
        if session.exec(stored).first() is None:
            return
        session.add(Conversation())
        session.commit()


def delete_conversation(engine: Engine, conversation_id: int) -> None:
    """Delete the conversation and all its messages.

    Raises :class:`ConversationNotFound` for an unknown id, and
    :class:`SendRefused` while one of its messages is being answered, so that a
    paid reply isn't thrown away.
    """
    # Under the lock, no message can be claimed between the check and the delete.
    with _CLAIM_LOCK, Session(engine) as session:
        _refuse_if_pending(session, conversation_id)
        # ON DELETE CASCADE removes the messages.
        result = session.exec(
            delete(Conversation).where(col(Conversation.id) == conversation_id)
        )
        if result.rowcount == 0:
            raise ConversationNotFound(conversation_id)
        session.commit()


def send_message(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    text: str,
    *,
    client_token: str,
    extra_sections: Sequence[DataSection] = (),
    zone: tzinfo | None = None,
) -> SendResult:
    """Store what the owner said in the current conversation and answer it.

    ``client_token`` identifies the send: a repeated one returns what is stored
    and makes no call. ``extra_sections`` is outside text for this message, such
    as calendar events, and is sent as data.

    Raises, with nothing stored, ``ValueError`` for a caller's mistake,
    :class:`SendRefused` and :class:`InvalidMessage`. Once the message is stored, a
    failed call is a result with a ``failure_code``, not an exception. An unexpected
    error marks the message failed and is raised unchanged. Raises
    :class:`MessageNotFound` if the conversation was deleted during the call.
    """
    extras = _checked_extras(extra_sections)
    if not (
        isinstance(client_token, str)
        and 1 <= len(client_token) <= MAX_CLIENT_TOKEN_CHARS
    ):
        raise ValueError(
            f"client_token must be a string of 1 to {MAX_CLIENT_TOKEN_CHARS} characters"
        )
    _refuse_if_unavailable(settings, engine, ai, zone)
    if not text.strip():
        raise InvalidMessage("empty")
    if len(text) > MAX_MESSAGE_CHARS:
        raise InvalidMessage("too_long")

    claim = _claim_new(engine, text, client_token)
    if isinstance(claim, _Claim):
        _answer(settings, engine, ai, claim, extras, zone)
        return _stored_result(settings, engine, claim.message_id, zone)
    return _stored_result(settings, engine, claim, zone)


def retry_message(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    message_id: int,
    *,
    extra_sections: Sequence[DataSection] = (),
    zone: tzinfo | None = None,
) -> SendResult:
    """Answer a failed owner message again, from its stored text.

    An answered one returns what is stored, with no call. Raises as
    :func:`send_message` does, and :class:`MessageNotFound` for an unknown id or
    the id of a MILES message.
    """
    extras = _checked_extras(extra_sections)
    _refuse_if_unavailable(settings, engine, ai, zone)
    claim = _claim_failed(engine, message_id)
    if claim is not None:
        _answer(settings, engine, ai, claim, extras, zone)
    return _stored_result(settings, engine, message_id, zone)


def sweep_pending_messages(engine: Engine) -> int:
    """Mark messages whose reply was cut off as failed, and return how many.

    Run once at startup. Messages that this process is answering are left alone.
    """
    with _CLAIM_LOCK, Session(engine) as session:
        answering = [claim.message_id for claim in _in_flight]
        result = session.exec(
            update(Message)
            .where(
                col(Message.role) == "owner",
                col(Message.reply_status) == "pending",
                col(Message.id).not_in(answering),
            )
            .values(_failed(CODE_INTERRUPTED))
        )
        session.commit()
        return result.rowcount


def _checked_extras(sections: Sequence[DataSection]) -> tuple[DataSection, ...]:
    """Raise ``ValueError``, quoting nothing, for sections a caller may not add."""
    sections = tuple(sections)
    if len(sections) > MAX_EXTRA_SECTIONS:
        raise ValueError(f"at most {MAX_EXTRA_SECTIONS} extra sections are allowed")
    for section in sections:
        check_section(section)
        if section.kind in _OWN_KINDS:
            raise ValueError("an extra section can't use the chat's own kinds")
    if sum(len(s.label) + len(s.text) for s in sections) > MAX_EXTRA_SECTION_CHARS:
        raise ValueError(
            f"extra sections may hold {MAX_EXTRA_SECTION_CHARS} characters in total"
        )
    return sections


def _refuse_if_unavailable(
    settings: Settings, engine: Engine, ai: AIService, zone: tzinfo | None
) -> None:
    if not ai.has_client:
        raise SendRefused(CODE_NO_API_KEY)
    if budget_status(settings, engine, zone=zone).state == "stopped":
        raise SendRefused(CODE_BUDGET_HARD_STOP)


def _claim_new(engine: Engine, text: str, client_token: str) -> _Claim | int:
    """Store the message as ``pending``, or return the id stored for its token."""
    with _CLAIM_LOCK:
        with Session(engine) as session:
            conversation_id = session.exec(select(func.max(Conversation.id))).one()
            if conversation_id is not None:
                _refuse_if_pending(session, conversation_id)
            seen = session.exec(
                select(Message.id).where(Message.client_token == client_token)
            ).first()
            if seen is not None:
                return seen
            if conversation_id is None:
                conversation = Conversation()
                session.add(conversation)
                session.flush()
                conversation_id = conversation.id
            assert conversation_id is not None
            message = Message(
                conversation_id=conversation_id,
                role="owner",
                text=text,
                client_token=client_token,
                reply_status="pending",
            )
            session.add(message)
            session.flush()
            assert message.id is not None
            claim = _Claim(message.id, conversation_id, text)
            session.commit()
        _in_flight.add(claim)
    return claim


def _claim_failed(engine: Engine, message_id: int) -> _Claim | None:
    """Make a failed message ``pending`` again, or ``None`` if it is answered."""
    with _CLAIM_LOCK:
        with Session(engine) as session:
            message = session.get(Message, message_id)
            if message is None or message.role != "owner":
                raise MessageNotFound(message_id)
            claim = _Claim(message_id, message.conversation_id, message.text)
            _refuse_if_pending(session, claim.conversation_id)
            # The code is cleared in the same statement: the table refuses one on
            # a message that hasn't failed.
            if not _change_status(
                session,
                message_id,
                "failed",
                {"reply_status": "pending", "failure_code": None},
            ):
                return None
            session.commit()
        _in_flight.add(claim)
    return claim


def _refuse_if_pending(session: Session, conversation_id: int) -> None:
    pending = select(Message.id).where(
        Message.conversation_id == conversation_id, Message.reply_status == "pending"
    )
    if session.exec(pending).first() is not None:
        raise SendRefused(CODE_REPLY_IN_PROGRESS)


def _answer(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    claim: _Claim,
    extras: tuple[DataSection, ...],
    zone: tzinfo | None,
) -> None:
    """Make the call and store its reply or failure code, then release the claim.

    Whatever goes wrong, the message doesn't stay ``pending``: that would block
    every later send. Only a crash leaves it so, for the sweep.
    """
    try:
        _call_and_store(settings, engine, ai, claim, extras, zone)
    except Exception:
        # If this write fails too, the first error is still the one to raise.
        with contextlib.suppress(Exception):
            _mark_failed(engine, claim.message_id, CODE_INTERNAL_ERROR)
        raise
    finally:
        with _CLAIM_LOCK:
            _in_flight.discard(claim)


def _call_and_store(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    claim: _Claim,
    extras: tuple[DataSection, ...],
    zone: tzinfo | None,
) -> None:
    document = load_system_document(settings)
    limits = limits_for(budget_status(settings, engine, zone=zone).state)
    exchanges = _newest_exchanges(
        engine, claim.conversation_id, limits.history_messages // 2
    )
    choose = parts_to_send if limits.whole_document else select_parts
    chosen = choose(
        claim.text,
        exchanges[-1].question if exchanges else None,
        document.parts,
        limits.document_chars,
    )
    sections, headings_left_out = document_sections(
        chosen,
        [part.heading_path for part in document.parts],
        outline_chars=limits.outline_chars,
    )
    # An exchange with a blank reply is left out whole, so two owner turns never
    # sit next to each other.
    turns = [
        (row_id, Turn(role, said))
        for exchange in exchanges
        if exchange.reply.strip()
        for row_id, role, said in (
            (exchange.question_id, "user", exchange.question),
            (exchange.reply_id, "assistant", exchange.reply),
        )
    ]
    history = [turn for _, turn in turns]
    # What the history limits drop is searched like any other older message.
    kept = newest_turns(history, limits.history_messages, limits.history_chars)
    recent_ids = {row_id for row_id, _ in turns[len(turns) - len(kept) :]}
    recalled = select_messages(
        claim.text,
        _earlier_messages(engine, claim.message_id, recent_ids),
        limits.recall_chars,
    )
    sent_on = [older.created_at.astimezone(zone).date() for older in recalled]
    older_sections = [
        older_message_section(older.role, older.text, day)
        for older, day in zip(recalled, sent_on, strict=True)
    ]
    # Looked up on the module at each call, so tests can patch the clock.
    now = base.utc_now().astimezone(zone)
    skipped: list[str] = []
    matches = find_matches(
        claim.text, load_owner_files(settings, skipped), limits.file_chars, now
    )
    prompt = build_prompt(
        message=claim.text,
        now=now,
        document_state=document.state,
        sections=(
            *sections,
            *(match.section for match in matches),
            *older_sections,
            *extras,
        ),
        history=history,
        max_history_turns=limits.history_messages,
        max_history_chars=limits.history_chars,
        headings_left_out=headings_left_out,
        headings_total=len(document.parts),
    )
    request = AIRequest(
        request_type="chat",
        origin="owner",
        essential=True,
        quality="standard",
        system=prompt.system,
        messages=prompt.messages,
        max_output_tokens=limits.max_output_tokens,
    )
    try:
        result = ai.call(request)
    except AIUnavailable as error:
        code = AI_FAILURE_CODES[error.category]
    except BudgetRefused as error:
        if error.reason != "hard_stop":
            raise
        code = CODE_BUDGET_HARD_STOP
    except NoApiKey:
        code = CODE_NO_API_KEY
    else:
        headings = [s.label for s in sections if s.kind == KIND_SYSTEM_DOCUMENT]
        # Two files can share a title; show it once.
        titles = dict.fromkeys(match.title for match in matches)
        dates = sorted({day.isoformat() for day in sent_on})
        _store_reply(
            engine, claim.message_id, result, [*headings, *titles], dates, skipped
        )
        return
    _mark_failed(engine, claim.message_id, code)


class _Exchange(NamedTuple):
    question_id: int
    question: str
    reply_id: int
    reply: str


def _earlier_messages(
    engine: Engine, message_id: int, leave_out: set[int]
) -> list[OlderMessage]:
    """Every stored message before this one, from any conversation.

    Cleared conversations are included. A deleted message has no row left.
    """
    query = select(Message.id, Message.role, Message.text, Message.created_at).where(
        col(Message.id) < message_id
    )
    with Session(engine) as session:
        return [
            OlderMessage(*row) for row in session.exec(query) if row[0] not in leave_out
        ]


def _newest_exchanges(
    engine: Engine, conversation_id: int, count: int
) -> list[_Exchange]:
    """The newest answered questions with their replies, oldest first.

    Built from the replies, so failed and pending messages can't appear.
    """
    question = aliased(Message)
    query = (
        select(question.id, question.text, Message.id, Message.text)
        .join(question, col(Message.reply_to_id) == question.id)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "miles",
            question.conversation_id == conversation_id,
            question.role == "owner",
            question.reply_status == "answered",
        )
        .order_by(col(Message.id).desc())
        .limit(count)
    )
    with Session(engine) as session:
        return [_Exchange(*row) for row in session.exec(query)][::-1]


def _change_status(
    session: Session, message_id: int, expected: str, values: Mapping[str, str | None]
) -> bool:
    """Change an owner message only if its status is still ``expected``."""
    result = session.exec(
        update(Message)
        .where(
            col(Message.id) == message_id,
            col(Message.role) == "owner",
            col(Message.reply_status) == expected,
        )
        .values(dict(values))
    )
    return result.rowcount == 1


def _failed(code: str) -> dict[str, str | None]:
    """The columns of a failed message: the only place a failure code is written."""
    if code not in FAILURE_CODES:
        raise ValueError("not a failure code that may be stored")
    return {"reply_status": "failed", "failure_code": code}


def _mark_failed(engine: Engine, message_id: int, code: str) -> None:
    """Does nothing if the message was deleted or is no longer ``pending``."""
    values = _failed(code)
    with Session(engine) as session:
        _change_status(session, message_id, "pending", values)
        session.commit()


def _store_reply(
    engine: Engine,
    message_id: int,
    result: AIResult,
    headings: list[str],
    recalled_dates: list[str],
    skipped: list[str],
) -> None:
    """Store the reply and mark its question answered, both or neither.

    Stores nothing if the question was deleted or is no longer ``pending``.
    """
    with Session(engine) as session:
        if not _change_status(
            session, message_id, "pending", {"reply_status": "answered"}
        ):
            return
        # Read from the question, so both are always in the same conversation.
        conversation_id = session.exec(
            select(Message.conversation_id).where(Message.id == message_id)
        ).one()
        session.add(
            Message(
                conversation_id=conversation_id,
                role="miles",
                text=result.text,
                reply_to_id=message_id,
                advisory=True,
                outcome=result.outcome,
                context_headings=headings,
                recalled_dates=recalled_dates,
                skipped_files=skipped,
            )
        )
        session.commit()


def _stored_result(
    settings: Settings, engine: Engine, message_id: int, zone: tzinfo | None
) -> SendResult:
    """What is stored for an owner message now.

    Raises :class:`MessageNotFound` if it was deleted, and :class:`SendRefused` if
    another attempt to answer it has already started.
    """
    with Session(engine) as session:
        message = session.get(Message, message_id)
        if message is None:
            raise MessageNotFound(message_id)
        if message.reply_status == "pending":
            raise SendRefused(CODE_REPLY_IN_PROGRESS)
        reply = None
        if message.reply_status == "answered":
            reply = session.exec(
                select(Message).where(Message.reply_to_id == message_id)
            ).one_or_none()
            if reply is None:  # Deleted since the message was read.
                raise MessageNotFound(message_id)
    return SendResult(
        owner_message=message,
        reply=reply,
        failure_code=message.failure_code,
        budget=budget_status(settings, engine, zone=zone),
    )
