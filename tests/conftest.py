from typing import Any

import pytest
from pytest_mock import MockerFixture
from support import ALBUM_ID, NOW, TRACK_ID

from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.clients.auth import AndroidAuth, DeviceAuth
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.models.tidal.resources import Track, TrackAlbum, TrackMediaMetadata


@pytest.fixture
def make_authenticator(mocker: MockerFixture):
    """Build an authenticator with its HTTP calls mocked."""

    def make(method: str = "device", sleeps: list[float] | None = None) -> Any:
        async def sleep(duration: float):
            if sleeps is not None:
                sleeps.append(duration)

        if method == "android":
            authenticator = AndroidAuth(clock=lambda: NOW)
            names = ["_exchange_code", "_get_session"]
            mocker.patch.object(authenticator, "_authorization_url")
        else:
            authenticator = DeviceAuth(clock=lambda: NOW, sleep=sleep)
            names = ["_request_device_code", "_request_token"]

        for name in [*names, "refresh_token", "logout_token"]:
            mocker.patch.object(authenticator, name, new_callable=mocker.AsyncMock)

        return authenticator

    return make


@pytest.fixture
def make_auth(make_authenticator):
    """Build `(service, store, authenticator, sleeps)` around a mocked API."""

    def make(data: AuthData | None = None, method: str = "device"):
        sleeps: list[float] = []
        authenticator = make_authenticator(method, sleeps)
        store = MemoryAuthStore(data)
        service = AuthService(store, authenticator, clock=lambda: NOW)
        return service, store, authenticator, sleeps

    return make


@pytest.fixture
def async_cm(mocker: MockerFixture):
    """Wrap a value so that `async with` returns it, like an aiohttp request."""

    def make(value: Any) -> Any:
        cm = mocker.MagicMock()
        cm.__aenter__.return_value = value
        cm.__aexit__.return_value = False
        return cm

    return make


@pytest.fixture
def track() -> Track:
    return Track.model_construct(
        id=TRACK_ID,
        title="Congratulations",
        trackNumber=1,
        volumeNumber=1,
        version=None,
        copyright=None,
        bpm=None,
        isrc="US",
        explicit=False,
        audioQuality="LOSSLESS",
        artist=None,
        artists=[],
        album=TrackAlbum(id=ALBUM_ID, title="Stoney", cover="cover-uid"),
        mediaMetadata=TrackMediaMetadata(tags=[]),
    )
