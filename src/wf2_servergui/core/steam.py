"""Find the server, the game and the save folder through Steam."""

import os
import re
from pathlib import Path

from . import platform

SERVER_APP = "3519390"
GAME_APP = "1203190"
INSTALL_LINK = f"steam://install/{SERVER_APP}"
TESTED_BUILD = "27480574"  # Steam's id for the server that calls itself build 385103


def libraries() -> list[Path]:
    found = {}
    for root in platform.steam_roots():
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text("utf-8", "replace")
        except OSError:
            continue
        paths = [raw.replace("\\\\", "\\") for raw in re.findall(r'"path"\s+"([^"]+)"', text)]
        for path in [root, *map(Path, paths)]:
            if (path / "steamapps").is_dir():
                found.setdefault(os.path.realpath(path), path)
    return list(found.values())


def find_install(app_id: str) -> Path | None:
    for library in libraries():
        manifest = library / "steamapps" / f"appmanifest_{app_id}.acf"
        try:
            text = manifest.read_text("utf-8", "replace")
        except OSError:
            continue
        match = re.search(r'"installdir"\s+"([^"]+)"', text)
        if match:
            folder = library / "steamapps/common" / match.group(1)
            if folder.is_dir():
                return folder
    return None


def server_build(server_dir: Path) -> str:
    """Steam's id for the installed version. Empty if it is not known."""
    # Steam keeps the file two folders up, SteamCMD inside the server's folder.
    for folder in (server_dir / "steamapps", server_dir.parent.parent):
        try:
            text = (folder / f"appmanifest_{SERVER_APP}.acf").read_text("utf-8", "replace")
        except OSError:
            continue
        if match := re.search(r'"buildid"\s+"(\d+)"', text):
            return match.group(1)
    return ""


def is_steams(server_dir: Path) -> bool:
    """Whether this is the copy that Steam installed and updates."""
    installed = find_install(SERVER_APP)
    return installed is not None and installed.resolve() == server_dir.resolve()


def is_tested(build: str) -> bool:
    """A build that is not known counts as the tested one."""
    return build in ("", TESTED_BUILD)


def default_save_dir(server_dir: Path) -> Path | None:
    """The server's own save folder. None if it does not exist, e.g. before the first start."""
    base = platform.local_appdata(server_dir, SERVER_APP)
    if base:
        for name in ("Wreckfest 2", "WF2"):
            if (base / name).is_dir():
                return base / name
    return None
