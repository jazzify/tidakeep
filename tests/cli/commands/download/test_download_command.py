from time import time
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture
from typer.testing import CliRunner

from tidakeep.cli.app import app
from tidakeep.cli.settings import CONFIG
from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.models.tidal.resources import TidalResource

runner = CliRunner()


def _logged_in_tidakeep(mocker: MockerFixture) -> SimpleNamespace:
    logged_in = AuthData(
        token="t",
        refresh_token="r",
        user_id="1",
        country_code="US",
        expires_at=int(time()) + 3600,
    )
    tidakeep = SimpleNamespace(
        auth=AuthService(MemoryAuthStore(logged_in), mocker.Mock(), mocker.Mock()),
        download=mocker.AsyncMock(),
        aclose=mocker.AsyncMock(),
    )
    mocker.patch("tidakeep.cli.commands.auth.get_tidakeep", return_value=tidakeep)
    mocker.patch(
        "tidakeep.cli.commands.download.command.get_authenticated_tidakeep",
        return_value=tidakeep,
    )
    return tidakeep


def test_download_url_goes_through_tidakeep(mocker: MockerFixture):
    """`tidakeep download url ...` works without any click context object."""

    tidakeep = _logged_in_tidakeep(mocker)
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
    mocker: MockerFixture, flag: list[str], expected: bool
):
    """`--no-skip` flips once at the CLI boundary; options stay positive."""

    tidakeep = _logged_in_tidakeep(mocker)
    mocker.patch("tidakeep.cli.app.init_tidakeep")

    result = runner.invoke(app, ["download", *flag, "url", "track/1"])

    assert result.exit_code == 0, result.output
    _, kwargs = tidakeep.download.call_args
    assert kwargs["download_options"].skip_existing is expected


def test_download_stops_when_not_logged_in(mocker: MockerFixture):
    tidakeep = SimpleNamespace(
        auth=AuthService(MemoryAuthStore(), mocker.Mock(), mocker.Mock()),
        download=mocker.AsyncMock(),
        aclose=mocker.AsyncMock(),
    )
    mocker.patch("tidakeep.cli.app.init_tidakeep")
    mocker.patch("tidakeep.cli.commands.auth.get_tidakeep", return_value=tidakeep)
    mocker.patch(
        "tidakeep.cli.commands.download.command.get_authenticated_tidakeep",
        return_value=tidakeep,
    )

    result = runner.invoke(app, ["download", "url", "track/1"])

    assert "Not logged in." in result.output
    tidakeep.download.assert_not_awaited()
