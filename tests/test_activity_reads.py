"""Tests for reading activity entries back (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from miles.activity.entries import add_entry
from miles.activity.errors import InvalidEntry
from miles.activity.reads import MAX_ID, PAGE_SIZE, read_entries
from miles.config import Settings
from miles.db import base
from miles.db.migrate import migrate_to_head

AHEAD = timezone(timedelta(hours=13))
LOGGED = datetime(2030, 1, 10, 3, tzinfo=UTC)
LOGGED_DAY = date(2030, 1, 10)
# Put in the bad values that can hold text, so a leak is easy to see.
MARKER = "zq_marker"


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: LOGGED)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _add(engine: Engine, kind: str = "section_opened", **values: Any) -> int:
    """Store one entry and return its id."""
    if kind == "lapse":
        values.setdefault("reason", "tired")
    with Session(engine) as session:
        entry = add_entry(session, kind, zone=AHEAD, **values)
        session.commit()
        assert entry.id is not None
        return entry.id


def _add_many(engine: Engine, count: int) -> list[int]:
    return [_add(engine) for _ in range(count)]


def _lapse_on(engine: Engine, day: int) -> int:
    return _add(engine, "lapse", day=date(2030, 1, day))


def _ids(engine: Engine, **filters: Any) -> list[int | None]:
    return [entry.id for entry in read_entries(engine, **filters).entries]


def test_an_empty_history_is_an_empty_page(db: Engine) -> None:
    page = read_entries(db)
    assert page.entries == []
    assert page.next_before is None


def test_no_filters_give_every_entry_highest_id_first(db: Engine) -> None:
    ids = [_add(db), _add(db, "lapse"), _add(db)]
    page = read_entries(db)
    assert [entry.id for entry in page.entries] == ids[::-1]
    assert page.next_before is None


def test_entries_are_filtered_by_kind(db: Engine) -> None:
    opened, lapse = _add(db), _add(db, "lapse")
    assert _ids(db, kinds=["lapse"]) == [lapse]
    assert _ids(db, kinds=("section_opened",)) == [opened]
    assert _ids(db, kinds={"lapse", "section_opened"}) == [lapse, opened]
    assert _ids(db, kinds=[]) == []


def test_days_are_inclusive_and_combine_with_the_kind(db: Engine) -> None:
    first, second, third, fourth = (_lapse_on(db, day) for day in (1, 2, 3, 4))
    two, three = date(2030, 1, 2), date(2030, 1, 3)
    assert _ids(db, first_day=two) == [fourth, third, second]
    assert _ids(db, last_day=three) == [third, second, first]
    assert _ids(db, first_day=two, last_day=three) == [third, second]
    assert _ids(db, first_day=two, last_day=two) == [second]
    assert _ids(db, first_day=three, last_day=two) == []

    opened = _add(db, occurred_at=datetime(2030, 1, 2, 3, tzinfo=UTC))
    assert _ids(db, first_day=two, last_day=two) == [opened, second]
    assert _ids(db, kinds=["lapse"], first_day=two, last_day=two) == [second]


def test_a_back_dated_lapse_is_found_on_its_own_day_and_sorts_by_id(
    db: Engine,
) -> None:
    opened = _add(db)
    lapse = _lapse_on(db, 2)
    day = date(2030, 1, 2)
    assert _ids(db, first_day=day, last_day=day) == [lapse]
    assert _ids(db, first_day=LOGGED_DAY, last_day=LOGGED_DAY) == [opened]
    assert _ids(db) == [lapse, opened]


def test_a_day_only_lapse_reads_back_with_no_time(db: Engine) -> None:
    _lapse_on(db, 2)
    [entry] = read_entries(db).entries
    assert entry.day == date(2030, 1, 2)
    assert entry.occurred_at is None
    assert entry.created_at == LOGGED


def test_paging_has_no_gap_and_no_repeat(db: Engine) -> None:
    wanted = []
    for _ in range(2 * PAGE_SIZE + 5):
        wanted.append(_add(db, "lapse"))
        _add(db)
    seen: list[int | None] = []
    sizes = []
    before: int | None = None
    while True:
        page = read_entries(db, kinds=["lapse"], before_id=before)
        sizes.append(len(page.entries))
        seen += [entry.id for entry in page.entries]
        before = page.next_before
        if before is None:
            break
        assert before == seen[-1]
    assert sizes == [PAGE_SIZE, PAGE_SIZE, 5]
    assert seen == wanted[::-1]


def test_a_full_page_names_a_next_one_only_if_there_is_more(db: Engine) -> None:
    ids = _add_many(db, PAGE_SIZE)
    assert read_entries(db).next_before is None

    newest = _add(db)
    page = read_entries(db)
    assert len(page.entries) == PAGE_SIZE
    assert page.entries[0].id == newest
    assert page.next_before == ids[1]
    last = read_entries(db, before_id=page.next_before)
    assert [entry.id for entry in last.entries] == [ids[0]]
    assert last.next_before is None


def test_an_entry_added_between_two_reads_moves_nothing(db: Engine) -> None:
    ids = _add_many(db, 4)
    page = read_entries(db, limit=2)
    assert page.next_before == ids[2]
    _add(db)
    assert _ids(db, before_id=page.next_before, limit=2) == [ids[1], ids[0]]


def test_the_largest_id_is_a_valid_bound(db: Engine) -> None:
    entry = _add(db)
    assert _ids(db, before_id=MAX_ID) == [entry]


@pytest.mark.parametrize(
    ("values", "error"),
    [
        ({"kinds": [MARKER]}, InvalidEntry),
        ({"kinds": ["lapse", MARKER]}, InvalidEntry),
        ({"kinds": MARKER}, InvalidEntry),
        ({"kinds": "lapse"}, InvalidEntry),
        ({"kinds": ""}, InvalidEntry),
        ({"first_day": datetime(2030, 1, 2)}, InvalidEntry),
        ({"last_day": datetime(2030, 1, 2, tzinfo=UTC)}, InvalidEntry),
        ({"first_day": MARKER}, InvalidEntry),
        ({"limit": 0}, ValueError),
        ({"limit": PAGE_SIZE + 1}, ValueError),
        ({"before_id": 0}, ValueError),
        ({"before_id": MAX_ID + 1}, ValueError),
    ],
)
def test_a_bad_argument_is_refused_without_repeating_it(
    engine: Engine, values: dict[str, Any], error: type[ValueError]
) -> None:
    # The database has no tables here, so a query would raise something else.
    with pytest.raises(ValueError) as raised:
        read_entries(engine, **values)
    assert type(raised.value) is error
    assert MARKER not in str(raised.value)
    assert "2030" not in str(raised.value)


def test_the_repr_of_a_page_holds_no_note(db: Engine) -> None:
    _add(db, note=MARKER)
    page = read_entries(db)
    assert page.entries[0].note == MARKER
    assert MARKER not in repr(page)
