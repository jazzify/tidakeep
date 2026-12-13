import getpass
import os
import stat
import sys
from logging import getLogger
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from tiddl.core.constants import FILE_WRITE_FLAGS, FILE_WRITE_MODE
from tiddl.core.models.credentials import AuthData

log = getLogger(__name__)


class AuthStore(Protocol):
    """Where `AuthData` is persisted. Implement it to keep tokens anywhere."""

    def load(self) -> AuthData: ...

    def save(self, auth_data: AuthData) -> None: ...


class FileAuthStore:
    """Stores `AuthData` as JSON in a file readable only by its owner."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AuthData:
        log.debug(f"loading from '{self.path}'")
        if not self.path.exists():
            return AuthData()
        try:
            return AuthData.model_validate_json(self.path.read_text(encoding="utf-8"))
        except ValidationError:
            corrupt_path = self.path.with_name(f"{self.path.name}.corrupt")
            log.warning(
                f"auth file '{self.path}' is invalid, moving it to '{corrupt_path}'"
            )
            try:
                self.path.replace(corrupt_path)
            except OSError as replace_error:
                log.warning(f"could not move invalid auth file: {replace_error}")
            return AuthData()

    def save(self, auth_data: AuthData) -> None:
        log.debug(f"saving to '{self.path}'")

        if not self.path.exists():
            file = os.open(self.path, FILE_WRITE_FLAGS, FILE_WRITE_MODE)
            os.close(file)

        self.path.write_text(auth_data.model_dump_json(), encoding="utf-8")

        # Lock down permissions based on OS
        if sys.platform == "win32":
            self._set_windows_owner_only()
        else:
            current_mode = stat.S_IMODE(self.path.stat().st_mode)
            if current_mode != FILE_WRITE_MODE:
                self.path.chmod(FILE_WRITE_MODE)

    def _set_windows_owner_only(self) -> None:
        """Restricts file access to the current user on Windows using icacls."""
        import subprocess  # nosec B404

        # Remove inherited permissions and grant full control only to the current user
        # Note: This requires the icacls command available in Windows
        username = getpass.getuser()
        try:
            subprocess.run(  # nosec B607, B603
                [
                    "icacls",
                    str(self.path),
                    "/inheritance:r",
                    "/grant:r",
                    f"{username}:(R,W)",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.CalledProcessError) as e:
            log.warning(f"could not restrict permissions of '{self.path}': {e}")


class MemoryAuthStore:
    """Keeps `AuthData` in memory. Useful for tests and short-lived scripts."""

    def __init__(self, auth_data: AuthData | None = None) -> None:
        self._data = auth_data or AuthData()

    def load(self) -> AuthData:
        return self._data.model_copy()

    def save(self, auth_data: AuthData) -> None:
        self._data = auth_data.model_copy()
