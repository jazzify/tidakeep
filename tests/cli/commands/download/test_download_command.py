from time import time

import pytest
from pytest_mock import MockerFixture
from support import auth_data

from tidakeep.cli.app import app
from tidakeep.cli.settings import CONFIG
from tidakeep.core.models.tidal.resources import TidalResource


def test_download_url_goes_through_tidakeep(
    mocker: MockerFixture, runner, make_cli_tidakeep
):
    """`tidakeep download url ...` works without any click context object."""

    tidakeep = make_cli_tidakeep(auth_data(expires_at=int(time()) + 3600))
    init = mocker.patch("tidakeep.cli.app.init_tidakeep")

    result = runner.invoke(
        app, ["--omit-cache", "download", "-q", "high", "url", "track/1"]
    )

    assert result.exit_code == 0, result.output
    init.assert_called_once_with(omit_cache=True, debug=False)

    tidakeep.download.assert_awaited_once()
    args, kwargs = tidakeep.download.call_args
    assert args[0] == [TidalResource(id="1", type="track")]
    assert kwargs["download_options"].track_quality == "high"
    assert kwargs["plan_options"].track_quality == "high"
    assert kwargs["reporter"] is not None
    assert callable(kwargs["on_plan_error"]) and callable(kwargs["on_failure"])


@pytest.mark.parametrize(
    ("flag", "expected"),
    [([], CONFIG.download.skip_existing), (["--no-skip"], False)],
)
def test_download_skip_existing_passes_positive_semantics(
    mocker: MockerFixture, flag: list[str], expected: bool, runner, make_cli_tidakeep
):
    """`--no-skip` flips once at the CLI boundary; options stay positive."""

    tidakeep = make_cli_tidakeep(auth_data(expires_at=int(time()) + 3600))
    mocker.patch("tidakeep.cli.app.init_tidakeep")

    result = runner.invoke(app, ["download", *flag, "url", "track/1"])

    assert result.exit_code == 0, result.output
    _, kwargs = tidakeep.download.call_args
    assert kwargs["download_options"].skip_existing is expected


def test_download_stops_when_not_logged_in(
    mocker: MockerFixture, runner, make_cli_tidakeep
):
    tidakeep = make_cli_tidakeep()
    mocker.patch("tidakeep.cli.app.init_tidakeep")

    result = runner.invoke(app, ["download", "url", "track/1"])

    assert "Not logged in." in result.output
    tidakeep.download.assert_not_awaited()
