# T8: Calendar service, coordinator and app wiring

## Source

Issue #162 (task T8 of epic #5). Scope: `plan/epics/issue-5-calendar/scope.md` §2.5, §3.1, §3.6 ("Coordinator", "Shutdown"), §3.8, §3.10 (status answer and `state` table), §6.3 items 15 and 16, §6.4 items 19 and 20, §6.8 item 50.

## Acceptance criteria

From the issue:

- Two refresh requests while a slow fake pulls start one pull.
- Shutdown with a fake blocked in `pull` returns within the limit and writes nothing.
- Each `state` of §3.10 (except `signing_in`) is reached in a test.
- The existing `app` and `client` fixtures pass unchanged; with isolated settings nothing is built, imported or sent.
- An unexpected error in the pull thread is recorded by class name and never crashes the app.

## Approach

- `miles/calendar/coordinator.py`: one daemon thread at a time, sources in the order of `SOURCES`. The lock that starts a thread also guards the stop flag, so nothing starts after `stop()`.
- `miles/calendar/store.py`: `pull_source` takes a `stopped` check, asked between the provider's answer and the write, because the write phase is inside it. `record_failure` (the existing storage-failure writer, generalised) lets the coordinator record an unexpected error without a second writer of the tables.
- `miles/calendar/service.py`: `status(session, *, zone)` and `refresh()`. Source configuration is checked once, at build; the Google token at each status call.
- `miles/calendar/providers.py`: the factory. It returns no provider yet (T13, T15).
- `create_app(..., calendar_providers=None)`, `CalendarDep`, and a lifespan that stops the service before disposing the engine. The stop is a plain join of at most 1 second: no request is being served by then.
- `tests/fake_calendar.py` gets a gate to hold a pull; `tests/conftest.py` gets the app fixtures.
- `docs/architecture.md` and `README.md` are left to Summarize and Finish, as the Execute rules require.

## Assumptions

- ASSUMED: an exception from a provider that isn't `ProviderError` is logged by class name and stored as `rejected` with its attempt time (because the source must not keep showing `ok` or `never_pulled`, T9 needs the attempt time to back off, and `rejected` covers an answer that can't be read).
- ASSUMED: an injected provider counts as configured and needs no Google token; its stored outcome still applies (because the issue says injected providers count as configured).
- ASSUMED: a source that is configured but has no provider yet (all real ones today) reports its usual state, and `refresh` answers false if no source has a provider (because the factory builds none until T13 and T15).
- ASSUMED: `refresh` also answers false once the app is stopping (because no pull starts then).
- ASSUMED: a source that isn't configured still reports its stored times and covered dates (because its stored events are still served).
