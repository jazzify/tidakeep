import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.download.downloader import Downloader
from tidakeep.core.exceptions import FFmpegError
from tidakeep.core.models.downloader import DownloadOptions
from tidakeep.core.models.tidal.items import Track


def _options(tmp_path: Path) -> DownloadOptions:
    return DownloadOptions(
        threads_count=1,
        track_quality="lossless",
        video_quality="fhd",
        videos_filter="none",
        skip_existing=True,
        download_path=tmp_path,
        scan_path=tmp_path,
    )


def test_download_reuses_api_client_session(mocker: MockerFixture, tmp_path: Path):
    api = mocker.Mock()
    api.get_track_stream = mocker.AsyncMock(
        return_value=SimpleNamespace(trackId=1, audioQuality="HIGH", audioMode="STEREO")
    )
    session = mocker.sentinel.session
    api.client.get_session.return_value = session

    mocker.patch(
        "tidakeep.core.download.downloader.parse_track_stream",
        return_value=(["https://stream"], ".m4a"),
    )
    stream = mocker.patch(
        "tidakeep.core.download.downloader.stream_to_file", new=mocker.AsyncMock()
    )

    downloader = Downloader(api, _options(tmp_path))
    track = Track.model_construct(
        id=1, title="track", allowStreaming=True, audioQuality="HIGH"
    )

    result = asyncio.run(downloader.download(track, tmp_path / "track"))

    assert result.item is track
    stream.assert_awaited_once()
    assert stream.call_args.kwargs["session"] is session


def test_failed_flac_extraction_leaves_no_file(mocker: MockerFixture, tmp_path: Path):
    api = mocker.Mock()
    api.get_track_stream = mocker.AsyncMock(
        return_value=SimpleNamespace(
            trackId=1, audioQuality="LOSSLESS", audioMode="STEREO"
        )
    )
    module = "tidakeep.core.download.downloader"
    mocker.patch(f"{module}.parse_track_stream", return_value=(["url"], ".flac"))

    async def write(urls, path, **kwargs):
        path.write_bytes(b"raw mp4 container")

    mocker.patch(f"{module}.stream_to_file", new=write)
    mocker.patch(f"{module}.extract_flac", side_effect=FFmpegError("boom"))
    reporter = mocker.Mock()
    downloader = Downloader(api, _options(tmp_path), reporter=reporter)
    track = Track.model_construct(
        id=1, title="track", allowStreaming=True, audioQuality="LOSSLESS"
    )

    with pytest.raises(FFmpegError):
        asyncio.run(downloader.download(track, tmp_path / "track"))

    assert list(tmp_path.iterdir()) == []
    reporter.on_done.assert_not_called()
