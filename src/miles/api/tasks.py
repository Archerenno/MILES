"""``/api/tasks`` and ``/api/lists``.

Titles, notes, tags and list names are personal. They travel only in JSON bodies,
and a URL carries only ids. Routes only call the service, build the answer and
commit once. A refusal is a ``TaskError``, answered by :mod:`miles.api.errors`.

The request models repeat the service's limits only so that the answer can name
the field.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from miles.api.activity import Day
from miles.api.deps import TasksDep
from miles.db.tasks import (
    BlockedReason,
    DeadlineType,
    OccurrenceOutcome,
    OverduePolicy,
    RecurUnit,
    TaskPlace,
    TaskStatus,
)
from miles.tasks import queries, service

MAX_ID = 2**63 - 1
"""The largest integer SQLite can store."""

router = APIRouter()


def _due_date(value: date) -> date:
    if not service.DUE_DATE_MIN <= value <= service.DUE_DATE_MAX:
        raise PydanticCustomError(
            "due_date_range", "A due date must be between 2000 and 2100."
        )
    return value


Id = Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]


def _text(maximum: int) -> StringConstraints:
    """Trimmed first, then 1 to ``maximum`` characters."""
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=maximum)


Title = Annotated[str, _text(service.TITLE_MAX)]
ListName = Annotated[str, _text(service.LIST_NAME_MAX)]
TagName = Annotated[str, _text(service.TAG_NAME_MAX)]
DueDate = Annotated[Day, AfterValidator(_due_date)]
RoughMinutes = Annotated[
    StrictInt,
    Field(ge=service.ROUGH_MINUTES_MIN, le=service.ROUGH_MINUTES_MAX),
]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class CreateTaskBody(_Body):
    title: Title
    notes: Annotated[str, Field(max_length=service.NOTES_MAX)] = ""
    due_date: DueDate | None = None
    deadline_type: DeadlineType | None = None
    rough_minutes: RoughMinutes | None = None
    tags: list[TagName] = []
    parent_id: Id | None = None
    """Send it to make a subtask. Without it, the task goes to the inbox."""

    @field_validator("deadline_type")
    @classmethod
    def _needs_a_date(
        cls, value: DeadlineType | None, info: ValidationInfo
    ) -> DeadlineType | None:
        # A due date that was refused isn't in ``data``, and has its own error.
        if value is not None and info.data.get("due_date", value) is None:
            raise PydanticCustomError(
                "deadline_without_date", "A deadline type needs a due date."
            )
        return value


class ToInbox(_Body):
    place: Literal["inbox"]


class ToList(_Body):
    place: Literal["list"]
    list_id: Id


class ToParent(_Body):
    place: Literal["subtask"]
    parent_id: Id


PLACES = ("inbox", "list", "subtask")


def _known_place(value: Any) -> Any:
    # Before the union, whose own message for a wrong place would be hidden.
    if isinstance(value, dict) and value.get("place") not in PLACES:
        raise PydanticCustomError(
            "unknown_place", "The place is inbox, list or subtask."
        )
    return value


Destination = Annotated[
    Annotated[ToInbox | ToList | ToParent, Field(discriminator="place")],
    BeforeValidator(_known_place),
]


class MoveTaskBody(_Body):
    to: Destination
    before_id: Id | None
    """The sibling to sit directly before, or ``null`` for the end."""


class ListBody(_Body):
    name: ListName


class MoveListBody(_Body):
    before_id: Id | None


class Blocked(BaseModel):
    reason: BlockedReason
    tag: str | None


class Recurrence(BaseModel):
    unit: RecurUnit
    interval: int
    anchor: date


class TaskResponse(BaseModel):
    """The task object. Its field names are the contract with the UI."""

    id: int
    title: str
    notes: str
    status: TaskStatus
    completed_at: datetime | None
    place: TaskPlace
    list_id: int | None
    parent_id: int | None
    position: int | None
    is_unit: bool
    due_date: date | None
    deadline_type: DeadlineType | None
    rough_minutes: int | None
    tags: list[str]
    blocked: Blocked | None
    recurrence: Recurrence | None
    overdue_policy: OverduePolicy | None
    overdue_gear_max: int | None
    subtasks: list[TaskResponse]
    created_at: datetime
    updated_at: datetime


class OccurrenceResponse(BaseModel):
    due_date: date
    outcome: OccurrenceOutcome
    closed_on: date


class TaskDetailResponse(TaskResponse):
    occurrences: list[OccurrenceResponse]
    """Latest due date first, at most ten."""


class ListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int


class DeletedResponse(BaseModel):
    deleted: int


def task_response(view: queries.TaskView) -> TaskResponse:
    task = view.task
    blocked = recurrence = None
    if task.blocked_reason is not None:
        blocked = Blocked(reason=task.blocked_reason, tag=view.blocked_tag)
    if task.recur_unit is not None:
        recurrence = Recurrence(
            unit=task.recur_unit,
            interval=task.recur_interval,
            anchor=task.recur_anchor,
        )
    return TaskResponse(
        id=task.id,
        title=task.title,
        notes=task.notes,
        status=task.status,
        completed_at=task.completed_at,
        place=task.place,
        list_id=task.list_id,
        parent_id=task.parent_id,
        position=task.position,
        is_unit=not view.subtasks,
        due_date=task.due_date,
        deadline_type=task.deadline_type,
        rough_minutes=task.rough_minutes,
        tags=view.tags,
        blocked=blocked,
        recurrence=recurrence,
        overdue_policy=task.overdue_policy,
        overdue_gear_max=task.overdue_gear_max,
        subtasks=[task_response(subtask) for subtask in view.subtasks],
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.post("/tasks", status_code=201)
def post_task(body: CreateTaskBody, tasks: TasksDep) -> TaskResponse:
    fields = body.model_dump(exclude={"title", "parent_id"})
    if body.parent_id is None:
        task = service.create_inbox_task(tasks.session, body.title, **fields)
    else:
        task = service.create_subtask(
            tasks.session, body.parent_id, body.title, **fields
        )
    response = task_response(queries.read_task(tasks.session, task.id))
    tasks.session.commit()
    return response


@router.get("/tasks/{task_id}")
def get_task(task_id: PathId, tasks: TasksDep) -> TaskDetailResponse:
    task = task_response(queries.read_task(tasks.session, task_id))
    occurrences = [
        OccurrenceResponse(
            due_date=row.due_date, outcome=row.outcome, closed_on=row.closed_on
        )
        for row in queries.newest_occurrences(tasks.session, task_id)
    ]
    return TaskDetailResponse(**dict(task), occurrences=occurrences)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: PathId, tasks: TasksDep) -> DeletedResponse:
    service.delete_task(tasks.session, task_id)
    tasks.session.commit()
    return DeletedResponse(deleted=task_id)


@router.post("/tasks/{task_id}/move")
def post_task_move(
    task_id: PathId, body: MoveTaskBody, tasks: TasksDep
) -> TaskResponse:
    service.move_task(
        tasks.session, task_id, before_id=body.before_id, **body.to.model_dump()
    )
    response = task_response(queries.read_task(tasks.session, task_id))
    tasks.session.commit()
    return response


@router.post("/lists", status_code=201)
def post_list(body: ListBody, tasks: TasksDep) -> ListResponse:
    task_list = service.create_list(tasks.session, body.name)
    response = ListResponse.model_validate(task_list)
    tasks.session.commit()
    return response


@router.patch("/lists/{list_id}")
def patch_list(list_id: PathId, body: ListBody, tasks: TasksDep) -> ListResponse:
    task_list = service.rename_list(tasks.session, list_id, body.name)
    response = ListResponse.model_validate(task_list)
    tasks.session.commit()
    return response


@router.delete("/lists/{list_id}")
def delete_list(list_id: PathId, tasks: TasksDep) -> DeletedResponse:
    service.delete_list(tasks.session, list_id)
    tasks.session.commit()
    return DeletedResponse(deleted=list_id)


@router.post("/lists/{list_id}/move")
def post_list_move(
    list_id: PathId, body: MoveListBody, tasks: TasksDep
) -> ListResponse:
    task_list = service.move_list(tasks.session, list_id, body.before_id)
    response = ListResponse.model_validate(task_list)
    tasks.session.commit()
    return response
