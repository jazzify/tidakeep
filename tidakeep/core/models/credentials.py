from dataclasses import dataclass

from pydantic import BaseModel

from tidakeep.core.constants import AUTH_METHOD_DEVICE
from tidakeep.core.types import AuthMethod


class AuthData(BaseModel):
    token: str | None = None
    refresh_token: str | None = None
    expires_at: int = 0
    user_id: str | None = None
    country_code: str | None = None
    auth_method: AuthMethod = AUTH_METHOD_DEVICE


@dataclass(frozen=True)
class LoggedInAuthData:
    """`AuthData` that is known to be complete, so no field is optional."""

    token: str
    refresh_token: str
    user_id: str
    country_code: str
    expires_at: int
