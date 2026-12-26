"""The MILES window: the HTTP server on a thread, and a pywebview window on it.

Nothing here prints or exits; the caller decides what to tell the owner.
``webview`` is imported only inside :func:`open_window`, so importing this
module needs no display and no window library.
"""

import socket
import sys
import threading
import time
import urllib.request
from http.client import HTTPException
from pathlib import Path

import uvicorn

from miles import win32
from miles.instance import Instance

TITLE = "MILES"
BACKGROUND = "#1a1b1d"
"""The value of ``--color-bg``, so the window is dark before the page paints."""

SIZE = (1280, 800)
MIN_SIZE = (800, 600)

STORAGE_DIR_NAME = "webview"
"""Folder for WebView2's data, inside the private folder."""

WEBVIEW2_DIR_NAME = "EBWebView"
"""The one thing WebView2 creates in the folder it is given."""

READY_TIMEOUT = 15.0
STOP_TIMEOUT = 15.0
"""A last resort, well above the server's own ``miles.server.SHUTDOWN_TIMEOUT``."""

_POLL_INTERVAL = 0.02
_HEALTH_TIMEOUT = 2.0


class ServerNotReadyError(RuntimeError):
    """The server thread ended (``timed_out`` false) or was too slow (true)."""

    def __init__(self, *, timed_out: bool) -> None:
        super().__init__("too slow" if timed_out else "the server thread ended")
        self.timed_out = timed_out


class StorageDirError(RuntimeError):
    """The storage folder exists and isn't a leftover of WebView2."""


class WindowError(RuntimeError):
    """The window could not be opened. ``kind`` is the error's type name."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def run(
    server: uvicorn.Server,
    sock: socket.socket,
    storage_dir: Path,
    *,
    minimised: bool = False,
    claim: Instance | None = None,
    icon: Path | None = None,
) -> None:
    """Serve on a thread, open the window, and stop the server when it closes.

    Main thread only. ``sock`` is already listening, and the caller closes it.
    ``storage_dir`` is deleted when the window closes. ``claim`` is this copy's
    claim from :mod:`miles.instance`, so a later start can show the window.
    ``icon`` is the ``.ico`` file for the window and the taskbar.
    """
    _check_storage_dir(storage_dir)
    host, port = sock.getsockname()
    url = f"http://{host}:{port}/"
    # A daemon, so a server that refuses to stop can't keep the process alive.
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        _wait_until_ready(server, thread, f"{url}api/health")
        try:
            open_window(url, storage_dir, minimised=minimised, claim=claim, icon=icon)
        except Exception as error:
            raise WindowError(type(error).__name__) from error
    finally:
        server.should_exit = True
        thread.join(STOP_TIMEOUT)


def open_window(
    url: str,
    storage_dir: Path,
    *,
    minimised: bool = False,
    claim: Instance | None = None,
    icon: Path | None = None,
) -> None:
    """Open the MILES window and block until it is closed. Main thread only."""
    import webview

    if sys.platform == "win32":
        win32.set_app_id()
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    window = webview.create_window(
        TITLE,
        url,
        width=SIZE[0],
        height=SIZE[1],
        min_size=MIN_SIZE,
        background_color=BACKGROUND,
        text_select=True,
        minimized=minimised,
    )
    if claim is not None:

        def listen() -> None:
            handle = window.native.Handle.ToInt64()
            claim.on_ask(lambda: win32.raise_window(handle))

        window.events.shown += listen
    webview.start(
        private_mode=True,
        storage_path=str(storage_dir),
        icon=None if icon is None else str(icon),
    )


def _check_storage_dir(storage_dir: Path) -> None:
    """Raise :class:`StorageDirError` unless it is safe to delete ``storage_dir``.

    In private mode, pywebview deletes the whole folder when the window closes.
    So it must be missing, empty, or hold WebView2's folder and nothing else.
    Links are refused, and so is anything that can't be read.
    """
    try:
        storage_dir.lstat()
    except FileNotFoundError:
        return
    except OSError as error:
        raise StorageDirError(str(storage_dir)) from error
    try:
        safe = _is_real_dir(storage_dir) and all(
            entry.name == WEBVIEW2_DIR_NAME and _is_real_dir(entry)
            for entry in storage_dir.iterdir()
        )
    except OSError as error:
        raise StorageDirError(str(storage_dir)) from error
    if not safe:
        raise StorageDirError(str(storage_dir))


def _is_real_dir(path: Path) -> bool:
    return path.is_dir(follow_symlinks=False) and not path.is_junction()


def _wait_until_ready(
    server: uvicorn.Server, thread: threading.Thread, health_url: str
) -> None:
    deadline = time.monotonic() + READY_TIMEOUT
    while not (server.started and _answers(health_url)):
        if not thread.is_alive():
            raise ServerNotReadyError(timed_out=False)
        if time.monotonic() >= deadline:
            raise ServerNotReadyError(timed_out=True)
        time.sleep(_POLL_INTERVAL)


def _answers(url: str) -> bool:
    # No proxy: a proxy setting on this computer must not affect a local request.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=_HEALTH_TIMEOUT) as response:
            return response.status == 200
    except OSError, HTTPException:
        return False
