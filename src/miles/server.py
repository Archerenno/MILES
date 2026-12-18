"""The MILES HTTP server: its socket and its uvicorn configuration.

Shared by every way of running MILES, whether in the foreground or on a thread.
Nothing here prints or exits; the caller decides what to tell the owner.

Bind first, then run the server on that socket, and close it afterwards::

    with bind_socket(settings.port) as sock:
        build_server(settings).run(sockets=[sock])
"""

import socket
import sys

import uvicorn

from miles.api import create_app
from miles.config import Settings

HOST = "127.0.0.1"
"""The only address MILES listens on. Not a setting."""

SHUTDOWN_TIMEOUT = 2
"""Seconds that requests and connections get to finish when the server stops.

On Windows, asyncio can miss that a connection has closed if the other side resets
it at that very moment. Without a limit, uvicorn would then wait for it forever.
"""


class PortUnavailableError(RuntimeError):
    """The port can't be used. ``port`` holds the port number."""

    def __init__(self, port: int) -> None:
        super().__init__(f"port {port} on {HOST} is not available")
        self.port = port


def bind_socket(port: int) -> socket.socket:
    """Bind and listen on ``HOST:port``. The caller closes the socket.

    Raises :class:`PortUnavailableError` if the port is taken or not allowed.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            # On Windows, SO_REUSEADDR lets two programs listen on one port.
            # This option stops any other program from sharing it.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            # Lets MILES restart while old connections are still timing out.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))
        # On Linux, two SO_REUSEADDR sockets can both bind until one listens.
        sock.listen()
    except OSError as error:
        sock.close()
        raise PortUnavailableError(port) from error
    return sock


def build_server(settings: Settings) -> uvicorn.Server:
    """Build the uvicorn server for the MILES app. Nothing is opened or started."""
    config = uvicorn.Config(
        create_app(settings),
        host=HOST,
        port=settings.port,
        timeout_graceful_shutdown=SHUTDOWN_TIMEOUT,
    )
    return uvicorn.Server(config)
