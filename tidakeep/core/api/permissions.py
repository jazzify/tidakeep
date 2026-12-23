import getpass
import stat
import sys
from logging import getLogger
from pathlib import Path

from tidakeep.core.constants import DIR_WRITE_MODE, FILE_WRITE_MODE

log = getLogger(__name__)


def restrict_to_owner(path: Path) -> None:
    """Make `path` accessible only by the current user. Best effort."""
    if sys.platform == "win32":
        _set_windows_owner_only(path)
        return

    mode = DIR_WRITE_MODE if path.is_dir() else FILE_WRITE_MODE
    if stat.S_IMODE(path.stat().st_mode) != mode:
        path.chmod(mode)


def _set_windows_owner_only(path: Path) -> None:
    """Restrict `path` with icacls, logging failures instead of raising."""
    import subprocess  # nosec B404

    # Directories need inheritable permissions, otherwise files created
    # inside them can fall back to wider default ACLs.
    permissions = "(OI)(CI)F" if path.is_dir() else "(R,W)"

    username = getpass.getuser()
    try:
        subprocess.run(  # nosec B607, B603
            [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"{username}:{permissions}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError) as e:
        log.warning(f"could not restrict permissions of '{path}': {e}")
