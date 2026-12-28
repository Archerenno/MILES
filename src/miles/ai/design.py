"""Design a new system from a goal (ML-42): questions, drafts and saving.

:func:`ask_questions` and :func:`write_draft` each make one Claude call.
:func:`save_design` writes an approved draft to a new file, and is the only
thing here that writes. Claude gets no file access.

Nothing is stored between calls: the caller holds the goal, the answers and the
draft. All of it is the owner's private words: never log it or put it in an
error.
"""

import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import tzinfo
from pathlib import Path

from sqlalchemy import Engine

from miles.ai.budget import Limits, budget_status, limits_for
from miles.ai.context import (
    DESIGN_PROMPT,
    KIND_SYSTEM_FILE,
    QUESTIONS_PROMPT,
    DataSection,
    build_prompt,
    clean_label,
    document_sections,
    outline_section,
)
from miles.ai.documents import (
    DOCUMENT_NAME,
    MAX_DOCUMENT_BYTES,
    DocumentPart,
    load_system_document,
    split_document,
)
from miles.ai.files import DESIGNED_FOLDER, Source, load_owner_files
from miles.ai.selection import parts_to_send
from miles.ai.service import DESIGN_DRAFT, AIRequest, AIResult, AIService
from miles.config import Settings, find_repo_root
from miles.db import base
from miles.privatefiles import check_private_dir, create_bytes_atomic

MAX_GOAL_CHARS = 4_000
"""Longest goal, and longest requested change."""

MAX_QUESTIONS = 4
MAX_SUGGESTIONS = 4
MAX_QUESTION_CHARS = 500
"""Longest question or suggested answer."""

MAX_ANSWER_CHARS = 1_000
MAX_DRAFT_CHARS = 60_000

_MAX_NAME_CHARS = 60
_MAX_NAME_TRIES = 100
_CURRENT_DRAFT = "current_draft"

CODE_CUT_OFF = "design_cut_off"
CODE_REFUSED = "design_refused"
CODE_BAD_REPLY = "design_bad_reply"
CODE_NOT_SAVED = "design_not_saved"


