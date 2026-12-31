from typing import Literal

from pydantic import BaseModel, field_validator

from tidakeep.core.types import ItemType

from .resources import (
    Album,
    Playlist,
    Track,
    Video,
)


class Page[T](BaseModel):
    """One page of a paginated Tidal listing."""

    limit: int
    offset: int
    totalNumberOfItems: int
    items: list[T]


class Contributor(BaseModel):
    name: str
    id: int | None = None


class CreditEntry(BaseModel):
    type: str
    contributors: list[Contributor]


class Entry(BaseModel):
    """One track or video of a listing; only the credits endpoint fills `credits`."""

    # `type` must stay before `item`: the validator reads it from `info.data`,
    # which only holds fields that were validated before `item`.
    type: ItemType
    item: Track | Video
    credits: list[CreditEntry] = []

    @field_validator("item", mode="before")
    @classmethod
    def parse_item_by_type(cls, v, info):
        if isinstance(v, dict):
            if info.data.get("type") == "video":
                return Video.model_validate(v)
            if info.data.get("type") == "track":
                return Track.model_validate(v)
        return v


class SearchArtist(BaseModel):  # search-specific, fewer required fields
    id: int
    name: str
    type: Literal["MAIN", "FEATURED"] | None = None
    url: str | None = None
    picture: str | None = None
    popularity: int | None = None


class SearchTopHit(BaseModel):
    value: SearchArtist | Track | Playlist | Album
    type: Literal["ARTISTS", "TRACKS", "PLAYLISTS", "ALBUMS"]


class Search(BaseModel):
    artists: Page[SearchArtist]
    albums: Page[Album]
    playlists: Page[Playlist]
    tracks: Page[Track]
    videos: Page[Video]
    topHit: SearchTopHit | None = None
