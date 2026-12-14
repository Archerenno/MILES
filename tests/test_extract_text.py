"""Tests for ``miles.extract.text``. All values are invented."""

import inspect
from datetime import datetime
from pathlib import Path

import pytest

from miles.extract import staging, text
from miles.extract.staging import SourceFailed
from miles.extract.text import (
    DecodedText,
    decode_export,
    list_export_files,
    parse_export_date,
    read_export,
    split_lines,
)
from synthetic_exports import LINE_SEP, NBSP, NNBSP, write_export

SAMPLE = f"Example note\n\t⁃\tFirst ✓\n3 Jun 2031 at 7:02{NNBSP}PM\n"


# Decoding


def test_decode_valid_utf8() -> None:
    assert decode_export(SAMPLE.encode()) == DecodedText(SAMPLE, 0)


def test_decode_drops_a_leading_bom_without_counting_it() -> None:
    assert decode_export(b"\xef\xbb\xbf" + SAMPLE.encode()) == DecodedText(SAMPLE, 0)


@pytest.mark.parametrize("newline", ["\r\n", "\r"])
def test_decode_normalises_newlines(newline: str) -> None:
    data = SAMPLE.replace("\n", newline).encode()
    assert decode_export(data) == DecodedText(SAMPLE, 0)


def test_decode_repairs_one_byte_and_leaves_the_rest() -> None:
    before = "\t⁃\tFirst"
    date = f"3 Jun 2031 at 7:02{NNBSP}PM"
    decoded = decode_export(before.encode() + b"\x92" + date.encode())
    assert decoded == DecodedText(before + "’" + date, 1)
    assert parse_export_date(decoded.text.split("’")[1]) is not None


@pytest.mark.parametrize(
    ("data", "expected", "repaired"),
    [
        (b"", "", 0),
        (b"a\x81b", "a�b", 1),
        (b"\xe2\x80A", "â€A", 2),
        (b"\x92abc", "’abc", 1),
        (b"abc\x92", "abc’", 1),
        (b"abc\xe2\x80", "abcâ€", 2),
        (b"\x93a\x94 \xe2\x9c\x93", "“a” ✓", 2),
    ],
)
def test_decode_invalid_bytes(data: bytes, expected: str, repaired: int) -> None:
    assert decode_export(data) == DecodedText(expected, repaired)


@pytest.mark.parametrize("value", [0x81, 0x8D, 0x8F, 0x90, 0x9D])
def test_decode_bytes_undefined_in_cp1252(value: int) -> None:
    assert decode_export(bytes([value])) == DecodedText("�", 1)


def test_read_export_matches_decode_export(tmp_path: Path) -> None:
    data = b"\xef\xbb\xbfExample\r\nnote\x92\r\n"
    path = write_export(tmp_path, "Export.txt", data)
    assert read_export(path) == decode_export(data)


# Lines


@pytest.mark.parametrize("char", [LINE_SEP, " ", "\u0085", "\x0b", "\x0c"])
def test_only_lf_splits_a_line(char: str) -> None:
    decoded = decode_export(f"one{char}still one\ntwo".encode())
    assert split_lines(decoded.text) == [f"one{char}still one", "two"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("a\nb\n", ["a", "b", ""]), ("a\nb", ["a", "b"]), ("", [""])],
)
def test_split_lines_is_lossless(value: str, expected: list[str]) -> None:
    assert split_lines(value) == expected
    assert "\n".join(split_lines(value)) == value


# Dates


@pytest.mark.parametrize(
    "value",
    [
        f"3 Jun 2031 at 7:02{NNBSP}PM",
        "3 Jun 2031 at 7:02 PM",
        f"3{NBSP}Jun 2031 at 7:02{NBSP}PM",
        "3   Jun  2031   at  7:02   PM",
        f"{NBSP} 3 Jun 2031 at 7:02 PM \t",
        "03 Jun 2031 at 07:02 PM",
    ],
)
def test_parse_date_whitespace(value: str) -> None:
    assert parse_export_date(value) == datetime(2031, 6, 3, 19, 2)


