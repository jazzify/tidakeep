from dataclasses import dataclass, field

from tidakeep.core.models.credentials import AuthData
from tidakeep.core.types import AuthMethod


@dataclass(frozen=True)
class LoginAttempt:
    """A started login. Pass it back to `complete_login`."""

    method: AuthMethod
    url: str  # where the user logs in
    needs_callback: bool  # the user has to paste the redirect URL back
    secret: str = field(repr=False)  # device code or PKCE verifier
    expires_in: int = 0  # only when polling
    interval: int = 0  # only when polling


@dataclass(frozen=True)
class LoginPending:
    """The user has not approved the login yet."""

    seconds_left: float


@dataclass(frozen=True)
class LoginDone:
    auth_data: AuthData


@dataclass(frozen=True)
class LoginExpired:
    """The attempt expired before the user approved it."""


type LoginEvent = LoginPending | LoginDone | LoginExpired
