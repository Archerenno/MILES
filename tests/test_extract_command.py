"""Tests for ``python -m miles.extract`` and the synthetic-export builder.

All values are invented, and every run works on folders under ``tmp_path``.
"""

import dataclasses
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import build_synthetic_exports
from build_synthetic_exports import build_exports
from miles import config
from miles.config import check_private_dir
from miles.extract import __main__ as command
from miles.extract.__main__ import main
from miles.extract.staging import StagingWarning
from synthetic_exports import write_export
from synthetic_exports.checklist import (
    checklist_csv,
    checklist_name,
    suspect_rows,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
INPUT_FOLDERS = {"notes": "notes", "reminders": "reminders", "checklist": "sheets"}
SOURCE_NAMES = list(INPUT_FOLDERS)
SECRET = "Example secret text"


@pytest.fixture
def private(tmp_path: Path) -> Path:
    """The isolated private folder, holding a full set of exports."""
    folder = tmp_path.resolve() / "private"
    build_exports(folder)
    return folder


def _staging(private: Path, name: str) -> Path:
    return private / "staging" / f"{name}.json"


def _load(private: Path, name: str) -> dict:
    return json.loads(_staging(private, name).read_text(encoding="utf-8"))


def _snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    """Content and modification time of every file in ``folder``."""
    return {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in folder.iterdir()
    }


def _empty(folder: Path) -> None:
    for path in folder.iterdir():
        path.unlink()


def _replace_importer(
    monkeypatch: pytest.MonkeyPatch, name: str, importer: Callable
) -> None:
    monkeypatch.setattr(
        command,
        "SOURCES",
        tuple(
            dataclasses.replace(source, importer=importer)
            if source.name == name
            else source
            for source in command.SOURCES
        ),
    )


def _raiser(error: BaseException) -> Callable:
    def fail(*_args: object) -> None:
        raise error

    return fail


def _forbid_work(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the test fail if a source is run. ``SystemExit`` isn't caught."""
    for name in SOURCE_NAMES:
        _replace_importer(monkeypatch, name, _raiser(SystemExit("importer called")))
    monkeypatch.setattr(command, "write_staging", _raiser(SystemExit("writer called")))


def _add_bad_files(private: Path) -> None:
    write_export(private / "notes", "Unreadable note.txt", b"no title line\n")
    write_export(private / "reminders", "Unreadable reminder.txt", b"no layout\n")


# Normal runs


def test_no_arguments_imports_everything_inside_tmp_path(
    private: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    used: list[Path] = []
    for source in command.SOURCES:

        def importer(folder: Path, original: Callable = source.importer) -> object:
            used.append(folder)
            return original(folder)

        _replace_importer(monkeypatch, source.name, importer)
    write = command.write_staging

    def recording_write(document: object, path: Path) -> str:
        used.append(path)
        return write(document, path)

    monkeypatch.setattr(command, "write_staging", recording_write)

    assert main([]) == 0
    assert {path.name for path in (private / "staging").iterdir()} == {
        "notes.json",
        "reminders.json",
        "checklist.json",
    }
    assert len(used) == 6
    assert all(path.is_relative_to(tmp_path.resolve()) for path in used)


def test_summary_of_the_full_set(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "notes: 10 files, 10 records, 0 skipped, 1 warning"
        f" -> {_staging(private, 'notes')} (written)\n"
        "  encoding_repaired: 1\n"
        "reminders: 5 files, 5 records, 0 skipped, 0 warnings"
        f" -> {_staging(private, 'reminders')} (written)\n"
        "checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings"
        f" -> {_staging(private, 'checklist')} (written)\n"
    )
    assert captured.err == ""


def test_second_run_changes_nothing(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([])
    before = _snapshot(private / "staging")
    capsys.readouterr()
    assert main([]) == 0
    assert _snapshot(private / "staging") == before
    out = capsys.readouterr().out
    assert out.count("(unchanged)\n") == 3
    assert "(written)" not in out


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["notes"], ["notes"]),
        (["reminders"], ["reminders"]),
        (["checklist"], ["checklist"]),
        (["checklist", "notes"], ["notes", "checklist"]),
        (["reminders", "notes", "reminders"], ["notes", "reminders"]),
        (["checklist", "reminders", "notes"], SOURCE_NAMES),
    ],
)
def test_only_named_sources_run_in_fixed_order(
    private: Path,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    expected: list[str],
) -> None:
    for name in SOURCE_NAMES:
        write_export(private / "staging", f"{name}.json", b"old")
    before = _snapshot(private / "staging")
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert re.findall(r"^(\w+):", out, re.MULTILINE) == expected
    after = _snapshot(private / "staging")
    changed = {name for name in SOURCE_NAMES if after[f"{name}.json"][0] != b"old"}
    assert changed == set(expected)
    for name in set(SOURCE_NAMES) - changed:
        assert after[f"{name}.json"] == before[f"{name}.json"]


@pytest.mark.parametrize("relative", [False, True])
def test_private_dir_option_replaces_the_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: bool
) -> None:
    folder = tmp_path.resolve() / "elsewhere" / "exports"
    build_exports(folder)
    monkeypatch.setattr(command, "load_settings", _raiser(SystemExit("called")))
    monkeypatch.chdir(tmp_path)
    value = str(Path("elsewhere/exports")) if relative else str(folder)
    assert main(["--private-dir", value]) == 0
    assert len(list((folder / "staging").iterdir())) == 3
    assert not (tmp_path / "private").exists()


