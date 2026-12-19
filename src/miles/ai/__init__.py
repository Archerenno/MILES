"""MILES's AI service layer: logic that is neither storage nor HTTP.

Import rule: from MILES, this package imports only ``miles.config``,
``miles.privatefiles``, ``miles.db``, ``miles.activity`` and ``miles.ai`` itself.
It never imports ``fastapi``, ``starlette``, ``miles.api``, ``miles.cli``,
``miles.server``, ``miles.desktop`` or ``webview``, so it runs with no window and
no request. ``tests/test_ai_imports.py`` enforces this. Nothing is built at
import time; import from the submodules.
"""
