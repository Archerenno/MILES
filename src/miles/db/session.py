"""The session provider."""

from collections.abc import Iterator

from sqlalchemy import Engine
from sqlmodel import Session


def iter_session(engine: Engine) -> Iterator[Session]:
    """Yield one session on ``engine`` and close it when the generator ends.

    Never commits: callers commit explicitly, and closing the session rolls
    back anything uncommitted.
    """
    with Session(engine) as session:
        yield session
