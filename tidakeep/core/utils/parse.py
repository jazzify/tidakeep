from base64 import b64decode
from typing import get_args
from urllib.parse import parse_qs, urlsplit

import aiohttp
from defusedxml.ElementTree import fromstring
from m3u8 import M3U8

from tidakeep.core.constants import DOLBY_CODECS
from tidakeep.core.models.tidal.manifests import TrackManifest, VideoManifest
from tidakeep.core.models.tidal.resources import TidalResource
from tidakeep.core.models.tidal.responses import TrackStream, VideoStream
from tidakeep.core.types import ResourceTypeLiteral


def parse_manifest_XML(xml_content: str):
    """
    Parses XML manifest file of the track.
    """

    NS = "{urn:mpeg:dash:schema:mpd:2011}"

    tree = fromstring(xml_content)

    representationElement = tree.find(
        f"{NS}Period/{NS}AdaptationSet/{NS}Representation"
    )
    if representationElement is None:
        raise ValueError("Representation element not found")

    codecs = representationElement.get("codecs", "")

    segmentElement = representationElement.find(f"{NS}SegmentTemplate")
    if segmentElement is None:
        raise ValueError("SegmentTemplate element not found")

    url_template = segmentElement.get("media")
    if url_template is None:
        raise ValueError("No `media` attribute in SegmentTemplate")

    timelineElements = segmentElement.findall(f"{NS}SegmentTimeline/{NS}S")
    if not timelineElements:
        raise ValueError("SegmentTimeline elements not found")

    total = 0
    for element in timelineElements:
        total += 1
        count = element.get("r")
        if count is not None:
            total += int(count)

    urls = [url_template.replace("$Number$", str(i)) for i in range(total + 1)]

    return urls, codecs


def parse_track_stream(track_stream: TrackStream) -> tuple[list[str], str]:
    """
    Parse URLs and file extension from `track_stream`

    | Quality Level   | Codec Type | Manifest MIME Type        | MIME Type  |
    | --------------- | ---------- | ------------------------- | ---------- |
    | LOW             | m4a        | application/vnd.tidal.bts | audio/mp4  |
    | HIGH            | m4a        | application/vnd.tidal.bts | audio/mp4  |
    | LOSSLESS        | flac       | application/vnd.tidal.bts | audio/flac |
    | HI_RES_LOSSLESS | flac       | application/dash+xml      | audio/flac |
    """

    decoded_manifest = b64decode(track_stream.manifest).decode()

    match track_stream.manifestMimeType:
        case "application/vnd.tidal.bts":
            track_manifest = TrackManifest.model_validate_json(decoded_manifest)
            urls, codecs = track_manifest.urls, track_manifest.codecs

        case "application/dash+xml":
            urls, codecs = parse_manifest_XML(decoded_manifest)

    if codecs == "flac":
        file_extension = ".flac"
        if track_stream.audioQuality == "HI_RES_LOSSLESS":
            file_extension = ".m4a"
    elif codecs.startswith("mp4") or codecs in DOLBY_CODECS:
        file_extension = ".m4a"
    else:
        raise ValueError(f"Unknown codecs `{codecs}` (trackId {track_stream.trackId}")

    return urls, file_extension


async def parse_video_stream(video_stream: VideoStream) -> list[str]:
    """Parse `video_stream` manifest and return video urls"""

    decoded_manifest = b64decode(video_stream.manifest).decode()
    manifest = VideoManifest.model_validate_json(decoded_manifest)
    async with aiohttp.ClientSession() as s:
        async with s.get(manifest.urls[0]) as resp:
            text = await resp.text()

        m3u8 = M3U8(text)
        uri = m3u8.playlists[-1].uri
        if not uri:
            raise ValueError("M3U8 Playlist does not have `uri`.")

        async with s.get(uri) as resp:
            text = await resp.text()
        video = M3U8(text)

    if not video.files:
        raise ValueError("M3U8 Playlist is empty.")

    return [url for url in video.files if url]


def parse_resource_string(string: str) -> TidalResource:
    """
    Extracts the resource type (e.g., "track", "album")
    and resource ID from a given input string.

    The input string can either be a full URL or a shorthand string
    in the format `resource_type/resource_id` (e.g., `track/12345678`).
    """

    segments = urlsplit(string).path.split("/")
    resource_types = get_args(ResourceTypeLiteral)

    for i, resource_type in enumerate(segments):
        if resource_type in resource_types:
            break
    else:
        raise ValueError(
            f"resource type in `{string}` does not match any expected schema"
        )

    resource_id = segments[i + 1] if i + 1 < len(segments) else ""
    if not resource_id:
        raise ValueError(f"No resource ID found in `{string}`")

    return TidalResource(type=resource_type, id=resource_id)  # type: ignore


def parse_auth_code(value: str) -> str:
    """Accept either the full authenticated URL or a bare authorization code."""
    value = value.strip()
    content = urlsplit(value)
    if content.query:
        params = parse_qs(content.query)
        return params["code"][0]
    return content.path
