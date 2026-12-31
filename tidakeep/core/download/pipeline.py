import asyncio
import os
from logging import getLogger
from pathlib import Path

from tidakeep.core.api.api import TidalAPI
from tidakeep.core.exceptions import ApiError
from tidakeep.core.job import ItemJob
from tidakeep.core.metadata.track import add_track_metadata
from tidakeep.core.metadata.video import add_video_metadata
from tidakeep.core.models.cover import Cover
from tidakeep.core.models.downloader import ItemPipelineOptions
from tidakeep.core.models.item_metadata import ItemMetadata
from tidakeep.core.models.tidal.items import Track, Video
from tidakeep.core.protocols import Reporter

from .build_job import build_item_job
from .downloader import Downloader
from .lrc import write_lrc_file
from .reporter import NullReporter

log = getLogger(__name__)


class ItemPipeline:
    """Download one item, then tag it."""

    def __init__(
        self,
        api: TidalAPI,
        downloader: Downloader,
        options: ItemPipelineOptions,
        reporter: Reporter | None = None,
    ) -> None:
        self.api = api
        self.downloader = downloader
        self.options = options
        self.reporter: Reporter = reporter or NullReporter()

    async def run(
        self,
        item: Track | Video,
        file_path: str | Path,
        track_metadata: ItemMetadata | None = None,
    ) -> tuple[Path | None, ItemJob]:
        log.debug(f"{item.id=}, {file_path=}")
        self.reporter.on_queued()
        result = await self.downloader.download(item=item, file_path=Path(file_path))
        download_path = result.path
        log.debug(f"{download_path=}, {result.downloaded=}")
        job = self._job(item, Path(file_path), track_metadata or ItemMetadata())
        if (
            self.options.metadata_enable
            and download_path
            # rewrite metadata when track was skipped due to already existing
            and (self.options.rewrite_metadata or result.downloaded)
        ):
            if track_metadata is None:
                track_metadata = ItemMetadata()
            lyrics = await self._lyrics(item)
            if isinstance(item, Track):
                if (
                    not track_metadata.cover
                    and item.album.cover
                    and self.options.metadata_cover
                ):
                    track_metadata.cover = Cover(item.album.cover)
                if track_metadata.cover and track_metadata.cover.data is None:
                    await track_metadata.cover.fetch_data()
            job.tags.lyrics = lyrics
            cover = track_metadata.cover
            await asyncio.to_thread(
                self._tag, job, download_path, cover.data if cover else None
            )
        if download_path and self.options.update_mtime:
            os.utime(download_path, None)
        return download_path, job

    async def _lyrics(self, item: Track | Video) -> str:
        if not isinstance(item, Track):
            return ""
        if not (self.options.metadata_lyrics or self.options.write_lrc_file):
            return ""
        try:
            response = await self.api.get_track_lyrics(item.id)
            return response.subtitles or response.lyrics or ""
        except ApiError as e:
            log.error(e)
            return ""

    def _job(
        self, item: Track | Video, file_path: Path, metadata: ItemMetadata
    ) -> ItemJob:
        options = self.downloader.options
        quality = (
            options.track_quality if isinstance(item, Track) else options.video_quality
        )
        return build_item_job(
            item=item,
            target_path=options.download_path / file_path,
            requested_quality=quality.lower(),
            metadata=metadata,
        )

    def _tag(self, job: ItemJob, path: Path, cover_data: bytes | None) -> None:
        if job.media_type == "video":
            add_video_metadata(path, job)
            return
        if self.options.write_lrc_file:
            write_lrc_file(job, path)
        if not self.options.metadata_lyrics:
            # they were only fetched for the lrc file
            job.tags.lyrics = ""
        add_track_metadata(path, job, cover_data)
