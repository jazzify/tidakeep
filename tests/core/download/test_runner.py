import asyncio
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.download.runner import DownloadRunner, run_plan
from tidakeep.core.models.cover import Cover
from tidakeep.core.models.plan import CoverJob, M3UJob, ResourcePlan, WorkItem
from tidakeep.core.models.settings import Config
from tidakeep.core.models.tidal.resources import Track

TRACK_ID = 77662595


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
        album=Track.Album(id=465173294, title="Stoney", cover=None),
        mediaMetadata=Track.MediaMetadata(tags=[]),
    )


def _pipeline(mocker: MockerFixture, results: list[Any]) -> Any:
    pipeline = mocker.Mock()
    pipeline.run = mocker.AsyncMock(side_effect=results)
    return pipeline


def test_run_plan_routes_item_failures_and_writes_m3u(
    mocker: MockerFixture, tmp_path: Path
):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    track = _track()
    failure = OSError("tagging failed")
    pipeline = _pipeline(mocker, [failure, (tmp_path / "b.flac", track)])
    plan = ResourcePlan(
        items=[
            WorkItem(item=track, file_path="a"),
            WorkItem(item=track, file_path="b"),
        ],
        m3u=M3UJob("album", "m3u/album"),
    )
    on_error = mocker.Mock()

    asyncio.run(run_plan(plan, pipeline, Config().m3u, tmp_path, on_error))

    exc, context = on_error.call_args.args
    assert exc is failure
    assert "Congratulations" in context

    save_m3u.assert_called_once()
    assert save_m3u.call_args.kwargs["tracks_with_path"] == [
        (tmp_path / "b.flac", track)
    ]


def test_run_plan_saves_cover_despite_item_failure(
    mocker: MockerFixture, tmp_path: Path
):
    cover = Cover("uid")
    save = mocker.patch.object(cover, "save_to_directory", new=mocker.AsyncMock())
    pipeline = _pipeline(mocker, [OSError("tagging failed")])
    plan = ResourcePlan(
        items=[WorkItem(item=_track(), file_path="a")],
        cover=CoverJob(cover=cover, directory=tmp_path / "covers"),
    )

    asyncio.run(run_plan(plan, pipeline, Config().m3u, tmp_path, mocker.Mock()))

    save.assert_awaited_once_with(path=tmp_path / "covers")


def test_run_plan_success_writes_all_items(mocker: MockerFixture, tmp_path: Path):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    track = _track()
    result = (tmp_path / "a.flac", track)
    pipeline = _pipeline(mocker, [result, result])
    plan = ResourcePlan(
        items=[
            WorkItem(item=track, file_path="a"),
            WorkItem(item=track, file_path="b"),
        ],
        m3u=M3UJob("album", "m3u/album"),
    )
    on_error = mocker.Mock()

    asyncio.run(run_plan(plan, pipeline, Config().m3u, tmp_path, on_error))

    on_error.assert_not_called()
    assert save_m3u.call_args.kwargs["tracks_with_path"] == [result, result]


def test_run_plan_reraises_when_sink_raises(mocker: MockerFixture, tmp_path: Path):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    failure = OSError("tagging failed")
    pipeline = _pipeline(mocker, [failure])
    plan = ResourcePlan(
        items=[WorkItem(item=_track(), file_path="a")],
        m3u=M3UJob("album", "m3u/album"),
    )

    def raise_sink(exc: Exception, context: str) -> None:
        raise exc

    with pytest.raises(OSError):
        asyncio.run(run_plan(plan, pipeline, Config().m3u, tmp_path, raise_sink))

    save_m3u.assert_not_called()


def test_runner_passes_sink_to_run_plan(mocker: MockerFixture, tmp_path: Path):
    run_plan_mock = mocker.patch(
        "tidakeep.core.download.runner.run_plan", new=mocker.AsyncMock()
    )
    on_error = mocker.Mock()
    runner = DownloadRunner(
        planner=mocker.Mock(),
        pipeline=mocker.Mock(),
        m3u_settings=Config().m3u,
        download_path=tmp_path,
        on_error=on_error,
    )
    plan = ResourcePlan(items=[WorkItem(item=_track(), file_path="a")])

    asyncio.run(runner._execute(plan))

    run_plan_mock.assert_awaited_once_with(
        plan, runner.pipeline, runner.m3u_settings, tmp_path, on_error
    )
