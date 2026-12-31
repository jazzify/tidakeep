import pytest
from pydantic import BaseModel, ValidationError

from tidakeep.core.models.tidal.responses import TrackStream, VideoStream

TRACK = {
    "trackId": 1,
    "audioMode": "STEREO",
    "audioQuality": "LOSSLESS",
    "manifestMimeType": "application/vnd.tidal.bts",
    "manifest": "x",
}
VIDEO = {
    "videoQuality": "HIGH",
    "manifestMimeType": "application/vnd.tidal.emu",
    "manifest": "x",
}


@pytest.mark.parametrize(
    ("model", "payload"), [(TrackStream, TRACK), (VideoStream, VIDEO)]
)
def test_only_full_streams_are_accepted(model: type[BaseModel], payload: dict):
    model.model_validate({**payload, "assetPresentation": "FULL"})

    with pytest.raises(ValidationError):
        model.model_validate({**payload, "assetPresentation": "PREVIEW"})
