import logging
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tidakeep.core.utils.permissions import restrict_to_owner


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_restrict_file_on_posix(tmp_path: Path):
    file = tmp_path / "auth.json"
    file.write_text("x")
    os.chmod(file, 0o644)
    restrict_to_owner(file)
    assert stat.S_IMODE(file.stat().st_mode) == 0o600


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_restrict_directory_on_posix(tmp_path: Path):
    directory = tmp_path / "debug"
    directory.mkdir()
    directory.chmod(0o755)
    restrict_to_owner(directory)
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700


def _use_windows(mocker):
    mocker.patch("tidakeep.core.utils.permissions.sys.platform", "win32")


def test_windows_file_acl_is_owner_only(tmp_path: Path, mocker):
    _use_windows(mocker)
    file = tmp_path / "auth.json"
    file.touch()
    mocker.patch(
        "tidakeep.core.utils.permissions.getpass.getuser", return_value="alice"
    )
    run = mocker.patch("subprocess.run")
    restrict_to_owner(file)
    assert run.call_args.args[0] == [
        "icacls",
        str(file),
        "/inheritance:r",
        "/grant:r",
        "alice:(R,W)",
    ]


def test_windows_directory_acl_is_inheritable(tmp_path: Path, mocker):
    _use_windows(mocker)
    directory = tmp_path / "debug"
    directory.mkdir()
    mocker.patch(
        "tidakeep.core.utils.permissions.getpass.getuser", return_value="alice"
    )
    run = mocker.patch("subprocess.run")
    restrict_to_owner(directory)
    assert run.call_args.args[0][-1] == "alice:(OI)(CI)F"


@pytest.mark.parametrize(
    "error", [OSError("no icacls"), subprocess.CalledProcessError(1, "icacls")]
)
def test_windows_acl_failure_is_logged(tmp_path: Path, mocker, caplog, error):
    _use_windows(mocker)
    file = tmp_path / "auth.json"
    file.touch()
    mocker.patch("subprocess.run", side_effect=error)
    with caplog.at_level(logging.WARNING):
        restrict_to_owner(file)
    assert "could not restrict permissions" in caplog.text
