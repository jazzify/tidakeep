import asyncio
from typing import Annotated, cast

import typer

from tiddl.cli.console import console
from tiddl.cli.state import get_authenticated_tiddl
from tiddl.core.models.tidal.resources import TidalResource
from tiddl.core.models.tidal.responses import Favorites
from tiddl.core.types import ResourceTypeLiteral

fav_subcommand = typer.Typer()


async def _fetch_favorites() -> Favorites:
    tiddl = get_authenticated_tiddl()
    try:
        return await tiddl.api.get_favorites()
    finally:
        await tiddl.aclose()


@fav_subcommand.command()
def fav(
    TYPES: Annotated[
        list[str],
        typer.Option(
            "-t",
            "--types",
            metavar="<resource>",
            help="Narrow resource types, usage: -t track -t album etc. Available resources: track, video, album, playlist, artist.",
        ),
    ] = ["track", "video", "album", "playlist", "artist"],
):
    """
    Get your Tidal favorites. You can narrow them to any type of your choice.
    """

    favorites = asyncio.run(_fetch_favorites())
    favorites_dict = favorites.model_dump()
    tidal_resources: list[TidalResource] = []

    stats: dict[ResourceTypeLiteral, int] = {}
    for resource_type in cast(list[ResourceTypeLiteral], TYPES):
        resources = favorites_dict[resource_type.upper()]
        stats[resource_type] = len(resources)
        for resource_id in resources:
            tidal_resources.append(TidalResource(id=resource_id, type=resource_type))

    console.print(f"[success]Loaded {len(tidal_resources)} resources")
    for resource_type, count in stats.items():
        console.print(f"{resource_type.title()}s: {count}")

    return tidal_resources
