import logging
from typing import Annotated

import typer

from tiddl.cli import commands
from tiddl.cli.console import console
from tiddl.cli.settings import CONFIG
from tiddl.cli.state import init_tiddl
from tiddl.core.constants import VERSION
from tiddl.core.utils.ffmpeg import is_ffmpeg_installed as ifs

log = logging.getLogger("tiddl")

app = typer.Typer(name="tiddl", no_args_is_help=True, rich_markup_mode="rich")
app.add_typer(commands.auth_command)
app.add_typer(commands.download_command)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"tiddl {VERSION}")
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

    init_tiddl(omit_cache=OMIT_CACHE, debug=DEBUG)

    if not is_ffmpeg_installed:
        console.print(
            "[warning]WARNING ffmpeg is not installed, tiddl might not work properly"
        )
