from pydantic import BaseModel


class TrackManifest(BaseModel):
    codecs: str
    urls: list[str]


class VideoManifest(BaseModel):
    urls: list[str]
