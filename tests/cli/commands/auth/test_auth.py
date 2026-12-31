from time import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ClientResponseError
from typer.testing import CliRunner

from tidakeep.cli.commands.auth import auth_command
from tidakeep.core.api.service import AuthService
from tidakeep.core.api.store import MemoryAuthStore
from tidakeep.core.clients.auth import AndroidAuth, DeviceAuth
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.models.credentials import AuthData

runner = CliRunner()


async def no_sleep(_):
    pass


def device_auth_mock(**kwargs) -> Any:
    """A `DeviceAuth` with its HTTP calls mocked."""
    authenticator = DeviceAuth(sleep=no_sleep, **kwargs)
    for name in [
        "_request_device_code",
        "_request_token",
        "refresh_token",
        "logout_token",
    ]:
        setattr(authenticator, name, AsyncMock())
    return authenticator


def android_auth_mock(**kwargs) -> Any:
    """An `AndroidAuth` with its HTTP calls mocked."""
    authenticator = AndroidAuth(**kwargs)
    authenticator._authorization_url = MagicMock()
    for name in ["_exchange_code", "_get_session"]:
        setattr(authenticator, name, AsyncMock())
    return authenticator


NOW = 1000


def run(service: AuthService, args: list[str], input: str | None = None):
    """Run an auth command with `service` as the CLI's `Tidakeep.auth`."""
    fake = SimpleNamespace(auth=service, use_auth_method=lambda _: service)
    with patch("tidakeep.cli.state._tidakeep", fake):
        return runner.invoke(auth_command, args, input=input)


def invoke(args: list[str], data: AuthData | None = None):
    """Run an auth command against an in-memory store and a mocked Tidal API."""
    device_client = device_auth_mock()
    store = MemoryAuthStore(data)

    service = AuthService(store, device_client, clock=lambda: NOW)
    result = run(service, args)
    return result, store, device_client


def device_auth() -> MagicMock:
    device = MagicMock()
    device.verificationUriComplete = "verify.uri"
    device.deviceCode = "device123"
    device.expiresIn = 60
    device.interval = 1
    return device


def auth_response() -> MagicMock:
    auth = MagicMock()
    auth.access_token = "newtoken"
    auth.refresh_token = "refreshtoken"
    auth.expires_in = 3600
    auth.user_id = 123
    auth.user.countryCode = "US"
    return auth


def test_login_already_logged():
    """Should exit early if user is logged in."""

    result, _, device_client = invoke(["login"], AuthData(token="token"))

    assert "Already logged in." in result.stdout
    device_client._request_device_code.assert_not_called()
    assert result.exit_code == 0


def test_login_success():
    """Should save user token."""

    device_client = device_auth_mock(clock=lambda: NOW)
    device_client._request_device_code.return_value = device_auth()
    device_client._request_token.side_effect = [
        AuthClientError(error="authorization_pending"),
        auth_response(),
    ]
    store = MemoryAuthStore()

    service = AuthService(store, device_client, clock=lambda: NOW)

    with patch("tidakeep.cli.commands.auth.typer.launch") as mock_launch:
        result = run(service, ["login"])

    mock_launch.assert_called_once_with("https://verify.uri")
    saved = store.load()
    assert saved.token == "newtoken"
    assert saved.refresh_token == "refreshtoken"
    assert saved.user_id == "123"
    assert saved.country_code == "US"
    assert saved.expires_at == NOW + 3600
    assert result.exit_code == 0


def test_login_no_browser():
    device_client = device_auth_mock()
    device_client._request_device_code.return_value = device_auth()
    device_client._request_token.return_value = auth_response()

    service = AuthService(
        MemoryAuthStore(),
        device_client,
        clock=lambda: NOW,
    )

    with patch("tidakeep.cli.commands.auth.typer.launch") as mock_launch:
        result = run(service, ["login", "--no-browser"])

    mock_launch.assert_not_called()
    assert "https://verify.uri" in result.stdout


def test_login_expired():
    """Should not save token and exit."""

    device_client = device_auth_mock()
    device_client._request_device_code.return_value = device_auth()
    device_client._request_token.side_effect = AuthClientError(error="expired_token")
    store = MemoryAuthStore()

    service = AuthService(store, device_client, clock=lambda: NOW)

    with patch("tidakeep.cli.commands.auth.typer.launch") as mock_launch:
        result = run(service, ["login"])

    mock_launch.assert_called_once_with("https://verify.uri")
    assert store.load() == AuthData()
    assert "Time for authentication has expired." in result.stdout
    assert result.exit_code == 1


