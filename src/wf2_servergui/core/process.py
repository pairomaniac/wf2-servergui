import re
from pathlib import Path

from . import platform

EXECUTABLE = "wreckfest2.exe"


def server_running(server_dir: Path) -> bool:
    """The game client has the same file name, so the folder name must match too."""
    for path in platform.process_paths():
        *folders, name = re.split(r"[\\/]", path)
        if name.lower() != EXECUTABLE:
            continue
        # Without a folder it cannot be told apart from the game: assume it is the server.
        if not folders or folders[-1].lower() == server_dir.name.lower():
            return True
    return False
