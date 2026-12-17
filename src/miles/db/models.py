"""The model registry: importing this module registers every MILES table.

Alembic autogenerate only sees tables whose modules have been imported. When
you add a table model, import its module here.
"""

from miles.db import ai_call, base  # noqa: F401
