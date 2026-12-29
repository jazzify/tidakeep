import asyncio
import os
from logging import getLogger
from pathlib import Path

from tidakeep.core.api.api import TidalAPI
from tidakeep.core.exceptions import ApiError
from tidakeep.core.metadata.track import add_track_metadata
from tidakeep.core.metadata.video import add_video_metadata
from tidakeep.core.models.cover import Cover
from tidakeep.core.models.downloader import ItemPipelineOptions
from tidakeep.core.models.item_metadata import ItemMetadata
from tidakeep.core.models.tidal.items import Track, Video
from tidakeep.core.protocols import Reporter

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
    ) -> tuple[Path | None, Track | Video]:
        log.debug(f"{item.id=}, {file_path=}")
        self.reporter.on_queued()
        result = await self.downloader.download(item=item, file_path=Path(file_path))
        download_path = result.path
        log.debug(f"{download_path=}, {result.downloaded=}")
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
            await asyncio.to_thread(
                self._tag, item, download_path, track_metadata, lyrics
            )
        if download_path and self.options.update_mtime:
            os.utime(download_path, None)
        return download_path, item

    async def _lyrics(self, item: Track | Video) -> str:
        if not isinstance(item, Track):
            return ""
        if not (self.options.metadata_lyrics or self.options.write_lrc_file):
            return ""
        try:
            return (await self.api.get_track_lyrics(item.id)).subtitles
        except ApiError as e:
            log.error(e)
            return ""

    def _tag(
        self, item: Track | Video, path: Path, metadata: ItemMetadata, lyrics: str
    ) -> None:
        if isinstance(item, Track):
            self._tag_track(item, path, metadata, lyrics)
        else:
            add_video_metadata(path=path, video=item)

    def _tag_track(
        self, item: Track, path: Path, metadata: ItemMetadata, lyrics: str
    ) -> None:
        if self.options.write_lrc_file:
            write_lrc_file(track=item, lyrics=lyrics, file_path=path)
        add_track_metadata(
            path=path,
            track=item,
            lyrics=lyrics if self.options.metadata_lyrics else "",
            album_artist=metadata.artist,
            cover_data=metadata.cover.data if metadata.cover else None,
            date=metadata.date,
            credits_contributors=metadata.credits,
            comment=metadata.album_review,
        )
