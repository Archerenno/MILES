"""Run the real MILES app with a fake Claude, for checking Chat by hand.

Run ``npm run fake-claude``, or ``npm run fake-claude -- --help`` for the options.
The database and the private folder are new ones in the computer's temporary
folder, the system document and every other value are invented, and nothing is
sent to Claude or billed. Feedback notes go to a fake ``gh``, so no issue is made.
"""

import argparse
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import uvicorn
from sqlmodel import Session

from fake_claude import FakeClaudeClient, make_reply
from miles.ai.ask import Choice, raise_question
from miles.ai.client import AIUnavailable, Reply, Turn
from miles.ai.service import MODELS
from miles.api import create_app
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.ai_call import AICall
from miles.db.migrate import migrate_to_head
from miles.server import HOST, SHUTDOWN_TIMEOUT, PortUnavailableError, bind_socket

REPO_ROOT = Path(__file__).resolve().parent.parent

CANNED_REPLY = "This is a canned reply from the fake Claude. Nothing was sent anywhere."
FAIL_WORDS = "please fail"
"""A message holding this fails every other time, so retry can be checked."""

CAP_NZD = Decimal("30")
NZD_PER_USD = Decimal("1.90")
SPEND_PERCENTS = (14, 80, 100)
SHORT_TIMEOUT = timedelta(seconds=60)
FAKE_GH = Path(__file__).resolve().parent / "fake_gh.py"
GH_MODES = ("ok", "signed-out", "offline", "lost", "missing")
BAD_KEY = "invented key with spaces"
"""Malformed on purpose: MILES builds no client from it, so it goes nowhere."""

DOCUMENT = """\
# The lighthouse keeper's handbook (invented)

Every word here is made up, for trying MILES out.

## Gears

- Tortoise: polish the brass slowly, one window at a time.
- Heron: trim the wicks and write up the tide log.
- Kite: everything at once, only while a storm is due.

## Tides

The log is filled in after the morning bell.

## Ferns

The three ferns on the stairs are watered on odd days.
"""


class UnsafeFolder(Exception):
    """The script won't run there. The message says why."""


class CannedClaude(FakeClaudeClient):
    """Answers every message with the same reply."""

    def __init__(self, delay: float = 0) -> None:
        super().__init__()
        self._delay = delay
        self._marked_calls = 0

    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        super().send(
            model=model, system=system, messages=messages, max_tokens=max_tokens
        )
        if FAIL_WORDS in messages[-1].text.lower():
            self._marked_calls += 1
            if self._marked_calls % 2:
                raise AIUnavailable("unreachable", "MadeUpFailure", may_be_billed=False)
        time.sleep(self._delay)
        return make_reply(CANNED_REPLY)


def check_temporary(path: Path) -> None:
    """Raise :class:`UnsafeFolder` unless ``path`` really is a temporary place.

    Links are followed first. It must be below the computer's temporary folder
    and outside this checkout, whose ``private/`` may hold real data.
    """
    resolved = path.resolve()
    temporary = Path(tempfile.gettempdir()).resolve()
    if resolved == temporary or not resolved.is_relative_to(temporary):
        raise UnsafeFolder(f"{path} is not inside the temporary folder {temporary}")
    if resolved.is_relative_to(REPO_ROOT):
        raise UnsafeFolder(f"{path} is inside this checkout")


def fake_gh_command(folder: Path, mode: str = "ok") -> tuple[str, ...]:
    """A stand-in for ``gh`` that keeps its made-up issues in ``folder``.

    Without one, a feedback note sent from a script would make a real, public
    issue. ``missing`` is as if ``gh`` weren't installed.
    """
    check_temporary(folder)
    if mode == "missing":
        return (str(folder / "no-gh"),)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mode").write_text(mode, encoding="utf-8")
    return (sys.executable, str(FAKE_GH), str(folder))


def fake_settings(
    db_path: Path,
    private_dir: Path,
    *,
    port: int,
    hard_stop: bool = False,
    bad_key: bool = False,
) -> Settings:
    """Settings that take nothing about data, keys or spend from the environment.

    Raises :class:`UnsafeFolder` unless both paths are temporary.
    """
    check_temporary(db_path)
    check_temporary(private_dir)
    check_temporary(private_dir / "systems" / "active-system.md")
    return Settings(
        db_path=db_path,
        private_dir=private_dir,
        port=port,
        anthropic_api_key=BAD_KEY if bad_key else None,
        ai_monthly_cap_nzd=CAP_NZD,
        ai_hard_stop=hard_stop,
        ai_nzd_per_usd=NZD_PER_USD,
        icloud_username=None,
        icloud_app_password=None,
        backup_dir=None,
        backup_passphrase=None,
        garmin_api_key=None,
        garmin_key_expires=None,
    )


