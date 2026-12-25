import asyncio
from typing import Annotated

import typer
from rich.panel import Panel
from rich.table import Table

from tidakeep.cli.console import console
from tidakeep.cli.state import get_authenticated_tidakeep
from tidakeep.core.models.tidal.items import (
    Album,
    Playlist,
    Search,
    SearchArtist,
    Track,
    Video,
)
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.utils.parse import parse_resource_string

search_subcommand = typer.Typer()


async def _fetch_search(query: str) -> Search:
    tidakeep = get_authenticated_tidakeep()
    try:
        return await tidakeep.api.get_search(query=query)
    finally:
        await tidakeep.aclose()


@search_subcommand.command(
    no_args_is_help=True,
)
def search(
    query: Annotated[str, typer.Argument()],
    resource_types: Annotated[
        list[str] | None,
        typer.Option(
            "-t",
            "--types",
            metavar="<resource>",
            help="Narrow resource types, usage: -t track -t album etc. Available resources: track, video, album, playlist, artist.",
        ),
    ] = None,
    number_top_results: Annotated[
        int,
        typer.Option(
            "--num-top",
            "-n",
            help="Number of top results to display per resource type.",
        ),
    ] = 3,
    pick_top_hit: Annotated[
        bool,
        typer.Option(
            "--top",
            "-T",
            help="Automatically pick the top hit if it exists and matches the specified resource types.",
        ),
    ] = False,
):
    """
    Search Tidal for tracks, videos, albums, playlists, artists, and mixes.

    By default, it searches for all resource types. You can specify which resource types to search for using the `--type` option.
    """
    if not resource_types:
        resource_types = ["track", "video", "album", "playlist", "artist"]

    results: Search = asyncio.run(_fetch_search(query))
    table = _prepare_table(query)
    tidal_resources: list[TidalResource] = []

    results_to_display = []
    if results.topHit is not None:
        top_hit = results.topHit
        top_hit_type = top_hit.type.rstrip("S").lower()  # "ARTISTS" -> "artist"
        if top_hit_type in resource_types:
            if pick_top_hit:
                console.print(
                    f"[success]Automatically added top hit: {top_hit.type.title()} '{_display_name(top_hit.value)}'"
                )
                return [
                    parse_resource_string(
                        f"{top_hit_type}/{_display_id(top_hit.value)}"
                    )
                ]
            else:
                results_to_display.append(
                    (
                        top_hit_type.title(),
                        _display_name(top_hit.value),
                        _display_id(top_hit.value),
                    )
                )

    type_to_items = {
        "artist": results.artists.items,
        "album": results.albums.items,
        "playlist": results.playlists.items,
        "track": results.tracks.items,
        "video": results.videos.items,
    }

    # TODO: Fix this closures
    for resource_type, items in type_to_items.items():
        if resource_type in resource_types:
            results_to_display.extend(
                (
                    resource_type.title(),
                    _display_name(item),
                    _display_id(item),
                )  # TODO: can we unify ids?
                for item in items[:number_top_results]
                if _display_id(item)
                not in [r[2] for r in results_to_display]  # remove duplicates
            )

    for i, (resource_type, name, id) in enumerate(results_to_display, start=1):
        table.add_row(str(i), resource_type, name, id)

    console.print(Panel(table, title="Search Results", highlight=True, expand=True))
    selection = console.input(
        "[info]Enter the number of the resource to add to your list (comma-separated for multiple, q/empty = quit): "
    )
    selected_numbers = [s.strip() for s in selection.split(",")]
    for num in selected_numbers:
        if num.lower() == "q":
            return []

        if not num.isdigit() or int(num) < 1 or int(num) > len(results_to_display):
            console.print(f"[error]Invalid selection: {num}")
            continue

        selected_resource = results_to_display[int(num) - 1]
        resource_type, name, id = selected_resource
        tidal_resources.append(parse_resource_string(f"{resource_type.lower()}/{id}"))
        console.print(f"[success]Added {resource_type} '{name}' to your list")
    return tidal_resources


def _display_name(item) -> str:
    if isinstance(item, SearchArtist):
        return item.name
    elif isinstance(item, Video):
        return f"{item.artist or item.artists[0].name or ''} - {item.title}"
    elif isinstance(item, (Track, Album)):
        return f"{item.artist or item.artists[0].name or ''} - {item.title} [dim_info][{', '.join(item.audioModes)}][/]"
    elif isinstance(item, (Playlist)):
        return item.title
    raise ValueError("Unknown item type")


def _display_id(item) -> str:
    return item.uuid if isinstance(item, Playlist) else str(item.id)


def _prepare_table(query: str) -> Table:
    table = Table(title=f"{query}", expand=True)
    table.add_column("#", style="yellow", ratio=1)
    table.add_column("Type", style="cyan", ratio=1)
    table.add_column("Title", style="green", ratio=8)
    table.add_column("ID", style="magenta", ratio=2)
    return table
