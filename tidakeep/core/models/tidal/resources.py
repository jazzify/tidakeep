from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from tidakeep.core.types import MediaMetadataTags, ResourceTypeLiteral, TrackQuality


class TidalResource(BaseModel):
    type: ResourceTypeLiteral
    id: str

    @property
    def url(self) -> str:
        return f"https://listen.tidal.com/{self.type}/{self.id}"

    def __str__(self) -> str:
        return f"{self.type}/{self.id}"


class TrackArtist(BaseModel):
    name: str
    type: str


class TrackAlbum(BaseModel):
    id: int
    title: str
    cover: str | None = None
    vibrantColor: str | None = None


class TrackMediaMetadata(BaseModel):
    tags: list[MediaMetadataTags]


class Track(BaseModel):
    id: int
    title: str
    duration: int
    allowStreaming: bool
    trackNumber: int
    volumeNumber: int
    isrc: str
    explicit: bool
    audioQuality: TrackQuality
    audioModes: list[str]
    mediaMetadata: TrackMediaMetadata
    artists: list[TrackArtist]
    album: TrackAlbum
    version: str | None = None
    copyright: str | None = None
    bpm: int | None = None
    artist: TrackArtist | None = None


class VideoArtist(BaseModel):
    name: str
    type: str


class VideoAlbum(BaseModel):
    id: int | None = None
    title: str | None = None
    cover: str | None = None


class Video(BaseModel):
    id: int
    title: str
    duration: int
    volumeNumber: int
    trackNumber: int
    allowStreaming: bool
    explicit: bool
    artists: list[VideoArtist]
    streamStartDate: datetime | None = None
    imageId: str | None = None
    vibrantColor: str | None = None
    artist: VideoArtist | None = None
    album: VideoAlbum | None = None


class AlbumArtist(BaseModel):
    name: str
    type: Literal["MAIN", "FEATURED"]


class AlbumMediaMetadata(BaseModel):
    tags: list[MediaMetadataTags]


class Album(BaseModel):
    id: int
    title: str
    type: Literal["ALBUM", "SINGLE", "EP"]
    explicit: bool
    audioModes: list[str]
    mediaMetadata: AlbumMediaMetadata
    artists: list[AlbumArtist]
    releaseDate: datetime | None = None
    cover: str | None = None
    # artist is none in search query
    artist: AlbumArtist | None = None


class Playlist(BaseModel):
    uuid: str
    title: str
    lastUpdated: str
    created: str
    squareImage: str | None = None


class Artist(BaseModel):
    id: int
    name: str
    type: Literal["MAIN", "FEATURED"]
