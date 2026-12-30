"""Put the server's own files aside, so that it makes new ones when it starts."""

from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from .cups import FILE_NAME as CUPS
from .events import DEFAULT_LOOP, loop_path
from .files import SaveRefused, back_up
from .server_config import FILE_NAME as CONFIG


def files(save_dir: Path) -> list[Path]:
    """What a reset puts aside. Other event loops, roles and bans stay."""
    paths = (save_dir / CONFIG, loop_path(save_dir, DEFAULT_LOOP), save_dir / CUPS)
    return [path for path in paths if path.exists()]


def reset(save_dir: Path, is_running: Callable[[], bool]) -> list[Path]:
    """Move the files to the backups, all or none. Returns their paths there.

    Raises SaveRefused or OSError.
    """
    if is_running():
        raise SaveRefused("The server is running and would go on without its files.")
    moved: dict[Path, Path] = {}
    try:
        for path in files(save_dir):
            moved[path] = back_up(path, move=True)
    except OSError:
        for path, backup in moved.items():
            with suppress(OSError):
                backup.rename(path)
        raise
    return list(moved.values())
