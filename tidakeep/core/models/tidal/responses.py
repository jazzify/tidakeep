from typing import Literal

from pydantic import BaseModel

from tidakeep.core.types import StreamVideoQuality, TrackQuality


class Favorites(BaseModel):
    PLAYLIST: list[str]
    ALBUM: list[str]
    VIDEO: list[str]
    TRACK: list[str]
    ARTIST: list[str]


class SessionResponse(BaseModel):
    sessionId: str
    userId: int
    countryCode: str


class TrackStream(BaseModel):
    trackId: int
    # a preview must fail validation, not be saved as the full track
    assetPresentation: Literal["FULL"]
    audioMode: Literal["STEREO", "DOLBY_ATMOS"]
    audioQuality: TrackQuality
    manifestMimeType: Literal["application/dash+xml", "application/vnd.tidal.bts"]
    manifest: str
    bitDepth: int | None = None
    sampleRate: int | None = None


class VideoStream(BaseModel):
    assetPresentation: Literal["FULL"]
    videoQuality: StreamVideoQuality
    manifestMimeType: Literal["application/dash+xml", "application/vnd.tidal.emu"]
    manifest: str


# It seemed like the search API doesn't return `artist.type`, so this is used instead of resources.Artist for search results to avoid validation errors.
# FIXME: This can be discarded if we are okay with making the `type` field optional in resources.Artist, but I don't think it's my decision to make lol
class TrackLyrics(BaseModel):
    # timed (LRC) lines; null when Tidal only has the plain text
    subtitles: str | None = None
    lyrics: str | None = None


class AuthTokenResponse(BaseModel):
    """Token response used by the Android PKCE flow.
    Unlike the device-code response it does not contain the full user object,
    so user id/country code are fetched separately from the sessions endpoint.
    """

    access_token: str
    expires_in: int
    refresh_token: str | None = None


class AuthUser(BaseModel):
    countryCode: str


class AuthResponse(BaseModel):
    user: AuthUser
    access_token: str
    expires_in: int
    user_id: int


class AuthResponseWithRefresh(AuthResponse):
    refresh_token: str


class AuthDeviceResponse(BaseModel):
    deviceCode: str
    verificationUriComplete: str
    expiresIn: int
    interval: int
