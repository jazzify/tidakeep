import asyncio

from tidakeep.core.settings import get_app_path
from tidakeep.core.tidakeep import Tidakeep

# run from the repository root: python -m examples.fetch_api

# !! remember to be logged in, use `tidakeep auth login`
# (or `tidakeep auth login --android` for 24-bit Hi-Res quality)
# it will save auth token in /home_directory/.tidakeep/auth.json
#
# `Tidakeep` reads that file, caches requests in the same directory
# and refreshes the token on its own when it expires.
# `tidakeep.api` raises `AuthRequiredError` if you are not logged in.

# `get_app_path()` is `~/.tidakeep`, or the `TIDAKEEP_PATH` environment variable
tidakeep = Tidakeep.from_dir(get_app_path())

# every data from the api is a `pydantic` model
api = tidakeep.api


async def main() -> None:
    try:
        # make the API call
        session = await api.get_session()

        print(f"session id: {session.sessionId}")

        # see every available endpoint at `tidakeep.core.api`
    finally:
        await tidakeep.aclose()


if __name__ == "__main__":
    asyncio.run(main())
