import logging
import unicodedata
from datetime import datetime
from pathlib import Path

from mutagen.easymp4 import EasyMP4 as MutagenEasyMP4
from mutagen.flac import FLAC as MutagenFLAC
from mutagen.flac import Picture
from mutagen.mp4 import MP4 as MutagenMP4
from mutagen.mp4 import MP4Cover

from tidakeep.core.job import ItemJob, Tags

log = logging.getLogger("tidakeep")


def add_flac_metadata(track_path: Path, tags: Tags, cover_data: bytes | None) -> None:
    log.debug(f"{track_path=}")

    mutagen = MutagenFLAC(track_path)

    if cover_data:
        picture = Picture()
        picture.data = cover_data
        picture.mime = "image/jpeg"
        picture.type = 3  # front cover
        mutagen.add_picture(picture)

    if tags.date:
        date = datetime.fromisoformat(tags.date)
    else:
        date = None

    mutagen.update(
        {
            "TITLE": tags.title,
            "TRACKNUMBER": str(tags.track_number),
            "DISCNUMBER": str(tags.disc_number),
            "ALBUM": tags.album,
            "ALBUMARTIST": tags.album_artist,
            "ARTIST": tags.artists,
            "DATE": str(date) if date else "",
            "YEAR": (str(date.year) if date else ""),
            "COPYRIGHT": tags.copyright,
            "ISRC": tags.isrc,
            "COMMENT": tags.comment,
        }
    )

    if tags.bpm:
        mutagen["BPM"] = str(tags.bpm)
    if tags.lyrics:
        mutagen["LYRICS"] = tags.lyrics

    for role, names in tags.credits.items():
        if key := _credit_key(role):
            mutagen[key] = sorted(names, key=_surname)

    mutagen.save()


def add_m4a_metadata(track_path: Path, tags: Tags, cover_data: bytes | None) -> None:
    mutagen = MutagenMP4(track_path)

    if cover_data:
        mutagen["covr"] = [MP4Cover(cover_data, imageformat=MP4Cover.FORMAT_JPEG)]

    if tags.lyrics:
        mutagen["\xa9lyr"] = [tags.lyrics]

    mutagen.save()

    mutagen = MutagenEasyMP4(track_path)

    mutagen.update(
        {
            "title": tags.title,
            "tracknumber": str(tags.track_number),
            "discnumber": str(tags.disc_number),
            "album": tags.album,
            "albumartist": tags.album_artist,
            "artist": ["; ".join(tags.artists)],
            "date": tags.date,
            "copyright": tags.copyright,
            "comment": tags.comment,
        }
    )

    if tags.bpm:
        mutagen["bpm"] = str(tags.bpm)

    mutagen.save()


def _surname(name: str) -> str:
    """The last word of the name."""
    parts = name.split()
    return parts[-1].lower() if parts else ""


def _credit_key(role: str) -> str:
    """A role as a valid Vorbis comment key, empty when nothing is left."""
    return (
        # NFKD splits accented chars (É → E + combining accent),
        unicodedata.normalize("NFKD", role.upper())
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace("=", "")
        .strip()
    )


def add_track_metadata(
    path: Path, job: ItemJob, cover_data: bytes | None = None
) -> None:
    """Add FLAC or M4A metadata based on file extension."""

    ext = path.suffix.lower()

    if ext == ".flac":
        add_flac_metadata(path, job.tags, cover_data)
    elif ext == ".m4a":
        add_m4a_metadata(path, job.tags, cover_data)
    else:
        raise ValueError(f"Unsupported file extension: {ext}")
