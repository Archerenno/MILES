"""The Windows calls MILES makes itself, through ``ctypes``.

Importing this module loads no Windows library, so it imports anywhere. Call the
functions only on Windows, except :func:`show_message`, which works everywhere.
"""

import ctypes
import sys

APP_ID = "MILES"
ERROR_ALREADY_EXISTS = 183
_INFINITE = 0xFFFFFFFF
_ASFW_ANY = 0xFFFFFFFF
_SW_RESTORE = 9
_HWND_TOPMOST = -1
_HWND_NOTOPMOST = -2
_SWP_NOSIZE_NOMOVE_SHOW = 0x0001 | 0x0002 | 0x0040
_MB_ERROR_IN_FRONT = 0x10 | 0x10000  # MB_ICONERROR | MB_SETFOREGROUND
_MB_QUESTION = 0x4 | 0x20  # MB_YESNO | MB_ICONQUESTION
_MB_DEFAULT_NO = 0x100  # MB_DEFBUTTON2
_MB_SETFOREGROUND = 0x10000
_IDYES = 6


def show_message(text: str) -> None:
    """Show ``text`` in a message box, or on the error output off Windows."""
    if sys.platform != "win32":
        print(text, file=sys.stderr)
        return
    ctypes.WinDLL("user32").MessageBoxW(None, text, "MILES", _MB_ERROR_IN_FRONT)


def ask(text: str, *, in_front: bool) -> bool:
    """Ask a yes or no question in a message box. True for yes.

    ``in_front`` takes the foreground and makes Yes the Enter key. Without it,
    the box doesn't ask for the foreground, and Enter means No.
    """
    style = _MB_QUESTION | (_MB_SETFOREGROUND if in_front else _MB_DEFAULT_NO)
    return ctypes.WinDLL("user32").MessageBoxW(None, text, "MILES", style) == _IDYES


def _kernel32():
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateEventW.argtypes = [
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32


class Events:
    """Named auto-reset events, used by :mod:`miles.instance`."""

    def create(self, name: str) -> tuple[int | None, bool]:
        """Open or create the event. Gives its handle and whether it existed.

        The handle is ``None`` if Windows refused.
        """
        handle = _kernel32().CreateEventW(None, False, False, name)
        return handle, ctypes.get_last_error() == ERROR_ALREADY_EXISTS

    def set(self, handle: int) -> None:
        _kernel32().SetEvent(handle)

    def wait(self, handle: int) -> bool:
        """Block until the event is set. ``False`` if waiting failed."""
        return _kernel32().WaitForSingleObject(handle, _INFINITE) == 0

    def close(self, handle: int) -> None:
        _kernel32().CloseHandle(handle)

    def allow_foreground(self) -> None:
        """Let another process take the foreground, which this one may do now."""
        ctypes.WinDLL("user32").AllowSetForegroundWindow(_ASFW_ANY)


def set_app_id() -> None:
    """Give this process its own taskbar identity, so the taskbar shows its icon.

    Without one, Windows files the window under ``pythonw.exe``. Call it before
    the window opens. A refusal is ignored: only the icon is at stake.
    """
    shell32 = ctypes.WinDLL("shell32")
    shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
    shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


def raise_window(handle: int) -> None:
    """Restore the window if it is minimised, and bring it to the front."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    if user32.IsIconic(handle):
        user32.ShowWindow(handle, _SW_RESTORE)
    # On top and straight back, which lifts the window even if Windows refuses
    # to give it the keyboard.
    for position in (_HWND_TOPMOST, _HWND_NOTOPMOST):
        user32.SetWindowPos(handle, position, 0, 0, 0, 0, _SWP_NOSIZE_NOMOVE_SHOW)
    user32.SetForegroundWindow(handle)
