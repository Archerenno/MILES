"""The Garmin service (ML-50): a read-only pull of the owner's runs.

From MILES it imports only ``miles.config``, ``miles.db`` and itself
(``tests/test_garmin_imports.py``). "Run" alone means a focus-timer session in
MILES, so names for this feature always say ``garmin`` or ``garmin_run``.
"""
