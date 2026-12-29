import asyncio
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import aiohttp
import pytest
from pytest_mock import MockerFixture

from tidakeep.core.clients.auth import AuthClient, AuthClientAndroid
from tidakeep.core.exceptions import AuthClientError

TOKEN_URL = "https://auth.tidal.com/v1/oauth2/token"
OAUTH_ERROR = {
    "error": "invalid_grant",
    "status": 400,
    "sub_status": 1001,
    "error_description": "invalid",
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
    response = _make_response(mocker, {"device_code": "abc"})
    session = _make_mock_session(mocker, response)

    client = AuthClient()
    result = asyncio.run(client.get_device_auth())

    session.post.assert_called_once_with(
        "https://auth.tidal.com/v1/oauth2/device_authorization",
        data={"client_id": client.client_id, "scope": "r_usr+w_usr+w_sub"},
        headers=None,
    )
    assert result == {"device_code": "abc"}


def test_get_auth_returns_json_on_200(mocker: MockerFixture):
    body = {"access_token": "a", "refresh_token": "r", "expires_in": 3600}
    _make_mock_session(mocker, _make_response(mocker, body))

    assert asyncio.run(AuthClient().get_auth("device123")) == body


def test_get_auth_raises_on_oauth_error(mocker: MockerFixture):
    _make_mock_session(mocker, _make_response(mocker, OAUTH_ERROR, status=400))

    with pytest.raises(AuthClientError) as exc_info:
        asyncio.run(AuthClient().get_auth("device123"))

    assert exc_info.value.error == "invalid_grant"


def test_refresh_token(mocker: MockerFixture):
    session = _make_mock_session(mocker, _make_response(mocker, {"token": "abc"}))
    client = AuthClient()

    result = asyncio.run(client.refresh_token("token"))

    assert result == {"token": "abc"}
    call = session.post.call_args
    assert call.args == (TOKEN_URL,)
    assert call.kwargs["data"]["grant_type"] == "refresh_token"
    assert call.kwargs["data"]["refresh_token"] == "token"
    assert call.kwargs["headers"]["Authorization"].startswith("Basic ")


@pytest.mark.parametrize("client_class", [AuthClient, AuthClientAndroid])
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
        asyncio.run(AuthClient().get_device_auth())


def test_android_get_auth_sends_code_and_verifier(mocker: MockerFixture):
    session = _make_mock_session(mocker, _make_response(mocker, {}))

    asyncio.run(AuthClientAndroid().get_auth("the-code", "the-verifier"))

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

    asyncio.run(AuthClient().logout_token("token"))

    session.post.assert_called_once_with(
        "https://api.tidal.com/v1/logout",
        headers={"authorization": "Bearer token"},
    )
