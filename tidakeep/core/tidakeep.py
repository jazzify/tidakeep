from collections.abc import Callable, Iterable
from pathlib import Path

from tidakeep.core.api import AuthService, FileAuthStore, TidalAPI, create_api
from tidakeep.core.clients.auth import AndroidAuth, Authenticator, DeviceAuth
from tidakeep.core.constants import (
    AUTH_FILENAME,
    AUTH_METHOD_ANDROID,
    AUTH_METHOD_DEVICE,
)
from tidakeep.core.download.downloader import Downloader
from tidakeep.core.download.pipeline import ItemPipeline
from tidakeep.core.download.planner import ResourcePlanner
from tidakeep.core.download.runner import DownloadRunner
from tidakeep.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tidakeep.core.models.plan import PlanError
from tidakeep.core.models.settings import Config
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.protocols import ErrorSink, FailureSink, Reporter
from tidakeep.core.types import AuthMethod

_AUTHENTICATORS: dict[AuthMethod, Callable[[], Authenticator]] = {
    AUTH_METHOD_DEVICE: DeviceAuth,
    AUTH_METHOD_ANDROID: AndroidAuth,
}


def _raise_plan_error(error: PlanError) -> None:
    raise error.exc


def _raise_failure(exc: Exception, context: str) -> None:
    raise exc


class Tidakeep:
    """
    The public entry point of tidakeep: authentication, the Tidal API and downloads.

    Frontends (the CLI, scripts, other apps) build one `Tidakeep` and never
    create clients, stores, planners or pipelines themselves.

        tidakeep = Tidakeep.from_dir(Path.home() / ".tidakeep")
        tidakeep.auth.require()                  # raises AuthRequiredError
        album = await tidakeep.api.get_album(123)  # the whole `TidalAPI`
        await tidakeep.download(resources, ...)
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
    ) -> "Tidakeep":
        """
        Use the `auth.json` written by `tidakeep auth login` in `app_dir`
        (e.g. `~/.tidakeep`), and keep the request cache and debug dumps there.
        """
        store = FileAuthStore(app_dir / AUTH_FILENAME)
        authenticator = _AUTHENTICATORS[store.load().auth_method]()

        return cls(
            AuthService(store, authenticator),
            cache_path=app_dir / "api_cache",
            config=config,
            omit_cache=omit_cache,
            debug_path=app_dir / "api_debug" if debug else None,
        )

    def use_auth_method(self, method: AuthMethod) -> AuthService:
        """
        Choose how to log in and return the matching `AuthService`.
        Call it before logging in, not to switch an active session.
        """
        if method != self.auth.method:
            self.auth = AuthService(self.auth.store, _AUTHENTICATORS[method]())

        return self.auth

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
