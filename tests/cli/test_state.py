from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.cli import state
from tidakeep.core.api import AuthService, MemoryAuthStore
from tidakeep.core.clients.auth import AuthClientAndroid, AuthClientDevice
from tidakeep.core.exceptions import CLIValidationException
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.tidakeep import Tidakeep


@pytest.fixture(autouse=True)
def reset_state(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(state, "_tidakeep", None)


def test_get_tidakeep_before_init_fails():
    with pytest.raises(RuntimeError, match="init_tidakeep"):
        state.get_tidakeep()


def test_init_tidakeep_uses_app_dir_and_options(mocker: MockerFixture, tmp_path: Path):
    mocker.patch.object(state, "APP_PATH", tmp_path)

    tidakeep = state.init_tidakeep(omit_cache=True, debug=True)

    assert state.get_tidakeep() is tidakeep
    assert isinstance(tidakeep, Tidakeep)
    assert tidakeep.config is state.CONFIG
    assert tidakeep._cache_path == tmp_path / "api_cache"
    assert tidakeep._debug_path == tmp_path / "api_debug"
    assert tidakeep._omit_cache is True


def test_logged_in_tidakeep_requires_login(monkeypatch: pytest.MonkeyPatch):
    service = AuthService(
        MemoryAuthStore(AuthData(token="t")), AuthClientDevice(), AuthClientAndroid()
    )
    monkeypatch.setattr(state, "_tidakeep", SimpleNamespace(auth=service))

    with pytest.raises(CLIValidationException, match="tidakeep auth login"):
        state.get_authenticated_tidakeep()


def test_logged_in_tidakeep_returns_instance(monkeypatch: pytest.MonkeyPatch):
    data = AuthData(
        token="t", refresh_token="r", user_id="1", country_code="US", expires_at=0
    )
    fake = SimpleNamespace(
        auth=AuthService(MemoryAuthStore(data), AuthClientDevice(), AuthClientAndroid())
    )
    monkeypatch.setattr(state, "_tidakeep", fake)

    assert state.get_authenticated_tidakeep() is fake
