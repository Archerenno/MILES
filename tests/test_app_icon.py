"""Tests for the app icon: the files, the window, the taskbar and the shortcuts.

Windows and pywebview are faked, so these show what MILES asks for, not what
Windows then draws.
"""

import re
import struct
import sys
import types
import zlib
from pathlib import Path
from xml.etree import ElementTree

import pytest

from conftest import SRC
from miles import desktop, instance, shortcuts, update, win32, windowed
from miles.cli import main

ROOT = SRC.parent
ICO = ROOT / "frontend" / "assets" / "miles.ico"
SVG = ROOT / "frontend" / "assets" / "miles.svg"
STYLES = ROOT / "frontend" / "src" / "styles.css"

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def _colour(token: str) -> tuple[int, int, int]:
    (value,) = re.findall(
        rf"--color-{token}: #(\w{{6}});", STYLES.read_text(encoding="utf-8")
    )
    return tuple(bytes.fromhex(value))


def _entries() -> dict[int, bytes]:
    data = ICO.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    entries = {}
    for index in range(count):
        width, height, *_, bits, length, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * index
        )
        assert width == height and bits == 32
        assert offset + length <= len(data)
        entries[width or 256] = data[offset : offset + length]
    return entries


def _pixels(size: int, image: bytes) -> list[list[tuple[int, int, int, int]]]:
    """The rows, top first, as red, green, blue and alpha."""
    if size < 256:  # a bitmap: bottom row first, blue before red
        header, width, height = struct.unpack_from("<Iii", image)
        assert (header, width, height) == (40, size, 2 * size)
        flat = image[40 : 40 + size * size * 4]
        rows = [flat[y * size * 4 : (y + 1) * size * 4] for y in range(size)][::-1]
        order = (2, 1, 0, 3)
    else:
        assert image.startswith(b"\x89PNG")
        assert struct.unpack_from(">IIBB", image, 16) == (size, size, 8, 6)
        start = image.index(b"IDAT")
        (length,) = struct.unpack_from(">I", image, start - 4)
        flat = zlib.decompress(image[start + 4 : start + 4 + length])
        stride = size * 4 + 1
        assert all(flat[y * stride] == 0 for y in range(size))  # unfiltered
        rows = [flat[y * stride + 1 : (y + 1) * stride] for y in range(size)]
        order = (0, 1, 2, 3)
    return [[tuple(row[x * 4 + i] for i in order) for x in range(size)] for row in rows]


def test_the_icon_has_every_size_windows_asks_for() -> None:
    assert list(_entries()) == SIZES


@pytest.mark.parametrize("size", SIZES)
def test_every_size_is_a_centred_green_bar_on_a_dark_tile(size: int) -> None:
    pixels = _pixels(size, _entries()[size])
    green, dark = (*_colour("highlight"), 255), (*_colour("bg"), 255)
    bar = [
        (x, y)
        for y, row in enumerate(pixels)
        for x, pixel in enumerate(row)
        if pixel == green
    ]
    xs, ys = sorted({x for x, _ in bar}), sorted({y for _, y in bar})
    assert len(bar) == len(xs) * len(ys)  # a solid rectangle with square corners
    assert xs[0] == size - 1 - xs[-1] and ys[0] == size - 1 - ys[-1]  # centred
    # The navbar block is 10 by 18; small sizes round to whole pixels.
    assert abs(len(xs) / len(ys) - 10 / 18) < 0.08
    assert 0.55 <= len(ys) / size < 0.7
    assert pixels[size // 2][1] == dark  # the tile reaches the sides
    assert pixels[1][size // 2] == dark
    assert pixels[0][0][3] < 32  # a rounded corner, all but clear


def test_the_source_logo_matches_the_icon() -> None:
    tile, bar = (
        ElementTree.parse(SVG).getroot().findall("{http://www.w3.org/2000/svg}rect")
    )
    assert tuple(bytes.fromhex(tile.get("fill")[1:])) == _colour("bg")
    assert tuple(bytes.fromhex(bar.get("fill")[1:])) == _colour("highlight")
    x, y, width, height = (int(bar.get(n)) for n in ("x", "y", "width", "height"))
    pixels = _pixels(256, _entries()[256])
    green = (*_colour("highlight"), 255)
    assert pixels[y][x] == pixels[y + height - 1][x + width - 1] == green
    assert pixels[y - 1][x] != green and pixels[y][x - 1] != green
    assert pixels[y + height][x] != green and pixels[y][x + width] != green


class _Hook:
    def __iadd__(self, function):
        return self


def _fake_webview(monkeypatch: pytest.MonkeyPatch) -> list:
    """Replaces pywebview. Holds what the window was asked for, in order."""
    done: list = []
    window = types.SimpleNamespace(events=types.SimpleNamespace(shown=_Hook()))
    webview = types.SimpleNamespace(
        settings={},
        create_window=lambda *args, **kwargs: done.append("window") or window,
        start=lambda **kwargs: done.append(kwargs["icon"]),
    )
    monkeypatch.setitem(sys.modules, "webview", webview)
    monkeypatch.setattr(win32, "set_app_id", lambda: done.append("app id"))
    return done


class _FirstClaim:
    first = True

    def __enter__(self):
        return self

    def __exit__(self, *error) -> None:
        pass

    def on_ask(self, show) -> None:
        pass


def test_a_start_gives_the_window_the_checked_in_icon(
    monkeypatch: pytest.MonkeyPatch, free_port: int
) -> None:
    done = _fake_webview(monkeypatch)
    # The single-copy check is Windows-only and has its own tests.
    monkeypatch.setattr(instance, "claim", lambda folder: _FirstClaim())
    # The real check contacts GitHub and can open a message box.
    monkeypatch.setattr(update, "offer", lambda root, minimised: False)
    monkeypatch.setenv("MILES_PORT", str(free_port))

    assert windowed.main([]) == 0

    assert done[-1] == str(ICO)
    assert Path(done[-1]).is_file()


@pytest.mark.parametrize("platform, expected", [("win32", 1), ("linux", 0)])
def test_only_windows_gets_a_taskbar_identity_before_the_window(
    platform: str, expected: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    done = _fake_webview(monkeypatch)
    monkeypatch.setattr(sys, "platform", platform)

    desktop.open_window("http://127.0.0.1:1234/", tmp_path, icon=ICO)

    assert done == ["app id"] * expected + ["window", str(ICO)]


def test_the_taskbar_identity_is_set_through_shell32(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given: list = []

    def set_id(value: str) -> int:
        given.append(value)
        return -2147467259  # a refusal, which must not stop the start

    libraries: list = []

    def load(name: str, **kwargs):
        libraries.append(name)
        return types.SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=set_id)

    monkeypatch.setattr(win32.ctypes, "WinDLL", load, raising=False)
    win32.set_app_id()
    assert libraries == ["shell32"]
    assert given == ["MILES"]


def test_both_shortcuts_show_the_icon(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "pythonw.exe").touch()
    given: list[dict] = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setattr(
        shortcuts.subprocess,
        "run",
        lambda command, **kwargs: given.append({**kwargs, "script": command[-1]}),
    )

    assert main(["shortcuts", "add"]) == 0

    assert [call["env"]["SHORTCUT_ICON"] for call in given] == [f"{ICO},0"] * 2
    for call in given:
        assert "$link.IconLocation = $env:SHORTCUT_ICON" in call["script"]
