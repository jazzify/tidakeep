from pathlib import Path

from mutagen.easymp4 import EasyMP4 as MutagenEasyMP4

from tidakeep.core.job import ItemJob


def add_video_metadata(path: Path, job: ItemJob):
    tags = job.tags
    mutagen = MutagenEasyMP4(path)

    mutagen.update({"title": tags.title, "artist": "; ".join(tags.artists)})

    if tags.album_artist:
        mutagen["albumartist"] = tags.album_artist

    if tags.album:
        mutagen["album"] = tags.album

    if tags.date:
        mutagen["date"] = tags.date

    if tags.track_number:
        mutagen["tracknumber"] = str(tags.track_number)

    if tags.disc_number:
        mutagen["discnumber"] = str(tags.disc_number)

    mutagen.save(path)
