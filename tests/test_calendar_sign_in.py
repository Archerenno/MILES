"""The Google sign-in (#170). The consent is faked: no browser, no listener."""

import json
import logging
import threading
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google_auth_oauthlib import flow as oauth_flow

from conftest import BASE_URL
from fake_calendar import FakeCalendarProvider, FakeSignInFlow
from miles.api import create_app
from miles.calendar import sources
from miles.calendar.google import provider as google_provider
from miles.calendar.google.provider import GoogleProvider, run_sign_in_flow
from miles.calendar.model import ProviderError, Window
from miles.calendar.sources import (
    READONLY_SCOPE,
    client_file_path,
    token_file_path,
)
from miles.config import Settings, load_settings

SIGN_IN = "/api/calendar/google/sign-in"
STATUS = "/api/calendar/status"
REFRESH = "/api/calendar/refresh"

Fakes = dict[str, FakeCalendarProvider]


def _sign_in(client: TestClient) -> Any:
    response = client.post(SIGN_IN, json={})
    assert response.status_code == 202
    return response.json()


def _google(client: TestClient) -> Any:
    return client.get(STATUS).json()["sources"][0]


def _finish(app: FastAPI) -> None:
    assert app.state.calendar.wait_for_sign_in(5) is True
    assert app.state.calendar.wait(5) is True


def test_success_writes_the_token_and_pulls_only_google_once(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
    sign_in_flow: FakeSignInFlow,
    settings: Settings,
) -> None:
    sign_in_flow.hold()

    body = _sign_in(calendar_client)

    google, icloud = body["sources"]
    assert (google["state"], google["sign_in_failed"]) == ("signing_in", False)
    assert icloud["state"] == "never_pulled"
    assert not token_file_path(settings.private_dir).exists()

    sign_in_flow.release()
    _finish(calendar_app)

    assert token_file_path(settings.private_dir).read_bytes() == sign_in_flow.token
    assert sign_in_flow.calls == [settings.private_dir]
    assert len(calendar_providers["google"].windows) == 1
    assert calendar_providers["icloud"].windows == []
    after = _google(calendar_client)
    assert (after["state"], after["sign_in_failed"]) == ("ok", False)


