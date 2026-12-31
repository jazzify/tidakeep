import pytest
from typer.testing import CliRunner

from tidakeep.cli import state


@pytest.fixture(autouse=True)
def reset_state(monkeypatch: pytest.MonkeyPatch):
    """No CLI test sees the `Tidakeep` left behind by another one."""
    monkeypatch.setattr(state, "_tidakeep", None)


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()
