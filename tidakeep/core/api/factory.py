from pathlib import Path

from tidakeep.core.api.api import TidalAPI
from tidakeep.core.api.service import AuthService
from tidakeep.core.clients.tidal import TidalClient


def create_api(
    auth: AuthService,
    cache_path: Path | str,
    omit_cache: bool = False,
    debug_path: Path | None = None,
) -> TidalAPI:
    """
    Build a `TidalAPI` for the logged in user. The client refreshes
    and persists the token through `auth` when Tidal rejects it.

    Raises `AuthRequiredError` when the user is not (fully) logged in.
    """
    credentials = auth.require()

    client = TidalClient(
        token=credentials.token,
        cache_path=cache_path,
        omit_cache=omit_cache,
        debug_path=debug_path,
        on_token_expiry=auth.refresh_access_token,
    )

    return TidalAPI(client, credentials.user_id, credentials.country_code)
