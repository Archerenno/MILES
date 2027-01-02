"""Draft a change to a system document with one Claude call.

:func:`draft_change` chooses sections of the editable documents by the request's
words, sends them with the request and nothing else, and checks the reply. It
writes nothing: the draft is only a value.

Claude is never sent a file name, so each section goes with a number and its
heading path. Text before a document's first heading is labelled with fixed words,
because the document's title can come from its file name.

It logs nothing, and no ``repr`` here holds document or request text.
"""

from dataclasses import dataclass, field
from datetime import tzinfo

from sqlalchemy import Engine

from miles.ai.budget import Limits, budget_status, limits_for
from miles.ai.context import (
    KIND_SYSTEM_DOCUMENT,
    SYSTEM_CHANGE_PROMPT,
    DataSection,
    build_prompt,
)
from miles.ai.documents import DocumentPart, DocumentState
from miles.ai.drafted_edit import (
    DraftedEdit,
    DraftFailure,
    SentSection,
    parse_drafted_edit,
)
from miles.ai.editable import sections
from miles.ai.editable_files import EditableDocument, load_editable_documents
from miles.ai.selection import parts_to_send, select_parts
from miles.ai.service import AIRequest, AIService
from miles.config import Settings
from miles.db import base

REQUEST_TYPE = "system_change"

_PREAMBLE_LABEL = "Text before the first heading"


@dataclass(frozen=True, slots=True)
class ChangeDraft:
    """A checked edit, and what it took to get it."""

    edit: DraftedEdit = field(repr=False)
    checked_headings: tuple[tuple[str, ...], ...] = field(repr=False)
    """The heading path of every section sent, in the order sent."""

    downgraded: bool
    """Whether the budget allowed only the cheaper model."""


@dataclass(frozen=True, slots=True)
class _Candidate:
    part: DocumentPart = field(repr=False)
    """What selection sees: the section's lines as they are, heading included."""

    label: str = field(repr=False)
    """The heading path as it may be sent."""

    sent: SentSection


def draft_change(
    settings: Settings,
    engine: Engine,
    ai: AIService,
    request: str,
    *,
    zone: tzinfo | None = None,
) -> ChangeDraft | DraftFailure:
    """Ask Claude, once at most, for the edit that ``request`` describes.

    ``request`` is the owner's words and must not be blank. No call is made when
    there is no document, or no section fits the budget. The errors of
    :meth:`~miles.ai.service.AIService.call` are raised unchanged.
    """
    pool = _pool(load_editable_documents(settings))
    if not pool:
        return DraftFailure.NO_DOCUMENTS
    limits = limits_for(budget_status(settings, engine, zone=zone).state)
    chosen = _choose(request, pool, limits)
    if not chosen:
        return DraftFailure.NO_SECTION

    numbered = dict(enumerate(chosen, start=1))
    prompt = build_prompt(
        message=request,
        # Looked up on the module at each call, so tests can patch the clock.
        now=base.utc_now().astimezone(zone),
        document_state=DocumentState.LOADED,
        sections=[
            DataSection(
                KIND_SYSTEM_DOCUMENT,
                f"{number}. {candidate.label}",
                candidate.part.text,
            )
            for number, candidate in numbered.items()
        ],
        history=(),
        max_history_turns=0,
        max_history_chars=0,
        instructions=SYSTEM_CHANGE_PROMPT,
    )
    result = ai.call(
        AIRequest(
            request_type=REQUEST_TYPE,
            origin="owner",
            essential=True,
            quality="high",
            system=prompt.system,
            messages=prompt.messages,
            max_output_tokens=limits.max_output_tokens,
        )
    )
    # A cut-off reply can parse, and would remove the lines it never got to.
    if result.outcome != "ok":
        return DraftFailure.UNUSABLE
    edit = parse_drafted_edit(
        result.text, {number: c.sent for number, c in numbered.items()}
    )
    if isinstance(edit, DraftFailure):
        return edit
    return ChangeDraft(
        edit=edit,
        checked_headings=tuple(c.sent.section.heading_path for c in chosen),
        downgraded=result.downgraded,
    )


def _pool(documents: list[EditableDocument]) -> list[_Candidate]:
    """Every section of every document, in order."""
    pool = []
    for found in documents:
        lines = found.document.lines
        # The same sections twice: only the title before the first heading differs.
        # Selection matches on the real one, and only the other is sent.
        for section, shown in zip(
            sections(found.document, found.title),
            sections(found.document, _PREAMBLE_LABEL),
            strict=True,
        ):
            text = "\n".join(
                line.text for line in lines[section.first_line - 1 : section.last_line]
            )
            pool.append(
                _Candidate(
                    DocumentPart(section.heading_path, text),
                    " > ".join(shown.heading_path),
                    SentSection(found.key, found.title, found.document, section),
                )
            )
    return pool


def _choose(request: str, pool: list[_Candidate], limits: Limits) -> list[_Candidate]:
    # Equal parts can repeat, so each is known by which object it is.
    by_part = {id(candidate.part): candidate for candidate in pool}
    choose = parts_to_send if limits.whole_document else select_parts
    parts = [candidate.part for candidate in pool]
    return [
        by_part[id(part)]
        for part in choose(request, None, parts, limits.document_chars)
    ]
