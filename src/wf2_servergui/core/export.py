"""Pack the server's settings, event loops, cups, roles and bans into one zip file."""

import zipfile
from io import BytesIO
from pathlib import Path

from . import cups, privileges, server_config
from .files import write_atomic


def export(save_dir: Path, target: Path, password: bool) -> list[str]:
    """Returns the names of the packed files. Raises OSError or ValueError."""
    names = (server_config.FILE_NAME, cups.FILE_NAME, privileges.FILE_NAME)
    paths = [save_dir / name for name in names] + sorted(save_dir.glob("*.becl"))
    files = {path.name: path.read_bytes() for path in paths if path.is_file()}
    if not password:
        config = server_config.ServerConfig(save_dir)
        config.net["password"] = ""
        files[server_config.FILE_NAME] = config.encoded()
    packed = BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    write_atomic(target, packed.getvalue())
    return list(files)
