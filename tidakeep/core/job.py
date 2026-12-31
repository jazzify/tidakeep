from pathlib import Path

from pydantic import BaseModel


class Tags(BaseModel):
    title: str
    artists: list[str]
    album: str = ""
    album_artist: str = ""
    date: str = ""
    track_number: int = 1
    disc_number: int = 1
    isrc: str = ""
    copyright: str = ""
    bpm: int | None = None
    lyrics: str = ""
    comment: str = ""
    credits: dict[str, list[str]] = {}


class ItemJob(BaseModel):
    target_path: Path  # final destination path, without extension
    tags: Tags
    duration: int  # for the m3u
    m3u_title: str = ""  # "main artist - title" line of the m3u
    requested_quality: str
    media_id: int  # what fetch downloads
    media_type: str  # "track" or "video"
    existing_path: Path | None = None  # real file: skip fetch, use for m3u and retag
    cover_path: Path | None = None  # local image process embeds
    cover_url: str = ""


class Job(BaseModel):  # one album, playlist, mix or single item
    items: list[ItemJob]
    m3u: Path | None = None
    cover_target: Path | None = None
    cover_url: str = ""
