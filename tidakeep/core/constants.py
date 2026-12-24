import os
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from tidakeep.core.types import (
    ChoiceQualityTrack,
    ChoiceQualityVideo,
    DownloadStatus,
    StreamVideoQuality,
    TrackQuality,
)

### CLI
ENV_APP_PATH = "TIDAKEEP_PATH"
APP_DIR_NAME = ".tidakeep"
# Config
CONFIG_FILENAME = "config.toml"
AUTH_FILENAME = "auth.json"
DEFAULT_DOWNLOAD_PATH = Path.home() / "Music" / "tidakeep"
# App
# `pyproject.toml` is the single source of truth; the installed package
# metadata is its runtime copy. A source checkout without installation
# falls back to an obvious placeholder.
try:
    VERSION = f"v{version('tidakeep')}"
except PackageNotFoundError:
    VERSION = "v0.0.0"
# Downloader
CHUNK_SIZE = 1024**2
QUALITY_COLOR_TRACK: dict[TrackQuality, str] = {
    "LOW": "[text]96 kbps",
    "HIGH": "[text]320 kbps",
    "LOSSLESS": "[info]",
    "HI_RES_LOSSLESS": "[warning]",
}
QUALITY_COLOR_VIDEO: dict[StreamVideoQuality, str] = {
    "LOW": "[text]360p",
    "MEDIUM": "[info]720p",
    "HIGH": "[warning]1080p",
}
RESULT_MESSAGE: dict[DownloadStatus, str] = {
    DownloadStatus.DOWNLOADED: "[success]Downloaded",
    DownloadStatus.OVERWRITTEN: "[warning]Overwrited",
}

### Core
TRACK_QUALITY_LADDER: tuple[TrackQuality, ...] = (
    "HI_RES_LOSSLESS",
    "LOSSLESS",
    "HIGH",
    "LOW",
)
QUALITIES_TRACK: dict[ChoiceQualityTrack, TrackQuality] = {
    "low": "LOW",
    "high": "HIGH",
    "lossless": "LOSSLESS",
    "max": "HI_RES_LOSSLESS",
}
QUALITIES_VIDEO: dict[ChoiceQualityVideo, StreamVideoQuality] = {
    "sd": "LOW",
    "hd": "MEDIUM",
    "fhd": "HIGH",
}
# API
API_URL = "https://api.tidal.com/v1"
MAX_RETRIES = 5
RETRY_DELAY = 2
# Client
ENV_AUTH = "TIDAKEEP_AUTH"
AUTH_URL = "https://auth.tidal.com/v1/oauth2"
ANDROID_CLIENT_ID = "6BDSRdpK9hqEBTgU"
ANDROID_REDIRECT_URI = "https://tidal.com/android/login/auth"
ANDROID_LOGIN_URL = "https://login.tidal.com/authorize"
BASE64_DEVICE_AUTH = "NE4zbjZRMXg5NUxMNUs3cDtvS09YZkpXMzcxY1g2eGFaMFB5aGdHTkJkTkxsQlpkNEFLS1lvdWdNamlrPQ=="
AUTH_METHOD_DEVICE = "device"
AUTH_METHOD_ANDROID = "android"
# Parse
DOLBY_CODECS = ["eac3", "ac4"]
# Auth
FILE_WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
FILE_WRITE_MODE = 0o600  # Owner: read & write; Group & Others: no access
DIR_WRITE_MODE = 0o700  # Owner: read, write & execute; Group & Others: no access
