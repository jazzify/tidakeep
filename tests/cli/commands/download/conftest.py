from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.models.credentials import AuthData


@pytest.fixture
def make_cli_tidakeep(mocker: MockerFixture):
    """Make the download command use a fake `Tidakeep` holding `data`."""

    def make(data: AuthData | None = None) -> SimpleNamespace:
        tidakeep = SimpleNamespace(
            auth=AuthService(MemoryAuthStore(data), mocker.Mock()),
            download=mocker.AsyncMock(),
            aclose=mocker.AsyncMock(),
        )
        for target in (
            "tidakeep.cli.commands.auth.get_tidakeep",
            "tidakeep.cli.commands.download.command.get_authenticated_tidakeep",
        ):
            mocker.patch(target, return_value=tidakeep)
        return tidakeep

    return make
