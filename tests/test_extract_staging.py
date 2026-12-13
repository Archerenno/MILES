"""Tests for ``miles.extract.staging``. All values are invented."""

import os
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import pytest
from pydantic import Field, ValidationError

from miles.extract import staging
from miles.extract.staging import (
    SkippedFile,
    SourceFailed,
    StagingDocument,
    StagingModel,
    StagingWarning,
    format_date,
    format_datetime,
    to_json_bytes,
    write_staging,
)
from synthetic_exports import LINE_SEP, NNBSP


class ExampleRecord(StagingModel):
    id: str
    title: str
    created: str | None = None


class ExampleDocument(StagingDocument):
    source: Literal["apple_notes"] = "apple_notes"
    records: list[ExampleRecord] = Field(default_factory=list)


TITLE = f"Example ⁃ note{NNBSP}with{LINE_SEP}marks"

EXPECTED = f"""\
{{
  "schema_version": 1,
  "source": "apple_notes",
  "records": [
    {{
      "id": "Export-2.txt",
      "title": "{TITLE}",
      "created": null
    }}
  ],
  "skipped": [
    {{
      "file": "Export-3.txt",
      "reason": "missing_header"
    }}
  ],
  "warnings": [
    {{
      "code": "date_unparsed",
      "file": "Export-2.txt",
      "detail": "Created"
    }}
  ]
}}
""".encode()


def _document(title: str = TITLE) -> ExampleDocument:
    return ExampleDocument(
        records=[ExampleRecord(id="Export-2.txt", title=title)],
        skipped=[SkippedFile(file="Export-3.txt", reason="missing_header")],
        warnings=[
            StagingWarning(
                code=staging.WARN_DATE_UNPARSED, file="Export-2.txt", detail="Created"
            )
        ],
    )


def test_format_datetime_and_date() -> None:
    value = datetime(2031, 6, 3, 19, 2, 59)
    assert format_datetime(value) == "2031-06-03T19:02"
    assert format_date(value) == "2031-06-03"
    assert format_date(date(2031, 8, 4)) == "2031-08-04"


def test_source_failed_carries_its_reason() -> None:
    error = SourceFailed("no input files")
    assert error.reason == "no input files"
    assert str(error) == "no input files"


@pytest.mark.parametrize("reason", ["", "café"])
def test_source_failed_rejects_a_bad_reason(reason: str) -> None:
    with pytest.raises(ValueError):
        SourceFailed(reason)


def test_models_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        SkippedFile(file="Export.txt", reason="empty", extra=1)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        ExampleDocument(extra=1)  # type: ignore[call-arg]


def test_warning_detail_defaults_to_empty() -> None:
    assert StagingWarning(code="example", file="Export.txt").detail == ""


def test_json_bytes_are_exact() -> None:
    data = to_json_bytes(_document())
    assert data == EXPECTED
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in data
    assert b"\\u" not in data
    assert data.endswith(b"}\n")


def test_json_writes_empty_lists() -> None:
    assert to_json_bytes(ExampleDocument()) == (
        b'{\n  "schema_version": 1,\n  "source": "apple_notes",\n'
        b'  "records": [],\n  "skipped": [],\n  "warnings": []\n}\n'
    )


def test_write_creates_the_folder(tmp_path: Path) -> None:
    path = tmp_path / "a" / "staging" / "notes.json"
    assert write_staging(_document(), path) == "written"
    assert path.read_bytes() == EXPECTED
    assert list(path.parent.iterdir()) == [path]


def test_writing_the_same_document_again_touches_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "notes.json"
    write_staging(_document(), path)

    def fail(*args: object) -> None:
        pytest.fail("an unchanged file was rewritten")

    monkeypatch.setattr(os, "replace", fail)
    assert write_staging(_document(), path) == "unchanged"
    assert path.read_bytes() == EXPECTED


def test_writing_a_changed_document_replaces_the_file(tmp_path: Path) -> None:
    path = tmp_path / "notes.json"
    write_staging(_document(), path)
    changed = _document("Another example")
    assert write_staging(changed, path) == "written"
    assert path.read_bytes() == to_json_bytes(changed)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("function", ["fsync", "replace"])
def test_failed_write_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, function: str
) -> None:
    path = tmp_path / "notes.json"
    write_staging(_document(), path)

    def fail(*args: object) -> None:
        raise OSError("synthetic failure")

    monkeypatch.setattr(os, function, fail)
    with pytest.raises(OSError, match="synthetic failure"):
        write_staging(_document("Another example"), path)
    assert path.read_bytes() == EXPECTED
    assert list(tmp_path.iterdir()) == [path]