def test_login_android_saves_token():
    """With `--android`, the pasted URL completes it."""

    android_client = android_auth_mock(clock=lambda: NOW)
    android_client._authorization_url.return_value = ("https://login.uri", "verifier")
    android_client._exchange_code.return_value = SimpleNamespace(
        access_token="androidtoken",
        refresh_token="androidrefresh",
        expires_in=3600,
    )
    android_client._get_session.return_value = SimpleNamespace(
        userId=7, countryCode="CO"
    )
    store = MemoryAuthStore()

    service = AuthService(store, android_client, clock=lambda: NOW)

    with patch("tidakeep.cli.commands.auth.typer.launch") as mock_launch:
        run(
            service,
            ["login", "--android"],
            input="https://tidal.com/android/login/auth?code=abc\n",
        )

    mock_launch.assert_called_once_with("https://login.uri")
    android_client._exchange_code.assert_called_once_with(
        "https://tidal.com/android/login/auth?code=abc", "verifier"
    )
    saved = store.load()
    assert saved.auth_method == "android"
    assert saved.token == "androidtoken"
    assert saved.refresh_token == "androidrefresh"
    assert saved.user_id == "7"
    assert saved.country_code == "CO"


def http_error(status: int, message: str) -> ClientResponseError:
    return ClientResponseError(
        request_info=MagicMock(), history=(), status=status, message=message
    )


def test_logout_with_token():
    """Should clear auth data and logout token in API."""

    result, store, device_client = invoke(["logout"], AuthData(token="token"))

    device_client.logout_token.assert_called_once_with("token")
    assert store.load() == AuthData()
    assert "Logged out successfully!\n" in result.stdout
    assert result.exit_code == 0


def test_logout_no_token():
    """Should do nothing."""

    result, _, device_client = invoke(["logout"], AuthData(token=None))

    device_client.logout_token.assert_not_called()
    assert "No active session found." in result.stdout
    assert result.exit_code == 0


def test_logout_force():
    """Should remove local token even when the API request raises an error."""

    device_client = device_auth_mock()
    device_client.logout_token.side_effect = http_error(500, "Server Down")
    store = MemoryAuthStore(AuthData(token="fake-token"))

    service = AuthService(store, device_client)

    result = run(service, ["logout", "--force"])

    device_client.logout_token.assert_called_once_with("fake-token")
    assert store.load() == AuthData()
    assert "Logout request failed: 500, message='Server Down'" in result.stdout
    assert "Logged out" in result.stdout
    assert "The token may still be valid" in result.stdout
    assert result.exit_code == 0


def test_logout_fails_without_force():
    device_client = device_auth_mock()
    device_client.logout_token.side_effect = http_error(500, "Error")
    store = MemoryAuthStore(AuthData(token="token"))

    service = AuthService(store, device_client)

    result = run(service, ["logout"])

    assert "Still logged in" in result.stdout
    assert "Use --force" in result.stdout
    assert store.load().token == "token"  # data wasn't wiped
    assert result.exit_code == 1


def test_refresh_not_logged_in():
    """Should exit early if refresh_token is missing."""

    result, _, device_client = invoke(["refresh"], AuthData(refresh_token=None))

    assert "Not logged in." in result.stdout
    device_client.refresh_token.assert_not_called()
    assert result.exit_code == 1


def test_refresh_not_expired():
    """Should exit early if token still valid."""

    # real clock: the printed remaining time is computed from the wall time
    data = AuthData(token="abc", refresh_token="ref", expires_at=int(time()) + 3600)
    device_client = device_auth_mock()

    service = AuthService(MemoryAuthStore(data), device_client)

    result = run(service, ["refresh"])

    assert "Auth token expires in" in result.stdout
    device_client.refresh_token.assert_not_called()
    assert result.exit_code == 0


def test_refresh_success():
    """Should refresh token if expired."""

    device_client = device_auth_mock()
    device_client.refresh_token.return_value = MagicMock(
        access_token="newtoken", expires_in=60
    )
    store = MemoryAuthStore(
        AuthData(token="oldtoken", refresh_token="refreshtoken", expires_at=0)
    )

    service = AuthService(store, device_client, clock=lambda: NOW)

    result = run(service, ["refresh"])

    device_client.refresh_token.assert_called_once_with("refreshtoken")
    assert store.load().token == "newtoken"
    assert "Auth token has been refreshed!" in result.stdout
    assert result.exit_code == 0


def test_refresh_force_when_valid():
    device_client = device_auth_mock()
    device_client.refresh_token.return_value = MagicMock(
        access_token="forced", expires_in=60
    )
    data = AuthData(token="abc", refresh_token="ref", expires_at=NOW + 3600)

    service = AuthService(
        MemoryAuthStore(data),
        device_client,
        clock=lambda: NOW,
    )

    result = run(service, ["refresh", "--force"])

    device_client.refresh_token.assert_called_once_with("ref")
    assert "Auth token has been refreshed!" in result.stdout
