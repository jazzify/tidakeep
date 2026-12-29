import asyncio
import json
from collections.abc import Awaitable, Callable
from hashlib import sha256
from logging import getLogger
from pathlib import Path
from time import time_ns
from typing import Any

import aiohttp

from tidakeep.core.clients.cache import HttpCache
from tidakeep.core.constants import API_URL, MAX_RETRIES, RETRY_DELAY
from tidakeep.core.exceptions import ApiError
from tidakeep.core.types import T
from tidakeep.core.utils.permissions import restrict_to_owner

log = getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30.0)


class TidalClient:
    def __init__(
        self,
        token: str,
        cache_path: Path | str,
        on_token_expiry: Callable[[], Awaitable[str]],
        omit_cache: bool = False,
        debug_path: Path | None = None,
    ) -> None:
        self.on_token_expiry = on_token_expiry
        self.debug_path = debug_path
        self._token = token
        self._cache = HttpCache(cache_path, omit=omit_cache)
        self._session: aiohttp.ClientSession | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._refresh_lock = asyncio.Lock()
        self._debug_dir_ready = False

    @property
    def token(self) -> str:
        return self._token

    @token.setter
    def token(self, token: str) -> None:
        self._token = token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }

    def _ensure_session(self) -> aiohttp.ClientSession:
        """
        Return the session of the running event loop, creating one if needed.

        The session (and its refresh lock) belong to one loop; when the client
        outlives an `asyncio.run` boundary a fresh pair is created.
        """
        loop = asyncio.get_running_loop()
        if self._session is None or self._session.closed or self._loop is not loop:
            if self._session is not None and not self._session.closed:
                log.warning(
                    "event loop changed, closing the previous session was skipped"
                )
            self._session = aiohttp.ClientSession(
                timeout=REQUEST_TIMEOUT,
                trust_env=True,
            )
            self._loop = loop
            self._refresh_lock = asyncio.Lock()
        return self._session

    def get_session(self) -> aiohttp.ClientSession:
        """Return the shared session for the running event loop."""
        return self._ensure_session()

    async def _refresh_token(self) -> str | None:
        """
        Refresh the token once even when several requests hit 401 at the same
        time: Tidal rotates refresh tokens, so parallel refreshes could
        invalidate the stored auth data.
        """
        old_token = self._token
        async with self._refresh_lock:
            if self._token != old_token:
                return self._token
            token = await self.on_token_expiry()
            if token:
                self.token = token
            return token

    async def fetch(
        self,
        model: type[T],
        endpoint: str,
        params: dict[str, Any] | None = None,
        cache_ttl: int | None = None,
        custom_api_exception: type[Exception] = ApiError,
        _attempt: int = 1,
        _token_refreshed: bool = False,
    ) -> T:
        """
        Fetch data from the API endpoint
        and parse it into the given Pydantic model.

        `cache_ttl` is the response cache lifetime in seconds;
        `None` bypasses the cache entirely (no read, no write).
        """
        url = f"{API_URL}/{endpoint}"
        key = HttpCache.make_key(url, params)
        cached = self._cache.load(key) if cache_ttl is not None else None
        if cached is not None:
            log.debug(f"{endpoint} {params} 'HIT' [200]")
            return model.model_validate_json(cached)

        log.debug(f"{endpoint} {params} 'MISS'")
        session = self._ensure_session()
        async with session.get(url, params=params, headers=self._headers()) as res:
            status = res.status
            if status == 401 and not _token_refreshed:
                token = await self._refresh_token()
                if token:
                    return await self.fetch(
                        model=model,
                        endpoint=endpoint,
                        params=params,
                        cache_ttl=cache_ttl,
                        _attempt=_attempt,
                        _token_refreshed=True,
                    )
            body = await res.text()
        try:
            data = json.loads(body)
        except json.JSONDecodeError as e:
            if _attempt >= MAX_RETRIES:
                log.error(f"JSON decode failed after {MAX_RETRIES} attempts: {e}")
                raise ApiError(
                    status=status,
                    subStatus="0",
                    userMessage="Response body does not contain valid json.",
                )
            log.warning(f"JSON decode error, retrying {_attempt}/{MAX_RETRIES}")
            await asyncio.sleep(RETRY_DELAY)
            return await self.fetch(
                model=model,
                endpoint=endpoint,
                params=params,
                cache_ttl=cache_ttl,
                _attempt=_attempt + 1,
                _token_refreshed=_token_refreshed,
            )
        if self.debug_path:
            self._write_debug_dump(endpoint, params, status, data)
        if status != 200:
            log.error(f"{endpoint=}, {params=}, {data=}")
            raise custom_api_exception(**data)
        if cache_ttl is not None:
            self._cache.save(key, body, cache_ttl)
        return model.model_validate(data)

    def _write_debug_dump(
        self,
        endpoint: str,
        params: dict[str, Any] | None,
        status: int,
        data: Any,
    ) -> None:
        debug_dir = self.debug_path
        if debug_dir is None:
            return

        if not self._debug_dir_ready:
            debug_dir.mkdir(parents=True, exist_ok=True)
            restrict_to_owner(debug_dir)
            self._debug_dir_ready = True

        params_hash = sha256(
            json.dumps(params or {}, sort_keys=True, default=str).encode()
        ).hexdigest()[:12]
        # flatten the endpoint so dumps stay in one owner-only directory
        safe_endpoint = endpoint.replace("/", "_")
        file = debug_dir / f"{safe_endpoint}-{params_hash}-{time_ns()}.json"
        file.write_text(
            json.dumps(
                {
                    "status_code": status,
                    "endpoint": endpoint,
                    "params": params,
                    "data": data,
                },
                indent=2,
            )
        )

    async def aclose(self) -> None:
        """Release the aiohttp session and the cache connection."""
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None
        self._loop = None
        self._cache.close()
