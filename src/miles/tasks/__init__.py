"""MILES's tasks service layer: task logic that is neither storage nor HTTP.

Import rule: from MILES, this package imports only ``miles.config``, ``miles.db``,
``miles.activity`` and ``miles.tasks`` itself. It never imports ``fastapi``,
``starlette``, ``miles.api``, ``miles.cli``, ``miles.server``, ``miles.desktop``,
``webview`` or any other service package, so it runs with no window and no
request.
``tests/test_tasks_imports.py`` enforces this. Nothing is built at import time;
import from the submodules.

Only ``miles.tasks.clock`` reads the system time. Everything else takes a
``Clock``. ``tests/test_tasks_time_guard.py`` enforces this.
"""
