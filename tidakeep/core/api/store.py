import os
from logging import getLogger
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from tidakeep.core.constants import FILE_WRITE_FLAGS, FILE_WRITE_MODE
from tidakeep.core.models.credentials import AuthData
from tidakeep.core.utils.permissions import restrict_to_owner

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
        restrict_to_owner(self.path)


class MemoryAuthStore:
    """Keeps `AuthData` in memory. Useful for tests and short-lived scripts."""

    def __init__(self, auth_data: AuthData | None = None) -> None:
        self._data = auth_data or AuthData()

    def load(self) -> AuthData:
        return self._data.model_copy()

    def save(self, auth_data: AuthData) -> None:
        self._data = auth_data.model_copy()
