"""Run the real MILES app with the real Claude on invented data, for testing Chat.

Run ``npm run real-claude``. Every message is billed to the owner's Claude key. The
key is the only thing taken from the main checkout's ``.env``, and it is never
printed. The database, the private folder and the system document are invented, as
in ``fake_claude_server``, so none of the owner's own data is sent or shown.

All runs in a month share one small budget. Each run starts from what the earlier
ones spent, and MILES refuses every call once the budget is used up.
"""

import argparse
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import uvicorn
from pydantic import SecretStr
from sqlmodel import Session

from fake_claude_server import (
    NZD_PER_USD,
    REPO_ROOT,
    UnsafeFolder,
    check_temporary,
    fake_gh_command,
    fake_settings,
    prepare,
)
from miles.ai.budget import month_spend_nzd_micros
from miles.ai.service import MODELS
from miles.api import create_app
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.ai_call import AICall
from miles.server import HOST, SHUTDOWN_TIMEOUT, PortUnavailableError, bind_socket

CAP_NZD = Decimal("3")
"""For all runs in a month together. The call that reaches it can go a little over."""


class NoKey(Exception):
    """There is no Claude key to use."""


def main_checkout_env() -> Path:
    """The main checkout's ``.env``. A worktree doesn't have one of its own."""
    listed = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout
    return Path(listed.splitlines()[0].removeprefix("worktree ")) / ".env"


def read_key(env_file: Path) -> SecretStr:
    """The Claude key, and nothing else, from the environment or ``env_file``."""
    key = Settings(_env_file=env_file).anthropic_api_key
    if key is None:
        raise NoKey(f"MILES_ANTHROPIC_API_KEY is not set in {env_file}")
    return key


def runs_folder() -> Path:
    """Where every run keeps its database, so that the next can read its spend."""
    return Path(tempfile.gettempdir()) / "miles-real-claude"


def real_settings(folder: Path, *, port: int, key: SecretStr) -> Settings:
    """The fake server's settings, with the real key and the small hard cap."""
    settings = fake_settings(
        folder / "miles.db", folder / "private", port=port, hard_stop=True
    )
    return settings.model_copy(
        update={"anthropic_api_key": key, "ai_monthly_cap_nzd": CAP_NZD}
    )


def spent_so_far(runs: Path) -> int:
    """This month's spend by all runs, in millionths of an NZ dollar.

    Every run starts with the spend before it, so the highest total covers them all.
    """
    totals = [0]
    for database in runs.glob("*/miles.db"):
        engine = create_db_engine(
            fake_settings(database, database.parent / "private", port=8765)
        )
        try:
            totals.append(month_spend_nzd_micros(engine))
        finally:
            engine.dispose()
    return max(totals)


def carry_over(settings: Settings, nzd_micros: int) -> None:
    """Log the earlier runs' spend in this run's database, as one call."""
    if not nzd_micros:
        return
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            session.add(
                AICall(
                    request_type="earlier_runs",
                    origin="owner",
                    essential=True,
                    model=MODELS["standard"],
                    outcome="ok",
                    cost_usd_micros=int(nzd_micros / NZD_PER_USD),
                    cost_nzd_micros=nzd_micros,
                    cost_is_estimate=True,
                    nzd_per_usd=NZD_PER_USD,
                )
            )
            session.commit()
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    """Serve until interrupted, and return the exit code."""
    parser = argparse.ArgumentParser(
        prog="real-claude",
        description="Run MILES with the real Claude, on invented data. Costs money.",
    )
    parser.add_argument("--port", type=int, default=8775, help="default: 8775")
    args = parser.parse_args(argv)
    try:
        key = read_key(main_checkout_env())
        runs = runs_folder()
        check_temporary(runs)
        runs.mkdir(exist_ok=True)
        # The port comes before the database, as in "miles serve".
        with bind_socket(args.port) as sock:
            spent = spent_so_far(runs)
            folder = Path(tempfile.mkdtemp(dir=runs))
            settings = real_settings(folder, port=args.port, key=key)
            prepare(settings, questions=False, spend=None)
            carry_over(settings, spent)
            config = uvicorn.Config(
                create_app(settings, gh_command=fake_gh_command(folder / "gh", "ok")),
                host=HOST,
                port=settings.port,
                timeout_graceful_shutdown=SHUTDOWN_TIMEOUT,
            )
            print("REAL Claude: every message is billed to the owner's key.")
            print(f"Spent this month: NZ${spent / 1_000_000:.2f} of NZ${CAP_NZD}")
            print(f"Folder: {folder}")
            print(f"MILES is at http://{HOST}:{settings.port} (Ctrl+C to stop)")
            sys.stdout.flush()
            uvicorn.Server(config).run(sockets=[sock])
    except (NoKey, UnsafeFolder, PortUnavailableError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
