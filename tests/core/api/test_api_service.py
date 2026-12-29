import asyncio
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.api.service import (
    AuthService,
    LoginDone,
    LoginExpired,
    LoginPending,
    LogoutStatus,
    RefreshStatus,
)
from tidakeep.core.api.store import MemoryAuthStore
from tidakeep.core.exceptions import AuthClientError, AuthRequiredError
from tidakeep.core.models.credentials import AuthData

NOW = 1000

FULL = AuthData(
    token="old",
    refresh_token="refresh",
    expires_at=NOW + 3600,
    user_id="1",
    country_code="US",
)


def make(mocker: MockerFixture, data: AuthData | None = None):
    device_client = mocker.AsyncMock()
    android_client = mocker.AsyncMock()
    # get_auth_url is sync (no HTTP), so use a regular Mock
    android_client.get_auth_url = mocker.MagicMock()
    store = MemoryAuthStore(data)
    sleeps: list[float] = []

    async def async_sleep(duration):
        sleeps.append(duration)

    service = AuthService(
        store, device_client, android_client, clock=lambda: NOW, sleep=async_sleep
    )
    return service, store, (device_client, android_client), sleeps


def device(expires_in: int = 60, interval: int = 1):
    return SimpleNamespace(deviceCode="dev", expiresIn=expires_in, interval=interval)


def auth_response():
    return SimpleNamespace(
        access_token="new",
        refresh_token="newrefresh",
        expires_in=3600,
        user_id=7,
        user=SimpleNamespace(countryCode="CO"),
    )


# require


def test_require_returns_complete_data(mocker: MockerFixture):
    service, *_ = make(mocker, FULL)
    auth = service.require()
    assert (auth.token, auth.user_id, auth.country_code) == ("old", "1", "US")


def test_require_lists_missing_fields(mocker: MockerFixture):
    service, *_ = make(mocker, AuthData(token="t", user_id="1"))
    with pytest.raises(AuthRequiredError) as exc:
        service.require()
    assert set(exc.value.missing) == {"refresh_token", "country_code"}


# login


def test_poll_login_waits_then_saves(mocker: MockerFixture):
    service, store, (device_client, _), sleeps = make(mocker)
    device_client.get_auth.side_effect = [
        AuthClientError(error="authorization_pending"),
        auth_response(),
    ]

    async def run():
        events = []
        async for event in service.poll_device_login(device(expires_in=60, interval=5)):
            events.append(event)
        return events

    events = asyncio.run(run())

    assert events[0] == LoginPending(seconds_left=60)
    assert isinstance(events[1], LoginDone)
    assert sleeps == [5, 5]
    saved = store.load()
    assert (saved.token, saved.refresh_token, saved.user_id) == (
        "new",
        "newrefresh",
        "7",
    )
    assert saved.country_code == "CO"
    assert saved.expires_at == NOW + 3600


def test_poll_login_expired_saves_nothing(mocker: MockerFixture):
    service, store, (device_client, _), _ = make(mocker)
    device_client.get_auth.side_effect = AuthClientError(error="expired_token")

    async def run():
        events = []
        async for event in service.poll_device_login(device()):
            events.append(event)
        return events

    events = asyncio.run(run())
    assert events == [LoginExpired()]
    assert store.load() == AuthData()


def test_poll_login_unknown_error_is_raised(mocker: MockerFixture):
    service, _, (device_client, _), _ = make(mocker)
    device_client.get_auth.side_effect = AuthClientError(error="access_denied")

    async def run():
        async for _ in service.poll_device_login(device()):
            pass

    with pytest.raises(AuthClientError):
        asyncio.run(run())


# android login


def test_start_android_login_returns_url_and_verifier(mocker: MockerFixture):
    service, _, (_, android_client), _ = make(mocker)
    android_client.get_auth_url.return_value = ("https://login.uri", "verifier")

    assert service.start_android_login() == ("https://login.uri", "verifier")


def test_complete_android_login_saves_android_data(mocker: MockerFixture):
    service, store, (_, android_client), _ = make(mocker)
    android_client.get_auth.return_value = SimpleNamespace(
        access_token="androidtoken",
        refresh_token="androidrefresh",
        expires_in=3600,
    )
    android_client.get_session.return_value = SimpleNamespace(
        userId=7, countryCode="CO"
    )

    data = asyncio.run(
        service.complete_android_login("https://callback?code=abc", "verifier")
    )

    android_client.get_auth.assert_called_once_with(
        "https://callback?code=abc", "verifier"
    )
    android_client.get_session.assert_called_once_with("androidtoken")
    assert data.auth_method == "android"
    assert (data.token, data.refresh_token, data.user_id) == (
        "androidtoken",
        "androidrefresh",
        "7",
    )
    assert data.country_code == "CO"
    assert data.expires_at == NOW + 3600
    assert store.load() == data


