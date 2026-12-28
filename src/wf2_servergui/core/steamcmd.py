"""Install and update the server with Valve's SteamCMD: no Steam, no account. Windows only."""

import sys
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

from . import platform, steam
from .control import ControlError
from .process import EXECUTABLE, find_server

AVAILABLE = sys.platform == "win32"  # on Linux the server needs Steam's Proton
URL = "https://steamcdn-a.akamaihd.net/client/installer/steamcmd.zip"
FOLDER = "Wreckfest 2 Dedicated Server"
ATTEMPTS = 3  # one can go to updating SteamCMD itself, one to "Missing configuration"


def program(server_dir: Path) -> Path:
    """Where SteamCMD is for a server that it installed."""
    return server_dir.parent / "steamcmd/steamcmd.exe"


def install(server_dir: Path) -> Path:
    """Download the server or its update. Takes minutes. Returns the folder."""
    steamcmd = program(server_dir)
    if not str(steamcmd).isascii():
        raise ControlError("SteamCMD needs a folder whose path has no letters such as ä or é.")
    libraries = [(library / "steamapps").resolve() for library in steam.libraries()]
    if any(library in server_dir.resolve().parents for library in libraries):
        raise ControlError("That folder belongs to Steam. Choose one outside its steamapps folder.")
    command = [
        str(steamcmd),
        *("+@ShutdownOnFailedCommand", "1"),
        *("+force_install_dir", str(server_dir)),
        *("+login", "anonymous"),
        *("+app_info_update", "1"),
        *("+app_update", steam.SERVER_APP, "validate"),
        "+quit",
    ]
    try:
        if server_dir.exists() and find_server(server_dir):
            raise ControlError("Stop the server first.")
        if not steamcmd.is_file():
            with urlopen(URL, timeout=30) as answer:
                archive = zipfile.ZipFile(BytesIO(answer.read()))
            archive.extract(steamcmd.name, steamcmd.parent)
        for _ in range(ATTEMPTS):
            if platform.run_in_window(command) == 0 and (server_dir / EXECUTABLE).is_file():
                return server_dir
    except (OSError, KeyError, zipfile.BadZipFile) as error:
        raise ControlError(f"SteamCMD could not be used: {error}") from error
    raise ControlError(
        f"SteamCMD did not finish. Its log is in {steamcmd.parent / 'logs'}. Trying again goes on "
        "from where it stopped."
    )
