from time import time
from types import SimpleNamespace

from pytest_mock import MockerFixture
from typer.testing import CliRunner

from tiddl.cli.app import app
from tiddl.core.api import AuthService, MemoryAuthStore
from tiddl.core.models.credentials import AuthData
from tiddl.core.models.tidal.resources import TidalResource

runner = CliRunner()


def test_download_url_goes_through_tiddl(mocker: MockerFixture):
    """`tiddl download url ...` works without any click context object."""

    logged_in = AuthData(
        token="t",
        refresh_token="r",
        user_id="1",
        country_code="US",
        expires_at=int(time()) + 3600,
    )
    tiddl = SimpleNamespace(
        auth=AuthService(MemoryAuthStore(logged_in), mocker.Mock()),
        download=mocker.AsyncMock(),
        aclose=mocker.AsyncMock(),
    )
    init = mocker.patch("tiddl.cli.app.init_tiddl")
    mocker.patch("tiddl.cli.commands.auth.get_tiddl", return_value=tiddl)
    mocker.patch(
        "tiddl.cli.commands.download.command.get_authenticated_tiddl",
        return_value=tiddl,
    )

    result = runner.invoke(
        app, ["--omit-cache", "download", "-q", "high", "url", "track/1"]
    )

    assert result.exit_code == 0, result.output
    init.assert_called_once_with(omit_cache=True, debug=False)

    tiddl.download.assert_awaited_once()
    args, kwargs = tiddl.download.call_args
    assert args[0] == [TidalResource(id="1", type="track")]
    assert kwargs["download_options"].track_quality == "high"
    assert kwargs["plan_options"].track_quality == "high"
    assert kwargs["reporter"] is not None
    assert callable(kwargs["on_plan_error"]) and callable(kwargs["on_failure"])


def test_download_stops_when_not_logged_in(mocker: MockerFixture):
    tiddl = SimpleNamespace(
        auth=AuthService(MemoryAuthStore(), mocker.Mock()),
        download=mocker.AsyncMock(),
        aclose=mocker.AsyncMock(),
    )
    mocker.patch("tiddl.cli.app.init_tiddl")
    mocker.patch("tiddl.cli.commands.auth.get_tiddl", return_value=tiddl)
    mocker.patch(
        "tiddl.cli.commands.download.command.get_authenticated_tiddl",
        return_value=tiddl,
    )

    result = runner.invoke(app, ["download", "url", "track/1"])

    assert "Not logged in." in result.output
    tiddl.download.assert_not_awaited()
