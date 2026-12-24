"""The commit guard for routes that write."""

from sqlmodel import Session


def guarded_commit(session: Session) -> None:
    """Commit, and leave nothing behind if it fails.

    A commit can fail because another connection is reading. SQLAlchemy then
    rolls nothing back, so the pool's next user would commit the row.
    """
    session.flush()  # A failed flush is rolled back by SQLAlchemy itself.
    # The session holds its connection until it closes, also after a failed commit.
    connection = session.connection()
    driver = connection.connection.driver_connection
    try:
        session.commit()
    except BaseException:
        try:
            driver.rollback()
        except Exception:
            connection.invalidate()
        raise
