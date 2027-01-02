"""The Garmin tables: the runs ML-50 pulls and the owner's corrections to them.

``garmin_run`` holds what Garmin last said, ``garmin_run_correction`` the
owner's values, at most one row per run, and ``garmin_pull_state`` how the
pulls went, in a single row. A correction is kept apart from its run so that a
pull can't overwrite it. No location, free text, activity name or type, key or
token is stored.

These are table models only. The database checks the form of a start time, the
limits on corrected values and the error category; the code that writes the
rows checks everything else. A ``CHECK`` passes a null, so each one leaves an
unset column alone.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

PULL_ERRORS = ("key_refused", "unreachable", "rejected", "storage_failed")

# YYYY-MM-DDTHH:MM:SS, the wall-clock time where the run happened.
_TWO = "[0-9][0-9]"
_STARTED_LOCAL_FORM = (
    f"started_local GLOB '{_TWO}{_TWO}-{_TWO}-{_TWO}T{_TWO}:{_TWO}:{_TWO}'"
)


class GarminRun(MilesModel, table=True):
    """One run as Garmin last described it, in Garmin's units, unrounded."""

    __tablename__ = "garmin_run"
    __table_args__ = (
        CheckConstraint(_STARTED_LOCAL_FORM, name="started_local_form"),
        {"sqlite_autoincrement": True},
    )

    activity_id: int = Field(unique=True)
    started_local: str
    started_at: datetime = Field(sa_type=UTCDateTime)
    distance_m: float | None = None
    duration_s: float | None = None
    moving_duration_s: float | None = None
    average_speed_mps: float | None = None
    elevation_gain_m: float | None = None
    average_hr: int | None = None
    max_hr: int | None = None
    # Set when Garmin no longer has it as a run. The row and its correction stay.
    removed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class GarminRunCorrection(MilesModel, table=True):
    """The owner's values for one run. A null column means Garmin's value."""

    __tablename__ = "garmin_run_correction"
    __table_args__ = (
        CheckConstraint(_STARTED_LOCAL_FORM, name="started_local_form"),
        CheckConstraint("distance_m > 0", name="distance_m_positive"),
        CheckConstraint("duration_s > 0", name="duration_s_positive"),
        CheckConstraint("pace_s_per_km > 0", name="pace_s_per_km_positive"),
        CheckConstraint("elevation_gain_m >= 0", name="elevation_gain_m_not_negative"),
        CheckConstraint("average_hr BETWEEN 1 AND 300", name="average_hr_range"),
        CheckConstraint("max_hr BETWEEN 1 AND 300", name="max_hr_range"),
        {"sqlite_autoincrement": True},
    )

    garmin_run_id: int = Field(foreign_key="garmin_run.id", unique=True)
    started_local: str | None = None
    distance_m: float | None = None
    duration_s: float | None = None
    pace_s_per_km: float | None = None
    elevation_gain_m: float | None = None
    average_hr: int | None = None
    max_hr: int | None = None


class GarminPullState(MilesModel, table=True):
    """How the pulls went. The table holds one row, with id 1."""

    __tablename__ = "garmin_pull_state"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint(
            "last_error IN ({})".format(", ".join(f"'{e}'" for e in PULL_ERRORS)),
            name="last_error_valid",
        ),
    )

    last_attempt_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_success_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_error: str | None = None
    # An exception's class name, never its message.
    last_error_class: str | None = None
    # True when the last success skipped items or stopped at the page limit.
    last_partial: bool = False
    failure_count: int = 0
    next_attempt_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # A short one-way mark of the key, to notice a new one. Never the key.
    key_mark: str | None = None
    key_first_ok_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    key_expiry_seen: datetime | None = Field(default=None, sa_type=UTCDateTime)
