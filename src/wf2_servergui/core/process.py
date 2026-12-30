"""Finds the running server among all processes."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import platform, steam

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

    The game client has the same file name, and there can be several servers, so the folder must
    be the same too. If the server's folder is not known, any process with that file name counts.
    """
    for pid, arguments in platform.processes(EXECUTABLE):
        *folders, name = re.split(r"[\\/]", arguments[0])
        if name.lower() != EXECUTABLE.lower():
            continue
        # Without a folder it cannot be told apart from the game: assume it is the server.
        if not folders or not server_dir or _is_in(arguments[0], folders[-1], server_dir):
            return Server(pid, [*arguments, *platform.process_arguments(pid)])
    return None


def _is_in(program: str, folder_name: str, server_dir: Path) -> bool:
    """Whether the program is in the server's folder. If that cannot be told, the name decides."""
    folder = platform.real_folder(program, server_dir, steam.SERVER_APP)
    try:
        if folder:
            return os.path.samefile(folder, server_dir)
    except OSError:  # one of them cannot be looked at
        pass
    return folder_name.lower() == server_dir.name.lower()
