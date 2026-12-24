# The `miles.tasks` package: clock, runtime, error type and guards

Issue: #180 (T2 of epic #6, ML-05 tasks core). Milestone: M2. Depends on: nothing.
Scope: `plan/epics/issue-6-tasks-core/scope.md` §2.3, §3.1, §3.3 point 5, §3.4 "Today", §3.9 "Errors from the service", §6.3 item 10.
Branch: `feat/issue-180-tasks-package`, from `origin/main` at `31e75d5`, with `main` merged in on 2026-12-24.

## Problem statement

ML-05 puts all task logic in a new service package, `miles.tasks`, that later features (#7, #70) call without HTTP. Nothing of it exists yet. Three things have to be on `main` before any task logic is written, because every later task of the epic leans on them:

- **A single source of "today".** MILES has timestamps in UTC only. The owner's day starts about half a day before the UTC day, so the UTC date would show tasks as due or overdue on the wrong day (scope §6.3 item 10). Every date-driven rule of the epic (due, overdue, catch-up, "behind") must read one clock that tests can fix.
- **One lock for task requests.** Routes run in worker threads, and reordering reads then writes positions. The epic's answer is one request at a time (scope §3.3 point 5), and the lock needs a home.
- **The package's rules, enforced from its first commit.** The import rule for service packages, and the rule that only the clock reads the system time, are worth little if they are added after the code they constrain.

This task creates the package with only the parts that need no table, plus the guards. It adds no behaviour the owner can see.

## Requirements

### Functional

1. `src/miles/tasks/` is an importable package. Importing it, or any of its modules, builds nothing: no clock, no lock, no runtime, no settings.
2. `miles.tasks.clock.Clock` is the default clock:
   - `now()` returns the current instant as an aware UTC `datetime`, taken from `miles.db.base.utc_now`, looked up on the module at each call so that a test's patch of `miles.db.base.utc_now` takes effect.
   - `today()` returns a `date`: `now()` converted to the clock's zone. The zone is the computer's own, through `astimezone()` with no zone, so a day starts at local midnight.
   - `Clock(zone=None)` accepts an optional `tzinfo`. `None`, the only value production code uses, means the computer's zone. Tests pass a fixed offset.
   - If `utc_now` returns a naive value, `now()` raises `ValueError` and doesn't guess a zone.
3. `miles.tasks.clock.FixedClock` is a `Clock` whose answers are set by hand and never read the system time or `utc_now`:
   - `FixedClock(today, now=None)`. `now` defaults to 12:00 UTC on `today`. A naive `now` raises `ValueError`; an aware one is returned as UTC.
   - `move_to(today, now=None)` changes both, with the same default and check.
   - `today` and `now` are independent, so no zone is involved.
4. `miles.tasks.runtime.TasksRuntime(clock=None)` holds exactly two things: `clock` (the given one, or a new default `Clock`) and `lock`, one `threading.Lock` created with the runtime. Two runtimes have different locks.
5. `miles.tasks.errors.TaskError` is the package's one error type. It is an `Exception` carrying `status` (int), `code` (snake_case string) and `detail` (one sentence). `str(error)` is the detail. It imports nothing from FastAPI.
6. `tests/test_tasks_imports.py` enforces that, from MILES, `miles.tasks` imports only `miles.config`, `miles.db`, `miles.activity` and itself, and never `fastapi`, `starlette` or `webview`, at any depth, and proves the guard with planted offenders.
7. `tests/test_api_imports.py` allows `miles.api` to import `miles.tasks`: the name is added to `_is_allowed` and to the cases of `test_api_import_rule`.
8. A time guard test fails if any file in `src/miles/tasks/` other than `clock.py`, or `src/miles/api/tasks.py` or `src/miles/api/checklists.py` once they exist, reads the time directly: `date.today`, `datetime.today`, `datetime.now`, `datetime.utcnow` or `utc_now`. It proves itself with planted offenders.
9. `tests/conftest.py` gains a `fixed_clock` fixture and the date it is fixed to.
10. "Backend conventions" (`docs/conventions/backend.md`, moved there from the README on `main`) and `docs/architecture.md` (dependency rule and table, "Where code goes", "Service packages") name `miles.tasks` and say that "today" comes from the clock.

### Non-functional

- **Determinism (hard rule 2).** Nothing in `miles.tasks` outside `clock.py` can observe the system time, so task rules depend only on stored data and the clock they are handed. A test enforces it.
- **No coupling to a front end.** No `fastapi`, `starlette` or `webview` import; the package runs with no window and no request.
- **Privacy.** `TaskError.detail` is a fixed sentence that never quotes a value the owner typed (the rule of #109's error body). Tests use synthetic values only. Nothing reads `private/` or `.env`.
- **Tests are machine-independent.** No test depends on the real date or the machine's time zone, and all pass on CI (Linux, normally UTC) and on Windows.
- **No new dependency, no setting.** `pyproject.toml`, `uv.lock`, `src/miles/config.py`, `.env.example` and `tests/test_config.py` don't change. No `tzdata`, no named zone.
- **Hard rule 7 (manual steps).** This task has no manual step and no UI, so there is nothing to make faster and no shortcut to register.
- **Performance.** Not relevant: `today()` is one conversion, and the lock is uncontended until T11 uses it.

## Proposed implementation

### New files

**`src/miles/tasks/__init__.py`**: a docstring only, in the style of `src/miles/ai/__init__.py`. It states the import rule and its guard file, that nothing is built at import time (import from the submodules), and that only `clock` reads the time, with the guard file's name. No re-exports.

**`src/miles/tasks/clock.py`**

```text
class Clock:
    __init__(self, zone: tzinfo | None = None)
    now(self) -> datetime      # aware UTC, from base.utc_now()
    today(self) -> date        # self.now().astimezone(self._zone).date()

class FixedClock(Clock):
    __init__(self, today: date, now: datetime | None = None)
    move_to(self, today: date, now: datetime | None = None) -> None
    now(self) -> datetime
    today(self) -> date
```

- It imports the module, `from miles.db import base`, and calls `base.utc_now()` inside `now()`. Importing the function by name would freeze it and defeat the patch every other test already uses (`monkeypatch.setattr(base, "utc_now", ...)`, as in `tests/test_db_base.py`).
- `datetime.astimezone(None)` is the same as `astimezone()` with no argument, so one code path serves the default and the tests.
- `FixedClock` doesn't call `Clock.__init__`'s zone logic and overrides both methods, so it can't fall through to the system time.

**`src/miles/tasks/runtime.py`**: `TasksRuntime`, a small plain class with `clock` and `lock` set in `__init__`. Its docstring records the contract T11 relies on: every tasks and checklists request takes `lock` before its first read and releases it after its commit, and the lock is a plain `threading.Lock`, not an `RLock`.

**`src/miles/tasks/errors.py`**: `TaskError(status, code, detail)`, calling `super().__init__(detail)`. Its docstring says the detail is a fixed sentence with no input value, and that `miles.api` turns it into the MILES error body (T11). No code constants and no subclasses: later tasks pass the codes scope §3.9 names.

**`tests/test_tasks_clock.py`**

- Local midnight, fixed offsets (the issue's first acceptance point). Parametrised over `timezone(timedelta(hours=13))` and `timezone(timedelta(hours=-5))`: with `base.utc_now` patched to one second before and one second after that zone's midnight of 2031-06-03, `Clock(zone).today()` is 2031-06-02 and then 2031-06-03. In both cases the UTC date is the same on either side of the change (2031-06-02 for +13, 2031-06-03 for -5), and the test asserts that too, so it shows the change is at local midnight and not at UTC midnight on any machine.
- Default zone. `datetime(2031, 6, 3).astimezone()` is local midnight on the machine running the test. With `utc_now` patched to one second either side of it, `Clock().today()` changes from 2031-06-02 to 2031-06-03. This passes in every zone, because the expected instant is derived from the same machine zone, and it proves `None` means the computer's zone.
- `now()` returns the patched instant, is aware, and has a zero UTC offset, including when the patch returns an aware value in another offset. A naive patched value raises `ValueError`.
- `FixedClock`: returns what it was given; the default `now` is 12:00 UTC on `today`; `move_to` changes both; a naive `now` raises; an aware non-UTC `now` comes back as the same instant in UTC; with `base.utc_now` patched to raise, both methods still answer (it never reads the time).
- `FixedClock` is a `Clock` (`isinstance`), so anything typed for `Clock` accepts it.

**`tests/test_tasks_runtime.py`**

- The default clock is a `Clock` and not a `FixedClock`; a given clock is kept as the same object.
- `lock` is not held after construction, and two runtimes hold different locks.
- The lock can be released by a thread other than the one that took it (acquire in the test thread, release in a `threading.Thread`, join, assert not locked). This pins the plain-lock decision in "Design notes".
- While the lock is held, `acquire(blocking=False)` from another thread fails.
- Nothing is built at import time: after importing `miles.tasks`, `miles.tasks.clock`, `miles.tasks.runtime` and `miles.tasks.errors`, no module attribute is an instance of `Clock`, `TasksRuntime` or the lock type.

**`tests/test_tasks_errors.py`**: `TaskError(409, "stale_order", "<synthetic sentence>")` exposes the three attributes, `str()` is the detail, and it is an `Exception` that `pytest.raises` catches.

**`tests/test_tasks_imports.py`**: a copy of `tests/test_ai_imports.py` down to and including `test_importing_ai_loads_no_http_window_or_higher_layer`, with the Claude SDK and `httpx` tests left out. Differences:

- `TASKS_PACKAGE = SRC / "miles" / "tasks"`; `ALLOWED_MILES = ("miles.config", "miles.db", "miles.activity", "miles.tasks")`. `miles.privatefiles` is not allowed here, unlike in the other service packages (see the assumptions).
- The planted cases write into a temporary `miles/tasks/_tmp.py` and add, to the list copied from the AI guard: `import miles.ai`, `from miles.ai import pricing`, `from ..ai import pricing`, `from miles import ai`, `from miles.privatefiles import check_private_dir`, `from miles.calendar import localtime`, `from miles.timer import runs`.
- The allowed case imports from `miles.config`, `miles.db`, `miles.activity`, `miles.tasks`, a relative sibling (`from . import clock`) and the standard library.
- The subprocess test imports `miles.tasks`, `miles.tasks.clock`, `miles.tasks.runtime` and `miles.tasks.errors`, and asserts none of `fastapi`, `starlette`, `miles.api`, `miles.cli`, `miles.server`, `miles.desktop`, `webview`, `miles.ai`, `miles.calendar` or `miles.timer` is in `sys.modules`.

**`tests/test_tasks_time_guard.py`**

- `guarded_files(root)` returns every `*.py` under `root/miles/tasks` except `clock.py`, plus `root/miles/api/tasks.py` and `root/miles/api/checklists.py` when they exist.
- `time_reads(path, root)` parses the file with `ast` and returns `"<relative path>: <what>"` for each direct read of the time. It first collects the file's names for the `datetime` module, the `datetime` class and the `date` class from its import statements, including `as` aliases, then reports:
  - an attribute access `today`, `now` or `utcnow` on one of those names (so `date.today`, `datetime.now`, `datetime.datetime.now`, `dt.date.today` after `import datetime as dt`, and `D.now` after `from datetime import datetime as D`), whether or not it is called;
  - any name or attribute `utc_now`, and any import of it (`from miles.db.base import utc_now`, `from miles.db import utc_now`, `base.utc_now`).
  - It doesn't report `clock.today()` or `runtime.clock.now()`: an attribute on any other name is the intended use.
- Tests:
  - The real tree: `guarded_files(SRC)` is not empty, and no guarded file has a time read.
  - `clock.py` is excluded by `guarded_files(SRC)`, and `time_reads` on the real `clock.py` does report `utc_now`. So the exemption is needed, and the guard can see the real thing.
  - Planted offenders, parametrised, each written to a temporary `miles/tasks/_tmp.py` and each reported exactly once per read: `date.today()`, `datetime.now(UTC)`, `datetime.utcnow()`, `datetime.today()`, `datetime.datetime.now()`, the two alias forms above, `from miles.db.base import utc_now`, `base.utc_now()`, a read inside a function body, and a bare reference without a call (`default_factory=date.today`).
  - Planted clean code is not reported: `clock.today()`, `runtime.clock.now()`, `date(2031, 6, 3)`, `datetime.combine(...)`, `timedelta(days=1)`.
  - File selection on a temporary tree: a planted `miles/api/tasks.py` and `miles/api/checklists.py` are guarded, `miles/api/health.py` is not, `miles/tasks/clock.py` is not, and a file in a sub-folder of `miles/tasks` is.

### Changed files

**`tests/test_api_imports.py`**: add `"miles.tasks"` to the tuple in `_is_allowed`, and to `test_api_import_rule` the cases `("miles.tasks", True)`, `("miles.tasks.clock.Clock", True)` and `("miles.tasksx", False)`. Nothing else in the file changes.

**`tests/conftest.py`**: `from datetime import date` and `from miles.tasks.clock import FixedClock` among the imports; a module constant `FIXED_TODAY = date(2031, 6, 3)`; and

```text
@pytest.fixture
def fixed_clock() -> FixedClock:
    """A clock fixed at FIXED_TODAY, 12:00 UTC. Move it with move_to."""
```

placed after the `free_port` fixture. The autouse fixture and the module docstring aren't touched (see "Work in flight").

**`docs/conventions/backend.md`** (the README keeps `main`'s short form)

- The "API" bullet: name `miles.tasks` with its guard `tests/test_tasks_imports.py`, and say it doesn't allow `miles.privatefiles`.
- A new bullet, "Today and the clock", after "API": task code gets "today" and "now" only from a `Clock` in `miles.tasks.clock`; today is the date in the computer's own time zone and the day starts at local midnight; there is no time zone setting; no other file in `miles.tasks`, and no task route, may call `date.today`, `datetime.now` or `utc_now` (`tests/test_tasks_time_guard.py`); tests use the `fixed_clock` fixture or `FixedClock`, never the real date.

**`docs/architecture.md`**

- "Dependency rule": the sentence names the service layer's packages, `miles.tasks` among them. A new table row: `miles.tasks` | `miles.config`, `miles.db`, `miles.activity`; never `fastapi`, `starlette` or `webview` | `tests/test_tasks_imports.py`. The `miles.api` row gains `miles.tasks`.
- "Where code goes": the service row names `src/miles/tasks/` beside `src/miles/ai/`. Two new rows: "Today's date, or the current time, in task code" goes through "a `Clock` from `miles.tasks.clock`, handed in; never `date.today`, `datetime.now` or `utc_now`", and "An error a task rule raises" is "`TaskError` from `miles.tasks.errors` (status, code, fixed sentence)".
- "Service packages": a paragraph on `miles.tasks`. It holds the clock, `TasksRuntime` (one clock and one lock per app; wired into the app by a later task) and `TaskError`; it may import `miles.activity` but, unlike the other services, not `miles.privatefiles`; "today" is the local date from the clock and only `clock.py` reads the time, enforced by `tests/test_tasks_time_guard.py`; the default clock sits on `miles.db.base.utc_now`, so patching that still controls it.
- "Test isolation": add `fixed_clock` to the list of fixtures.

### Key decisions

- **One concrete `Clock` with a `FixedClock` subclass**, not a `Protocol` with two implementations. There is no type checker in `npm run check`, and a base class gives `isinstance` and one name to annotate with.
- **`zone` is a constructor argument, not a setting.** It exists so the midnight rule can be tested on CI, which runs in UTC, where local and UTC midnight are the same instant. `datetime.astimezone()` can't be redirected on Windows (there is no `time.tzset`). PR #210 (`miles.ai.budget`, issue #91) and the calendar scope (§3.4, "`None` means the computer's zone") use the same shape, so the three read alike.
- **`FixedClock` lives in `src/`, not in `tests/`.** T11 passes a fixed clock through `create_app(clock=...)`, and the manual-check start script of scope §3.12 takes an optional fixed date.
- **A plain `threading.Lock`.** See "Design notes".
- **The time guard is its own file,** not part of `tests/test_tasks_imports.py`, because it covers two files in `miles.api` as well and later tasks (T11, T14) rely on it by name.
- **The guard follows import aliases** but not assignments (`d = date`) or `getattr`. Those would be deliberate evasion, which review catches; an alias is an ordinary habit.

### Alternatives rejected

- **A shared local-time helper used by tasks, the AI budget and the calendar.** Each needs "the computer's zone", and each has a few lines for it. Sharing them needs a home below the service layer (`miles.db` or a new module) and a change to code on two unmerged branches. A service package can't import a sibling. The duplication is three lines; revisit if a fourth copy appears.
- **`time.tzset` or a `TZ` variable in tests.** Not available on Windows, where the owner develops.
- **A `Protocol` for the clock.** Nothing checks it.
- **`RLock`, or a context-manager wrapper on the runtime.** See "Design notes"; a wrapper adds nothing a `with runtime.lock:` doesn't give.
- **Code constants or helper constructors on `TaskError`** (`not_found(...)`). Not stated in the issue; the tasks that raise them can add what they need.
- **Wiring into `create_app`, the dependency and the error handler.** T11, which also waits for #109.
- **A shared, parametrised import guard for all service packages.** `docs/architecture.md` "Service packages" already decides each package gets its own copied file.

### Work in flight, checked on 2026-12-18

- `origin/main` is `31e75d5`. The scope's facts hold, with one difference: the AI guard on `main` now also allows `miles.privatefiles`, and `docs/architecture.md` describes the service rule with it. This plan keeps the issue's narrower list for `miles.tasks`.
- `src/miles/api/errors.py` (#109, PR #149) is not on `main`. Nothing here needs it.
- `feat/issue-156-calendar-packages` (#156) has no commits yet. Its issue edits the autouse fixture in `tests/conftest.py`, "Test isolation" in `docs/architecture.md` and the README test bullets. This plan adds a separate fixture and separate sentences, so any conflict is textual and small. It adds `tzdata`; this task still must not rely on it.
- PR #210 (#91) adds `miles.ai.budget` with its own zone parameter. No shared code, same shape.
- Update, 2026-12-24: `miles.activity`, `miles.calendar`, `miles.timer` and `src/miles/api/errors.py` are now on `main`, and the coding conventions moved to `docs/conventions/`. The bullets above are as first planned.
- #112 (`miles.systems`), the calendar's service package and this task each add a name to the same tuple in `tests/test_api_imports.py` and rows to the same doc table. Whoever merges second resolves a one-line conflict by keeping both names.
- T1 (#179) adds `miles.db.tasks`. Nothing here imports it, and the two PRs share no file except possibly `README.md` and `docs/architecture.md` (different bullets and sections).

## Acceptance criteria

- [ ] `src/miles/tasks/` exists with `__init__.py`, `clock.py`, `runtime.py` and `errors.py`, and importing them builds nothing.
- [ ] With `utc_now` patched to just before and just after local midnight, `today()` changes date at local midnight and not at UTC midnight: shown for +13:00 and -05:00, and for the machine's own zone.
- [ ] `now()` is aware UTC and follows a patch of `miles.db.base.utc_now`; a naive value raises.
- [ ] `FixedClock` never reads the time, and `move_to` changes its answers.
- [ ] `TasksRuntime` holds one clock and one plain lock, which a second thread can release.
- [ ] `TaskError` carries `status`, `code` and `detail`, and the package imports nothing from FastAPI.
- [ ] `tests/test_tasks_imports.py` passes on the real package and reports each planted offender, including a sibling service package, `miles.privatefiles` and bare `miles`.
- [ ] `tests/test_api_imports.py` allows `miles.tasks` and still refuses `miles.tasksx`.
- [ ] The time guard passes on the real tree, reports each planted offender, reports the real `clock.py` when pointed at it, and covers `src/miles/api/tasks.py` and `checklists.py` once they exist.
- [ ] `tests/conftest.py` has the `fixed_clock` fixture, and at least one test uses it.
- [ ] No test depends on the real date or the machine's zone; the suite passes on Windows and on CI.
- [ ] `pyproject.toml`, `uv.lock`, `src/miles/config.py`, `.env.example` and everything under `.claude/` and `src/miles/api/` are unchanged.
- [ ] "Backend conventions" (`docs/conventions/backend.md`) and `docs/architecture.md` (dependency rule and table, "Where code goes", "Service packages", "Test isolation") name `miles.tasks` and say "today" comes from the clock.
- [ ] Tests written and passing; `npm run check` passes; CI green.

## Design notes

### Why the lock is a plain `threading.Lock`

T11 takes the lock in a FastAPI dependency that yields. FastAPI runs the part before the `yield` and the part after it through its thread pool, and the two can land on **different worker threads**. An `RLock` belongs to the thread that took it, and releasing it from another raises `RuntimeError`. A plain `Lock` may be released by any thread. The cost is that it isn't re-entrant: code already holding it must not take it again, or the request hangs. So the lock is taken in exactly one place (T11's dependency), and service functions never touch it. The runtime's docstring says so, and a test pins the cross-thread release.

### Data shapes

| Thing | Shape |
|---|---|
| `Clock.now()` | aware `datetime`, UTC |
| `Clock.today()` | `datetime.date` in the clock's zone (the computer's, unless a test passes one) |
| `FixedClock(today, now=None)` | `now` defaults to `datetime.combine(today, time(12), UTC)` |
| `TasksRuntime` | `clock: Clock`, `lock: threading.Lock` |
| `TaskError` | `status: int`, `code: str`, `detail: str`; `args == (detail,)` |

`FIXED_TODAY` is 2031-06-03, the date the scope's own examples use, and far enough ahead that no test can pass by accident on the real date.

### Edge cases

- **The fixed clock's `today` and `now` can disagree** (a `today` of 2031-06-03 with a `now` on another UTC date). That is intended: near midnight they really do differ, and tying them together would bring the machine's zone back into tests.
- **A daylight-saving change at midnight.** In a few zones a local midnight doesn't exist on one day a year. The default-zone test uses 3 June, which is no zone's change date in practice; the fixed-offset tests can't be affected.
- **The PC's zone changes while MILES runs.** `astimezone()` asks the operating system at each call, so `today()` follows it on the next request. Scope §6.7 item 35 already records that "today" follows the computer.
- **`utc_now` patched to a non-UTC aware value.** `now()` converts it to UTC, so callers always get a zero offset.
- **The guard and `MilesModel`.** `created_at` and `updated_at` still come from `miles.db.base`, which is outside the guarded files. The guard is about task logic, not about storage timestamps.
- **A later module named `clock.py` in a sub-folder.** Only `miles/tasks/clock.py` itself is exempt; the guard compares the path, not the file name.
- **A guarded file that mentions the words in a string or comment** isn't reported, because the guard reads the syntax tree and not the text.

### Out of scope, and where it goes

| Not here | Where |
|---|---|
| `create_app(clock=...)`, the runtime on `app.state`, the dependency that takes the lock, the handler for `TaskError`, updating the `src/miles/api/__init__.py` docstring | T11 (#189) |
| Recurrence arithmetic | T3 |
| Any table, the factory for synthetic lists and tasks | T1 (#179), T4 onwards |
| Catch-up | T7, T9 |

## Open Questions

None block the work. Assumptions made in pipeline mode (none changes what the owner sees or what is stored; this task adds no visible behaviour and no table):

- ASSUMED: `Clock` takes an optional `zone` argument, where `None` means the computer's zone and only tests pass anything else (because CI runs in UTC, where local and UTC midnight coincide, so the midnight rule can't be shown otherwise; PR #210 and the calendar scope use the same shape). This is not a setting.
- ASSUMED: `FixedClock` lives in `src/miles/tasks/clock.py`, not under `tests/` (because the issue lists it under `clock.py`, T11 passes it to `create_app`, and the manual-check start script takes a fixed date).
- ASSUMED: `FixedClock` holds `today` and `now` separately, with `now` defaulting to 12:00 UTC on `today`, and has one method, `move_to`, to change them (because deriving one from the other would make tests depend on the machine's zone, and later tests need to move the day forward).
- ASSUMED: the lock is a plain `threading.Lock`, not an `RLock` (because T11's dependency may release it from a different worker thread than the one that took it).
- ASSUMED: the error type is named `TaskError`, in `src/miles/tasks/errors.py`, with no code constants or subclasses (because the issue asks for one type carrying status, code and detail, and nothing more).
- ASSUMED: `miles.tasks` may import `miles.activity`, although nothing in it does yet (because the rule now on `main` lets every service package import it so that each can record history, with `miles.calendar` the exception as it records none, and completing or missing a task is something #68 and #72 will record).
- ASSUMED: `miles.tasks` may not import `miles.privatefiles`, although every other service package on `main` may (because the issue doesn't list it, task code reads no file from the private folder, and the narrower list can be widened when something needs it).
- ASSUMED: the time guard also reports `datetime.utcnow` and `datetime.today`, and follows import aliases, beyond the three names the issue lists (because they are the same hole, and a guard that an `as` alias defeats gives false comfort).
- ASSUMED: the time guard is its own file, `tests/test_tasks_time_guard.py` (because it also covers two files under `miles.api`, and T11 and T14 refer to it).
- ASSUMED: the fixture is named `fixed_clock` and is fixed at 2031-06-03 through a constant `FIXED_TODAY` (because the scope's examples use that date and later tasks name "the fixed clock" in `tests/conftest.py`).
- ASSUMED: `now()` raises `ValueError` if `utc_now` returns a naive value (because `UTCDateTime` refuses naive values the same way, and guessing a zone would move "today" silently).
- ASSUMED: the issue's criterion about README "Backend conventions" is met by `docs/conventions/backend.md`, with a new "Today and the clock" bullet as well as the mention in the "API" bullet (because `main` moved the conventions there, and the "API" bullet is already long).
- ASSUMED: `src/miles/api/__init__.py`'s out-of-date docstring is left for T11 (because T11's acceptance names it, and this task changes nothing under `src/miles/api/`).
- ASSUMED: the local-time lines aren't shared with `miles.ai.budget` (PR #210) or the calendar's `localtime` module (because a service package can't import a sibling, and a shared lower module would mean changing two unmerged branches for three lines).
