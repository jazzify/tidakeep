import asyncio
from types import SimpleNamespace

import pytest
from aiohttp import ClientResponseError
from support import NOW, auth_data, http_error

from tidakeep.core.api.service import (
    LogoutStatus,
    RefreshStatus,
)
from tidakeep.core.exceptions import AuthClientError, AuthMethodError, AuthRequiredError
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.models.login import (
    LoginAttempt,
    LoginDone,
    LoginExpired,
    LoginPending,
)

FULL = auth_data(token="old", refresh_token="refresh", expires_at=NOW + 3600)


def attempt(expires_in: int = 60, interval: int = 1):
    return LoginAttempt(
        method="device",
        url="https://verify",
        needs_callback=False,
        secret="dev",
        expires_in=expires_in,
        interval=interval,
    )


def android_attempt():
    return LoginAttempt(
        method="android",
        url="https://login.uri",
        needs_callback=True,
        secret="verifier",
    )


async def collect(events):
    return [event async for event in events]


def android_login(service):
    events = service.complete_login(android_attempt(), "https://callback?code=abc")
    return asyncio.run(collect(events))


def auth_response():
    return SimpleNamespace(
        access_token="new",
        refresh_token="newrefresh",
        expires_in=3600,
        user_id=7,
        user=SimpleNamespace(countryCode="CO"),
    )


# require


def test_require_returns_complete_data(make_auth):
    service, *_ = make_auth(FULL)
    auth = service.require()
    assert (auth.token, auth.user_id, auth.country_code) == ("old", "1", "US")


def test_require_lists_missing_fields(make_auth):
    service, *_ = make_auth(AuthData(token="t", user_id="1"))
    with pytest.raises(AuthRequiredError) as exc:
        service.require()
    assert set(exc.value.missing) == {"refresh_token", "country_code"}


# login


def test_device_login_waits_then_saves(make_auth):
    service, store, api, sleeps = make_auth()
    api._request_token.side_effect = [
        AuthClientError(error="authorization_pending"),
        auth_response(),
    ]

    events = asyncio.run(collect(service.complete_login(attempt(interval=5))))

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


def test_device_login_expired_saves_nothing(make_auth):
    service, store, api, _ = make_auth()
    api._request_token.side_effect = AuthClientError(error="expired_token")

    events = asyncio.run(collect(service.complete_login(attempt())))

    assert events == [LoginExpired()]
    assert store.load() == AuthData()


def test_device_login_unknown_error_is_raised(make_auth):
    service, _, api, _ = make_auth()
    api._request_token.side_effect = AuthClientError(error="access_denied")

    with pytest.raises(AuthClientError):
        asyncio.run(collect(service.complete_login(attempt())))


def test_android_start_login_needs_callback(make_auth):
    service, _, api, _ = make_auth(method="android")
    api._authorization_url.return_value = ("https://login.uri", "verifier")

    assert asyncio.run(service.start_login()) == android_attempt()


def test_android_login_without_callback_fails(make_auth):
    service, _, api, _ = make_auth(method="android")

    with pytest.raises(ValueError):
        asyncio.run(collect(service.complete_login(android_attempt())))

    api._exchange_code.assert_not_called()


def test_android_login_saves_android_data(make_auth):
    service, store, api, _ = make_auth(method="android")
    api._exchange_code.return_value = SimpleNamespace(
        access_token="androidtoken",
        refresh_token="androidrefresh",
        expires_in=3600,
    )
    api._get_session.return_value = SimpleNamespace(userId=7, countryCode="CO")

    [done] = android_login(service)

    api._exchange_code.assert_called_once_with("https://callback?code=abc", "verifier")
    api._get_session.assert_called_once_with("androidtoken")
    data = done.auth_data
    assert data.auth_method == "android"
    assert (data.token, data.refresh_token, data.user_id) == (
        "androidtoken",
        "androidrefresh",
        "7",
    )
    assert data.country_code == "CO"
    assert data.expires_at == NOW + 3600
    assert store.load() == data


