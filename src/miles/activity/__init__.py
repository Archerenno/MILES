"""The activity history service: what may be written, and how.

Entries are added with ``add_entry`` or ``record``, and never deleted. The one
change to a stored entry is ``set_reason``, once per entry.

Import rule: every service package may import this one, and it imports no other
service package. From MILES, it imports only ``miles.config``,
``miles.privatefiles``, ``miles.db`` and ``miles.activity`` itself. It never
imports ``fastapi``, ``starlette``, ``miles.api``, ``miles.cli``,
``miles.server``, ``miles.desktop`` or ``webview``, so it runs with no window and
no request. ``tests/test_activity_imports.py`` enforces this. Nothing is built at
import time; import from the submodules.
"""
