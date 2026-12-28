"""Finds the running server among all processes."""

import re
from dataclasses import dataclass
from pathlib import Path

from . import platform

EXECUTABLE = "Wreckfest2.exe"


@dataclass
class Server:
    """A running server and how it was started."""

    pid: int
    arguments: list[str]

    @property
    def mode(self) -> str:
        """Return "local", "online", or "" when the command line does not tell."""
        if "--local-server" in self.arguments:
            return "local"
        return "online" if "--server" in self.arguments else ""


def find_server(server_dir: Path | None) -> Server | None:
    """The running server, or None.

    The game client has the same file name, so the folder name must match too. If the server's
    folder is not known, any process with that file name counts.
    """
    for pid, arguments in platform.processes():
        *folders, name = re.split(r"[\\/]", arguments[0])
        if name.lower() != EXECUTABLE.lower():
            continue
        # Without a folder it cannot be told apart from the game: assume it is the server.
        if not folders or not server_dir or folders[-1].lower() == server_dir.name.lower():
            return Server(pid, arguments)
    return None
