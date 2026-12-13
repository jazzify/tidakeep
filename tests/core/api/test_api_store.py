import getpass
import logging
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tiddl.core.api.store import FileAuthStore, MemoryAuthStore
from tiddl.core.constants import FILE_WRITE_MODE
from tiddl.core.models.credentials import AuthData

AUTH = AuthData(
    token="token",
    refresh_token="refresh",
    expires_at=1,
    user_id="1",
    country_code="US",
)


def test_file_store_roundtrip(tmp_path: Path):
    store = FileAuthStore(tmp_path / "auth.json")
    store.save(AUTH)
    assert store.load() == AUTH


def test_file_store_missing_file_is_empty(tmp_path: Path):
    assert FileAuthStore(tmp_path / "auth.json").load() == AuthData()


def test_file_store_invalid_file_is_moved_aside(tmp_path: Path, caplog):
    file = tmp_path / "auth.json"
    content = '{"expires_at": "nope"}'
    file.write_text(content)

    with caplog.at_level(logging.WARNING):
        assert FileAuthStore(file).load() == AuthData()

    corrupt = tmp_path / "auth.json.corrupt"
    assert not file.exists()
    assert corrupt.read_text() == content
    assert "invalid" in caplog.text


def test_save_survives_permission_hardening_failure(tmp_path: Path, mocker, caplog):
    file = tmp_path / "auth.json"
    store = FileAuthStore(file)
    mocker.patch("tiddl.core.api.store.sys.platform", "win32")
    mocker.patch("subprocess.run", side_effect=OSError("icacls unavailable"))

    with caplog.at_level(logging.WARNING):
        store.save(AUTH)

    assert store.load() == AUTH
    assert "could not restrict permissions" in caplog.text


@pytest.mark.parametrize(
    "error", [OSError("icacls unavailable"), subprocess.CalledProcessError(1, "icacls")]
)
def test_windows_owner_only_failure_is_logged(tmp_path: Path, mocker, caplog, error):
    store = FileAuthStore(tmp_path / "auth.json")
    store.path.touch()
    mocker.patch("subprocess.run", side_effect=error)

    with caplog.at_level(logging.WARNING):
        store._set_windows_owner_only()

    assert "could not restrict permissions" in caplog.text


def test_windows_owner_only_grants_current_user(tmp_path: Path, mocker):
    store = FileAuthStore(tmp_path / "auth.json")
    store.path.touch()
    mocker.patch("tiddl.core.api.store.getpass.getuser", return_value="alice")
    run = mocker.patch("subprocess.run")

    store._set_windows_owner_only()

    assert run.call_args.args[0] == [
        "icacls",
        str(store.path),
        "/inheritance:r",
        "/grant:r",
        "alice:(R,W)",
    ]


def test_memory_store_copies():
    store = MemoryAuthStore()
    data = AuthData(token="a")
    store.save(data)
    data.token = "mutated"
    assert store.load().token == "a"


def test_file_store_restricts_access_to_owner(tmp_path: Path):
    file = tmp_path / "auth.json"
    file.touch()

    if sys.platform == "win32":
        # On Windows, files inherit ACLs from the temp folder.
        # Just ensuring it's not read-only is enough for the "before" state.
        os.chmod(file, 0o666)
    else:
        # On POSIX, explicitly set insecure permissions
        os.chmod(file, 0o644)

    FileAuthStore(file).save(AUTH)

    if sys.platform == "win32":
        _assert_windows_owner_only(file)
    else:
        assert stat.S_IMODE(file.stat().st_mode) == FILE_WRITE_MODE


def _assert_windows_owner_only(file: Path):
    """Helper to verify Windows ACLs restrict access to the owner."""
    # Using the built-in Windows 'icacls' command to inspect permissions
    result = subprocess.run(
        ["icacls", str(file)], capture_output=True, text=True, check=True
    )
    output = result.stdout.lower()
    # Verify the current user has Full/Read/Write access
    # (Adjust this string matching based on how you implement the ACLs in save())
    username = getpass.getuser().lower()
    assert username in output, f"Owner {username} not found in ACLs"
    # Verify "Everyone" and "Users" groups DO NOT have access
    assert "everyone:(f)" not in output and "everyone:(r)" not in output
    assert "builtin\\users:(f)" not in output and "builtin\\users:(r)" not in output
