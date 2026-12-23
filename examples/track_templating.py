import asyncio

from examples.fetch_api import api, tidakeep
from tidakeep.core.utils.template import format_template

# run from the repository root: python -m examples.track_templating

ALBUM_ID = 465173294

TEMPLATE = (
    "{album.artists}/{album.title}, {album.date:%Y}, {album.explicit}/"
    "{item.number:02d}. {item.artists} - {item.title} ({custom_field}) "
    "{item.explicit:full}"
)


async def main() -> None:
    try:
        album = await api.get_album(ALBUM_ID)
        album_items = await api.get_album_items(ALBUM_ID)

        for album_item in album_items.items:
            track = album_item.item

            print(
                format_template(
                    template=TEMPLATE,
                    item=track,
                    album=album,
                    with_asterisk_ext=False,
                    custom_field="custom_field",
                )
            )
    finally:
        await tidakeep.aclose()


if __name__ == "__main__":
    asyncio.run(main())
