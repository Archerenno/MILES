"""The model registry: importing this module registers every MILES table.

Alembic autogenerate only sees tables whose modules have been imported. When
you add a table model, import its module here. There are no tables yet (ML-01
registers none).
"""

from miles.db import base  # noqa: F401
