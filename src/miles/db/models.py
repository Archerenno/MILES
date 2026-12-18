"""The model registry: importing this module registers every MILES table.

Alembic autogenerate only sees tables whose modules have been imported. When
you add a table model, import its module here. The tables so far are ML-02's
four systems tables, in :mod:`miles.db.systems`, the Claude call log, in
:mod:`miles.db.ai_call`, ML-07's three calendar tables (``calendar_source``,
``calendar`` and ``calendar_event``), in :mod:`miles.db.calendar`, and MILES
chat's ``conversation`` and ``message``, in :mod:`miles.db.conversation`.
"""

from miles.db import ai_call, base, calendar, conversation, systems  # noqa: F401
