from dataclasses import dataclass, field

from tidakeep.core.models.cover import Cover
from tidakeep.core.models.tidal.items import AlbumItemsCredits


@dataclass
class ItemMetadata:
    date: str = ""
    artist: str = ""
    credits: list[AlbumItemsCredits.ItemWithCredits.CreditsEntry] = field(
        default_factory=list
    )
    cover: Cover | None = None
    album_review: str = ""
