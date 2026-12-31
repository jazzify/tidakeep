import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from logging import getLogger

from aiohttp import ClientResponseError

from tidakeep.core.api.store import AuthStore
from tidakeep.core.clients.auth import Authenticator
from tidakeep.core.exceptions import AuthMethodError, AuthRequiredError
from tidakeep.core.models.credentials import AuthData, LoggedInAuthData
from tidakeep.core.models.login import LoginAttempt, LoginDone, LoginEvent
from tidakeep.core.types import AuthMethod

log = getLogger(__name__)


class RefreshStatus(Enum):
    NOT_LOGGED_IN = auto()
    STILL_VALID = auto()
    REFRESHED = auto()


@dataclass(frozen=True)
class RefreshResult:
    status: RefreshStatus
    auth_data: AuthData


class LogoutStatus(Enum):
    NO_SESSION = auto()
    LOGGED_OUT = auto()  # revoked remotely and cleared locally
    FORCED = auto()  # remote request failed, cleared locally anyway
    RETAINED = auto()  # remote request failed, local data kept


@dataclass(frozen=True)
class LogoutResult:
    status: LogoutStatus
    error: Exception | None = None


class AuthService:
    """
    Login, token refresh and logout on top of an `AuthStore`, using one
    `Authenticator`.

    It never prints or reads from the terminal, so any frontend
    (CLI, GUI, script) can drive it.
    """

    def __init__(
        self,
        store: AuthStore,
        authenticator: Authenticator,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.store = store
        self._authenticator = authenticator
        self._clock = clock

    @property
    def method(self) -> AuthMethod:
        return self._authenticator.method

    def load(self) -> AuthData:
        return self.store.load()

    @property
    def is_logged_in(self) -> bool:
        return bool(self.store.load().token)

    def require(self) -> LoggedInAuthData:
        """Return complete auth data or raise `AuthRequiredError`."""
        data = self.store.load()
        missing = [
            name
            for name in ("token", "refresh_token", "user_id", "country_code")
            if not getattr(data, name)
        ]
        if missing:
            raise AuthRequiredError(missing)

        # `missing` is empty, so every field below is set
        return LoggedInAuthData(
            token=data.token,  # ty: ignore[invalid-argument-type]
            refresh_token=data.refresh_token,  # ty: ignore[invalid-argument-type]
            user_id=data.user_id,  # ty: ignore[invalid-argument-type]
            country_code=data.country_code,  # ty: ignore[invalid-argument-type]
            expires_at=data.expires_at,
        )

    # login
    async def start_login(self) -> LoginAttempt:
        return await self._authenticator.start_login()

    async def complete_login(
        self, attempt: LoginAttempt, callback_url: str | None = None
    ) -> AsyncIterator[LoginEvent]:
        """
        Finish `attempt`. `callback_url` is required when
        `attempt.needs_callback`. Yields `LoginPending` while waiting and ends
        with `LoginDone` (auth data is saved) or `LoginExpired`.
        """
        async for event in self._authenticator.complete_login(attempt, callback_url):
            if isinstance(event, LoginDone):
                self.store.save(event.auth_data)
            yield event

    # token lifecycle
    async def refresh(
        self, *, force: bool = False, early_expire: int = 0
    ) -> RefreshResult:
        """Refresh the access token unless it is still valid (and not `force`)."""
        data = self.store.load()

        if data.refresh_token is None:
            return RefreshResult(RefreshStatus.NOT_LOGGED_IN, data)

        if not force and self._clock() < data.expires_at - early_expire:
            return RefreshResult(RefreshStatus.STILL_VALID, data)

        self._check_method(data)
        response = await self._authenticator.refresh_token(data.refresh_token)
        data.token = response.access_token
        # keep the old refresh token unless the server sent a new one
        data.refresh_token = (
            getattr(response, "refresh_token", None) or data.refresh_token
        )
        data.expires_at = response.expires_in + int(self._clock())
        self.store.save(data)

        return RefreshResult(RefreshStatus.REFRESHED, data)

    async def refresh_access_token(self) -> str:
        """Force a refresh and return the new token (for `TidalClient`)."""
        result = await self.refresh(force=True)

        if result.status is RefreshStatus.NOT_LOGGED_IN or not result.auth_data.token:
            raise AuthRequiredError(["refresh_token"])

        return result.auth_data.token

    async def logout(self, *, force: bool = False) -> LogoutResult:
        """
        Revoke the token and clear the stored auth data. When revoking fails
        the local data is cleared only with `force`.
        """
        data = self.store.load()

        if not data.token:
            return LogoutResult(LogoutStatus.NO_SESSION)

        self._check_method(data)

        error: ClientResponseError | None = None
        try:
            await self._authenticator.logout_token(data.token)
        except ClientResponseError as e:
            log.debug(f"logout request failed: {e}")
            error = e

        if error is None or (
            isinstance(error, ClientResponseError) and error.status == 401
        ):
            self.store.save(AuthData())
            return LogoutResult(LogoutStatus.LOGGED_OUT)

        if force:
            self.store.save(AuthData())
            return LogoutResult(LogoutStatus.FORCED, error)

        return LogoutResult(LogoutStatus.RETAINED, error)

    def _check_method(self, data: AuthData) -> None:
        if data.auth_method != self.method:
            raise AuthMethodError(expected=data.auth_method, actual=self.method)