def test_complete_android_login_requires_refresh_token(mocker: MockerFixture):
    service, store, (_, android_client), _ = make(mocker)
    android_client.get_auth.return_value = SimpleNamespace(
        access_token="androidtoken",
        refresh_token=None,
        expires_in=3600,
    )

    with pytest.raises(RuntimeError):
        asyncio.run(
            service.complete_android_login("https://callback?code=abc", "verifier")
        )

    android_client.get_session.assert_not_called()
    assert store.load() == AuthData()


# refresh


def test_refresh_routes_android_tokens_to_android_client(mocker: MockerFixture):
    android = AuthData(
        token="old",
        refresh_token="refresh",
        expires_at=0,
        user_id="1",
        country_code="US",
        auth_method="android",
    )
    service, _, (device_client, android_client), _ = make(mocker, android)
    android_client.refresh_token.return_value = SimpleNamespace(
        access_token="n", expires_in=10
    )

    asyncio.run(service.refresh(force=True))

    android_client.refresh_token.assert_called_once_with("refresh")
    device_client.refresh_token.assert_not_called()


def test_refresh_not_logged_in(mocker: MockerFixture):
    service, _, (device_client, _), _ = make(mocker)
    result = asyncio.run(service.refresh())
    assert result.status is RefreshStatus.NOT_LOGGED_IN
    device_client.refresh_token.assert_not_called()


def test_refresh_skipped_while_valid(mocker: MockerFixture):
    service, _, (device_client, _), _ = make(mocker, FULL)
    result = asyncio.run(service.refresh())
    assert result.status is RefreshStatus.STILL_VALID
    device_client.refresh_token.assert_not_called()


def test_refresh_early_expire_and_force(mocker: MockerFixture):
    service, _, (device_client, _), _ = make(mocker, FULL)
    device_client.refresh_token.return_value = SimpleNamespace(
        access_token="n", expires_in=10
    )

    assert (
        asyncio.run(service.refresh(early_expire=7200)).status
        is RefreshStatus.REFRESHED
    )
    assert asyncio.run(service.refresh(force=True)).status is RefreshStatus.REFRESHED
    assert device_client.refresh_token.call_count == 2


def test_refresh_persists_new_token(mocker: MockerFixture):
    service, store, (device_client, _), _ = make(mocker, FULL)
    device_client.refresh_token.return_value = SimpleNamespace(
        access_token="fresh", expires_in=100
    )

    assert asyncio.run(service.refresh_access_token()) == "fresh"
    device_client.refresh_token.assert_called_once_with("refresh")
    assert store.load().token == "fresh"
    assert store.load().expires_at == NOW + 100
    assert store.load().refresh_token == "refresh"


def test_refresh_access_token_requires_login(mocker: MockerFixture):
    service, *_ = make(mocker)
    with pytest.raises(AuthRequiredError):
        asyncio.run(service.refresh_access_token())


# logout


def test_logout_no_session(mocker: MockerFixture):
    service, _, (device_client, _), _ = make(mocker)
    result = asyncio.run(service.logout())
    assert result.status is LogoutStatus.NO_SESSION
    device_client.logout_token.assert_not_called()


def test_logout_clears_data(mocker: MockerFixture):
    service, store, (device_client, _), _ = make(mocker, FULL)
    result = asyncio.run(service.logout())
    assert result.status is LogoutStatus.LOGGED_OUT
    device_client.logout_token.assert_called_once_with("old")
    assert store.load() == AuthData()


def test_logout_failure_retains_without_force(mocker: MockerFixture):
    service, store, (device_client, _), _ = make(mocker, FULL)
    device_client.logout_token.side_effect = RuntimeError("down")

    result = asyncio.run(service.logout())

    assert result.status is LogoutStatus.RETAINED
    assert isinstance(result.error, RuntimeError)
    assert store.load().token == "old"


def test_logout_failure_with_force_clears(mocker: MockerFixture):
    service, store, (device_client, _), _ = make(mocker, FULL)
    device_client.logout_token.side_effect = RuntimeError("down")

    result = asyncio.run(service.logout(force=True))
    assert result.status is LogoutStatus.FORCED
    assert store.load() == AuthData()
