import asyncio
import json
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pytest_mock import MockerFixture

from tidakeep.core.clients.tidal import REQUEST_TIMEOUT, TidalClient
from tidakeep.core.exceptions import ApiError


class DummyModel(BaseModel):
    foo: str


def _response(mocker: MockerFixture, async_cm, status: int, data: dict):
    res = mocker.Mock()
    res.status = status
    res.text = mocker.AsyncMock(return_value=json.dumps(data))
    return async_cm(res)


def _make_client(
    mocker: MockerFixture,
    tmp_path: Path,
    expiry_callback: Callable | None = None,
    **kwargs,
) -> tuple[TidalClient, Any]:
    """Client with a mocked session (returned as the second element)."""
    if expiry_callback is None:
        expiry_callback = mocker.AsyncMock()
    client = TidalClient("token", tmp_path / "cache", expiry_callback, **kwargs)
    session = mocker.Mock()
    session.closed = False
    session.close = mocker.AsyncMock()
    mocker.patch.object(client, "_ensure_session", return_value=session)
    return client, session


_UNAUTHORIZED = {"status": 401, "subStatus": "11002", "userMessage": "expired"}


def test_tidal_client_init(mocker: MockerFixture, tmp_path: Path):
    _dummy_expiry_callback = mocker.Mock()
    client = TidalClient(
        token="test-token",
        cache_path=tmp_path / "cache",
        omit_cache=True,
        debug_path=Path("/tmp/debug"),
        on_token_expiry=_dummy_expiry_callback,
    )
    assert client.token == "test-token"
    assert client.debug_path == Path("/tmp/debug")
    assert client.on_token_expiry is _dummy_expiry_callback
    assert client._cache.omit is True
    # session is created lazily, inside the event loop
    assert client._session is None


def test_token_setter_updates_headers(mocker: MockerFixture, tmp_path: Path):
    client = TidalClient("old", tmp_path / "cache", mocker.Mock())
    client.token = "new"
    assert client.token == "new"
    assert client._headers() == {
        "Authorization": "Bearer new",
        "Accept": "application/json",
    }


@pytest.mark.parametrize("omit_cache", [True, False])
def test_omit_cache_flag(mocker: MockerFixture, tmp_path: Path, omit_cache: bool):
    client = TidalClient(
        "token",
        tmp_path / "cache",
        mocker.Mock(),
        omit_cache=omit_cache,
    )
    assert client._cache.omit is omit_cache


def test_session_created_lazily_and_closed(mocker: MockerFixture, tmp_path: Path):
    mock_session_cls = mocker.patch("tidakeep.core.clients.tidal.aiohttp.ClientSession")
    mock_session = mock_session_cls.return_value
    mock_session.closed = False
    mock_session.close = mocker.AsyncMock()

    async def run():
        client = TidalClient("token", tmp_path / "cache", mocker.Mock())
        assert client._ensure_session() is mock_session
        await client.aclose()

    asyncio.run(run())
    mock_session.close.assert_awaited_once()
    mock_session_cls.assert_called_once_with(timeout=REQUEST_TIMEOUT, trust_env=True)


def test_get_session_returns_shared_session(mocker: MockerFixture, tmp_path: Path):
    client = TidalClient("token", tmp_path / "cache", mocker.Mock())
    session = mocker.sentinel.session
    ensure = mocker.patch.object(client, "_ensure_session", return_value=session)

    assert client.get_session() is session
    ensure.assert_called_once_with()


