import base64
import hashlib
import logging
import secrets
import urllib.parse
from os import environ
from typing import Any

import aiohttp

from tidakeep.core.constants import (
    ANDROID_CLIENT_ID,
    ANDROID_LOGIN_URL,
    ANDROID_REDIRECT_URI,
    API_URL,
    AUTH_METHOD_ANDROID,
    AUTH_URL,
    BASE64_DEVICE_AUTH,
    ENV_AUTH,
)
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.utils.parse import parse_auth_code

log = logging.getLogger("tidakeep")

TIMEOUT = aiohttp.ClientTimeout(total=30)
SCOPE = "r_usr+w_usr+w_sub"


def get_auth_credentials() -> tuple[str, str]:
    client_id, client_secret = base64.b64decode(BASE64_DEVICE_AUTH).decode().split(";")
    env_value = environ.get(ENV_AUTH, None)
    if env_value:
        client_id, client_secret = env_value.split(";")
    log.debug(f"{client_id=}, {bool(env_value)=}")
    return client_id, client_secret


class BaseAuthClient:
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.auth_url = AUTH_URL

    async def _post_oauth(
        self, path: str, data: dict[str, str], headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        """POST to the auth server, raising `AuthClientError` on an OAuth error."""
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as s,
            s.post(
                f"{self.auth_url}/{path}",
                data={"client_id": self.client_id, **data},
                headers=headers,
            ) as res,
        ):
            try:
                body = await res.json()
            except (aiohttp.ContentTypeError, ValueError):
                res.raise_for_status()
                raise
            if res.status >= 400:
                raise AuthClientError(**body)
            return body

    async def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        return await self._post_oauth(
            "token",
            {"grant_type": "refresh_token", "refresh_token": refresh_token},
        )

    async def logout_token(self, access_token: str) -> None:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as s,
            s.post(
                f"{API_URL}/logout",
                headers={"authorization": f"Bearer {access_token}"},
            ) as res,
        ):
            res.raise_for_status()


class AuthClient(BaseAuthClient):
    def __init__(self) -> None:
        client_id, self.client_secret = get_auth_credentials()
        super().__init__(client_id)

    def _basic_auth(self) -> dict[str, str]:
        encoded = aiohttp.encode_basic_auth(self.client_id, self.client_secret)
        return {"Authorization": encoded}

    async def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        return await self._post_oauth(
            "token",
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "scope": SCOPE,
            },
            self._basic_auth(),
        )

    async def get_device_auth(self) -> dict[str, Any]:
        return await self._post_oauth("device_authorization", {"scope": SCOPE})

    async def get_auth(self, device_code: str) -> dict[str, Any]:
        return await self._post_oauth(
            "token",
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": device_code,
                "scope": SCOPE,
            },
            self._basic_auth(),
        )


class AuthClientAndroid(BaseAuthClient):
    """OAuth2 authorization-code + PKCE client for the Tidal Android app."""

    def __init__(self) -> None:
        super().__init__(ANDROID_CLIENT_ID)
        self.redirect_uri = ANDROID_REDIRECT_URI

    def get_auth_url(self) -> tuple[str, str]:
        """Return (authorization URL, PKCE code verifier)."""
        verifier = secrets.token_urlsafe(96)
        hashed = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(hashed).decode("ascii").rstrip("=")

        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "appMode": AUTH_METHOD_ANDROID,
            "lang": "en",
            "restrictSignup": "true",
            "autoredirect": "true",
            "scope": "r_usr+w_usr",
        }

        return f"{ANDROID_LOGIN_URL}?{urllib.parse.urlencode(params)}", verifier

    async def get_auth(self, callback_url: str, verifier: str) -> dict[str, Any]:
        return await self._post_oauth(
            "token",
            {
                "grant_type": "authorization_code",
                "code": parse_auth_code(callback_url),
                "redirect_uri": self.redirect_uri,
                "code_verifier": verifier,
            },
        )

    async def get_session(self, access_token: str) -> dict[str, Any]:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as s,
            s.get(
                f"{API_URL}/sessions",
                headers={"authorization": f"Bearer {access_token}"},
            ) as res,
        ):
            res.raise_for_status()
            return await res.json()
