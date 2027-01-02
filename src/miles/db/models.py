"""The model registry: importing this module registers every MILES table.

Alembic autogenerate only sees tables whose modules have been imported. When
you add a table model, import its module here. The tables so far are ML-02's
four systems tables, in :mod:`miles.db.systems`, the Claude call log, in
:mod:`miles.db.ai_call`, ML-07's three calendar tables (``calendar_source``,
``calendar`` and ``calendar_event``), in :mod:`miles.db.calendar`, MILES chat's
``conversation`` and ``message``, in :mod:`miles.db.conversation`, ML-50's
``garmin_run``, ``garmin_run_correction`` and ``garmin_pull_state``, in
:mod:`miles.db.garmin`, the activity history, ``activity_entry``, in
:mod:`miles.db.activity`, the questions MILES asks, ``question``, in
:mod:`miles.db.question`, the changes to system documents, ``system_change``,
in :mod:`miles.db.system_change`, the focus timer's ``work_run``,
``work_pause``, ``day_off`` and ``presession_item``, in :mod:`miles.db.timer`,
and ML-05's eleven tables: the task tables in :mod:`miles.db.tasks` and the
checklist tables in :mod:`miles.db.checklists`.
"""

from miles.db import (  # noqa: F401
    activity,
    ai_call,
    base,
    calendar,
    checklists,
    conversation,
    garmin,
    question,
    system_change,
    systems,
    tasks,
    timer,
)
