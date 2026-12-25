from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from tidakeep.cli.commands.download.subcommands.fav import fav
from tidakeep.cli.commands.download.subcommands.search import search
from tidakeep.core.models.tidal.resources import TidalResource


@pytest.fixture
def tidakeep(mocker: MockerFixture):
    """A fake `Tidakeep` that is returned to every subcommand."""
    fake = SimpleNamespace(
        api=SimpleNamespace(
            get_favorites=mocker.AsyncMock(),
            get_search=mocker.AsyncMock(),
        ),
        aclose=mocker.AsyncMock(),
    )
    for module in ("fav", "search"):
        mocker.patch(
            f"tidakeep.cli.commands.download.subcommands.{module}.get_authenticated_tidakeep",
            return_value=fake,
        )
    return fake


def test_fav_returns_resources_from_the_api(tidakeep, mocker: MockerFixture):
    favorites = mocker.MagicMock()
    favorites.model_dump.return_value = {
        "TRACK": ["1", "2"],
        "ALBUM": ["3"],
    }
    tidakeep.api.get_favorites.return_value = favorites

    resources = fav(resource_types=["track", "album"])

    assert resources == [
        TidalResource(id="1", type="track"),
        TidalResource(id="2", type="track"),
        TidalResource(id="3", type="album"),
    ]


def test_search_quits_without_resources(tidakeep, mocker: MockerFixture):
    results = tidakeep.api.get_search.return_value
    results.topHit = None
    for name in ("artists", "albums", "playlists", "tracks", "videos"):
        getattr(results, name).items = []
    mocker.patch(
        "tidakeep.cli.commands.download.subcommands.search.console.input",
        return_value="q",
    )

    assert (
        search(
            query="radiohead",
            resource_types=["track"],
            number_top_results=3,
            pick_top_hit=False,
        )
        == []
    )
    tidakeep.api.get_search.assert_awaited_once_with(query="radiohead")
    tidakeep.aclose.assert_awaited_once()