def test_success_lifts_the_schedulers_stop(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    calendar_providers["google"].queue(ProviderError("needs_sign_in", "Invented"))
    calendar = calendar_app.state.calendar
    calendar_client.post(REFRESH, json={})
    _finish(calendar_app)
    assert calendar._coordinator.refused("google")

    _sign_in(calendar_client)
    _finish(calendar_app)

    assert not calendar._coordinator.refused("google")
    assert _google(calendar_client)["state"] == "ok"


def test_a_sign_in_during_a_pull_pulls_google_afterwards(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    google = calendar_providers["google"]
    google.queue(ProviderError("needs_sign_in", "Invented"))
    google.hold()
    calendar_client.post(REFRESH, json={})
    assert google.entered.wait(5)

    _sign_in(calendar_client)

    assert calendar_app.state.calendar.wait_for_sign_in(0.5) is False
    assert _google(calendar_client)["state"] == "signing_in"
    google.release()
    _finish(calendar_app)
    assert len(google.windows) == 2
    assert _google(calendar_client)["state"] == "ok"


@pytest.mark.parametrize(
    "error", [oauth_flow.WSGITimeoutError("MARKER-URL"), OSError("MARKER-URL")]
)
def test_a_failed_sign_in_is_reported_until_the_next_attempt(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
    sign_in_flow: FakeSignInFlow,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    sign_in_flow.error = error

    _sign_in(calendar_client)
    _finish(calendar_app)

    body = calendar_client.get(STATUS).json()
    google, icloud = body["sources"]
    assert (google["state"], google["sign_in_failed"]) == ("never_pulled", True)
    assert icloud["sign_in_failed"] is False
    assert not token_file_path(settings.private_dir).exists()
    assert calendar_providers["google"].windows == []
    assert type(error).__name__ in caplog.text
    assert "MARKER" not in caplog.text + json.dumps(body)

    sign_in_flow.error = None
    sign_in_flow.hold()
    again = _sign_in(calendar_client)["sources"][0]
    assert (again["state"], again["sign_in_failed"]) == ("signing_in", False)
    sign_in_flow.release()
    _finish(calendar_app)


def test_a_double_start_runs_one_flow(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    sign_in_flow: FakeSignInFlow,
) -> None:
    sign_in_flow.hold()

    _sign_in(calendar_client)
    assert sign_in_flow.entered.wait(5)
    second = _sign_in(calendar_client)

    assert second["sources"][0]["state"] == "signing_in"
    sign_in_flow.release()
    _finish(calendar_app)
    assert len(sign_in_flow.calls) == 1


def test_shutdown_does_not_wait_and_a_late_consent_is_dropped(
    calendar_app: FastAPI,
    calendar_providers: Fakes,
    sign_in_flow: FakeSignInFlow,
    settings: Settings,
) -> None:
    sign_in_flow.hold()
    with TestClient(calendar_app, base_url=BASE_URL) as client:
        _sign_in(client)
        assert sign_in_flow.entered.wait(5)

    calendar = calendar_app.state.calendar
    assert calendar.wait_for_sign_in(0) is False
    thread = next(t for t in threading.enumerate() if t.name == "miles-google-sign-in")
    assert thread.daemon
    sign_in_flow.release()
    assert calendar.wait_for_sign_in(5) is True
    assert not token_file_path(settings.private_dir).exists()
    assert calendar_providers["google"].windows == []


def test_shutdown_ends_a_sign_in_waiting_for_a_pull(
    calendar_app: FastAPI, calendar_providers: Fakes
) -> None:
    google = calendar_providers["google"]
    google.hold()
    with TestClient(calendar_app, base_url=BASE_URL) as client:
        client.post(REFRESH, json={})
        assert google.entered.wait(5)
        _sign_in(client)

    assert calendar_app.state.calendar.wait_for_sign_in(5) is True


def test_the_token_is_never_written_into_an_unsafe_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A stand-in repo, so a broken check can't write into the real one.
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(sources, "find_repo_root", lambda: repo)
    unsafe = repo / "not-ignored"
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(unsafe))
    providers = [FakeCalendarProvider("google")]
    app = create_app(
        load_settings(),
        calendar_providers=providers,
        calendar_auto_pull=False,
        google_sign_in_flow=FakeSignInFlow(),
    )
    with TestClient(app, base_url=BASE_URL) as client:
        _sign_in(client)
        _finish(app)
        assert _google(client)["sign_in_failed"] is True

    assert not unsafe.exists()
    assert providers[0].windows == []


@pytest.mark.parametrize("fakes", [False, True])
def test_the_route_is_refused_when_google_cannot_be_signed_in_to(
    fakes: bool,
) -> None:
    providers = [FakeCalendarProvider("icloud")] if fakes else None
    app = create_app(
        load_settings(), calendar_providers=providers, calendar_auto_pull=False
    )
    with TestClient(app, base_url=BASE_URL) as client:
        response = client.post(SIGN_IN, json={})

    assert response.status_code == 409
    assert response.json()["code"] == "calendar_not_configured"


def test_fake_providers_never_get_the_real_flow() -> None:
    app = create_app(
        load_settings(),
        calendar_providers=[FakeCalendarProvider("google")],
        calendar_auto_pull=False,
    )
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.post(SIGN_IN, json={}).status_code == 409


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"data": {"a": "b"}},
        {"content": "{}", "headers": {"content-type": "text/plain"}},
        {"json": {"extra": 1}},
    ],
)
def test_the_route_takes_only_an_empty_json_object(
    calendar_client: TestClient,
    sign_in_flow: FakeSignInFlow,
    options: dict[str, Any],
) -> None:
    assert calendar_client.post(SIGN_IN, **options).status_code == 422
    assert calendar_client.get(SIGN_IN).status_code == 405
    assert sign_in_flow.calls == []


# The real flow, with the library's listener and browser step replaced.


