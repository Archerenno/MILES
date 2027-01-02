# Manual Garmin Table Testing (dev/test-only)

Covers the tables `garmin_run`, `garmin_run_correction` and `garmin_pull_state` and their revision `17ddf4b4fc3e` (#454, PR #493). Nothing in the app reads or writes them yet, so these rows write to them with SQL. No backend, Garmin key or network is needed. Every row makes its own new database in a temporary folder, with invented values. The general migration checks stay in [section 10](../TESTING_AND_EVALUATION.md#10-manual-migration-testing-devtest-only).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="$(uv run python -c 'import pathlib, tempfile; print(pathlib.Path(tempfile.gettempdir()).as_posix())')/miles-pr493"
rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOS'
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
os.environ.update(MILES_DB_PATH=str(HERE / "miles.db"), MILES_PRIVATE_DIR=str(HERE / "private"))

from alembic import command
from sqlalchemy import inspect, text

from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import alembic_config, migrate_to_head

settings = load_settings()
engine = create_db_engine(settings)
NOW = "'2031-01-01 00:00:00'"


def sql(statement):
    """Run one statement as the app would, with foreign keys on."""
    try:
        with engine.begin() as c:
            result = c.execute(text(statement))
            print(result.fetchall() if result.returns_rows else "ok")
    except Exception as error:
        print("refused:", error.orig)


def add(table, **values):
    names = ", ".join(["created_at", "updated_at", *values])
    sql(f"INSERT INTO {table} ({names}) VALUES ({', '.join([NOW, NOW, *map(repr, values.values())])})")


def run(activity_id=1, started_local="2031-03-04T10:00:00"):
    add("garmin_run", activity_id=activity_id, started_local=started_local, started_at="2031-03-04 09:00:00")


def correct(**values):
    add("garmin_run_correction", garmin_run_id=1, **values)


def state(**values):
    add("garmin_pull_state", last_partial=0, failure_count=0, **values)


def garmin_tables():
    print([name for name in sorted(inspect(engine).get_table_names()) if "garmin" in name])


if sys.argv[1] == "upgrade":
    config = alembic_config(settings)
    command.upgrade(config, "c67db60c36c0")
    add("day_off", day="2031-03-04")
    garmin_tables()
    for step, target in ((command.upgrade, "17ddf4b4fc3e"), (command.downgrade, "c67db60c36c0")):
        step(config, target)
        garmin_tables()
        sql("SELECT id, day, updated_at FROM day_off")
else:
    migrate_to_head(settings)

match sys.argv[1]:
    case "runs":
        run(9223372036854775807)
        sql("SELECT activity_id, typeof(activity_id) FROM garmin_run")
        run(9223372036854775807)
        run(2, "2031-03-04 10:00")
    case "limits":
        run()
        for name in ("distance_m", "duration_s", "pace_s_per_km"):
            correct(**{name: 0})
        correct(elevation_gain_m=-1)
        for name in ("average_hr", "max_hr"):
            correct(**{name: 0})
            correct(**{name: 301})
        correct(started_local="10:00")
        correct(elevation_gain_m=0, average_hr=1, max_hr=300)
    case "one":
        run()
        correct(distance_m=5000)
        correct(duration_s=1500)
        sql("DELETE FROM garmin_run")
        sql("SELECT garmin_run_id, distance_m, duration_s FROM garmin_run_correction")
    case "state":
        state(last_error="other")
        state(last_error="unreachable")
        state()
        sql("DELETE FROM garmin_pull_state")
        state()
        sql("SELECT id, last_error FROM garmin_pull_state")
    case "loose":
        run(1, "2031-99-99T99:99:99")
engine.dispose()
EOS
echo ready
```

When finished: `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Upgrading adds only the three Garmin tables and changes no existing row, and the revision can be undone | `uv run python "$W/check.py" upgrade` | Six lines: `ok`, `[]`, `['garmin_pull_state', 'garmin_run', 'garmin_run_correction']`, `[(1, '2031-03-04', '2031-01-01 00:00:00')]`, `[]`, then `[(1, '2031-03-04', '2031-01-01 00:00:00')]` again | cli |
| 2 | The largest 64-bit activity id is stored exactly. The same activity twice, and a start time in another form, are refused | `uv run python "$W/check.py" runs` | Four lines: `ok`, `[(9223372036854775807, 'integer')]`, `refused: UNIQUE constraint failed: garmin_run.activity_id`, `refused: CHECK constraint failed: ck_garmin_run_started_local_form` | cli |
| 3 | A corrected value outside its limits is refused, but a climb of 0 and heart rates of 1 and 300 are accepted | `uv run python "$W/check.py" limits` | Eleven lines: `ok`, nine starting `refused: CHECK constraint failed: ck_garmin_run_correction_` and ending, in order, `distance_m_positive`, `duration_s_positive`, `pace_s_per_km_positive`, `elevation_gain_m_not_negative`, `average_hr_range` twice, `max_hr_range` twice and `started_local_form`, then `ok` | cli |
| 4 | A run has at most one correction, and a run with a correction can't be deleted | `uv run python "$W/check.py" one` | Five lines: `ok` twice, `refused: UNIQUE constraint failed: garmin_run_correction.garmin_run_id`, `refused: FOREIGN KEY constraint failed`, `[(1, 5000.0, None)]` | cli |
| 5 | The pull state holds one row and only the listed errors, and can be made again after it is deleted | `uv run python "$W/check.py" state` | Six lines: `refused: CHECK constraint failed: ck_garmin_pull_state_last_error_valid`, `ok`, `refused: CHECK constraint failed: ck_garmin_pull_state_single_row`, `ok` twice, `[(1, None)]` | cli |
| 6 | Known limit: the database accepts a start time in the right form that isn't a real date | `uv run python "$W/check.py" loose` | One line: `ok` | cli |
