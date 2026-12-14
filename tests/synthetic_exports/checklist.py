"""Build synthetic course-checklist CSVs. Every code, label and name is invented."""

import csv
import io
from collections.abc import Sequence
from pathlib import Path

from synthetic_exports import write_export


def checklist_name(
    code: str, *, title: str = "Example checklist", tab: str = "Example"
) -> str:
    """Return a file name such as ``Example checklist - 31S2 - Example.csv``."""
    return f"{title} - {code} - {tab}.csv"


def checklist_csv(
    rows: Sequence[Sequence[str]], *, newline: str = "\r\n", final_newline: bool = False
) -> bytes:
    """Return ``rows`` as UTF-8 CSV, by default with the real export's newlines."""
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator=newline).writerows(rows)
    value = buffer.getvalue()
    return (value if final_newline else value.removesuffix(newline)).encode("utf-8")


def example_rows(*, a1: str = "  ") -> list[list[str]]:
    """Return a small sheet. The headings are weekdays in 2031.

    With a course code as ``a1`` it has the older layout: the first course
    starts on the date row and there are no general items.
    """
    general = [
        ["General item", "TRUE", "", "FALSE", ""],
        ["Another general item", "", "TRUE", "", ""],
        ["", "", "", "", ""],
        ["ABCD123", "", "", "", ""],
    ]
    return [
        [a1, "4/8", "5/8", "6/8", "7/8"],
        *([] if a1.strip() else general),
        ["Pre lecture", "", "", "", ""],
        ["Example reading", "TRUE", "", "FALSE", ""],
        ["Optional reading", "", "FALSE", "", ""],
        ["Lecture", "", "", "", ""],
        ["Example lecture", "", "TRUE", "", ""],
        ["Post lecture", "", "", "", ""],
        ["Example review", "", "", "TRUE", ""],
        ["Tutorial", "", "", "", "TRUE"],
        ["Assignment 1", "FALSE", "", "", ""],
        ["Test", "", "", "", ""],
        ["", "", "", "", ""],
        ["EFGH456", "", "", "", ""],
        ["Pre lecture", "", "", "", ""],
        ["Example notes", "TRUE", "TRUE", "", ""],
        ["Lecture", "", "", "", ""],
        ["Example lecture", "", "", "FALSE", ""],
        ["Post lecture", "", "", "", ""],
        ["Example quiz", "", "", "", "TRUE"],
        ["Tutorial", "", "TRUE", "", ""],
        ["", "", "", "", ""],
        ["", "Key", "", "", ""],
        ["", "Done, or not needed", "", "", ""],
    ]


def write_checklists(folder: Path) -> Path:
    """Write an older-layout file and the latest file; return the latest's path."""
    write_export(
        folder, checklist_name("30S1"), checklist_csv(example_rows(a1="WXYZ789"))
    )
    return write_export(folder, checklist_name("31S2"), checklist_csv(example_rows()))