def test_removed_input_files_leave_staging(private: Path) -> None:
    main([])
    removed = {"notes": "NotesExport-2.txt", "reminders": "RemindersExport-2.txt"}
    for name, file in removed.items():
        assert file in {record["id"] for record in _load(private, name)["records"]}
        (private / name / file).unlink()
    assert main([]) == 0
    for name, file in removed.items():
        ids = {record["id"] for record in _load(private, name)["records"]}
        assert ids
        assert file not in ids


def test_module_runs_as_a_script(tmp_path: Path) -> None:
    folder = tmp_path / "exports"
    build_exports(folder)
    result = subprocess.run(
        [sys.executable, "-m", "miles.extract", "--private-dir", str(folder)],
        cwd=tmp_path,
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode("ascii").count("(written)") == 3


# Summary details


def test_singular_nouns_and_sorted_warning_codes(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _empty(private / "notes")
    write_export(
        private / "notes",
        "One.txt",
        b"# Example\nCreated: never\nModified: never\n\nIt\x92s",
    )
    assert main(["notes"]) == 0
    assert capsys.readouterr().out == (
        "notes: 1 file, 1 record, 0 skipped, 3 warnings"
        f" -> {_staging(private, 'notes')} (written)\n"
        "  date_unparsed: 2\n"
        "  encoding_repaired: 1\n"
    )


def test_suspect_date_columns_shows_the_number_of_columns(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_export(
        private / "sheets", checklist_name("31S2"), checklist_csv(suspect_rows())
    )
    assert main(["checklist"]) == 0
    # The general item counts as an item, but its block isn't a course.
    assert capsys.readouterr().out == (
        "checklist: 1 file, 1 course, 3 items, 0 skipped, 1 warning"
        f" -> {_staging(private, 'checklist')} (written)\n"
        "  suspect_date_columns: 5 columns\n"
    )


@pytest.mark.parametrize(("detail", "count"), [("1", "1 column"), ("many", "1")])
def test_suspect_date_columns_wording(detail: str, count: str) -> None:
    warning = StagingWarning(code="suspect_date_columns", file="x.csv", detail=detail)
    assert command._summarise_warnings([warning]) == [
        f"  suspect_date_columns: {count}"
    ]


def test_non_ascii_path_is_escaped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build_exports(tmp_path / "caf\u00e9")
    assert main(["notes", "--private-dir", str(tmp_path / "caf\u00e9")]) == 0
    out = capsys.readouterr().out
    assert out.isascii()
    assert "caf\\xe9" in out


def _fixture_strings(private: Path) -> set[str]:
    """Every string of the exports and staging that must not be printed."""
    strings = {
        path.name
        for name in INPUT_FOLDERS.values()
        for path in (private / name).iterdir()
    }
    strings |= {Path(name).stem for name in strings}
    for record in _load(private, "notes")["records"]:
        strings |= {record["title"], *record["body"].split("\n")}
        strings |= {line["text"] for line in record["lines"]}
    for record in _load(private, "reminders")["records"]:
        strings |= {record["title"], record["list"], *record["tags"]}
        strings |= set(record["notes"].split("\n"))
    for course in _load(private, "checklist")["courses"]:
        strings |= {course["code"] or "", *(item["label"] for item in course["items"])}
    return {value for value in strings if len(value) >= 4}


def test_output_holds_nothing_from_the_exports(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 0
    _add_bad_files(private)
    assert main([]) == 1
    forbidden = _fixture_strings(private)
    _empty(private / "notes")
    (private / "sheets" / checklist_name("31S2")).write_bytes(b" ")
    assert main([]) == 1

    hard_coded = {
        "Example note",
        "Example list",
        "exampletag",
        "ABCD123",
        "NotesExport",
        "RemindersExport",
        "Example checklist",
        "Unreadable",
    }
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.isascii()
    assert captured.out.count("FAILED") == 2
    assert len(forbidden) > 40
    found = {value for value in forbidden | hard_coded if value in captured.out}
    assert found == set()


# Skipped files and failures


def test_skipped_files_are_listed_and_exit_1_every_time(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _add_bad_files(private)
    for result in ("written", "unchanged"):
        assert main([]) == 1
        out = capsys.readouterr().out
        assert "notes: 11 files, 10 records, 1 skipped, 1 warning ->" in out
        assert "reminders: 6 files, 5 records, 1 skipped, 0 warnings ->" in out
        assert out.count(f"({result})") == 3
    assert _load(private, "notes")["skipped"] == [
        {"file": "Unreadable note.txt", "reason": "missing_header"}
    ]
    assert _load(private, "reminders")["skipped"] == [
        {"file": "Unreadable reminder.txt", "reason": "bad_layout"}
    ]


def _assert_only_failure(
    private: Path, out: str, name: str, reason: str, folder: Path
) -> None:
    """``name`` failed with one line and kept its old staging; the others ran."""
    lines = [line for line in out.split("\n") if line.startswith(f"{name}:")]
    assert lines == [f"{name}: FAILED {reason} in {folder}"]
    assert out.count("FAILED") == 1
    assert _staging(private, name).read_bytes() == b"old"
    for other in set(SOURCE_NAMES) - {name}:
        assert _load(private, other)["schema_version"] == 1
    assert len(list((private / "staging").iterdir())) == 3


@pytest.mark.parametrize("name", SOURCE_NAMES)
@pytest.mark.parametrize("missing", [True, False])
def test_source_without_input_fails_alone(
    private: Path, capsys: pytest.CaptureFixture[str], name: str, missing: bool
) -> None:
    write_export(private / "staging", f"{name}.json", b"old")
    folder = private / INPUT_FOLDERS[name]
    _empty(folder)
    if missing:
        folder.rmdir()
    else:
        write_export(folder, "other.md", b"x")
    assert main([]) == 1
    reason = "input folder not found" if missing else "no input files"
    _assert_only_failure(private, capsys.readouterr().out, name, reason, folder)


def test_missing_private_folder_creates_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 1
    assert capsys.readouterr().out.count("FAILED input folder not found") == 3
    assert not (tmp_path / "private").exists()


@pytest.mark.parametrize("name", SOURCE_NAMES)
@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (PermissionError(SECRET), "cannot read input files (PermissionError)"),
        (ValueError(SECRET), "unexpected error (ValueError)"),
    ],
)
def test_importer_exception_fails_only_its_source(
    private: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    error: Exception,
    reason: str,
) -> None:
    write_export(private / "staging", f"{name}.json", b"old")
    _replace_importer(monkeypatch, name, _raiser(error))
    assert main([]) == 1
    captured = capsys.readouterr()
    folder = private / INPUT_FOLDERS[name]
    _assert_only_failure(private, captured.out, name, reason, folder)
    assert SECRET not in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (PermissionError(SECRET), "cannot write staging file (PermissionError)"),
        (ValueError(SECRET), "unexpected error (ValueError)"),
    ],
)
def test_writer_exception_fails_only_its_source(
    private: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
    reason: str,
) -> None:
    write_export(private / "staging", "reminders.json", b"old")
    write = command.write_staging

    def failing_write(document: object, path: Path) -> str:
        if path.name == "reminders.json":
            raise error
        return write(document, path)

    monkeypatch.setattr(command, "write_staging", failing_write)
    assert main([]) == 1
    captured = capsys.readouterr()
    _assert_only_failure(
        private, captured.out, "reminders", reason, private / "staging"
    )
    assert SECRET not in captured.out
    assert captured.err == ""


def test_staging_path_that_is_a_folder_fails_only_its_source(
    private: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _staging(private, "notes").mkdir(parents=True)
    assert main([]) == 1
    out = capsys.readouterr().out
    # The exception class depends on the operating system.
    assert re.match(r"notes: FAILED cannot write staging file \(\w+Error\) in ", out)
    assert out.count("FAILED") == 1
    assert {path.name for path in (private / "staging").iterdir()} == {
        "notes.json",
        "reminders.json",
        "checklist.json",
    }


@pytest.mark.parametrize("content", [b"   ", b"\r\n", b" , \r\n , "])
def test_blank_checklist_never_replaces_staging(
    private: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    write_export(private / "staging", "checklist.json", b"old")
    write_export(private / "sheets", checklist_name("31S2"), content)
    assert main([]) == 1
    _assert_only_failure(
        private,
        capsys.readouterr().out,
        "checklist",
        "checklist has no courses",
        private / "sheets",
    )


# Exit code 2


@pytest.mark.parametrize(
    "argv",
    [
        ["sheets"],
        ["notes", "everything"],
        ["--force"],
        ["--private", "x"],
        ["--private-dir"],
        ["--private-dir", ""],
        ["--private-dir", "  "],
    ],
)
def test_bad_arguments(
    private: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    _forbid_work(monkeypatch)
    assert main(argv) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage: python -m miles.extract" in captured.err
    assert not (private / "staging").exists()


def test_help_returns_0(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["-h"]) == 0
    assert "--private-dir" in capsys.readouterr().out


def test_invalid_settings_are_named_without_their_values(
    private: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MILES_PORT", "abc")
    with monkeypatch.context() as patch:
        _forbid_work(patch)
        assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: invalid setting MILES_PORT (check the environment and .env)\n"
    )
    assert main(["--private-dir", str(private)]) == 0


def test_missing_repo_root_is_one_line(
    private: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _forbid_work(monkeypatch)
    monkeypatch.setattr(
        command, "find_repo_root", _raiser(RuntimeError("no checkout found"))
    )
    assert main([]) == 2
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "error: no checkout found\n")


@pytest.mark.parametrize(
    ("folder", "accepted"),
    [
        ("repo", False),
        ("repo/data/exports", False),
        ("repo/~/exports", False),
        ("repo/privateer/x", False),
        ("repo/private", True),
        ("repo/private/2031-01-example", True),
        ("repo/sub/private/x", True),
        ("elsewhere", True),
        ("repository/data", True),
    ],
)
def test_check_private_dir(tmp_path: Path, folder: str, accepted: bool) -> None:
    (tmp_path / "repo").mkdir()
    reason = check_private_dir(tmp_path / folder, tmp_path / "repo")
    if accepted:
        assert reason is None
    else:
        assert reason == (
            f"private folder {tmp_path / folder} is inside the repository but not "
            'under a folder named "private"; nothing was read or written'
        )


def test_a_private_folder_above_the_repo_does_not_count(tmp_path: Path) -> None:
    root = tmp_path / "private" / "repo"
    root.mkdir(parents=True)
    assert check_private_dir(root / "data", root) is not None


@pytest.mark.parametrize(
    ("setting", "option", "refused"),
    [
        ("", None, "."),
        ("data", None, "data"),
        (None, "data", "data"),
        (None, "private/../data", "data"),
    ],
)
def test_unignored_private_folder_is_refused_before_any_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    setting: str | None,
    option: str | None,
    refused: str,
) -> None:
    root = tmp_path.resolve() / "repo"
    folder = root / refused
    build_exports(folder)
    _forbid_work(monkeypatch)
    # Both modules, so that a relative setting resolves to the made-up root too.
    monkeypatch.setattr(config, "find_repo_root", lambda: root)
    monkeypatch.setattr(command, "find_repo_root", lambda: root)
    if setting is not None:
        monkeypatch.setenv("MILES_PRIVATE_DIR", setting)
    argv = [] if option is None else ["--private-dir", str(root / option)]
    assert main(argv) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: {check_private_dir(folder, root)}\n"
    assert not list(root.rglob("staging"))


@pytest.fixture
def made_up_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A made-up repo root with exports in ``data`` and in ``private``."""
    root = tmp_path.resolve() / "repo"
    build_exports(root / "data")
    build_exports(root / "private")
    monkeypatch.setattr(command, "find_repo_root", lambda: root)
    return root


def _assert_refused(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    folder: str,
) -> str:
    """The command refuses ``folder`` before any work. Returns the error line."""
    with monkeypatch.context() as patch:
        _forbid_work(patch)
        assert main(["--private-dir", folder]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")
    assert captured.err.count("\n") == 1
    assert not list(root.rglob("*.json"))
    return captured.err


def test_repo_root_is_recognised_by_identity_not_text(
    made_up_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Runs everywhere: ``alias`` stands in for another spelling of the root."""
    alias = tmp_path.resolve() / "alias"
    build_exports(alias / "private")
    samefile = os.path.samefile

    def same(first: Path, second: Path) -> bool:
        return samefile(made_up_root if first == alias else first, second)

    monkeypatch.setattr(config.os.path, "samefile", same)
    # Neither folder exists yet, so missing ancestors are skipped.
    folder = str(alias / "data" / "exports")
    error = _assert_refused(made_up_root, monkeypatch, capsys, folder)
    assert "is inside the repository" in error
    assert not (alias / "data").exists()
    assert main(["--private-dir", str(alias / "private")]) == 0


def _admin_share(path: Path) -> str:
    return f"\\\\localhost\\{path.drive[0]}$\\{path.relative_to(path.anchor)}"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows path spellings")
@pytest.mark.parametrize(
    "spell", [lambda path: f"\\\\?\\{path}", _admin_share], ids=["extended", "unc"]
)
def test_other_windows_spellings_of_the_repo(
    made_up_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    spell: Callable[[Path], str],
) -> None:
    if not os.path.isdir(spell(made_up_root)):
        pytest.skip("the administrative share isn't reachable")
    for name in ("data", "not there yet"):
        folder = spell(made_up_root / name)
        error = _assert_refused(made_up_root, monkeypatch, capsys, folder)
        assert "is inside the repository" in error
    assert main(["--private-dir", spell(made_up_root / "private")]) == 0
    assert len(list((made_up_root / "private" / "staging").iterdir())) == 3


def _link_folder(link: Path, target: Path) -> None:
    """Make ``link`` lead to ``target``. A junction needs no rights on Windows."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_staging_link_to_an_unignored_folder_is_refused(
    made_up_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    target = made_up_root / "data" / "staging"
    target.mkdir()
    private = made_up_root / "private"
    _link_folder(private / "staging", target)
    error = _assert_refused(made_up_root, monkeypatch, capsys, str(private))
    assert str(target) in error


@pytest.mark.parametrize("error", [PermissionError(SECRET), OSError(SECRET)])
def test_failed_folder_check_is_refused(
    made_up_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: OSError,
) -> None:
    monkeypatch.setattr(config.os.path, "samefile", _raiser(error))
    folder = str(made_up_root / "private")
    assert _assert_refused(made_up_root, monkeypatch, capsys, folder) == (
        "error: cannot check the settings and private folder "
        f"({type(error).__name__}); nothing was read or written\n"
    )


def test_missing_root_folder_is_not_taken_as_outside(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        check_private_dir(tmp_path / "repo" / "data", tmp_path / "repo")


def test_env_file_that_is_not_utf8_is_one_line(
    private: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_file = tmp_path / "invalid.env"
    env_file.write_bytes(b"MILES_PORT=secret\xff\n")
    monkeypatch.setattr(config, "default_env_file", lambda: env_file)
    _forbid_work(monkeypatch)
    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: the .env file is not valid UTF-8\n"


def test_gitignore_covers_the_folder_name_the_check_relies_on() -> None:
    lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").split("\n")
    assert f"{config.IGNORED_FOLDER}/" in lines


# The builder script


def test_builder_writes_a_set_that_imports_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path.resolve() / "exports"
    assert build_synthetic_exports.main([str(folder)]) == 0
    assert capsys.readouterr().out == f"wrote synthetic exports to {folder}\n"
    assert main(["--private-dir", str(folder)]) == 0
    records = _load(folder, "reminders")["records"]
    assert [record["list"] for record in records] == [
        "Example list",
        "Another list",
        "Example list",
        "Another list",
        "Recurring",
    ]
    assert records[2]["parent_id"] == records[0]["id"]
    assert len(records[0]["tags"]) > 1
    assert "\n" in records[2]["notes"]
    assert records[4]["repeat_unknown"]


def test_builder_refuses_a_folder_inside_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert build_synthetic_exports.REPO_ROOT == REPO_ROOT
    root = tmp_path.resolve() / "repo"
    monkeypatch.setattr(build_synthetic_exports, "REPO_ROOT", root)
    for folder in (root, root / "private"):
        assert build_synthetic_exports.main([str(folder)]) == 2
        assert capsys.readouterr().err.count("\n") == 1
    assert not root.exists()


@pytest.mark.parametrize("name", ["notes", "reminders", "sheets"])
def test_builder_refuses_a_folder_with_exports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    (tmp_path / name).mkdir()
    assert build_synthetic_exports.main([str(tmp_path)]) == 2
    assert capsys.readouterr().err.count("\n") == 1
    assert [path.name for path in tmp_path.iterdir()] == [name]


def test_builder_needs_a_folder(capsys: pytest.CaptureFixture[str]) -> None:
    assert build_synthetic_exports.main([]) == 2
    assert "folder" in capsys.readouterr().err