class DesignFailed(Exception):
    """Nothing usable came back, or nothing was saved. ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Question:
    question: str
    suggestions: tuple[str, ...]


@dataclass(frozen=True)
class Draft:
    text: str = field(repr=False)
    downgraded: bool
    """Whether Haiku wrote it because the budget is past the cap."""


def ask_questions(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    goal: str,
    *,
    zone: tzinfo | None = None,
) -> list[Question]:
    """What MILES needs to know before drafting; empty if nothing.

    Raises :class:`DesignFailed`, and what ``AIService.call`` raises.
    """
    result = _call(
        settings,
        engine,
        ai,
        instructions=QUESTIONS_PROMPT,
        message=_message(goal, (), None),
        matching=goal,
        draft=None,
        zone=zone,
    )
    return _parse_questions(result.text)


def write_draft(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    goal: str,
    answers: Sequence[tuple[str, str]],
    *,
    draft: str | None = None,
    change: str | None = None,
    zone: tzinfo | None = None,
) -> Draft:
    """A complete draft, or a revision of ``draft`` with ``change`` made.

    Raises :class:`DesignFailed`, so half a system is never returned, and what
    ``AIService.call`` raises.
    """
    if (draft is None) != (change is None):
        raise ValueError("a revision needs both the draft and the change")
    matching = "\n".join([goal, *(answer for _, answer in answers), change or ""])
    result = _call(
        settings,
        engine,
        ai,
        instructions=DESIGN_PROMPT,
        message=_message(goal, answers, change),
        matching=matching,
        draft=draft,
        zone=zone,
    )
    text = result.text.strip()
    if not text:
        raise DesignFailed(CODE_BAD_REPLY)
    return Draft(text=text, downgraded=result.downgraded)


def _message(goal: str, answers: Sequence[tuple[str, str]], change: str | None) -> str:
    paragraphs = [f"Design a system for this goal:\n{goal}"]
    if answers:
        lines = [f"- {question} {answer}" for question, answer in answers]
        paragraphs.append("\n".join(["My answers:", *lines]))
    if change is not None:
        paragraphs.append(f"Change the current draft like this:\n{change}")
    return "\n\n".join(paragraphs)


def _call(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    *,
    instructions: str,
    message: str,
    matching: str,
    draft: str | None,
    zone: tzinfo | None,
) -> AIResult:
    """One call, with the parts of the system documents that ``matching`` needs."""
    drafting = instructions == DESIGN_PROMPT
    limits = limits_for(budget_status(settings, engine, zone=zone).state)
    document = load_system_document(settings)
    paths = [part.heading_path for part in document.parts]
    sections, left_out = document_sections(
        parts_to_send(matching, None, document.parts, limits.document_chars),
        paths,
        outline_chars=limits.outline_chars,
    )
    others, others_left_out, others_total = _other_systems(settings, matching, limits)
    sections = [*sections, *others]
    if draft is not None:
        sections.append(DataSection(_CURRENT_DRAFT, "The current draft", draft))
    prompt = build_prompt(
        message=message,
        # Looked up on the module at each call, so tests can patch the clock.
        now=base.utc_now().astimezone(zone),
        document_state=document.state,
        sections=sections,
        history=(),
        max_history_turns=0,
        max_history_chars=0,
        headings_left_out=left_out,
        headings_total=len(paths),
        other_headings_left_out=others_left_out,
        other_headings_total=others_total,
        instructions=instructions,
    )
    result = ai.call(
        AIRequest(
            request_type=DESIGN_DRAFT if drafting else "design_questions",
            origin="owner",
            essential=True,
            quality="high" if drafting else "standard",
            system=prompt.system,
            messages=prompt.messages,
            max_output_tokens=(
                limits.design_output_tokens if drafting else limits.max_output_tokens
            ),
        )
    )
    if result.outcome != "ok":
        raise DesignFailed(
            CODE_CUT_OFF if result.outcome == "truncated" else CODE_REFUSED
        )
    return result


def _other_systems(
    settings: Settings, matching: str, limits: Limits
) -> tuple[list[DataSection], int, int]:
    """The headings of the other system documents and the parts the goal needs; then
    how many headings that list leaves out, and how many there are.

    The ARRO work document is left out, as are lists, notes, goals and tickets.
    """
    parts: list[DocumentPart] = []
    for file in load_owner_files(settings):
        if file.source is not Source.SYSTEM or file.work:
            continue
        for part in split_document("\n".join(file.lines)):
            path = part.heading_path
            if path == (DOCUMENT_NAME,):
                path = (file.title,)
            elif path[0] != file.title:
                path = (file.title, *path)
            parts.append(DocumentPart(path, part.text))
    if not parts:
        return [], 0, 0
    outline, left_out = outline_section(
        "other_outline",
        "Headings in the other system documents",
        [part.heading_path for part in parts],
        max_chars=limits.outline_chars,
    )
    chosen = parts_to_send(matching, None, parts, limits.design_example_chars)
    sections = [
        outline,
        *(
            DataSection(
                KIND_SYSTEM_FILE, clean_label(part.heading) or "Untitled", part.text
            )
            for part in chosen
        ),
    ]
    return sections, left_out, len(parts)


def _parse_questions(reply: str) -> list[Question]:
    # A model may wrap JSON in a fence or a sentence whatever it is told.
    start, end = reply.find("["), reply.rfind("]")
    try:
        if start < 0 or end < start:
            raise ValueError
        items = json.loads(reply[start : end + 1])
        questions = [_question(item) for item in items[:MAX_QUESTIONS]]
    except ValueError, TypeError, KeyError, RecursionError:
        raise DesignFailed(CODE_BAD_REPLY) from None
    return questions


def _question(item: object) -> Question:
    if not isinstance(item, dict):
        raise TypeError
    suggestions = item.get("suggestions", [])
    if not isinstance(suggestions, list):
        raise TypeError
    return Question(
        _line(item["question"]),
        tuple(_line(suggestion) for suggestion in suggestions[:MAX_SUGGESTIONS]),
    )


def _line(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    # Half of a surrogate pair can't be sent to the page.
    value = value.strip().encode("utf-8", errors="replace").decode("utf-8")
    return value[:MAX_QUESTION_CHARS]


def save_design(settings: Settings, text: str) -> str:
    """Write ``text``, exactly, to a new file for a designed system.

    Returns the file's name. No existing file is changed: a taken name gets a
    number, unless that file already holds the same text, as after a repeated
    approval. Raises :class:`DesignFailed` if nothing could be written safely.
    """
    data = text.encode("utf-8")
    if not text.strip() or len(data) > MAX_DOCUMENT_BYTES:
        raise DesignFailed(CODE_NOT_SAVED)
    try:
        folder = _designed_folder(settings)
        stem = _file_stem(text)
        for number in range(1, _MAX_NAME_TRIES + 1):
            name = f"{stem}.md" if number == 1 else f"{stem}-{number}.md"
            path = folder / name
            try:
                create_bytes_atomic(path, data)
            except FileExistsError:
                if (
                    not path.is_symlink()
                    and path.is_file()
                    and path.read_bytes() == data
                ):
                    return name
                continue
            return name
    except OSError, RuntimeError:
        # Not chained: the error names the path.
        raise DesignFailed(CODE_NOT_SAVED) from None
    raise DesignFailed(CODE_NOT_SAVED)


def _designed_folder(settings: Settings) -> Path:
    """The folder for designed systems, made if needed.

    No part of it below the private folder may be a link, which could lead a
    write outside the places the chat reads, or into the repository.
    """
    repo_root = find_repo_root()
    path = settings.private_dir.resolve()
    if check_private_dir(path, repo_root) is not None:
        raise DesignFailed(CODE_NOT_SAVED)
    path.mkdir(parents=True, exist_ok=True)
    for part in DESIGNED_FOLDER.split("/"):
        path = path / part
        path.mkdir(exist_ok=True)
        if os.path.normcase(path.resolve()) != os.path.normcase(path):
            raise DesignFailed(CODE_NOT_SAVED)
    if check_private_dir(path, repo_root) is not None:
        raise DesignFailed(CODE_NOT_SAVED)
    return path


def _file_stem(text: str) -> str:
    """A file name from the draft's first heading: ``a-to-z`` and digits only."""
    heading = re.search(r"^#[ \t]+(.+)$", text, re.MULTILINE)
    words = re.findall(r"[a-z0-9]+", heading[1].lower() if heading else "")
    stem = "-".join(words)[:_MAX_NAME_CHARS].strip("-") or "system"
    # Windows reads these names as devices, whatever their ending.
    if re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", stem):
        stem = f"{stem}-system"
    return stem
