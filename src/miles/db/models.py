"""The model registry: importing this module registers every MILES table.

Alembic autogenerate only sees tables whose modules have been imported. When
you add a table model, import its module here. The tables so far are ML-02's
four systems tables, in :mod:`miles.db.systems`, the Claude call log, in
:mod:`miles.db.ai_call`, and ML-05's eleven tables: the task tables in
:mod:`miles.db.tasks` and the checklist tables in :mod:`miles.db.checklists`.
"""

from miles.db import ai_call, base, checklists, systems, tasks  # noqa: F401
