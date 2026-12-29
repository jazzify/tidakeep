import asyncio
import base64
import hashlib
import logging
import secrets
import time
import urllib.parse
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from os import environ
from typing import Any

import aiohttp

from tidakeep.core.constants import (
    ANDROID_CLIENT_ID,
    ANDROID_LOGIN_URL,
    ANDROID_REDIRECT_URI,
    API_URL,
    AUTH_METHOD_ANDROID,
    AUTH_METHOD_DEVICE,
    AUTH_URL,
    BASE64_DEVICE_AUTH,
    ENV_AUTH,
)
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.models.login import (
    LoginAttempt,
    LoginDone,
    LoginEvent,
    LoginExpired,
    LoginPending,
)
from tidakeep.core.models.tidal.responses import (
    AuthDeviceResponse,
    AuthResponse,
    AuthResponseWithRefresh,
    AuthTokenResponse,
    SessionResponse,
)
from tidakeep.core.types import AuthMethod
from tidakeep.core.utils.parse import parse_auth_code

log = logging.getLogger("tidakeep")

TIMEOUT = aiohttp.ClientTimeout(total=30)
SCOPE = "r_usr+w_usr+w_sub"


class Authenticator(ABC):
    """
    One login method: how to log in, refresh and log out.

    `AuthService` takes exactly one. A token can only be refreshed by the
    method that issued it.
    """

    method: AuthMethod

    def __init__(self, client_id: str, clock: Callable[[], float] = time.time) -> None:
        self.client_id = client_id
        self.auth_url = AUTH_URL
        self._clock = clock

    @abstractmethod
    async def start_login(self) -> LoginAttempt: ...

    @abstractmethod
    def complete_login(
        self, attempt: LoginAttempt, callback_url: str | None = None
    ) -> AsyncIterator[LoginEvent]:
        """End with `LoginDone` or `LoginExpired`. Nothing is persisted here."""

    @abstractmethod
    async def refresh_token(
        self, refresh_token: str
    ) -> AuthTokenResponse | AuthResponse: ...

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

    async def logout_token(self, access_token: str) -> None:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as s,
            s.post(
                f"{API_URL}/logout",
                headers={"authorization": f"Bearer {access_token}"},
            ) as res,
        ):
            res.raise_for_status()


class DeviceAuth(Authenticator):
    """TV device-code login: the user approves while we poll."""

    method: AuthMethod = AUTH_METHOD_DEVICE

    def __init__(
        self,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        client_id, self.client_secret = self._get_auth_credentials()
        self._basic_headers = {
            "Authorization": aiohttp.encode_basic_auth(client_id, self.client_secret)
        }
        self._sleep = sleep
        super().__init__(client_id, clock)

    async def start_login(self) -> LoginAttempt:
        device = await self._request_device_code()
        return LoginAttempt(
            method=self.method,
            url=f"https://{device.verificationUriComplete}",
            needs_callback=False,
            secret=device.deviceCode,
            expires_in=device.expiresIn,
            interval=device.interval,
        )

    async def complete_login(
        self, attempt: LoginAttempt, callback_url: str | None = None
    ) -> AsyncIterator[LoginEvent]:
        end_at = self._clock() + attempt.expires_in

        while self._clock() < end_at:
            await self._sleep(attempt.interval)

            try:
                auth = await self._request_token(attempt.secret)
            except AuthClientError as e:
                if e.error == "authorization_pending":
                    yield LoginPending(seconds_left=end_at - self._clock())
                    continue

                if e.error == "expired_token":
                    break

                raise

            yield LoginDone(
                AuthData(
                    token=auth.access_token,
                    refresh_token=auth.refresh_token,
                    expires_at=auth.expires_in + int(self._clock()),
                    user_id=str(auth.user_id),
                    country_code=auth.user.countryCode,
                    auth_method=self.method,
                )
            )
            return

        yield LoginExpired()

    def _get_auth_credentials(self) -> tuple[str, str]:
        client_id, client_secret = (
            base64.b64decode(BASE64_DEVICE_AUTH).decode().split(";")
        )
        env_value = environ.get(ENV_AUTH, None)
        if env_value:
            client_id, client_secret = env_value.split(";")
        log.debug(f"{client_id=}, {bool(env_value)=}")
        return client_id, client_secret

    async def refresh_token(self, refresh_token: str) -> AuthResponse:
        body = await self._post_oauth(
            path="token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "scope": SCOPE,
            },
            headers=self._basic_headers,
        )
        return AuthResponse.model_validate(body)

    async def _request_device_code(self) -> AuthDeviceResponse:
        body = await self._post_oauth("device_authorization", {"scope": SCOPE})
        return AuthDeviceResponse.model_validate(body)

    async def _request_token(self, device_code: str) -> AuthResponseWithRefresh:
        body = await self._post_oauth(
            path="token",
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": device_code,
                "scope": SCOPE,
            },
            headers=self._basic_headers,
        )
        return AuthResponseWithRefresh.model_validate(body)


class AndroidAuth(Authenticator):
    """Android app login (authorization code + PKCE): the user pastes a URL back."""

    method: AuthMethod = AUTH_METHOD_ANDROID

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        super().__init__(ANDROID_CLIENT_ID, clock)
        self.redirect_uri = ANDROID_REDIRECT_URI

    async def start_login(self) -> LoginAttempt:
        url, verifier = self._authorization_url()
        return LoginAttempt(
            method=self.method, url=url, needs_callback=True, secret=verifier
        )

    async def complete_login(
        self, attempt: LoginAttempt, callback_url: str | None = None
    ) -> AsyncIterator[LoginEvent]:
        if not callback_url:
            raise ValueError("This login method needs the redirect URL.")

        token = await self._exchange_code(callback_url, attempt.secret)

        if not token.refresh_token:
            raise RuntimeError("Tidal did not return a refresh token.")

        session = await self._get_session(token.access_token)

        yield LoginDone(
            AuthData(
                token=token.access_token,
                refresh_token=token.refresh_token,
                expires_at=token.expires_in + int(self._clock()),
                user_id=str(session.userId),
                country_code=session.countryCode,
                auth_method=self.method,
            )
        )

    def _authorization_url(self) -> tuple[str, str]:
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

    async def _exchange_code(
        self, callback_url: str, verifier: str
    ) -> AuthTokenResponse:
        body = await self._post_oauth(
            path="token",
            data={
                "grant_type": "authorization_code",
                "code": parse_auth_code(callback_url),
                "redirect_uri": self.redirect_uri,
                "code_verifier": verifier,
            },
        )
        return AuthTokenResponse.model_validate(body)

    async def _get_session(self, access_token: str) -> SessionResponse:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as s,
            s.get(
                f"{API_URL}/sessions",
                headers={"authorization": f"Bearer {access_token}"},
            ) as res,
        ):
            res.raise_for_status()
            return SessionResponse.model_validate(await res.json())

    async def refresh_token(self, refresh_token: str) -> AuthTokenResponse:
        body = await self._post_oauth(
            path="token",
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        )
        return AuthTokenResponse.model_validate(body)
