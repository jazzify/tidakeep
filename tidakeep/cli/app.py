import logging
from typing import Annotated

import typer

from tidakeep.cli import commands
from tidakeep.cli.console import console
from tidakeep.cli.settings import CONFIG
from tidakeep.cli.state import init_tidakeep
from tidakeep.core.constants import VERSION
from tidakeep.core.utils.ffmpeg import is_ffmpeg_installed as ifs

log = logging.getLogger("tidakeep")

app = typer.Typer(name="tidakeep", no_args_is_help=True, rich_markup_mode="rich")
app.add_typer(commands.auth_command)
app.add_typer(commands.download_command)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"tidakeep {VERSION}")
        raise typer.Exit()


@app.callback()
def callback(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
    OMIT_CACHE: Annotated[
        bool,
        typer.Option(
            "--omit-cache",
        ),
    ] = not CONFIG.enable_cache,
    DEBUG: Annotated[
        bool,
        typer.Option(
            "--debug",
        ),
    ] = CONFIG.debug,
):
    log.debug(f"{VERSION=}")
    log.debug(f"{ctx.params=}")

    is_ffmpeg_installed = ifs()
    log.debug(f"{is_ffmpeg_installed=}")

    init_tidakeep(omit_cache=OMIT_CACHE, debug=DEBUG)

    if not is_ffmpeg_installed:
        console.print(
            "[warning]WARNING ffmpeg is not installed, tidakeep might not work properly"
        )
