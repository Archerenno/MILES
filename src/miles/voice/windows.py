"""The Windows ports: the only part of :mod:`miles.voice` that may use
:mod:`miles.win32`.

Import it only on Windows with voice on (:func:`miles.voice.factory.build_ports`).
Building a port must be cheap and safe: work that can fail belongs in ``start``.
Every port is absent until its real one is built.
"""

from miles.config import Settings
from miles.voice.factory import VoicePorts, absent_ports


def build_ports(settings: Settings) -> VoicePorts:
    return absent_ports()
