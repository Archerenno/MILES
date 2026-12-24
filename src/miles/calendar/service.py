"""The calendar service: the one object the app holds for the calendar.

A status holds codes and fixed names only, never a provider's message, an
address, a username or a calendar name, so it is safe to show.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Literal

from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.calendar.coordinator import Coordinator
from miles.calendar.due import is_due
from miles.calendar.events import local_today
from miles.calendar.localtime import to_local
from miles.calendar.model import CalendarProvider, Source, Window, pull_window
from miles.calendar.providers import build_providers
from miles.calendar.sign_in import GoogleSignIn, SignInFlow
from miles.calendar.sources import Reason, SourceConfig, check_sources, has_usable_token
from miles.calendar.store import WORKSPACE_BY_SOURCE
from miles.config import Settings
from miles.db import base
from miles.db.calendar import SOURCES, CalendarSource

State = Literal[
    "not_configured",
    "signing_in",
    "needs_sign_in",
    "never_pulled",
    "ok",
    "partial",
    "auth_failed",
    "unreachable",
    "rejected",
    "storage_failed",
]


@dataclass(frozen=True, kw_only=True)
class SourceStatus:
    """One source. The times are in the owner's local time, with their offset."""

    source: Source
    workspace: str
    state: State
    sign_in_failed: bool
    missing: tuple[str, ...]
    reason: Reason | None
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    covered_start: date | None
    # Exclusive.
    covered_end: date | None


@dataclass(frozen=True, kw_only=True)
class CalendarStatus:
    """Both sources, always in the same order."""

    today: date
    pulling: bool
    window: Window
    sources: tuple[SourceStatus, ...]


class CalendarService:
    """Status, refresh and Google sign-in. It keeps no database session of its own."""

    def __init__(
        self,
        settings: Settings,
        coordinator: Coordinator,
        configs: dict[Source, SourceConfig],
        injected: Collection[Source] = (),
        sign_in: GoogleSignIn | None = None,
    ) -> None:
        self._settings = settings
        self._coordinator = coordinator
        self._configs = configs
        # An injected provider needs no Google token.
        self._injected = frozenset(injected)
        # None while Google can't be signed in to.
        self._sign_in = sign_in

    def status(self, session: Session, *, zone: tzinfo | None) -> CalendarStatus:
        """How both sources stand. ``None`` means the computer's zone."""
        # Read before ``pulling``: a sign-in ends only after its pull has started.
        signing_in, failed = self._sign_in.state() if self._sign_in else (False, False)
        # Read first: a run that ends after the rows are read would otherwise
        # show as finished beside its old result.
        pulling = self._coordinator.pulling
        rows = {row.source: row for row in session.exec(select(CalendarSource))}
        today = local_today(zone=zone)
        return CalendarStatus(
            today=today,
            pulling=pulling,
            window=pull_window(today),
            sources=tuple(
                self._source_status(
                    source,
                    rows.get(source),
                    zone=zone,
                    signing_in=signing_in and source == "google",
                    sign_in_failed=failed and source == "google",
                )
                for source in SOURCES
            ),
        )

    def refresh(self) -> bool:
        """Pull every configured source now. Returns whether a pull started."""
        return self._coordinator.start(self._configured())

    def sign_in_to_google(self) -> bool:
        """Start a sign-in unless one is under way.

        Returns ``False`` when Google isn't configured.
        """
        if self._sign_in is None:
            return False
        self._sign_in.start()
        return True

    def wait_for_sign_in(self, timeout: float | None = None) -> bool:
        """Wait for the sign-in under way. ``False`` if it's still running."""
        return self._sign_in is None or self._sign_in.wait(timeout)

    @property
    def has_configured_source(self) -> bool:
        return bool(self._configured())

    def pull_due(self, session: Session) -> bool:
        """Pull the sources that are due. Returns whether a pull started.

        A configured source is due by the times in :func:`miles.calendar.due.is_due`,
        unless its sign-in was refused since MILES started.
        """
        rows = {row.source: row for row in session.exec(select(CalendarSource))}
        due = []
        for source in self._configured():
            if self._coordinator.refused(source):
                continue
            row = rows.get(source)
            # Read after the rows, so a run that has just ended is counted.
            attempts = [
                self._coordinator.last_attempt(source),
                row.last_attempt_at if row else None,
            ]
            # Read after the times, so none of this run's can look later.
            now = base.utc_now()
            # A future time would hide an earlier one that still counts.
            attempted = max(
                (time for time in attempts if time and time <= now), default=None
            )
            if is_due(now, attempted, row.last_success_at if row else None):
                due.append(source)
        # Starts nothing while a run is already under way.
        return self._coordinator.start(due)

    def _configured(self) -> list[Source]:
        return [source for source, config in self._configs.items() if config.configured]

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the pull under way. Returns ``False`` if it's still running."""
        return self._coordinator.wait(timeout)

    def stop(self) -> None:
        """Start no more pulls, and give a running one a moment to end.

        A waiting sign-in isn't waited for.
        """
        if self._sign_in is not None:
            self._sign_in.stop()
        self._coordinator.stop()

    def _source_status(
        self,
        source: Source,
        row: CalendarSource | None,
        *,
        zone: tzinfo | None,
        signing_in: bool,
        sign_in_failed: bool,
    ) -> SourceStatus:
        config = self._configs[source]
        attempted = row.last_attempt_at if row else None
        succeeded = row.last_success_at if row else None
        return SourceStatus(
            source=source,
            workspace=WORKSPACE_BY_SOURCE[source],
            state="signing_in" if signing_in else self._state(source, row),
            sign_in_failed=sign_in_failed,
            missing=config.missing,
            reason=config.reason,
            last_attempt_at=to_local(attempted, zone=zone) if attempted else None,
            last_success_at=to_local(succeeded, zone=zone) if succeeded else None,
            covered_start=row.covered_start if row else None,
            covered_end=row.covered_end if row else None,
        )

    def _state(self, source: Source, row: CalendarSource | None) -> State:
        """The first of these that applies; the order matters."""
        if not self._configs[source].configured:
            return "not_configured"
        outcome = row.last_outcome if row else None
        no_token = (
            source == "google"
            and source not in self._injected
            and not has_usable_token(self._settings)
        )
        if no_token or outcome == "needs_sign_in":
            return "needs_sign_in"
        if outcome is None:
            return "never_pulled"
        return outcome


def build_calendar_service(
    settings: Settings,
    engine: Engine,
    providers: Sequence[CalendarProvider] | None = None,
    google_sign_in_flow: SignInFlow | None = None,
) -> CalendarService:
    """Build the service. Nothing is sent, and no pull starts.

    ``providers`` replaces the real ones, and their sources count as configured.
    ``google_sign_in_flow`` replaces the real consent flow, which is never used
    beside injected providers.
    """
    configs = check_sources(settings)
    injected: list[Source] = []
    if providers is None:
        providers = build_providers(settings, configs)
        if google_sign_in_flow is None and configs["google"].configured:
            # Imported here, so an unconfigured source loads no library.
            from miles.calendar.google.provider import run_sign_in_flow

            google_sign_in_flow = run_sign_in_flow
    else:
        injected = [provider.source for provider in providers]
        configs |= {source: SourceConfig(True) for source in injected}
    coordinator = Coordinator(engine, providers)
    sign_in = None
    if google_sign_in_flow is not None and configs["google"].configured:
        sign_in = GoogleSignIn(settings.private_dir, coordinator, google_sign_in_flow)
    return CalendarService(
        settings, coordinator, configs, injected=injected, sign_in=sign_in
    )