def test_fetch_success_caches_and_dumps_debug(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    mocker.patch("tidakeep.core.clients.tidal.API_URL", "https://api.test")
    mocker.patch("tidakeep.core.clients.tidal.restrict_to_owner")

    async def run():
        client, session = _make_client(mocker, tmp_path, debug_path=tmp_path)
        session.get.return_value = _response(mocker, async_cm, 200, {"foo": "bar"})

        result = await client.fetch(
            DummyModel, "albums/123", {"limit": 10}, cache_ttl=999
        )
        assert result.foo == "bar"

        session.get.assert_called_once()
        args, kwargs = session.get.call_args
        assert args[0] == "https://api.test/albums/123"
        assert kwargs["params"] == {"limit": 10}
        assert kwargs["headers"]["Authorization"] == "Bearer token"

        # second fetch is served from the cache
        cached = await client.fetch(
            DummyModel, "albums/123", {"limit": 10}, cache_ttl=999
        )
        assert cached.foo == "bar"
        assert session.get.call_count == 1

        debug_files = list(tmp_path.glob("albums_123-*.json"))
        assert len(debug_files) == 1

        params_hash = sha256(
            json.dumps({"limit": 10}, sort_keys=True).encode()
        ).hexdigest()[:12]
        assert debug_files[0].name.startswith(f"albums_123-{params_hash}-")

        content = json.loads(debug_files[0].read_text())
        assert content["status_code"] == 200
        assert content["endpoint"] == "albums/123"
        assert content["params"]["limit"] == 10
        assert content["data"]["foo"] == "bar"
        await client.aclose()

    asyncio.run(run())


def test_debug_dumps_do_not_collide_and_restrict_directory(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    mocker.patch("tidakeep.core.clients.tidal.API_URL", "https://api.test")
    mocker.patch("tidakeep.core.clients.tidal.time_ns", side_effect=[1, 2])
    restrict = mocker.patch("tidakeep.core.clients.tidal.restrict_to_owner")
    debug_dir = tmp_path / "debug"

    async def run():
        client, session = _make_client(mocker, tmp_path, debug_path=debug_dir)
        session.get.side_effect = [
            _response(mocker, async_cm, 200, {"foo": "a"}),
            _response(mocker, async_cm, 200, {"foo": "b"}),
        ]

        await client.fetch(DummyModel, "albums/1", {"limit": 10})
        await client.fetch(DummyModel, "albums/1", {"limit": 20})

        await client.aclose()

    asyncio.run(run())

    restrict.assert_called_once_with(debug_dir)
    files = list(debug_dir.glob("albums_1-*.json"))
    assert len(files) == 2

    expected_hashes = {
        sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]
        for params in ({"limit": 10}, {"limit": 20})
    }
    assert {file.name.split("-")[1] for file in files} == expected_hashes
    assert {json.loads(file.read_text())["params"]["limit"] for file in files} == {
        10,
        20,
    }


def test_fetch_without_ttl_bypasses_cache(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    async def run():
        client, session = _make_client(mocker, tmp_path)
        session.get.return_value = _response(mocker, async_cm, 200, {"foo": "bar"})

        await client.fetch(DummyModel, "albums/1", {"a": 1}, cache_ttl=60)
        await client.fetch(DummyModel, "albums/1", {"a": 1})
        await client.fetch(DummyModel, "albums/1", {"a": 1}, cache_ttl=60)

        # first fetch cached, ttl-less fetch bypassed the read, third was a hit
        assert session.get.call_count == 2

        await client.aclose()

    asyncio.run(run())


def test_fetch_error_raises_api_error(mocker: MockerFixture, tmp_path: Path, async_cm):
    async def run():
        client, session = _make_client(mocker, tmp_path)
        session.get.return_value = _response(
            mocker,
            async_cm,
            400,
            {
                "status": 400,
                "subStatus": "Bad request",
                "userMessage": "user_message",
            },
        )

        with pytest.raises(ApiError):
            await client.fetch(DummyModel, "bad/endpoint")

        await client.aclose()

    asyncio.run(run())


def test_fetch_refreshes_token_once_on_401(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    async def run():
        on_expiry = mocker.AsyncMock(return_value="new-token")
        client, session = _make_client(mocker, tmp_path, expiry_callback=on_expiry)
        session.get.side_effect = [
            _response(mocker, async_cm, 401, _UNAUTHORIZED),
            _response(mocker, async_cm, 200, {"foo": "bar"}),
        ]

        assert (await client.fetch(DummyModel, "albums/1")).foo == "bar"
        on_expiry.assert_awaited_once()
        assert client.token == "new-token"

        await client.aclose()

    asyncio.run(run())


def test_fetch_does_not_loop_when_401_persists(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    async def run():
        on_expiry = mocker.AsyncMock(return_value="still-bad-token")
        client, session = _make_client(mocker, tmp_path, expiry_callback=on_expiry)
        session.get.return_value = _response(mocker, async_cm, 401, _UNAUTHORIZED)

        with pytest.raises(ApiError):
            await client.fetch(DummyModel, "albums/1")

        on_expiry.assert_awaited_once()
        assert session.get.call_count == 2

        await client.aclose()

    asyncio.run(run())


def test_fetch_401_without_new_token_raises(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    async def run():
        on_expiry = mocker.AsyncMock(return_value=None)
        client, session = _make_client(mocker, tmp_path, expiry_callback=on_expiry)
        session.get.return_value = _response(mocker, async_cm, 401, _UNAUTHORIZED)

        with pytest.raises(ApiError):
            await client.fetch(DummyModel, "albums/1")

        on_expiry.assert_awaited_once()
        assert session.get.call_count == 1

        await client.aclose()

    asyncio.run(run())
