import asyncio
from typing import Annotated, cast

import typer

from tidakeep.cli.console import console
from tidakeep.cli.state import get_authenticated_tidakeep
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.models.tidal.responses import Favorites
from tidakeep.core.types import ResourceTypeLiteral

fav_subcommand = typer.Typer()


async def _fetch_favorites() -> Favorites:
    tidakeep = get_authenticated_tidakeep()
    try:
        return await tidakeep.api.get_favorites()
    finally:
        await tidakeep.aclose()


@fav_subcommand.command()
def fav(
    resource_types: Annotated[
        list[str] | None,
        typer.Option(
            "-t",
            "--types",
            metavar="<resource>",
            help="Narrow resource types, usage: -t track -t album etc. Available resources: track, video, album, playlist, artist.",
        ),
    ] = None,
):
    """
    Get your Tidal favorites. You can narrow them to any type of your choice.
    """
    if not resource_types:
        resource_types = ["track", "video", "album", "playlist", "artist"]

    favorites = asyncio.run(_fetch_favorites())
    favorites_dict = favorites.model_dump()
    tidal_resources: list[TidalResource] = []

    stats: dict[ResourceTypeLiteral, int] = {}
    for resource_type in cast(list[ResourceTypeLiteral], resource_types):
        resources = favorites_dict[resource_type.upper()]
        stats[resource_type] = len(resources)
        for resource_id in resources:
            tidal_resources.append(TidalResource(id=resource_id, type=resource_type))

    console.print(f"[success]Loaded {len(tidal_resources)} resources")
    for resource_type, count in stats.items():
        console.print(f"{resource_type.title()}s: {count}")

    return tidal_resources
