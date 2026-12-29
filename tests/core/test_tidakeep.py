import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.exceptions import AuthRequiredError
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.models.plan import PlanError
from tidakeep.core.models.settings import Config
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.tidakeep import Tidakeep
from tidakeep.core.types import PlanErrorKind

FULL = AuthData(
    token="tok", refresh_token="ref", expires_at=0, user_id="1", country_code="US"
)


def make(mocker: MockerFixture, tmp_path: Path, data: AuthData | None = FULL, **kw):
    auth = AuthService(MemoryAuthStore(data), mocker.Mock(), mocker.Mock())
    return Tidakeep(auth, cache_path=tmp_path / "cache", **kw)


def options(mocker: MockerFixture, tmp_path: Path):
    return {
        "download_options": mocker.Mock(),
        "plan_options": mocker.Mock(download_path=tmp_path),
        "pipeline_options": mocker.Mock(),
    }


# api


def test_api_is_created_lazily_and_once(mocker: MockerFixture, tmp_path: Path):
    create = mocker.patch("tidakeep.core.tidakeep.create_api")
    tidakeep = make(mocker, tmp_path, omit_cache=True, debug_path=tmp_path / "dbg")
    create.assert_not_called()

    assert tidakeep.api is tidakeep.api is create.return_value

    create.assert_called_once_with(
        tidakeep.auth,
        cache_path=tmp_path / "cache",
        omit_cache=True,
        debug_path=tmp_path / "dbg",
    )


def test_api_requires_login(mocker: MockerFixture, tmp_path: Path):
    tidakeep = make(mocker, tmp_path, data=None)

    with pytest.raises(AuthRequiredError):
        _ = tidakeep.api


def test_from_dir_uses_the_app_dir(mocker: MockerFixture, tmp_path: Path):
    create = mocker.patch("tidakeep.core.tidakeep.create_api")

    tidakeep = Tidakeep.from_dir(tmp_path, omit_cache=True, debug=True)
    _ = tidakeep.api

    kwargs = create.call_args.kwargs
    assert kwargs["cache_path"] == tmp_path / "api_cache"
    assert kwargs["debug_path"] == tmp_path / "api_debug"
    assert kwargs["omit_cache"] is True

    # reads auth.json from the same directory
    assert tidakeep.auth.store.path == tmp_path / "auth.json"  # ty: ignore[missing-attribute]


def test_from_dir_without_debug(mocker: MockerFixture, tmp_path: Path):
    create = mocker.patch("tidakeep.core.tidakeep.create_api")
    _ = Tidakeep.from_dir(tmp_path).api
    assert create.call_args.kwargs["debug_path"] is None


def test_default_config(mocker: MockerFixture, tmp_path: Path):
    assert make(mocker, tmp_path).config == Config()


# download


@pytest.fixture
def parts(mocker: MockerFixture):
    mocker.patch("tidakeep.core.tidakeep.create_api")
    return SimpleNamespace(
        planner=mocker.patch("tidakeep.core.tidakeep.ResourcePlanner"),
        pipeline=mocker.patch("tidakeep.core.tidakeep.ItemPipeline"),
        downloader=mocker.patch("tidakeep.core.tidakeep.Downloader"),
        runner=mocker.patch("tidakeep.core.tidakeep.DownloadRunner"),
    )


def test_download_wires_collaborators(mocker: MockerFixture, tmp_path: Path, parts):
    parts.runner.return_value.run = mocker.AsyncMock()
    config = Config()
    tidakeep = make(mocker, tmp_path, config=config)
    reporter, on_plan_error, on_failure = mocker.Mock(), mocker.Mock(), mocker.Mock()
    opts = options(mocker, tmp_path)
    resources = [TidalResource(id="1", type="track")]

    asyncio.run(
        tidakeep.download(
            resources,
            reporter=reporter,
            on_plan_error=on_plan_error,
            on_failure=on_failure,
            **opts,
        )
    )

    api = tidakeep.api
    parts.downloader.assert_called_once_with(
        api=api, options=opts["download_options"], reporter=reporter
    )
    parts.planner.assert_called_once_with(
        api=api, config=config, options=opts["plan_options"], on_error=on_plan_error
    )
    parts.pipeline.assert_called_once_with(
        api=api,
        downloader=parts.downloader.return_value,
        options=opts["pipeline_options"],
        reporter=reporter,
    )
    kwargs = parts.runner.call_args.kwargs
    assert kwargs["planner"] is parts.planner.return_value
    assert kwargs["pipeline"] is parts.pipeline.return_value
    assert kwargs["m3u_settings"] is config.m3u
    assert kwargs["download_path"] == tmp_path
    assert kwargs["on_error"] is on_failure
    parts.runner.return_value.run.assert_awaited_once_with(resources)


def test_download_errors_are_raised_by_default(
    mocker: MockerFixture, tmp_path: Path, parts
):
    parts.runner.return_value.run = mocker.AsyncMock()
    tidakeep = make(mocker, tmp_path)

    asyncio.run(tidakeep.download([], **options(mocker, tmp_path)))

    on_plan_error = parts.planner.call_args.kwargs["on_error"]
    on_failure = parts.runner.call_args.kwargs["on_error"]

    with pytest.raises(ValueError, match="boom"):
        on_plan_error(PlanError(PlanErrorKind.TEMPLATE, ValueError("boom"), "ctx"))
    with pytest.raises(KeyError):
        on_failure(KeyError("x"), "ctx")


def test_download_requires_login(mocker: MockerFixture, tmp_path: Path):
    tidakeep = make(mocker, tmp_path, data=None)

    with pytest.raises(AuthRequiredError):
        asyncio.run(tidakeep.download([], **options(mocker, tmp_path)))
