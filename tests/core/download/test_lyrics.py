import asyncio
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.download.pipeline import ItemPipeline
from tidakeep.core.models.downloader import ItemPipelineOptions
from tidakeep.core.models.tidal.responses import TrackLyrics

PLAIN = "First line\nSecond line"
TIMED = "[00:01.00] First line\n[00:02.00] Second line"


@pytest.mark.parametrize(
    ("subtitles", "embedded", "has_lrc"),
    [(TIMED, TIMED, True), (None, PLAIN, False)],
)
def test_lyrics_are_embedded_and_lrc_needs_timestamps(
    mocker: MockerFixture,
    tmp_path: Path,
    track,
    subtitles: str | None,
    embedded: str,
    has_lrc: bool,
):
    add = mocker.patch("tidakeep.core.download.pipeline.add_track_metadata")
    path = tmp_path / "song.flac"
    api = mocker.Mock()
    api.get_track_lyrics = mocker.AsyncMock(
        return_value=TrackLyrics.model_validate(
            {"trackId": 1, "lyrics": PLAIN, "subtitles": subtitles}
        )
    )
    downloader = mocker.Mock()
    downloader.options.download_path = tmp_path
    downloader.options.track_quality = "max"
    downloader.download = mocker.AsyncMock(
        return_value=mocker.Mock(path=path, downloaded=True)
    )
    pipeline = ItemPipeline(
        api,
        downloader,
        ItemPipelineOptions(
            metadata_enable=True,
            metadata_lyrics=True,
            metadata_cover=False,
            write_lrc_file=True,
            update_mtime=False,
            rewrite_metadata=False,
        ),
    )

    asyncio.run(pipeline.run(track.model_copy(update={"duration": 1}), "song"))

    assert add.call_args.args[1].tags.lyrics == embedded
    assert path.with_suffix(".lrc").exists() is has_lrc
