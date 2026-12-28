"""MILES started from a shortcut: ``pythonw -m miles.windowed``.

There is no terminal, so a start that fails is shown in a message box. This is also
the only start that offers an update.
"""

import os
import sys
from collections.abc import Sequence

from miles import win32


def main(argv: Sequence[str] | None = None) -> int:
    """Open the MILES window and return the exit code."""
    # pythonw has no output streams, and uvicorn's logging needs them.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    try:
        from miles import cli, update  # inside, so that a failing import is shown too

        return cli.main(argv, show_error=win32.show_message, offer_update=update.offer)
    except Exception as error:
        # Only the type: an unexpected error's text could be personal.
        win32.show_message(
            f"MILES stopped because of an unexpected error ({type(error).__name__})."
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
