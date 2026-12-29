import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.api import AuthService, MemoryAuthStore, TidalAPI, create_api
from tidakeep.core.exceptions import AuthRequiredError
from tidakeep.core.models.credentials import AuthData

FULL = AuthData(
    token="tok",
    refresh_token="ref",
    expires_at=0,
    user_id="42",
    country_code="CO",
)


def test_create_api_wires_credentials(mocker: MockerFixture, tmp_path: Path):
    service = AuthService(MemoryAuthStore(FULL), mocker.AsyncMock(), mocker.AsyncMock())

    api = create_api(service, cache_path=tmp_path / "cache", omit_cache=True)

    assert isinstance(api, TidalAPI)
    assert (api.user_id, api.country_code) == ("42", "CO")
    assert api.client.token == "tok"
    assert api.client.on_token_expiry == service.refresh_access_token


def test_create_api_requires_login(mocker: MockerFixture, tmp_path: Path):
    service = AuthService(MemoryAuthStore(), mocker.AsyncMock(), mocker.AsyncMock())

    with pytest.raises(AuthRequiredError):
        create_api(service, cache_path=tmp_path / "cache")


def test_client_refresh_updates_store(mocker: MockerFixture, tmp_path: Path):
    device_client = mocker.AsyncMock()
    device_client.refresh_token.return_value = SimpleNamespace(
        access_token="fresh", expires_in=10
    )
    store = MemoryAuthStore(FULL)

    async def async_sleep(_):
        pass

    service = AuthService(store, device_client, mocker.AsyncMock(), sleep=async_sleep)
    api = create_api(service, cache_path=tmp_path / "cache")

    assert api.client.on_token_expiry is not None

    async def run():
        result = await api.client.on_token_expiry()
        assert result == "fresh"

    asyncio.run(run())
    assert store.load().token == "fresh"
