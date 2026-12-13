"""Tests for the shared synthetic-export helpers."""

from datetime import datetime
from pathlib import Path

import pytest

from miles.extract.text import parse_export_date
from synthetic_exports import LINE_SEP, NBSP, NNBSP, export_date, write_export


def test_special_characters_are_the_real_code_points() -> None:
    assert [ord(char) for char in (NNBSP, NBSP, LINE_SEP)] == [0x202F, 0x00A0, 0x2028]


def test_write_export_creates_the_folder_and_keeps_the_bytes(tmp_path: Path) -> None:
    data = b"Example\r\n\x92\xff\r"
    path = write_export(tmp_path / "a" / "b", "Export.txt", data)
    assert path == tmp_path / "a" / "b" / "Export.txt"
    assert path.read_bytes() == data


def test_write_export_rejects_text(tmp_path: Path) -> None:
    with pytest.raises(TypeError):
        write_export(tmp_path, "Export.txt", "text")  # type: ignore[arg-type]


def test_export_date_format() -> None:
    value = datetime(2031, 6, 3, 19, 2)
    assert export_date(value) == f"3 Jun 2031 at 7:02{NNBSP}PM"
    assert export_date(value, space=" ") == "3 Jun 2031 at 7:02 PM"


@pytest.mark.parametrize("hour", [0, 1, 11, 12, 13, 23])
def test_export_date_parses_back(hour: int) -> None:
    value = datetime(2031, 6, 3, hour, 5)
    assert parse_export_date(export_date(value)) == value
