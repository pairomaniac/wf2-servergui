"""Find the server, the game and the save folder through Steam."""

import os
import re
from pathlib import Path

from . import platform

SERVER_APP = "3519390"
GAME_APP = "1203190"
INSTALL_LINK = f"steam://install/{SERVER_APP}"
DOWNLOADS_LINK = "steam://open/downloads"
TESTED_BUILD = "27480574"  # Steam's id for the server that calls itself build 385103


def libraries() -> list[Path]:
    """Every Steam library, once each, although several paths can lead to one."""
    found: dict[str, Path] = {}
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
    """The app's folder, from Steam's own list of what is installed."""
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


def protons() -> dict[Path, str]:
    """The installed Proton versions, each with the name that Steam shows. Linux only."""
    found = {}
    for library in libraries():
        names = {}
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            text = _read(manifest)
            folder = re.search(r'"installdir"\s+"([^"]+)"', text)
            name = re.search(r'"name"\s+"([^"]+)"', text)
            if folder and name:
                names[folder[1]] = name[1]
        for script in (library / "steamapps/common").glob("*/proton"):
            found[script.parent] = names.get(script.parent.name, script.parent.name)
    for root in platform.steam_roots():
        for script in (root / "compatibilitytools.d").glob("*/proton"):
            text = _read(script.parent / "compatibilitytool.vdf")
            name = re.search(r'^\s*"display_name"\s+"([^"]+)"', text, re.MULTILINE)
            found[script.parent] = name[1] if name else script.parent.name
    unique: dict[str, tuple[Path, str]] = {}  # two of Steam's folders can be links to the same one
    for proton, label in found.items():
        unique.setdefault(os.path.realpath(proton), (proton, label))
    return dict(sorted(unique.values(), key=lambda entry: entry[1].lower()))


def _read(path: Path) -> str:
    try:
        return path.read_text("utf-8", "replace")
    except OSError:
        return ""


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


def make_save_dir(server_dir: Path) -> Path | None:
    """The folder that the server would make at its first start. Raises OSError.

    None if its place is not known. Proton and the server take one that is there already.
    """
    base = platform.local_appdata(server_dir, SERVER_APP)
    if base is None:
        return None
    folder = base / "Wreckfest 2"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
