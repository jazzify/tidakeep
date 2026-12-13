from rich.live import Live

from tiddl.cli.console import console
from tiddl.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tiddl.core.models.tidal.resources import TidalResource
from tiddl.core.tiddl import Tiddl

from .output import ErrorReporter, RichOutput


async def download_resources(
    tiddl: Tiddl,
    resources: list[TidalResource],
    download_options: DownloadOptions,
    plan_options: PlanOptions,
    pipeline_options: ItemPipelineOptions,
    raise_errors: bool,
) -> None:
    """Download `resources`, showing progress and errors in the console."""

    rich_output = RichOutput(console)
    error_reporter = ErrorReporter(console, raise_errors)

    try:
        with Live(
            rich_output.group,
            refresh_per_second=10,
            console=console,
            transient=True,
        ):
            await tiddl.download(
                resources,
                download_options=download_options,
                plan_options=plan_options,
                pipeline_options=pipeline_options,
                reporter=rich_output,
                on_plan_error=error_reporter.plan_error,
                on_failure=error_reporter.failure,
            )
    finally:
        await tiddl.aclose()

    rich_output.show_stats()