def test_android_login_requires_refresh_token(make_auth):
    service, store, api, _ = make_auth(method="android")
    api._exchange_code.return_value = SimpleNamespace(
        access_token="androidtoken", refresh_token=None, expires_in=3600
    )

    with pytest.raises(RuntimeError):
        android_login(service)

    api._get_session.assert_not_called()
    assert store.load() == AuthData()


# method mismatch


@pytest.mark.parametrize("action", ["refresh", "logout"])
def test_other_method_token_is_rejected(action, make_auth):
    data = FULL.model_copy(update={"auth_method": "android"})
    service, store, api, _ = make_auth(data)
    call = service.refresh(force=True) if action == "refresh" else service.logout()

    with pytest.raises(AuthMethodError):
        asyncio.run(call)

    api.refresh_token.assert_not_called()
    api.logout_token.assert_not_called()
    assert store.load() == data


# refresh


def test_refresh_not_logged_in(make_auth):
    service, _, device_client, _ = make_auth()
    result = asyncio.run(service.refresh())
    assert result.status is RefreshStatus.NOT_LOGGED_IN
    device_client.refresh_token.assert_not_called()


def test_refresh_skipped_while_valid(make_auth):
    service, _, device_client, _ = make_auth(FULL)
    result = asyncio.run(service.refresh())
    assert result.status is RefreshStatus.STILL_VALID
    device_client.refresh_token.assert_not_called()


def test_refresh_early_expire_and_force(make_auth):
    service, _, device_client, _ = make_auth(FULL)
    device_client.refresh_token.return_value = SimpleNamespace(
        access_token="n", expires_in=10
    )

    assert (
        asyncio.run(service.refresh(early_expire=7200)).status
        is RefreshStatus.REFRESHED
    )
    assert asyncio.run(service.refresh(force=True)).status is RefreshStatus.REFRESHED
    assert device_client.refresh_token.call_count == 2


def test_refresh_persists_new_token(make_auth):
    service, store, device_client, _ = make_auth(FULL)
    device_client.refresh_token.return_value = SimpleNamespace(
        access_token="fresh", expires_in=100
    )

    assert asyncio.run(service.refresh_access_token()) == "fresh"
    device_client.refresh_token.assert_called_once_with("refresh")
    assert store.load().token == "fresh"
    assert store.load().expires_at == NOW + 100
    assert store.load().refresh_token == "refresh"


def test_refresh_access_token_requires_login(make_auth):
    service, *_ = make_auth()
    with pytest.raises(AuthRequiredError):
        asyncio.run(service.refresh_access_token())


# logout


def test_logout_no_session(make_auth):
    service, _, device_client, _ = make_auth()
    result = asyncio.run(service.logout())
    assert result.status is LogoutStatus.NO_SESSION
    device_client.logout_token.assert_not_called()


def test_logout_clears_data(make_auth):
    service, store, device_client, _ = make_auth(FULL)
    result = asyncio.run(service.logout())
    assert result.status is LogoutStatus.LOGGED_OUT
    device_client.logout_token.assert_called_once_with("old")
    assert store.load() == AuthData()


@pytest.mark.parametrize("force", [False, True])
def test_logout_unauthorized_clears_data(force: bool, make_auth):
    service, store, device_client, _ = make_auth(FULL)
    device_client.logout_token.side_effect = http_error(401)

    result = asyncio.run(service.logout(force=force))

    assert result.status is LogoutStatus.LOGGED_OUT
    assert result.error is None
    assert store.load() == AuthData()


def test_logout_failure_retains_without_force(make_auth):
    service, store, device_client, _ = make_auth(FULL)
    device_client.logout_token.side_effect = http_error(500)

    result = asyncio.run(service.logout())

    assert result.status is LogoutStatus.RETAINED
    assert isinstance(result.error, ClientResponseError)
    assert store.load().token == "old"


def test_logout_failure_with_force_clears(make_auth):
    service, store, device_client, _ = make_auth(FULL)
    device_client.logout_token.side_effect = http_error(500)

    result = asyncio.run(service.logout(force=True))
    assert result.status is LogoutStatus.FORCED
    assert store.load() == AuthData()
