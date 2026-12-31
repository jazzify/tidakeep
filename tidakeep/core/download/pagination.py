from collections.abc import AsyncIterator, Awaitable, Callable

from tidakeep.core.models.tidal.items import Page


async def paginate[T](
    fetch: Callable[[int], Awaitable[Page[T]]],
) -> AsyncIterator[Page[T]]:
    """
    Yield pages from `fetch(offset)` until `totalNumberOfItems` is reached.

    Fetching is lazy: the next page is requested only when the caller
    asks for it.
    """

    offset = 0

    while True:
        page = await fetch(offset)

        yield page

        offset += page.limit

        if page.limit <= 0 or offset >= page.totalNumberOfItems:
            return
