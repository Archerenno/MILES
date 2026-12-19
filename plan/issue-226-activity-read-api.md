# Read activity entries: `read_entries` and `GET /api/activity` (#226)

Task T4 of epic #68. Base `origin/main` (15e6256, with #223 and #224 merged).
Execute must read: the issue, and `plan/epics/issue-68-activity-history/scope.md`
§3.3 ("Reads"), §3.5 (the `GET` row, the entry shape, the rules), §2.12,
hazards 14, 16, 41 and assumptions 18, 19.

## Problem statement

Entries can be written (`add_entry`) but not read. Later features (#69, #14) need
to read them from Python, and the UI and phone client over HTTP. The three write
routes (#227, #228, #229) also need the router and the entry's response shape.

## Requirements

Functional:

1. `read_entries(engine, *, kinds=None, first_day=None, last_day=None, before_id=None, limit=50)`
   returns one page of entries, highest `id` first, plus the id to pass as
   `before_id` for the next page (`None` when there is none).
2. Both days are inclusive and compare with the `day` column only. Filters
   combine with AND; several kinds combine with OR.
3. `GET /api/activity` takes `kind` (repeatable), `from`, `to` and `before`, all
   optional, and answers 200 `{entries, next_before}` with up to 50 entries.
4. An entry has exactly the eleven fields of scope §3.5, always all present,
   null when unset. `logged_at` is `created_at`.
5. An unknown kind, malformed day or bad `before` is a 422 with the MILES error
   body that repeats no sent value.

Non-functional:

- Privacy: only kinds, days and ids in the URL. Nothing is logged. No error text
  holds a value or a note.
- Plain `def` route, one query per page (no count query), no new dependency,
  setting, migration, index or engine change. The existing indexes are enough.
- No UI, so no keyboard or manual-step impact.

## Proposed implementation

| File | Change |
|---|---|
| `src/miles/activity/reads.py` (new) | `read_entries`, the `EntryPage` result, `PAGE_SIZE = 50`, `MAX_ID = 2**63 - 1` |
| `src/miles/api/activity.py` (new) | The router, shared request types, response models, the `GET` route |
| `src/miles/api/router.py` | Import and register `activity.router` |
| `tests/test_activity_reads.py` (new) | Service tests |
| `tests/test_api_activity.py` (new) | Route tests |
| `docs/architecture.md` | See Documentation |
| `README.md` | One new bullet, see Documentation |

### `miles.activity.reads`

A new module, so that #225 (recorder) and this task don't edit the same source
file. Leave `entries.py`, `errors.py`, `localday.py`, `__init__.py` and
`tests/test_activity_imports.py` alone; the import guard already covers every
module in the package.

- `EntryPage`: frozen dataclass with `entries: list[ActivityEntry]` (newest-stored
  first, with `repr=False` because entries hold notes) and `next_before: int | None`.
- Follow `read_messages` in `src/miles/ai/conversation.py`: order by id
  descending, fetch `limit + 1`, use the extra row only to learn that another page
  exists. Unlike it, don't reverse the page. `next_before` is the last returned
  entry's id.
- Own short `Session(engine)`; returned rows are detached and fully loaded.
- Bad arguments are refused before any query, with fixed text that holds no value:
  an unknown kind (checked against `entries.KINDS`) and a day that isn't a plain
  `date` (reuse `localday.checked_day`) raise `InvalidEntry`; a `limit` outside
  1 to `PAGE_SIZE` or a `before_id` outside 1 to `MAX_ID` raises `ValueError`.
- `kinds=None` means every kind. An empty collection matches nothing.

### `miles.api.activity`

`APIRouter(prefix="/activity")`, with the list route at `""`. Take `EngineDep`
(not `SessionDep`), because `read_entries` takes an engine, as `api/ai.py` does.

Query types, verified against the installed FastAPI and pydantic:

- `Day`: a `date` with a `BeforeValidator` that accepts only text that fully
  matches `[0-9]{4}-[0-9]{2}-[0-9]{2}` and is a real date; otherwise a fixed-text
  `PydanticCustomError`. **A plain `date` isn't enough:** pydantic also accepts
  `from=0` and `from=1893456000` (as timestamps) and `2030-01-02T00:00:00`. Make it
  refuse a non-string too, since #227 will reuse it for a JSON body.
- `Kind`: a `str` with an `AfterValidator` that checks `KINDS` and raises a
  fixed-text `PydanticCustomError`. No `Literal` copy of the list, which would
  have to be kept in step.
- `before`: `int` with `ge=1` and `le=MAX_ID`. Without the upper bound, a larger
  id reaches SQLite and is a 500.
- `from` is a Python keyword: name the parameters `first_day` and `last_day` with
  `Query(alias=...)`. The error's `loc` then reads `["query", "from"]`.

The existing handler in `src/miles/api/errors.py` turns all of these into the
MILES 422. Don't change `errors.py` or `SAFE_TYPES`.

Response models, hand-written: `ItemResponse {type, id}`, `EntryResponse` (field
order of §3.5) and `EntriesResponse {entries, next_before}`. `kind` and `reason`
are plain `str`, so an old entry still reads back if a list changes later.
One function, `entry_response(entry: ActivityEntry) -> EntryResponse`, does the
mapping. #227 and #228 call it after their commit and refresh.

**Layout for #227, #228 and #229.** Module order: docstring, router, shared
request types, shared response models and `entry_response`, then routes. Each
later task adds its own request model directly above its own route, as one block
at the end of the file, and its tests in its own file (such as
`tests/test_api_activity_lapses.py`). Add no stubs or placeholder comments for them.

### Documentation

- `docs/architecture.md`:
  - "API routes": the sentence now says "There are two routes so far" (the issue's
    "one route" is out of date). Make it a list without a count, and add this route.
  - "Where code goes" table: one row for reading entries.
  - "Activity history": one new bullet, at the end of the list, with the reading
    rules: function and route, order and paging, inclusive days on `day`, that
    stored order isn't the order things happened, that URLs carry only kinds, days
    and ids because the access log prints them, and that #227 to #229 reuse
    `entry_response`.
- `README.md`: a new "Activity route" bullet after "AI budget route". Don't edit the
  "Activity history" bullet, which #225 is likely to change.
- `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md`: only in the pipeline's
  normal documentation steps.

### Alternatives rejected

- `read_entries` in `entries.py`: conflicts with #225, and that module is the write side.
- Returning `ActivityEntry` from the route: it would expose column names and
  `updated_at`, and tie the API to the table.
- Offset paging or a total count: unstable or unneeded (scope assumption 19).

### Likely conflicts with parallel work

| File | With | Resolution |
|---|---|---|
| `docs/architecture.md` ("Activity history" and the table) | #225 | Keep both sides |
| `docs/architecture.md` ("API routes"), `README.md` | #99, PR #126 | Keep both sides |
| `src/miles/api/router.py` | #99 | Keep both routers |
| `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md` | #225, #99 | Keep both; renumber the section |

No source or test file overlaps with #225 as planned here.

## Acceptance criteria

Use synthetic data only. Create rows with `add_entry`, with
`miles.db.base.utc_now` patched and a fixed `zone` where days matter. Use the
`client` fixture for route tests. A `TestClient` built by hand takes
`base_url="http://127.0.0.1"`, which works with or without PR #126.

Service (`tests/test_activity_reads.py`):

- [ ] No filters: every entry, highest id first; an empty table gives `[]` and `None`.
- [ ] One kind, several kinds, an empty collection of kinds.
- [ ] `first_day` only, `last_day` only, both, and both the same day; each boundary
      day is included and the days next to it aren't. Kind and days combine.
- [ ] A back-dated lapse is found on its `day`, not on the day it was logged, and
      still sorts by id.
- [ ] A day-only lapse reads back with a null `occurred_at`.
- [ ] More than 100 matching entries, mixed with non-matching ones, page through with no
      gap or repeat, ending in `None`. Exactly 50 gives `None`; 51 gives a second
      page of one. An entry added between two reads doesn't change the next page.
- [ ] Unknown kind, a bare string as `kinds`, a datetime as a day, `limit` 0 and 51,
      `before_id` 0 and 2**63 are refused, and a marker value isn't in the error text.
- [ ] `repr` of a page doesn't contain a note.

Route (`tests/test_api_activity.py`):

- [ ] A fully filled entry answers with exactly the eleven keys and the right
      values, including `item` as `{type, id}`, duration and sub-system.
      `occurred_at` and `logged_at` carry a UTC offset.
- [ ] A minimal entry has the same keys, with null for everything unset.
- [ ] `kind` once and repeated, `from`, `to`, both, and all combined with `before`.
- [ ] Following `next_before` over more than 50 entries returns each once and ends
      in null.
- [ ] 422 with code `validation_failed`, the right `loc` and no sent value in the
      body: unknown kind, a known and an unknown kind together, empty `kind`;
      for both `from` and `to`: free text, empty, `0`, `1893456000`, `20300102`,
      `2030-1-2`, `2030-02-30`, `2030-01-02T00:00:00`; for `before`: text, empty,
      `0`, `-1`, 2**63 and a 5,000-digit number. (Use a marker for "no sent value"
      where the sent value is too short to search for.)
- [ ] A read changes no row.

Overall:

- [ ] `npm run check` passes and CI is green.
- [ ] `docs/architecture.md` and `README.md` are updated as above.

## Design notes

```
GET /api/activity?kind=lapse&kind=section_opened&from=2030-01-01&to=2030-01-31&before=120
200 {"entries": [{"id": 119, "kind": "lapse", "day": "2030-01-02", "occurred_at": null,
     "logged_at": "2030-01-05T03:00:00Z", "item": null, "gear": null, "reason": "tired",
     "note": null, "duration_seconds": null, "subsystem_uid": null}], "next_before": null}
```

`before` needn't name an existing entry: it is only a bound, so an unknown id isn't
a 404.

Security: this route can return private notes, and the API has no login. Until
PR #126 (Host check) merges, a website that rebinds its own name to `127.0.0.1` could
read them (hazard 19). Nothing in the app writes entries yet, so nothing is exposed by
this PR alone. PR #126 should merge before #227 and #229 start storing real entries.
Say so in the PR description.

## Assumptions

Changes user-visible behaviour, security, permissions or stored data:

- ASSUMED (security): the route ships without waiting for PR #126 (because the issue
  allows either order and nothing writes entries yet).
- ASSUMED (API behaviour): `from` later than `to` gives 200 with an empty page, not a
  422 (because the issue lists only malformed values as errors, and no day lies in
  such a range).
- ASSUMED (API behaviour): days must be written exactly `YYYY-MM-DD`; the timestamps
  and datetimes pydantic would accept are refused (because the scope fixes that format).

Internal only:

- ASSUMED: an unknown query parameter is ignored, and a repeated `from`, `to` or
  `before` uses the last value (because that is FastAPI's default and no route on
  `main` does otherwise).
- ASSUMED: there is no `limit` query parameter, and `read_entries` refuses a `limit`
  over 50 (because the issue lists four parameters, and `read_messages` has the same cap).
- ASSUMED: `read_entries` raises on an unknown kind instead of returning nothing
  (because a typing mistake would otherwise look like an empty history), and an empty
  collection of kinds matches nothing (because `None` already means all).
- ASSUMED: `read_entries` returns a page object with `next_before`, not a bare list
  (because the route needs to know whether more exist, and `read_messages` does this).

## Open Questions

None that block the work.
