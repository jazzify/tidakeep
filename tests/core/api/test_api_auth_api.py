import asyncio
from typing import Any

from pytest_mock import MockerFixture

from tidakeep.core.api.auth import AuthAPI
from tidakeep.core.models.tidal.responses import (
    AuthDeviceResponse,
    AuthResponse,
    AuthResponseWithRefresh,
    AuthTokenResponse,
    SessionResponse,
)


def _mock_auth_client(mocker: MockerFixture) -> Any:
    client = mocker.AsyncMock()

    client.get_device_auth.return_value = {
        "deviceCode": "abc",
        "userCode": "123",
        "verificationUri": "https://verify",
        "verificationUriComplete": "https://verify?code=123",
        "expiresIn": 300,
        "interval": 5,
    }

    user_data: dict[str, Any] = {
        "userId": 1,
        "email": "test@example.com",
        "countryCode": "US",
        "fullName": None,
        "firstName": None,
        "lastName": None,
        "nickname": None,
        "username": "tester",
        "address": None,
        "city": None,
        "postalcode": None,
        "usState": None,
        "phoneNumber": None,
        "birthday": None,
        "channelId": 0,
        "parentId": 0,
        "acceptedEULA": True,
        "created": 0,
        "updated": 0,
        "facebookUid": 0,
        "appleUid": None,
        "googleUid": None,
        "accountLinkCreated": True,
        "emailVerified": True,
        "newUser": True,
    }

    auth_base: dict[str, Any] = {
        "access_token": "token123",
        "refresh_token": "refresh123",
        "expires_in": 3600,
        "user_id": 1,
        "scope": "r_usr",
        "clientName": "tidal",
        "token_type": "Bearer",
        "user": user_data,
    }

    client.get_auth.return_value = auth_base.copy()
    client.refresh_token.return_value = auth_base.copy()
    client.logout_token.return_value = None

    return client


def _mock_android_client(mocker: MockerFixture) -> Any:
    client = mocker.AsyncMock()

    # get_auth_url is sync (no HTTP), so use a regular Mock
    from unittest.mock import MagicMock

    client.get_auth_url = MagicMock(return_value=("https://login.uri", "verifier"))
    client.get_auth.return_value = {
        "access_token": "androidtoken",
        "refresh_token": "androidrefresh",
        "expires_in": 3600,
    }
    client.get_session.return_value = {
        "sessionId": "sid",
        "userId": 7,
        "countryCode": "CO",
        "channelId": 0,
        "partnerId": 0,
        "client": {
            "id": 1,
            "name": "android",
            "authorizedForOffline": False,
            "authorizedForOfflineDate": None,
        },
    }
    client.refresh_token.return_value = {
        "access_token": "refreshed",
        "refresh_token": "rotated",
        "expires_in": 3600,
    }

    return client


def test_get_device_auth_returns_model(mocker: MockerFixture) -> None:
    mock_auth_client = _mock_auth_client(mocker)
    api = AuthAPI(device_client=mock_auth_client)
    result = asyncio.run(api.get_device_auth())

    mock_auth_client.get_device_auth.assert_called_once()
    assert isinstance(result, AuthDeviceResponse)
    assert result.deviceCode == "abc"
    assert result.interval == 5


def test_get_device_auth_token_returns_model(mocker: MockerFixture) -> None:
    mock_auth_client = _mock_auth_client(mocker)
    api = AuthAPI(device_client=mock_auth_client)
    result = asyncio.run(api.get_device_auth_token("device123"))

    mock_auth_client.get_auth.assert_called_once_with("device123")
    assert isinstance(result, AuthResponseWithRefresh)
    assert result.access_token == "token123"
    assert result.refresh_token == "refresh123"
    assert result.user.userId == 1


def test_refresh_token_returns_model(mocker: MockerFixture) -> None:
    mock_auth_client = _mock_auth_client(mocker)
    api = AuthAPI(device_client=mock_auth_client)
    result = asyncio.run(api.refresh_token("refresh123", "device"))

    mock_auth_client.refresh_token.assert_called_once_with("refresh123")
    assert isinstance(result, AuthResponse)
    assert result.access_token == "token123"


def test_refresh_token_routes_to_android_client(mocker: MockerFixture) -> None:
    mock_auth_client = _mock_auth_client(mocker)
    mock_android_client = _mock_android_client(mocker)
    api = AuthAPI(device_client=mock_auth_client, android_client=mock_android_client)

    result = asyncio.run(api.refresh_token("androidrefresh", "android"))

    mock_android_client.refresh_token.assert_called_once_with("androidrefresh")
    mock_auth_client.refresh_token.assert_not_called()
    assert result.access_token == "refreshed"


def test_get_android_auth_url_returns_url_and_verifier(mocker: MockerFixture) -> None:
    mock_android_client = _mock_android_client(mocker)
    api = AuthAPI(android_client=mock_android_client)

    assert api.get_android_auth_url() == ("https://login.uri", "verifier")


def test_get_android_auth_token_returns_model(mocker: MockerFixture) -> None:
    mock_android_client = _mock_android_client(mocker)
    api = AuthAPI(android_client=mock_android_client)
    result = asyncio.run(
        api.get_android_auth_token("https://callback?code=abc", "verifier")
    )

    mock_android_client.get_auth.assert_called_once_with(
        "https://callback?code=abc", "verifier"
    )
    assert isinstance(result, AuthTokenResponse)
    assert result.access_token == "androidtoken"
    assert result.refresh_token == "androidrefresh"


def test_get_session_returns_model(mocker: MockerFixture) -> None:
    mock_android_client = _mock_android_client(mocker)
    api = AuthAPI(android_client=mock_android_client)
    result = asyncio.run(api.get_session("androidtoken"))

    mock_android_client.get_session.assert_called_once_with("androidtoken")
    assert isinstance(result, SessionResponse)
    assert result.userId == 7
    assert result.countryCode == "CO"


def test_logout_token_calls_client(mocker: MockerFixture) -> None:
    mock_auth_client = _mock_auth_client(mocker)
    api = AuthAPI(device_client=mock_auth_client)
    asyncio.run(api.logout_token("token123"))

    mock_auth_client.logout_token.assert_called_once_with("token123")
