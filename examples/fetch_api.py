import asyncio

from tiddl.core.settings import get_app_path
from tiddl.core.tiddl import Tiddl

# run from the repository root: python -m examples.fetch_api

# !! remember to be logged in, use `tiddl auth login`
# it will save auth token in /home_directory/.tiddl/auth.json
#
# `Tiddl` reads that file, caches requests in the same directory
# and refreshes the token on its own when it expires.
# `tiddl.api` raises `AuthRequiredError` if you are not logged in.

# `get_app_path()` is `~/.tiddl`, or the `TIDDL_PATH` environment variable
tiddl = Tiddl.from_dir(get_app_path())

# every data from the api is a `pydantic` model
api = tiddl.api


async def main() -> None:
    try:
        # make the API call
        session = await api.get_session()

        print(f"session id: {session.sessionId}")

        # see every available endpoint at `tiddl.core.api`
    finally:
        await tiddl.aclose()


if __name__ == "__main__":
    asyncio.run(main())
