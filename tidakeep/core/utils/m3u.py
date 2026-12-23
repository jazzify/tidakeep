from logging import getLogger
from pathlib import Path

from tidakeep.core.models.settings import Config
from tidakeep.core.models.tidal.items import Track, Video
from tidakeep.core.types import ChoiceResourceM3U

log = getLogger(__name__)


def save_m3u(
    settings: Config.M3UConfig,
    download_path: Path,
    resource_type: ChoiceResourceM3U,
    filename: str,
    tracks_with_path: list[tuple[Path | None, Track | Video]],
) -> None:
    if not settings.save:
        return

    if resource_type not in settings.allowed:
        return

    tracks_with_existing_paths = [
        (path, track)
        for (path, track) in tracks_with_path
        if path and isinstance(track, Track)
    ]

    log.debug(f"{resource_type=}, {filename=}, {len(tracks_with_existing_paths)=}")

    save_tracks_to_m3u(
        tracks_with_path=tracks_with_existing_paths, path=download_path / filename
    )


def save_tracks_to_m3u(tracks_with_path: list[tuple[Path, Track]], path: Path):
    """
    tracks_with_path: [track_path, Track]
    path: m3u file location
    filename: name of the m3u file
    """

    file = path.with_suffix(".m3u")
    log.debug(f"{path=}, {file=}")

    if not tracks_with_path:
        log.warning(f"can't save '{file}', no tracks")
        return

    try:
        file.parent.mkdir(parents=True, exist_ok=True)

        with file.open("w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for track_path, track in tracks_with_path:
                f.write(
                    f"#EXTINF:{track.duration},{track.artist.name if track.artist else ''} - {track.title}\n{track_path}\n"
                )

            log.debug(f"saved m3u file as '{file}' with {len(tracks_with_path)} tracks")

    except Exception as e:
        log.error(f"can't save m3u file: {e}")
