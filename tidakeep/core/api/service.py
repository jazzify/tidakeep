import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum, auto
from logging import getLogger

from tidakeep.core.api.store import AuthStore
from tidakeep.core.clients.auth import AuthClientAndroid, AuthClientDevice
from tidakeep.core.constants import AUTH_METHOD_ANDROID
from tidakeep.core.exceptions import AuthClientError, AuthRequiredError
from tidakeep.core.models.credentials import AuthData, LoggedInAuthData
from tidakeep.core.models.tidal.responses import AuthDeviceResponse

log = getLogger(__name__)


@dataclass(frozen=True)
class LoginPending:
    """The user has not approved the device yet."""

    seconds_left: float


@dataclass(frozen=True)
class LoginDone:
    auth_data: AuthData


@dataclass(frozen=True)
class LoginExpired:
    """The device code expired before the user approved it."""


type LoginEvent = LoginPending | LoginDone | LoginExpired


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
    Login, token refresh and logout on top of an `AuthStore`.

    Login methods differ only in how the token is obtained, so they are
    two flows on one service. Everything after login is method
    independent: `refresh` picks the client of the `auth_method` that
    issued the stored token.

    It never prints or reads from the terminal, so any frontend
    (CLI, GUI, script) can drive it.
    """

    def __init__(
        self,
        store: AuthStore,
        device_client: AuthClientDevice,
        android_client: AuthClientAndroid,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.store = store
        self._device = device_client
        self._android = android_client
        self._clock = clock
        self._sleep = sleep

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

    # device flow
    async def start_device_login(self) -> AuthDeviceResponse:
        return await self._device.get_device_auth()

    async def poll_device_login(self, device: AuthDeviceResponse):
        """
        Wait for the user to approve `device`. Yields `LoginPending` while
        waiting and ends with `LoginDone` (auth data is saved) or `LoginExpired`.
        Any other auth error is raised.
        """
        end_at = self._clock() + device.expiresIn

        while self._clock() < end_at:
            await self._sleep(device.interval)

            try:
                auth = await self._device.get_auth(device.deviceCode)
            except AuthClientError as e:
                if e.error == "authorization_pending":
                    yield LoginPending(seconds_left=end_at - self._clock())
                    continue

                if e.error == "expired_token":
                    break

                raise

            data = AuthData(
                token=auth.access_token,
                refresh_token=auth.refresh_token,
                expires_at=auth.expires_in + int(self._clock()),
                user_id=str(auth.user_id),
                country_code=auth.user.countryCode,
            )
            self.store.save(data)
            yield LoginDone(auth_data=data)
            return

        yield LoginExpired()

    # android flow
    def start_android_login(self) -> tuple[str, str]:
        """Return the authorization URL and the PKCE code verifier."""
        return self._android.get_auth_url()

    async def complete_android_login(
        self, callback_url: str, verifier: str
    ) -> AuthData:
        """Exchange the pasted callback URL for auth data and save it."""
        token = await self._android.get_auth(callback_url, verifier)

        if not token.refresh_token:
            raise RuntimeError("Tidal did not return a refresh token.")

        session = await self._android.get_session(token.access_token)

        data = AuthData(
            token=token.access_token,
            refresh_token=token.refresh_token,
            expires_at=token.expires_in + int(self._clock()),
            user_id=str(session.userId),
            country_code=session.countryCode,
            auth_method=AUTH_METHOD_ANDROID,
        )
        self.store.save(data)
        return data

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

        # a token can only be refreshed by the client of the method that issued it
        client = self._device
        if data.auth_method == AUTH_METHOD_ANDROID:
            client = self._android
        response = await client.refresh_token(data.refresh_token)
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

        error: Exception | None = None
        try:
            await self._device.logout_token(data.token)
        except Exception as e:  # noqa: BLE001 - revoking is best effort
            log.debug(f"logout request failed: {e}")
            error = e

        if error is None:
            self.store.save(AuthData())
            return LogoutResult(LogoutStatus.LOGGED_OUT)

        if force:
            self.store.save(AuthData())
            return LogoutResult(LogoutStatus.FORCED, error)

        return LogoutResult(LogoutStatus.RETAINED, error)