def _client_file(settings: Settings, **changes: str) -> None:
    path = client_file_path(settings.private_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    desktop = {
        "client_id": "invented-id",
        "client_secret": "MARKER-CLIENT-SECRET",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    } | changes
    path.write_text(json.dumps({"installed": desktop}), encoding="utf-8")


class Consent:
    """Stands in for ``run_local_server``: the answer Google would give."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.answer: dict[str, Any] = {
            "access_token": "MARKER-ACCESS",
            "refresh_token": "MARKER-REFRESH",
            "expires_at": 1_900_000_000,
            "scope": [READONLY_SCOPE],
        }
        self.calls: list[tuple[Any, dict]] = []
        self.exchange: dict = {}
        consent = self

        def run_local_server(flow: Any, **kwargs: Any) -> Any:
            consent.calls.append((flow, kwargs))

            def fetch_token(url: str, **options: Any) -> None:
                consent.exchange = options
                flow.oauth2session.token = consent.answer

            flow.oauth2session.fetch_token = fetch_token
            flow.fetch_token(code="invented-code")
            return flow.credentials

        monkeypatch.setattr(
            oauth_flow.InstalledAppFlow, "run_local_server", run_local_server
        )
        monkeypatch.setattr(oauth_flow._WSGIRequestHandler, "timeout", None)


@pytest.fixture
def consent(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Consent:
    _client_file(settings)
    return Consent(monkeypatch)


def test_the_real_flow_asks_for_read_only_offline_access_and_limits_the_wait(
    consent: Consent,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Everything on, so only the flow's own levels keep the libraries quiet.
    caplog.set_level(logging.DEBUG)
    for name in ("google_auth_oauthlib", "requests_oauthlib"):
        caplog.set_level(logging.NOTSET, logger=name)
    caplog.set_level(logging.DEBUG)

    token = json.loads(run_sign_in_flow(settings.private_dir))

    ((flow, kwargs),) = consent.calls
    assert flow.oauth2session.scope == [READONLY_SCOPE]
    assert kwargs == {
        "host": "127.0.0.1",
        "port": 0,
        "open_browser": True,
        "authorization_prompt_message": None,
        "timeout_seconds": 300,
        "access_type": "offline",
        "prompt": "consent",
    }
    assert consent.exchange["timeout"] == 30
    assert oauth_flow._WSGIRequestHandler.timeout == 30
    assert token["scopes"] == [READONLY_SCOPE]
    assert token["refresh_token"] == "MARKER-REFRESH"
    assert token["client_secret"] == "MARKER-CLIENT-SECRET"
    assert capsys.readouterr().out == ""
    for name in ("google_auth_oauthlib.flow", "requests_oauthlib.oauth2_session"):
        assert not logging.getLogger(name).isEnabledFor(logging.INFO)


@pytest.mark.parametrize(
    "change",
    [
        {"refresh_token": None},
        {"scope": [READONLY_SCOPE, "invented-scope"]},
        {"scope": "invented-scope"},
    ],
)
def test_the_real_flow_refuses_a_token_that_is_not_what_was_asked_for(
    consent: Consent, settings: Settings, change: dict
) -> None:
    consent.answer |= change

    with pytest.raises(google_provider.SignInRefused):
        run_sign_in_flow(settings.private_dir)


def test_the_real_flow_refuses_another_token_address(
    consent: Consent, settings: Settings
) -> None:
    _client_file(settings, token_uri="https://example.invalid/token")

    with pytest.raises(google_provider.SignInRefused):
        run_sign_in_flow(settings.private_dir)
    assert consent.calls == []


def test_a_configured_google_uses_the_real_flow_only_when_asked(
    consent: Consent, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    app = create_app(settings, calendar_auto_pull=False)
    with TestClient(app, base_url=BASE_URL) as client:
        assert _google(client)["state"] == "needs_sign_in"
        assert consent.calls == []
        app.state.calendar._coordinator.stop()  # No pull may reach Google.

        answers = [_sign_in(client)]
        assert app.state.calendar.wait_for_sign_in(0.3) is False
        answers.append(client.get(STATUS).json())

    assert app.state.calendar.wait_for_sign_in(5) is True
    assert len(consent.calls) == 1
    assert token_file_path(settings.private_dir).is_file()
    assert "MARKER" not in caplog.text + json.dumps(answers)


# A refresh of the old token, beside a new sign-in.


def test_a_refresh_never_writes_over_a_newer_sign_in(settings: Settings) -> None:
    path = token_file_path(settings.private_dir)
    path.parent.mkdir(parents=True)
    old = {
        "token": "old-access",
        "refresh_token": "old-refresh",
        "client_id": "invented-id",
        "client_secret": "invented-secret",
        "scopes": [READONLY_SCOPE],
    }
    path.write_text(json.dumps(old), encoding="utf-8")
    newer = json.dumps(old | {"refresh_token": "new-refresh"}).encode()

    def session(credentials: Any, auth_request: Any) -> Any:
        class Session:
            def request(self, *args: Any, **kwargs: Any) -> Any:
                credentials.token = "refreshed-access"
                path.write_bytes(newer)  # The owner signs in meanwhile.
                raise OSError

            def close(self) -> None:
                pass

        return Session()

    provider = GoogleProvider(settings.private_dir, session_factory=session)
    window = Window(date(2031, 3, 1), date(2031, 10, 1))
    with pytest.raises(ProviderError):
        provider.pull(window)

    assert path.read_bytes() == newer
