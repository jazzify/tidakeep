import asyncio
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pytest_mock import MockerFixture

from tidakeep.core.download.planner import ResourcePlanner
from tidakeep.core.models.downloader import PlanOptions
from tidakeep.core.models.settings import Config
from tidakeep.core.models.tidal.resources import Album, TidalResource, Track, Video

TRACK_ID = 77662595
ALBUM_ID = 465173294
VIDEO_ID = 113483426

NO_METADATA = Config(metadata=Config.MetadataConfig(enable=False))


def _options(template: str, tmp_path: Path) -> PlanOptions:
    return PlanOptions(
        template=template,
        track_quality="lossless",
        video_quality="fhd",
        videos_filter="none",
        singles_filter="none",
        download_path=tmp_path,
    )


def _make(
    mocker: MockerFixture, config: Config, template: str, tmp_path: Path
) -> tuple[Any, ResourcePlanner]:
    api = mocker.Mock()
    planner = ResourcePlanner(
        api=api,
        config=config,
        options=_options(template, tmp_path),
        on_error=mocker.Mock(),
    )
    return api, planner


def _track() -> Track:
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
        album=Track.Album(id=ALBUM_ID, title="Stoney", cover="cover-uid"),
        mediaMetadata=Track.MediaMetadata(tags=[]),
    )


def _album() -> Album:
    artist = Album.Artist(id=1, name="Post Malone", type="MAIN")
    return Album.model_construct(
        id=ALBUM_ID,
        title="Stoney",
        releaseDate=datetime(2016, 12, 9),
        cover=None,
        type="ALBUM",
        artist=artist,
        artists=[artist],
        mediaMetadata=Album.MediaMetadata(tags=[]),
    )


def _video(album_id: int | None = None) -> Video:
    return Video.model_construct(
        id=VIDEO_ID,
        title="Old Town Road",
        trackNumber=1,
        volumeNumber=1,
        explicit=False,
        artists=[],
        artist=None,
        album=Video.Album(id=album_id, title=None),
    )


def _playlist() -> SimpleNamespace:
    return SimpleNamespace(
        uuid="uuid",
        title="My Playlist",
        created="2024-01-15 10:42:00",
        lastUpdated="2024-03-02 10:42:00",
        squareImage=None,
    )


def _playlist_page() -> SimpleNamespace:
    return SimpleNamespace(
        items=[SimpleNamespace(item=_track(), type="track")],
        limit=20,
        offset=0,
        totalNumberOfItems=1,
    )


# _track


def test_track_skips_album_fetch_when_unused(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{item.title}", tmp_path)
    api.get_track = mocker.AsyncMock(return_value=_track())
    api.get_album = mocker.AsyncMock()

    plan = asyncio.run(planner._track(TidalResource(type="track", id=str(TRACK_ID))))

    api.get_album.assert_not_called()
    work = plan.items[0]
    assert work.file_path == "Congratulations.*"
    assert work.metadata.date == ""
    assert work.metadata.artist == ""


def test_track_fetches_album_for_template(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{album.title}/{item.title}", tmp_path)
    api.get_track = mocker.AsyncMock(return_value=_track())
    api.get_album = mocker.AsyncMock(return_value=_album())

    plan = asyncio.run(planner._track(TidalResource(type="track", id=str(TRACK_ID))))

    api.get_album.assert_called_once_with(ALBUM_ID)
    work = plan.items[0]
    assert work.file_path == "Stoney/Congratulations.*"
    assert work.metadata.date == "2016-12-09 00:00:00"
    assert work.metadata.artist == "Post Malone"


def test_track_fetches_album_for_tags(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, Config(), "{item.title}", tmp_path)
    api.get_track = mocker.AsyncMock(return_value=_track())
    api.get_album = mocker.AsyncMock(return_value=_album())

    plan = asyncio.run(planner._track(TidalResource(type="track", id=str(TRACK_ID))))

    api.get_album.assert_called_once_with(ALBUM_ID)
    assert plan.items[0].metadata.artist == "Post Malone"


def test_track_cover_comes_from_track_album_without_fetch(
    mocker: MockerFixture, tmp_path: Path
):
    config = Config(
        metadata=Config.MetadataConfig(enable=False, cover=True),
    )
    api, planner = _make(mocker, config, "{item.title}", tmp_path)
    api.get_track = mocker.AsyncMock(return_value=_track())
    api.get_album = mocker.AsyncMock()

    plan = asyncio.run(planner._track(TidalResource(type="track", id=str(TRACK_ID))))

    api.get_album.assert_not_called()
    cover = plan.items[0].metadata.cover
    assert cover is not None
    assert cover.uid == "cover-uid"


# _video


def test_video_skips_album_fetch_when_unused(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{item.title}", tmp_path)
    api.get_video = mocker.AsyncMock(return_value=_video())
    api.get_album = mocker.AsyncMock()

    plan = asyncio.run(planner._video(TidalResource(type="video", id=str(VIDEO_ID))))

    api.get_album.assert_not_called()
    assert plan.items[0].file_path == "Old Town Road.*"


def test_video_fetches_album_for_template(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{album.title}/{item.title}", tmp_path)
    api.get_video = mocker.AsyncMock(return_value=_video(album_id=ALBUM_ID))
    api.get_album = mocker.AsyncMock(return_value=_album())

    plan = asyncio.run(planner._video(TidalResource(type="video", id=str(VIDEO_ID))))

    api.get_album.assert_called_once_with(ALBUM_ID)
    assert plan.items[0].file_path == "Stoney/Old Town Road.*"


# _playlist


def test_playlist_skips_album_fetch_when_unused(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{playlist.title}/{item.title}", tmp_path)
    api.get_playlist = mocker.AsyncMock(return_value=_playlist())
    api.get_playlist_items = mocker.AsyncMock(return_value=_playlist_page())
    api.get_album = mocker.AsyncMock()

    plan = asyncio.run(planner._playlist(TidalResource(type="playlist", id="uuid")))

    api.get_album.assert_not_called()
    assert plan.items[0].file_path == "My Playlist/Congratulations.*"


def test_playlist_fetches_album_for_template(mocker: MockerFixture, tmp_path: Path):
    api, planner = _make(mocker, NO_METADATA, "{album.title}/{item.title}", tmp_path)
    api.get_playlist = mocker.AsyncMock(return_value=_playlist())
    api.get_playlist_items = mocker.AsyncMock(return_value=_playlist_page())
    api.get_album = mocker.AsyncMock(return_value=_album())

    plan = asyncio.run(planner._playlist(TidalResource(type="playlist", id="uuid")))

    api.get_album.assert_called_once_with(ALBUM_ID)
    assert plan.items[0].file_path == "Stoney/Congratulations.*"
