"""Put the server's own files aside, so that it makes new ones when it starts."""

from collections.abc import Callable
from pathlib import Path

from .cups import FILE_NAME as CUPS
from .events import DEFAULT_LOOP, loop_path
from .files import SaveRefused, backup_path
from .server_config import FILE_NAME as CONFIG


def files(save_dir: Path) -> list[Path]:
    """What a reset puts aside. Other event loops, roles and bans stay."""
    paths = (save_dir / CONFIG, loop_path(save_dir, DEFAULT_LOOP), save_dir / CUPS)
    return [path for path in paths if path.exists()]


def reset(save_dir: Path, is_running: Callable[[], bool]) -> list[Path]:
    """Rename the files to backups, whose paths are returned. Raises SaveRefused or OSError."""
    if is_running():
        raise SaveRefused("The server is running and would go on without its files.")
    return [path.rename(backup_path(path)) for path in files(save_dir)]
