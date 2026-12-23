from rich.live import Live

from tidakeep.cli.console import console
from tidakeep.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.tidakeep import Tidakeep

from .output import ErrorReporter, RichOutput


async def download_resources(
    tidakeep: Tidakeep,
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
            await tidakeep.download(
                resources,
                download_options=download_options,
                plan_options=plan_options,
                pipeline_options=pipeline_options,
                reporter=rich_output,
                on_plan_error=error_reporter.plan_error,
                on_failure=error_reporter.failure,
            )
    finally:
        await tidakeep.aclose()

    rich_output.show_stats()