def prepare(settings: Settings, *, questions: bool, spend: int | None) -> None:
    """Write the invented document, the database and what the options ask for."""
    document = settings.private_dir / "systems" / "active-system.md"
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text(DOCUMENT, encoding="utf-8")
    migrate_to_head(settings)
    engine = create_db_engine(settings)
    try:
        if questions:
            _raise_questions(engine)
        if spend is not None:
            with Session(engine) as session:
                session.add(_spend_row(spend))
                session.commit()
    finally:
        engine.dispose()


def _raise_questions(engine) -> None:
    breaks = [
        Choice("long", "Two hours"),
        Choice("short", "One hour"),
        Choice("none", "No break"),
    ]
    raise_question(
        engine,
        source="made_up",
        prompt="How long a break before polishing the lamp?",
        choices=breaks,
    )
    raise_question(
        engine, source="made_up", prompt="What should the tide log say today?"
    )
    raise_question(
        engine,
        source="made_up",
        prompt="Water the ferns now? This one times out.",
        choices=[Choice("yes", "Yes"), Choice("no", "No")],
        timeout=SHORT_TIMEOUT,
        default="no",
    )


def _spend_row(percent: int) -> AICall:
    """One invented call that cost ``percent`` of the cap this month."""
    nzd_micros = int(CAP_NZD * percent * 10_000)
    return AICall(
        request_type="chat",
        origin="owner",
        essential=True,
        model=MODELS["standard"],
        outcome="ok",
        input_tokens=0,
        cache_write_5m_tokens=0,
        cache_write_1h_tokens=0,
        cache_read_tokens=0,
        output_tokens=0,
        cost_usd_micros=int(nzd_micros / NZD_PER_USD),
        cost_nzd_micros=nzd_micros,
        cost_is_estimate=False,
        nzd_per_usd=NZD_PER_USD,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fake-claude",
        description="Run MILES with a fake Claude, on a temporary database.",
    )
    parser.add_argument("--port", type=int, default=8765, help="default: 8765")
    parser.add_argument(
        "--folder",
        type=Path,
        help="a new or empty folder inside the temporary folder (default: a new one)",
    )
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument(
        "--no-key", action="store_true", help="start as if no Claude key is set"
    )
    keys.add_argument(
        "--bad-key",
        action="store_true",
        help="start as if the Claude key is malformed",
    )
    parser.add_argument(
        "--questions",
        action="store_true",
        help="raise a choice, a free-text and a 60-second question",
    )
    parser.add_argument(
        "--spend",
        type=int,
        choices=SPEND_PERCENTS,
        help="this month's spend, as a percentage of the cap",
    )
    parser.add_argument(
        "--gh",
        choices=GH_MODES,
        default="ok",
        help="how the fake gh that feedback notes go to behaves (default: ok)",
    )
    parser.add_argument(
        "--hard-stop", action="store_true", help="turn the hard stop on"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0,
        metavar="SECONDS",
        help="delay each canned reply by that many seconds (default: 0)",
    )
    return parser


def _new_folder(folder: Path | None) -> Path:
    if folder is None:
        folder = Path(tempfile.mkdtemp(prefix="miles-fake-"))
    check_temporary(folder)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise UnsafeFolder(f"{folder} is not a new or empty folder")
    folder.mkdir(parents=True, exist_ok=True)
    return folder.resolve()


def main(argv: Sequence[str] | None = None) -> int:
    """Serve until interrupted, and return the exit code."""
    args = _build_parser().parse_args(argv)
    try:
        folder = _new_folder(args.folder)
        settings = fake_settings(
            folder / "miles.db",
            folder / "private",
            port=args.port,
            hard_stop=args.hard_stop,
            bad_key=args.bad_key,
        )
        # The port comes before the database, as in "miles serve".
        with bind_socket(settings.port) as sock:
            prepare(settings, questions=args.questions, spend=args.spend)
            no_client = args.no_key or args.bad_key
            claude = None if no_client else CannedClaude(args.delay)
            app = create_app(
                settings,
                claude_client=claude,
                gh_command=fake_gh_command(folder / "gh", args.gh),
            )
            config = uvicorn.Config(
                app,
                host=HOST,
                port=settings.port,
                timeout_graceful_shutdown=SHUTDOWN_TIMEOUT,
            )
            print(f"Fake Claude: nothing is sent or billed. Folder: {folder}")
            print(f"MILES is at http://{HOST}:{settings.port} (Ctrl+C to stop)")
            sys.stdout.flush()
            uvicorn.Server(config).run(sockets=[sock])
    except (UnsafeFolder, PortUnavailableError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
