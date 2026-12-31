from logging import getLogger
from pathlib import Path

from tidakeep.core.job import ItemJob

log = getLogger(__name__)


def write_lrc_file(job: ItemJob, file_path: Path) -> None:
    lyrics = job.tags.lyrics

    if not lyrics.strip():
        return

    try:
        with open(file_path.with_suffix(".lrc"), "w", encoding="utf-8") as f:
            f.write(lyrics)
    except FileExistsError as e:
        log.error(
            f"[DOWNLOAD_CALLBACK] Failed to write LRC file for track {job.tags.title} (ID: {job.media_id}): {e}"
        )
