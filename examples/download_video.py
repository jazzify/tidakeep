import asyncio
from pathlib import Path

from examples.fetch_api import tidakeep
from tidakeep.core.models.downloader import (
    DownloadOptions,
    ItemPipelineOptions,
    PlanOptions,
)
from tidakeep.core.utils.parse import parse_resource_string

# run from the repository root: python -m examples.download_video

# Old Town Road by Lil Nas X
VIDEO = parse_resource_string("video/113483426")
DOWNLOAD_PATH = Path.cwd() / "downloads"


async def main() -> None:
    try:
        await tidakeep.download(
            [VIDEO],
            download_options=DownloadOptions(
                threads_count=4,
                track_quality="lossless",
                video_quality="fhd",
                videos_filter="allow",
                skip_existing=True,
                download_path=DOWNLOAD_PATH,
                scan_path=DOWNLOAD_PATH,
            ),
            plan_options=PlanOptions(
                track_quality="lossless",
                video_quality="fhd",
                videos_filter="allow",
                singles_filter="none",
                download_path=DOWNLOAD_PATH,
            ),
            pipeline_options=ItemPipelineOptions(
                metadata_enable=True,
                metadata_lyrics=False,
                metadata_cover=False,
                write_lrc_file=False,
                update_mtime=False,
                rewrite_metadata=False,
            ),
        )
    finally:
        await tidakeep.aclose()


if __name__ == "__main__":
    asyncio.run(main())
