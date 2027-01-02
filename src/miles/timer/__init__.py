"""The focus timer's service: the rules for a work run.

``rules`` holds the constants and the arithmetic over a run and its pauses,
``runs`` the state read and the actions, ``totals`` the hours by local day,
``manual`` the blocks added or corrected by hand, ``days_off`` the days that
aren't working days, ``items`` the checklist shown before a block, and ``errors``
what the actions refuse.

Nothing runs in the background and nothing derived is stored: the state, the flag
and every length are worked out from stored instants each time they are asked for.

Import rule: from MILES, this package imports only ``miles.config``,
``miles.privatefiles``, ``miles.db``, ``miles.activity`` and ``miles.timer``
itself. It never imports ``fastapi``, ``starlette``, ``miles.api``, ``miles.cli``,
``miles.server``, ``miles.desktop`` or ``webview``, so it runs with no window and
no request. ``tests/test_timer_imports.py`` enforces this. Nothing is built at
import time; import from the submodules.
"""
