import asyncio
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.download.build_job import build_item_job
from tidakeep.core.download.runner import DownloadRunner, run_plan
from tidakeep.core.models.cover import Cover
from tidakeep.core.models.item_metadata import ItemMetadata
from tidakeep.core.models.plan import CoverJob, M3UJob, ResourcePlan, WorkItem
from tidakeep.core.models.settings import M3UConfig

M3U = M3UConfig(save=True, allowed=["album"])


def _item_job(track) -> Any:
    track = track.model_copy(update={"duration": 1})
    return build_item_job(track, Path("a"), "MAX", ItemMetadata())


def _pipeline(mocker: MockerFixture, results: list[Any]) -> Any:
    pipeline = mocker.Mock()
    pipeline.run = mocker.AsyncMock(side_effect=results)
    return pipeline


def test_run_plan_routes_item_failures_and_writes_m3u(
    mocker: MockerFixture, tmp_path: Path, track
):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    failure = OSError("tagging failed")
    item_job = _item_job(track)
    pipeline = _pipeline(mocker, [failure, (tmp_path / "b.flac", item_job)])
    plan = ResourcePlan(
        items=[
            WorkItem(item=track, file_path="a"),
            WorkItem(item=track, file_path="b"),
        ],
        m3u=M3UJob("album", "m3u/album"),
    )
    on_error = mocker.Mock()

    asyncio.run(run_plan(plan, pipeline, M3U, tmp_path, on_error))

    exc, context = on_error.call_args.args
    assert exc is failure
    assert "Congratulations" in context

    save_m3u.assert_called_once()
    job, paths = save_m3u.call_args.args
    assert (job.items, paths) == ([item_job], [tmp_path / "b.flac"])


def test_run_plan_saves_cover_despite_item_failure(
    mocker: MockerFixture, tmp_path: Path, track
):
    cover = Cover("uid")
    save = mocker.patch.object(cover, "save_to_directory", new=mocker.AsyncMock())
    pipeline = _pipeline(mocker, [OSError("tagging failed")])
    plan = ResourcePlan(
        items=[WorkItem(item=track, file_path="a")],
        cover=CoverJob(cover=cover, directory=tmp_path / "covers"),
    )

    asyncio.run(run_plan(plan, pipeline, M3U, tmp_path, mocker.Mock()))

    save.assert_awaited_once_with(path=tmp_path / "covers")


def test_run_plan_success_writes_all_items(
    mocker: MockerFixture, tmp_path: Path, track
):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    item_job = _item_job(track)
    result = (tmp_path / "a.flac", item_job)
    pipeline = _pipeline(mocker, [result, result])
    plan = ResourcePlan(
        items=[
            WorkItem(item=track, file_path="a"),
            WorkItem(item=track, file_path="b"),
        ],
        m3u=M3UJob("album", "m3u/album"),
    )
    on_error = mocker.Mock()

    asyncio.run(run_plan(plan, pipeline, M3U, tmp_path, on_error))

    on_error.assert_not_called()
    job, paths = save_m3u.call_args.args
    assert (job.items, paths) == ([item_job] * 2, [tmp_path / "a.flac"] * 2)


def test_run_plan_reraises_when_sink_raises(
    mocker: MockerFixture, tmp_path: Path, track
):
    save_m3u = mocker.patch("tidakeep.core.download.runner.save_m3u")
    failure = OSError("tagging failed")
    pipeline = _pipeline(mocker, [failure])
    plan = ResourcePlan(
        items=[WorkItem(item=track, file_path="a")],
        m3u=M3UJob("album", "m3u/album"),
    )

    def raise_sink(exc: Exception, context: str) -> None:
        raise exc

    with pytest.raises(OSError):
        asyncio.run(run_plan(plan, pipeline, M3U, tmp_path, raise_sink))

    save_m3u.assert_not_called()


def test_runner_passes_sink_to_run_plan(mocker: MockerFixture, tmp_path: Path, track):
    run_plan_mock = mocker.patch(
        "tidakeep.core.download.runner.run_plan", new=mocker.AsyncMock()
    )
    on_error = mocker.Mock()
    runner = DownloadRunner(
        planner=mocker.Mock(),
        pipeline=mocker.Mock(),
        m3u_settings=M3U,
        download_path=tmp_path,
        on_error=on_error,
    )
    plan = ResourcePlan(items=[WorkItem(item=track, file_path="a")])

    asyncio.run(runner._execute(plan))

    run_plan_mock.assert_awaited_once_with(
        plan, runner.pipeline, runner.m3u_settings, tmp_path, on_error
    )
