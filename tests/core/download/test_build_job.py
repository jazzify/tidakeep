from pathlib import Path

from tidakeep.core.download.build_job import build_item_job
from tidakeep.core.models.item_metadata import ItemMetadata
from tidakeep.core.models.tidal.items import Contributor, CreditEntry, Track
from tidakeep.core.models.tidal.resources import TrackArtist


def test_track_job_holds_what_process_needs(track: Track):
    track = track.model_copy(
        update={
            "duration": 200,
            "version": "Remix",
            "artists": [
                TrackArtist(name="Zed ", type="MAIN"),
                TrackArtist(name="Amy", type="FEATURED"),
            ],
        }
    )
    credits = [CreditEntry(type="Producer", contributors=[Contributor(name="Bo Li")])]

    job = build_item_job(track, Path("out/a"), "MAX", ItemMetadata(credits=credits))

    assert job.tags.title == "Congratulations (Remix)"
    assert job.tags.artists == ["Amy", "Zed"]
    assert job.tags.credits == {"Producer": ["Bo Li"]}
    assert (job.media_type, job.media_id, job.duration) == ("track", track.id, 200)
    assert job.target_path == Path("out/a")
