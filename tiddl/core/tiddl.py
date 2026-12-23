from collections.abc import Iterable
from pathlib import Path

from tiddl.core.api import AuthService, FileAuthStore, TidalAPI, create_api
from tiddl.core.constants import AUTH_FILENAME
from tiddl.core.download.downloader import Downloader
from tiddl.core.download.pipeline import ItemPipeline
from tiddl.core.download.planner import ResourcePlanner
from tiddl.core.download.runner import DownloadRunner
from tiddl.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tiddl.core.models.plan import PlanError
from tiddl.core.models.settings import Config
from tiddl.core.models.tidal.resources import TidalResource
from tiddl.core.protocols import ErrorSink, FailureSink, Reporter


def _raise_plan_error(error: PlanError) -> None:
    raise error.exc


def _raise_failure(exc: Exception, context: str) -> None:
    raise exc


class Tiddl:
    """
    The public entry point of tiddl: authentication, the Tidal API and downloads.

    Frontends (the CLI, scripts, other apps) build one `Tiddl` and never
    create clients, stores, planners or pipelines themselves.

        tiddl = Tiddl.from_dir(Path.home() / ".tiddl")
        tiddl.auth.require()                  # raises AuthRequiredError
        album = await tiddl.api.get_album(123)  # the whole `TidalAPI`
        await tiddl.download(resources, ...)
    """

    def __init__(
        self,
        auth: AuthService,
        cache_path: Path | str,
        config: Config | None = None,
        omit_cache: bool = False,
        debug_path: Path | None = None,
    ) -> None:
        self.auth = auth
        self.config = config or Config()
        self._cache_path = cache_path
        self._omit_cache = omit_cache
        self._debug_path = debug_path
        self._api: TidalAPI | None = None

    @classmethod
    def from_dir(
        cls,
        app_dir: Path,
        config: Config | None = None,
        omit_cache: bool = False,
        debug: bool = False,
    ) -> "Tiddl":
        """
        Use the `auth.json` written by `tiddl auth login` in `app_dir`
        (e.g. `~/.tiddl`), and keep the request cache and debug dumps there.
        """
        return cls(
            AuthService(FileAuthStore(app_dir / AUTH_FILENAME)),
            cache_path=app_dir / "api_cache",
            config=config,
            omit_cache=omit_cache,
            debug_path=app_dir / "api_debug" if debug else None,
        )

    @property
    def api(self) -> TidalAPI:
        """
        The Tidal API of the logged in user, created on first use.
        It refreshes and persists the token on its own when it expires.

        Raises `AuthRequiredError` when the user is not logged in.
        """
        if self._api is None:
            self._api = create_api(
                self.auth,
                cache_path=self._cache_path,
                omit_cache=self._omit_cache,
                debug_path=self._debug_path,
            )

        return self._api

    async def aclose(self) -> None:
        """Release the API client resources (session, cache) if created."""
        if self._api is not None:
            await self._api.client.aclose()

    async def download(
        self,
        resources: Iterable[TidalResource],
        download_options: DownloadOptions,
        plan_options: PlanOptions,
        pipeline_options: ItemPipelineOptions,
        reporter: Reporter | None = None,
        on_plan_error: ErrorSink | None = None,
        on_failure: FailureSink | None = None,
    ) -> None:
        """
        Plan and download `resources`.

        `reporter` receives progress. `on_plan_error` and `on_failure` receive
        errors that happen per resource; by default they are re-raised, so
        pass your own sinks to keep going after a failure.
        """
        api = self.api

        runner = DownloadRunner(
            planner=ResourcePlanner(
                api=api,  # Gather resource metadata
                config=self.config,
                options=plan_options,
                on_error=on_plan_error or _raise_plan_error,
            ),
            pipeline=ItemPipeline(
                api=api,  # Gather resource lyrics
                downloader=Downloader(
                    api=api,  # Gets resource stream
                    options=download_options,
                    reporter=reporter,
                ),
                options=pipeline_options,
                reporter=reporter,
            ),
            m3u_settings=self.config.m3u,
            download_path=plan_options.download_path,
            on_error=on_failure or _raise_failure,
        )

        await runner.run(resources)
