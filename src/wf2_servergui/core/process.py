import re
from pathlib import Path

from . import platform

EXECUTABLE = "wreckfest2.exe"


def server_arguments(server_dir: Path | None) -> list[str] | None:
    """The running server's command line, or None if it is not running.

    The game client has the same file name, so the folder name must match too. If the server's
    folder is not known, any process with that file name counts.
    """
    for arguments in platform.processes():
        *folders, name = re.split(r"[\\/]", arguments[0])
        if name.lower() != EXECUTABLE:
            continue
        # Without a folder it cannot be told apart from the game: assume it is the server.
        if not folders or not server_dir or folders[-1].lower() == server_dir.name.lower():
            return arguments
    return None


def server_mode(arguments: list[str]) -> str:
    """Return "local", "online", or "" when the command line does not tell."""
    if "--local-server" in arguments:
        return "local"
    return "online" if "--server" in arguments else ""
