import typer

from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.utils.parse import parse_resource_string

url_subcommand = typer.Typer()


@url_subcommand.command(
    no_args_is_help=True,
)
def url(
    urls: list[str],
) -> list[TidalResource]:
    """
    Get Tidal URLs.

    It can be Tidal link or `resource_type/resource_id` format
    e.g. track/12345, album/67890.

    Available resource types are: track, video, album, playlist, artist, mix.
    """
    resources = []
    try:
        for string in urls:
            resources.append(parse_resource_string(string))
    except ValueError as err:
        raise typer.BadParameter(str(err))
    return resources