@pytest.mark.parametrize(
    ("time", "hour", "minute"),
    [
        ("12:00 AM", 0, 0),
        ("1:00 AM", 1, 0),
        ("11:59 AM", 11, 59),
        ("12:05 PM", 12, 5),
        ("11:59 PM", 23, 59),
    ],
)
def test_parse_date_twelve_hour_clock(time: str, hour: int, minute: int) -> None:
    expected = datetime(2031, 6, 3, hour, minute)
    assert parse_export_date(f"3 Jun 2031 at {time}") == expected


def test_parse_date_every_month() -> None:
    names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    parsed = [parse_export_date(f"1 {name} 2031 at 1:00 AM") for name in names]
    assert parsed == [datetime(2031, month, 1, 1, 0) for month in range(1, 13)]


@pytest.mark.parametrize(
    "value",
    [
        "",
        "tomorrow",
        "3 Sept 2031 at 7:02 PM",
        "3 jun 2031 at 7:02 PM",
        "3 Xyz 2031 at 7:02 PM",
        "3 Jun 2031 at 0:02 PM",
        "3 Jun 2031 at 13:02 PM",
        "3 Jun 2031 at 7:60 PM",
        "31 Feb 2031 at 7:02 PM",
        "0 Jun 2031 at 7:02 PM",
        "3 Jun 0000 at 7:02 PM",
        "3 Jun 2031 at 19:02",
        "3 Jun 2031 at 7:02 PM extra",
        "٣ Jun 2031 at 7:02 PM",
    ],
)
def test_parse_date_that_does_not_fit(value: str) -> None:
    assert parse_export_date(value) is None


@pytest.mark.parametrize("module", [text, staging])
def test_no_locale_dependent_parsing(module: object) -> None:
    source = inspect.getsource(module)  # type: ignore[arg-type]
    assert "strptime" not in source
    assert "locale" not in source


# File order


def _names(folder: Path, suffix: str = ".txt") -> list[str]:
    return [path.name for path in list_export_files(folder, suffix)]


def test_files_are_in_numeric_order(tmp_path: Path) -> None:
    for name in ("Export-10.txt", "Export.txt", "Alpha-3.txt", "Export-2.txt"):
        write_export(tmp_path, name, b"")
    assert _names(tmp_path) == [
        "Alpha-3.txt",
        "Export.txt",
        "Export-2.txt",
        "Export-10.txt",
    ]


def test_unnumbered_file_comes_before_number_one(tmp_path: Path) -> None:
    for name in ("Export-1.txt", "Export.txt", "Export-0.txt"):
        write_export(tmp_path, name, b"")
    assert _names(tmp_path) == ["Export-0.txt", "Export.txt", "Export-1.txt"]


def test_only_matching_files_directly_in_the_folder(tmp_path: Path) -> None:
    write_export(tmp_path, "Export.TXT", b"")
    write_export(tmp_path, "Other.csv", b"")
    write_export(tmp_path / "nested", "Export-2.txt", b"")
    (tmp_path / "folder.txt").mkdir()
    assert _names(tmp_path) == ["Export.TXT"]
    assert _names(tmp_path, ".CSV") == ["Other.csv"]


def test_missing_folder_fails_the_source(tmp_path: Path) -> None:
    with pytest.raises(SourceFailed) as caught:
        list_export_files(tmp_path / "missing", ".txt")
    assert caught.value.reason == staging.REASON_FOLDER_MISSING


def test_folder_without_matching_files_fails_the_source(tmp_path: Path) -> None:
    for _ in range(2):  # empty, then holding only another suffix
        with pytest.raises(SourceFailed) as caught:
            list_export_files(tmp_path, ".txt")
        assert caught.value.reason == staging.REASON_NO_FILES
        write_export(tmp_path, "Other.csv", b"")
