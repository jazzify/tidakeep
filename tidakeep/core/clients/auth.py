import base64
import hashlib
import logging
import secrets
import urllib.parse
from os import environ
from typing import Any

from requests import request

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


def get_auth_credentials() -> tuple[str, str]:
    client_id, client_secret = base64.b64decode(BASE64_DEVICE_AUTH).decode().split(";")
    env_value = environ.get(ENV_AUTH, None)
    if env_value:
        client_id, client_secret = env_value.split(";")
    log.debug(f"{client_id=}, {bool(env_value)=}")
    return client_id, client_secret


CLIENT_ID, CLIENT_SECRET = get_auth_credentials()


class BaseAuthClient:
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.auth_url = AUTH_URL

    def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        res.raise_for_status()
        return res.json()

    def logout_token(self, access_token: str) -> None:
        res = request(
            "POST",
            f"{API_URL}/logout",
            headers={"authorization": f"Bearer {access_token}"},
        )
        res.raise_for_status()


class AuthClient(BaseAuthClient):
    def __init__(self) -> None:
        super().__init__(CLIENT_ID)
        self.client_secret = CLIENT_SECRET

    def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "scope": "r_usr+w_usr+w_sub",
            },
            auth=(self.client_id, self.client_secret),
        )
        res.raise_for_status()
        return res.json()

    def get_device_auth(self) -> dict[str, Any]:
        res = request(
            "POST",
            f"{self.auth_url}/device_authorization",
            data={"client_id": self.client_id, "scope": "r_usr+w_usr+w_sub"},
        )
        res.raise_for_status()
        return res.json()

    def get_auth(self, device_code: str) -> dict[str, Any]:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "scope": "r_usr+w_usr+w_sub",
            },
            auth=(self.client_id, self.client_secret),
        )
        json_data = res.json()
        if res.status_code != 200:
            raise AuthClientError(**json_data)
        return json_data


class AuthClientAndroid(BaseAuthClient):
    """OAuth2 authorization-code + PKCE client for the Tidal Android app."""

    def __init__(self) -> None:
        super().__init__(ANDROID_CLIENT_ID)
        self.redirect_uri = ANDROID_REDIRECT_URI

    def get_auth_url(self) -> tuple[str, str]:
        """Return (authorization URL, PKCE code verifier)."""
        verifier = secrets.token_urlsafe(96)[:128]
        hashed = hashlib.sha256(verifier.encode("ascii")).digest()
        encoded = base64.urlsafe_b64encode(hashed)
        challenge = encoded.decode("ascii")[:-1]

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

    def get_auth(self, callback_url: str, verifier: str) -> dict[str, Any]:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "grant_type": "authorization_code",
                "code": parse_auth_code(callback_url),
                "redirect_uri": self.redirect_uri,
                "code_verifier": verifier,
            },
        )
        json_data = res.json()
        if res.status_code != 200:
            raise AuthClientError(**json_data)
        return json_data

    def get_session(self, access_token: str) -> dict[str, Any]:
        res = request(
            "GET",
            f"{API_URL}/sessions",
            headers={"authorization": f"Bearer {access_token}"},
        )
        res.raise_for_status()
        return res.json()
