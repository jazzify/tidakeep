import asyncio
from logging import getLogger
from pathlib import Path
from typing import Annotated

import typer

from tidakeep.cli.commands.auth import refresh
from tidakeep.cli.settings import CONFIG
from tidakeep.cli.state import get_authenticated_tidakeep
from tidakeep.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.types import (
    ChoiceFilterArtistSingles,
    ChoiceFilterAtmos,
    ChoiceFilterVideos,
    ChoiceQualityTrack,
    ChoiceQualityVideo,
)

from .session import download_resources
from .subcommands import (
    fav_subcommand,
    search_subcommand,
    url_subcommand,
)

download_command = typer.Typer(name="download")
download_command.add_typer(url_subcommand)
download_command.add_typer(fav_subcommand)
download_command.add_typer(search_subcommand)


log = getLogger(__name__)


def add_resource_to_download(resources: list[TidalResource] | None, **kwargs):
    if not resources:
        return typer.Exit()

    skip_existing = not kwargs["no_skip"]

    asyncio.run(
        download_resources(
            tidakeep=get_authenticated_tidakeep(),
            resources=resources,
            download_options=DownloadOptions(
                threads_count=kwargs["threads_count"],
                track_quality=kwargs["track_quality"],
                video_quality=kwargs["video_quality"],
                videos_filter=kwargs["videos_filter"],
                skip_existing=skip_existing,
                download_path=kwargs["download_path"],
                scan_path=kwargs["scan_path"],
                match_existing_path_case=CONFIG.download.match_existing_path_case,
                atmos_filter=kwargs["dolby_atmos_filter"],
            ),
            plan_options=PlanOptions(
                template=kwargs["template"],
                track_quality=kwargs["track_quality"],
                video_quality=kwargs["video_quality"],
                videos_filter=kwargs["videos_filter"],
                singles_filter=kwargs["singles_filter"],
                download_path=kwargs["download_path"],
            ),
            pipeline_options=ItemPipelineOptions(
                metadata_enable=CONFIG.metadata.enable,
                metadata_lyrics=CONFIG.metadata.lyrics,
                metadata_cover=CONFIG.metadata.cover,
                write_lrc_file=CONFIG.download.write_lrc_file,
                update_mtime=CONFIG.download.update_mtime,
                rewrite_metadata=kwargs["rewrite_metada"],
            ),
            raise_errors=kwargs["raise_errors"],
        )
    )


@download_command.callback(
    no_args_is_help=True, result_callback=add_resource_to_download
)
def download_callback(
    track_quality: Annotated[
        ChoiceQualityTrack,
        typer.Option(
            "--track-quality",
            "-q",
            help="",
        ),
    ] = CONFIG.download.track_quality,
    video_quality: Annotated[
        ChoiceQualityVideo,
        typer.Option(
            "--video-quality",
            "-vq",
        ),
    ] = CONFIG.download.video_quality,
    no_skip: Annotated[
        bool,
        typer.Option(
            "--no-skip",
            "-ns",
            help="Don't skip downloading existing files.",
        ),
    ] = not CONFIG.download.skip_existing,
    rewrite_metada: Annotated[
        bool,
        typer.Option(
            "--rewrite-metadata",
            "-r",
            help="Rewrite metadata for already downloaded tracks.",
        ),
    ] = CONFIG.download.rewrite_metadata,
    threads_count: Annotated[
        int,
        typer.Option(
            "--threads-count",
            "-t",
            help="Number of concurrent download threads.",
            min=1,
        ),
    ] = CONFIG.download.threads_count,
    download_path: Annotated[
        Path,
        typer.Option(
            "--path",
            "-p",
            help="Base directory path for all downloads.",
        ),
    ] = CONFIG.download.download_path,
    scan_path: Annotated[
        Path,
        typer.Option(
            "--scan-path",
            "--sp",
            help="Directory to search for your existing downloads.",
        ),
    ] = CONFIG.download.scan_path,
    template: Annotated[
        str,
        typer.Option(
            "--output",
            "-o",
            help="Format output file template.",
        ),
    ] = "",
    singles_filter: Annotated[
        ChoiceFilterArtistSingles,
        typer.Option(
            "--singles",
            "-s",
            help="Filter for including artists' singles, used while downloading artist.",
        ),
    ] = CONFIG.download.singles_filter,
    videos_filter: Annotated[
        ChoiceFilterVideos,
        typer.Option(
            "--videos",
            "-vid",
            help="Videos handling: 'none' to exclude, 'allow' to include, 'only' to download videos only.",
        ),
    ] = CONFIG.download.videos_filter,
    dolby_atmos_filter: Annotated[
        ChoiceFilterAtmos,
        typer.Option(
            "--dolby-atmos",
            "-da",
            help="Dolby Atmos filter, 'none' to exclude, 'allow' to include, 'only' to download only Dolby Atmos, if available.",
        ),
    ] = CONFIG.download.atmos_filter,
    raise_errors: Annotated[
        bool,
        typer.Option(
            "--raise-errors",
            "-err",
            help="Raise an error on resource download failure. Use for debugging",
        ),
    ] = False,
):
    """
    Download resources from TIDAL, including tracks, albums, playlists, and videos.

    Remember that better quality tracks and videos consume more bandwidth and storage space. Choose wisely based on your needs and available resources.

    """
    refresh(force=False, early_expire_time=600)
