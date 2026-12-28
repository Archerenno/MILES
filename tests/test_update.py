"""Tests for the offer to update, on made-up repositories. No window, no network."""

import os
import subprocess
import types
from pathlib import Path

import pytest

from miles import update, win32


def git(folder: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.com"]
    result = subprocess.run(
        ["git", *identity, *arguments],
        cwd=folder,
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def commit(folder: Path, name: str, text: str = "made up") -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    git(folder, "add", "-f", name)
    git(folder, "commit", "-q", "-m", f"change {name}")


def record_build(checkout: Path) -> None:
    path = checkout / update.BUILD_COMMIT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(git(checkout, "rev-parse", "HEAD") + "\n", encoding="ascii")


@pytest.fixture
def github(tmp_path: Path) -> Path:
    folder = tmp_path / "github"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    commit(folder, "src/app.py", "first")
    return folder


@pytest.fixture
def checkout(github: Path, tmp_path: Path) -> Path:
    """A clone of ``github`` that is up to date and built."""
    folder = tmp_path / "a checkout"
    git(tmp_path, "clone", "-q", str(github), str(folder))
    record_build(folder)
    return folder


def test_an_up_to_date_build_has_no_update(checkout: Path) -> None:
    assert not update.is_available(checkout)


@pytest.mark.parametrize(
    ("name", "available"),
    [
        ("src/app.py", True),
        ("frontend/src/main.tsx", True),
        ("uv.lock", True),
        ("frontend/src/ui/dates.test.ts", False),
        ("docs/guide.md", False),
        ("tests/test_app.py", False),
    ],
)
def test_only_a_change_to_the_app_is_an_update(
    name: str, available: bool, github: Path, checkout: Path
) -> None:
    commit(github, name, "second")
    assert update.is_available(checkout) is available


def test_a_pull_without_a_rebuild_is_still_an_update(
    github: Path, checkout: Path
) -> None:
    commit(github, "src/app.py", "second")
    git(checkout, "pull", "-q")
    assert update.is_available(checkout)
    record_build(checkout)
    assert not update.is_available(checkout)


def test_a_build_with_no_record_is_an_update(checkout: Path) -> None:
    (checkout / update.BUILD_COMMIT).unlink()
    assert update.is_available(checkout)


def test_another_branch_is_left_alone(github: Path, checkout: Path) -> None:
    commit(github, "src/app.py", "second")
    git(checkout, "switch", "-q", "-c", "feature")
    assert not update.is_available(checkout)


def test_a_checkout_with_its_own_commits_is_left_alone(
    github: Path, checkout: Path
) -> None:
    commit(github, "src/app.py", "second")
    commit(checkout, "src/other.py")
    assert not update.is_available(checkout)


def test_no_connection_means_no_update(github: Path, checkout: Path) -> None:
    commit(github, "src/app.py", "second")
    github.rename(github.with_name("gone"))
    assert not update.is_available(checkout)


@pytest.mark.parametrize(
    "error", [FileNotFoundError(), subprocess.TimeoutExpired("git", 5)]
)
def test_a_missing_or_slow_git_means_no_update(
    error: Exception, checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(update.subprocess, "run", fail)
    assert not update.is_available(checkout)


@pytest.fixture
def owner(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """The owner's answer, what they were asked, and the updates started."""
    owner = types.SimpleNamespace(available=True, answer=True, asked=[], started=[])

    def ask(text: str, *, in_front: bool) -> bool:
        owner.asked.append(in_front)
        return owner.answer

    monkeypatch.setattr(update, "is_available", lambda root: owner.available)
    monkeypatch.setattr(win32, "ask", ask)
    monkeypatch.setattr(
        update.subprocess, "Popen", lambda *args, **kw: owner.started.append((args, kw))
    )
    return owner


def test_no_update_asks_nothing(owner, tmp_path: Path) -> None:
    owner.available = False
    assert not update.offer(tmp_path, False)
    assert owner.asked == owner.started == []


def test_no_opens_the_version_there_is(owner, tmp_path: Path) -> None:
    owner.answer = False
    assert not update.offer(tmp_path, False)
    assert owner.asked == [True]
    assert owner.started == []


@pytest.mark.parametrize("minimised", [False, True])
def test_yes_starts_the_update(
    minimised: bool, owner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PSModulePath", "made-up")
    assert update.offer(tmp_path, minimised)
    assert owner.asked == [not minimised]
    [((command,), kwargs)] = owner.started
    script = command.index("-File")
    values = [str(update.SCRIPT), str(tmp_path), str(os.getpid())]
    assert command[script + 1 :] == values + ["-Minimised"] * minimised
    assert update.SCRIPT.is_file()
    assert "PSMODULEPATH" not in {name.upper() for name in kwargs["env"]}
