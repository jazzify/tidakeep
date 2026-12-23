"""
The `Tidakeep` instance shared by all CLI commands.

The app callback calls `init_tidakeep()` once with the global options, commands
call `get_tidakeep()`. Commands never create clients, stores or pipelines.
"""

from tidakeep.cli.settings import APP_PATH, CONFIG
from tidakeep.core.exceptions import AuthRequiredError, CLIValidationException
from tidakeep.core.tidakeep import Tidakeep

_tidakeep: Tidakeep | None = None


def init_tidakeep(*, omit_cache: bool, debug: bool) -> Tidakeep:
    global _tidakeep
    _tidakeep = Tidakeep.from_dir(
        APP_PATH, config=CONFIG, omit_cache=omit_cache, debug=debug
    )
    return _tidakeep


def get_tidakeep() -> Tidakeep:
    if _tidakeep is None:
        raise RuntimeError("Tidakeep is not initialized, call init_tidakeep() first")
    return _tidakeep


def get_authenticated_tidakeep() -> Tidakeep:
    """`get_tidakeep()` for commands that talk to Tidal, with a CLI friendly error."""
    tidakeep = get_tidakeep()

    try:
        tidakeep.auth.require()
    except AuthRequiredError as e:
        raise CLIValidationException(
            key="CLI_VALIDATION_AUTH_DATA_EXCEPTION",
            message=f"{e.message}. Use `tidakeep auth login`",
        ) from e

    return tidakeep
