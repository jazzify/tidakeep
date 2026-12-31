from typing import Any
from unittest.mock import MagicMock

from aiohttp import ClientResponseError

from tidakeep.core.models.credentials import AuthData

NOW = 1000

TRACK_ID = 77662595
ALBUM_ID = 465173294
VIDEO_ID = 113483426


def auth_data(**overrides: Any) -> AuthData:
    """Complete auth data of a logged in user."""
    fields: dict[str, Any] = {
        "token": "tok",
        "refresh_token": "ref",
        "expires_at": 0,
        "user_id": "1",
        "country_code": "US",
    }
    return AuthData(**(fields | overrides))


def http_error(status: int, message: str = "") -> ClientResponseError:
    return ClientResponseError(
        request_info=MagicMock(), history=(), status=status, message=message
    )
