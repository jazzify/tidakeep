from pathlib import Path

from tidakeep.core.job import ItemJob, Tags
from tidakeep.core.models.item_metadata import ItemMetadata
from tidakeep.core.models.tidal.items import Track, Video


def _track_tags(track: Track, metadata: ItemMetadata) -> Tags:
    return Tags(
        title=f"{track.title} ({track.version})" if track.version else track.title,
        artists=sorted(a.name.strip() for a in track.artists),
        album=track.album.title,
        album_artist=metadata.artist,
        date=metadata.date,
        track_number=track.trackNumber,
        disc_number=track.volumeNumber,
        isrc=track.isrc,
        copyright=track.copyright or "",
        bpm=track.bpm,
        comment=metadata.album_review,
        credits={
            entry.type: [c.name for c in entry.contributors]
            for entry in metadata.credits
        },
    )


def _video_tags(video: Video) -> Tags:
    return Tags(
        title=video.title,
        artists=[a.name.strip() for a in video.artists],
        album=(video.album.title or "") if video.album else "",
        album_artist=video.artist.name if video.artist else "",
        date=str(video.streamStartDate) if video.streamStartDate else "",
        track_number=video.trackNumber,
        disc_number=video.volumeNumber,
    )


def build_item_job(
    item: Track | Video,
    target_path: Path,
    requested_quality: str,
    metadata: ItemMetadata,
) -> ItemJob:
    is_track = isinstance(item, Track)
    main_artist = item.artist.name if item.artist else ""
    return ItemJob(
        target_path=target_path,
        tags=_track_tags(item, metadata) if is_track else _video_tags(item),
        duration=item.duration,
        m3u_title=f"{main_artist} - {item.title}",
        requested_quality=requested_quality,
        media_id=item.id,
        media_type="track" if is_track else "video",
    )
