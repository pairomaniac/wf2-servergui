"""Pack the server's settings, event loops, cups, roles and bans and the presets into one zip.

The zip holds the save folder as the server lays it out, without backups and logs. The
app's presets have their own folder, because the server does not read them.
"""

import zipfile
from io import BytesIO
from pathlib import Path

from . import cups, presets, privileges, server_config
from .files import write_atomic

SAVE_FOLDER = "Wreckfest 2"  # the server's own name for it, also if the user has chosen another
PRESETS = "wf2-servergui/presets.json"
OTHERS = ("modlist.json", "modlist.mods", "telemetry/config.json")


def export(save_dir: Path, target: Path, password: bool) -> list[str]:
    """Returns the packed files. Raises OSError or ValueError."""
    names = (server_config.FILE_NAME, cups.FILE_NAME, privileges.FILE_NAME, *OTHERS)
    paths = [save_dir / name for name in names] + sorted(save_dir.glob("*.becl"))
    files = {
        f"{SAVE_FOLDER}/{path.relative_to(save_dir).as_posix()}": path.read_bytes()
        for path in paths
        if path.is_file()
    }
    if not password:
        config = server_config.ServerConfig(save_dir)
        config.net["password"] = ""
        files[f"{SAVE_FOLDER}/{server_config.FILE_NAME}"] = config.encoded()
    if presets.path().is_file():
        files[PRESETS] = presets.path().read_bytes()
    packed = BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    write_atomic(target, packed.getvalue())
    return list(files)
