"""
`Tidakeep.download` from resource to tagged files, with only Tidal faked.

Real planner, downloader, ffmpeg and tagging: these pin the output paths and
tags so the internals can be rewritten safely.
"""

import asyncio
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from mutagen.easymp4 import EasyMP4
from mutagen.flac import FLAC
from pytest_mock import MockerFixture
from support import ALBUM_ID, TRACK_ID, VIDEO_ID

from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tidakeep.core.models.settings import (
    Config,
    M3UConfig,
    M3UTemplatesConfig,
    MetadataConfig,
)
from tidakeep.core.models.tidal.resources import (
    Album,
    AlbumArtist,
    AlbumMediaMetadata,
    TidalResource,
    Track,
    Video,
)
from tidakeep.core.tidakeep import Tidakeep

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="needs ffmpeg and ffprobe",
)

MODULE = "tidakeep.core.download.downloader"


def _media(path: Path, *args: str) -> bytes:
    subprocess.run(["ffmpeg", "-y", *args, str(path)], check=True, capture_output=True)
    return path.read_bytes()


@pytest.fixture(scope="module")
def media(tmp_path_factory: pytest.TempPathFactory) -> dict[str, bytes]:
    """Tiny files in the containers Tidal serves."""
    tmp = tmp_path_factory.mktemp("media")
    tone = ["-f", "lavfi", "-i", "sine=duration=0.2"]
    picture = ["-f", "lavfi", "-i", "color=size=64x64:duration=0.2"]
    return {
        "flac": _media(tmp / "a.mp4", *tone, "-c:a", "flac", "-strict", "-2"),
        "aac": _media(tmp / "b.mp4", *tone, "-c:a", "aac"),
        "video": _media(tmp / "c.ts", *picture, *tone, "-c:v", "mpeg4", "-c:a", "aac"),
    }


@pytest.fixture
def setup(mocker: MockerFixture, tmp_path: Path, track: Track, media):
    """Return a function that runs a download against a fake Tidal."""
    served = {"kind": "flac"}
    track = track.model_copy(update={"duration": 1, "allowStreaming": True})
    artist = AlbumArtist(name="Post Malone", type="MAIN")
    album = Album.model_construct(
        id=ALBUM_ID,
        title="Stoney",
        releaseDate=datetime(2016, 12, 9),
        cover=None,
        type="ALBUM",
        artist=artist,
        artists=[artist],
        mediaMetadata=AlbumMediaMetadata(tags=[]),
    )
    video = Video.model_construct(
        id=VIDEO_ID,
        title="Old Town Road",
        duration=1,
        trackNumber=1,
        volumeNumber=1,
        explicit=False,
        allowStreaming=True,
        artists=[],
        artist=None,
        album=None,
        streamStartDate=None,
    )

    async def get_track_stream(**kwargs):
        quality = "LOSSLESS" if served["kind"] == "flac" else "HIGH"
        return SimpleNamespace(
            trackId=TRACK_ID, audioQuality=quality, audioMode="STEREO"
        )

    api = mocker.Mock()
    api.get_track = mocker.AsyncMock(return_value=track)
    api.get_video = mocker.AsyncMock(return_value=video)
    api.get_album = mocker.AsyncMock(return_value=album)
    api.get_album_items_credits = mocker.AsyncMock(
        return_value=SimpleNamespace(
            items=[SimpleNamespace(item=track, credits=[])],
            limit=100,
            offset=0,
            totalNumberOfItems=1,
        )
    )
    api.get_track_stream = get_track_stream
    api.get_video_stream = mocker.AsyncMock()

    mocker.patch(f"{MODULE}.parse_track_stream", return_value=(["url"], ".mp4"))
    mocker.patch(f"{MODULE}.parse_video_stream", mocker.AsyncMock(return_value=[]))

    async def fake_stream(urls, destination: Path, **kwargs):
        kind = "video" if destination.suffix == ".ts" else served["kind"]
        destination.write_bytes(media[kind])

    fetch = mocker.patch(f"{MODULE}.stream_to_file", side_effect=fake_stream)

    config = Config(
        metadata=MetadataConfig(enable=True),
        m3u=M3UConfig(
            save=True,
            allowed=["album"],
            templates=M3UTemplatesConfig(album="{album.title}"),
        ),
    )

    def download(resource: str, kind: str = "flac") -> list[str]:
        served["kind"] = kind
        kind_of_resource, resource_id = resource.split("/")
        tidakeep = Tidakeep(
            AuthService(MemoryAuthStore(), mocker.Mock()),
            cache_path=tmp_path / "cache",
            config=config,
        )
        tidakeep._api = api
        out = tmp_path / "out"
        asyncio.run(
            tidakeep.download(
                [
                    TidalResource.model_validate(
                        {"type": kind_of_resource, "id": resource_id}
                    )
                ],
                download_options=DownloadOptions(
                    threads_count=1,
                    track_quality="lossless",
                    video_quality="fhd",
                    videos_filter="allow",
                    skip_existing=True,
                    download_path=out,
                    scan_path=out,
                ),
                plan_options=PlanOptions(
                    track_quality="lossless",
                    video_quality="fhd",
                    videos_filter="allow",
                    singles_filter="none",
                    download_path=out,
                ),
                pipeline_options=ItemPipelineOptions(
                    metadata_enable=True,
                    metadata_lyrics=False,
                    metadata_cover=False,
                    write_lrc_file=False,
                    update_mtime=False,
                    rewrite_metadata=False,
                ),
            )
        )
        return sorted(
            p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()
        )

    return SimpleNamespace(download=download, fetch=fetch, out=tmp_path / "out")


def test_album_writes_tagged_flac_and_m3u(setup):
    files = setup.download(f"album/{ALBUM_ID}")

    assert files == ["Post Malone/Stoney/Congratulations.flac", "Stoney.m3u"]
    tags = FLAC(setup.out / files[0])
    assert tags["title"] == ["Congratulations"]
    assert tags["album"] == ["Stoney"]
    assert tags["albumartist"] == ["Post Malone"]
    assert tags["tracknumber"] == ["1"]
    assert tags["isrc"] == ["US"]
    assert tags["date"][0].startswith("2016-12-09")
    assert "Congratulations.flac" in (setup.out / "Stoney.m3u").read_text()


def test_lossy_track_is_saved_as_tagged_m4a(setup):
    files = setup.download(f"track/{TRACK_ID}", kind="aac")

    assert files == ["Post Malone/Stoney/Congratulations.m4a"]
    assert EasyMP4(setup.out / files[0])["title"] == ["Congratulations"]


def test_video_is_saved_as_tagged_mp4(setup):
    setup.download(f"video/{VIDEO_ID}")

    [file] = setup.out.rglob("*.mp4")
    assert EasyMP4(file)["title"] == ["Old Town Road"]


def test_existing_file_is_not_fetched_again(setup):
    setup.download(f"track/{TRACK_ID}")
    setup.download(f"track/{TRACK_ID}")

    assert setup.fetch.call_count == 1


def test_m4a_in_place_of_predicted_flac_is_fetched_again(setup):
    """Current behavior, to change on purpose when naming is centralized."""
    setup.download(f"track/{TRACK_ID}", kind="aac")
    setup.download(f"track/{TRACK_ID}", kind="aac")

    assert setup.fetch.call_count == 2
