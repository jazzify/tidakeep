import asyncio
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import aiohttp
import pytest
from pytest_mock import MockerFixture

from tidakeep.core.clients.auth import AuthClientAndroid, AuthClientDevice
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.models.tidal.responses import (
    AuthDeviceResponse,
    AuthResponse,
    AuthResponseWithRefresh,
    AuthTokenResponse,
    SessionResponse,
)

TOKEN_URL = "https://auth.tidal.com/v1/oauth2/token"
OAUTH_ERROR = {
    "error": "invalid_grant",
    "status": 400,
    "sub_status": 1001,
    "error_description": "invalid",
}
DEVICE_BODY = {
    "deviceCode": "abc",
    "userCode": "123",
    "verificationUri": "https://verify",
    "verificationUriComplete": "https://verify?code=123",
    "expiresIn": 300,
    "interval": 5,
}
USER = {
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
AUTH_BODY = {
    "access_token": "token123",
    "refresh_token": "refresh123",
    "expires_in": 3600,
    "user_id": 1,
    "scope": "r_usr",
    "clientName": "tidal",
    "token_type": "Bearer",
    "user": USER,
}
SESSION_BODY = {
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


def _make_response(mocker: MockerFixture, body=None, status: int = 200):
    response = mocker.MagicMock()
    response.status = status
    response.json = mocker.AsyncMock(return_value=body)
    return response


def _make_mock_session(mocker: MockerFixture, response):
    """Patch aiohttp.ClientSession so every request returns `response`."""
    request_cm = mocker.MagicMock()  # MagicMock supports `async with`
    request_cm.__aenter__.return_value = response
    request_cm.__aexit__.return_value = False

    session = mocker.MagicMock()
    session.post.return_value = request_cm
    session.get.return_value = request_cm

    session_cm = mocker.MagicMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = False

    mocker.patch(
        "tidakeep.core.clients.auth.aiohttp.ClientSession", return_value=session_cm
    )
    return session


def test_get_device_auth_calls_request(mocker: MockerFixture):
    response = _make_response(mocker, DEVICE_BODY)
    session = _make_mock_session(mocker, response)

    client = AuthClientDevice()
    result = asyncio.run(client.get_device_auth())

    session.post.assert_called_once_with(
        "https://auth.tidal.com/v1/oauth2/device_authorization",
        data={"client_id": client.client_id, "scope": "r_usr+w_usr+w_sub"},
        headers=None,
    )
    assert result == AuthDeviceResponse.model_validate(DEVICE_BODY)


def test_get_auth_returns_model_on_200(mocker: MockerFixture):
    _make_mock_session(mocker, _make_response(mocker, AUTH_BODY))

    result = asyncio.run(AuthClientDevice().get_auth("device123"))

    assert isinstance(result, AuthResponseWithRefresh)
    assert result.refresh_token == "refresh123"


def test_get_auth_raises_on_oauth_error(mocker: MockerFixture):
    _make_mock_session(mocker, _make_response(mocker, OAUTH_ERROR, status=400))

    with pytest.raises(AuthClientError) as exc_info:
        asyncio.run(AuthClientDevice().get_auth("device123"))

    assert exc_info.value.error == "invalid_grant"


def test_refresh_token(mocker: MockerFixture):
    session = _make_mock_session(mocker, _make_response(mocker, AUTH_BODY))
    client = AuthClientDevice()

    result = asyncio.run(client.refresh_token("token"))

    assert isinstance(result, AuthResponse)
    call = session.post.call_args
    assert call.args == (TOKEN_URL,)
    assert call.kwargs["data"]["grant_type"] == "refresh_token"
    assert call.kwargs["data"]["refresh_token"] == "token"
    assert call.kwargs["headers"]["Authorization"].startswith("Basic ")


@pytest.mark.parametrize("client_class", [AuthClientDevice, AuthClientAndroid])
def test_refresh_token_raises_on_oauth_error(mocker: MockerFixture, client_class):
    _make_mock_session(mocker, _make_response(mocker, OAUTH_ERROR, status=400))

    with pytest.raises(AuthClientError):
        asyncio.run(client_class().refresh_token("token"))


def test_non_json_error_page_raises_http_error(mocker: MockerFixture):
    response = _make_response(mocker, status=502)
    response.json.side_effect = ValueError("not json")
    response.raise_for_status.side_effect = aiohttp.ClientError("bad gateway")
    _make_mock_session(mocker, response)

    with pytest.raises(aiohttp.ClientError):
        asyncio.run(AuthClientDevice().get_device_auth())


def test_android_get_auth_sends_code_and_verifier(mocker: MockerFixture):
    body = {"access_token": "a", "expires_in": 3600}
    session = _make_mock_session(mocker, _make_response(mocker, body))

    result = asyncio.run(AuthClientAndroid().get_auth("the-code", "the-verifier"))
    assert isinstance(result, AuthTokenResponse)

    data = session.post.call_args.kwargs["data"]
    assert data["grant_type"] == "authorization_code"
    assert data["code"] == "the-code"
    assert data["code_verifier"] == "the-verifier"


def test_android_auth_url_has_matching_pkce_challenge():
    url, verifier = AuthClientAndroid().get_auth_url()

    digest = hashlib.sha256(verifier.encode()).digest()
    expected = base64.urlsafe_b64encode(digest).decode().rstrip("=")

    assert parse_qs(urlsplit(url).query)["code_challenge"] == [expected]
    assert len(verifier) == 128


def test_logout_token(mocker: MockerFixture):
    session = _make_mock_session(mocker, _make_response(mocker))

    asyncio.run(AuthClientDevice().logout_token("token"))

    session.post.assert_called_once_with(
        "https://api.tidal.com/v1/logout",
        headers={"authorization": "Bearer token"},
    )


def test_android_refresh_token_returns_model(mocker: MockerFixture):
    body = {"access_token": "a", "expires_in": 3600}
    _make_mock_session(mocker, _make_response(mocker, body))

    result = asyncio.run(AuthClientAndroid().refresh_token("token"))

    assert isinstance(result, AuthTokenResponse)


def test_android_get_session_returns_model(mocker: MockerFixture):
    _make_mock_session(mocker, _make_response(mocker, SESSION_BODY))

    result = asyncio.run(AuthClientAndroid().get_session("token"))

    assert isinstance(result, SessionResponse)
    assert result.userId == 7
