"""The calendar service (ML-07): a read-only pull of the owner's calendars.

From MILES it imports only ``miles.config``, ``miles.privatefiles``,
``miles.db`` and itself (``tests/test_calendar_imports.py``). Imports are
absolute, so ``import calendar`` in here still means Python's own module.
"""
