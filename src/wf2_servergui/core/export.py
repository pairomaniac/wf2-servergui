"""Pack the server's settings, event loops, cups, roles, bans and presets into a zip, and back.

The zip holds the save folder as the server lays it out, without backups and logs. The
app's presets have their own folder, because the server does not read them.
"""

import zipfile
import zlib
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from . import cups, events, presets, privileges, server_config
from .files import SaveRefused, back_up, stays_inside, write_atomic

SAVE_FOLDER = "Wreckfest 2"  # the server's own name for it, also if the user has chosen another
PRESETS = "wf2-servergui/presets.json"
OTHERS = ("modlist.json", "modlist.mods", "telemetry/config.json")
MOST = 50_000_000  # bytes of one file, far more than the longest event loop has


@dataclass(frozen=True)
class Packed:
    """What is in a zip of the app."""

    files: dict[str, bytes]  # by their names in the save folder
    presets: bytes | None
    unreadable: list[str]  # event loops that are left out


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


def read(source: Path) -> Packed:
    """Only files that the export makes. Raises OSError, or ValueError if one cannot be read."""
    files, own = {}, None
    known = {server_config.FILE_NAME, cups.FILE_NAME, privileges.FILE_NAME, *OTHERS}
    try:
        with zipfile.ZipFile(source) as archive:
            for info in archive.infolist():
                folder, _, name = info.filename.partition("/")
                loop = name.endswith(".becl") and Path(name).name == name and stays_inside(name)
                ours = folder == SAVE_FOLDER and "\\" not in name and (name in known or loop)
                if not ours and info.filename != PRESETS:
                    continue
                if info.file_size > MOST:
                    raise ValueError(f"{info.filename} is too large.")
                if info.filename == PRESETS:
                    own = archive.read(info)
                else:
                    files[name] = archive.read(info)
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as error:
        raise ValueError(f"{source.name} cannot be read: {error}") from error
    unreadable = _unreadable(files)
    for name in unreadable:
        del files[name]
    if not files:
        raise ValueError(f"{source.name} has nothing that was made with Export.")
    return Packed(files, own, unreadable)


def _unreadable(files: dict[str, bytes]) -> list[str]:
    """The event loops that cannot be read. Raises ValueError for one of the other files."""
    found = []
    kinds = {
        server_config.FILE_NAME: server_config.ServerConfig,
        cups.FILE_NAME: cups.CupFile,
        privileges.FILE_NAME: privileges.PrivilegeFile,
    }
    with TemporaryDirectory() as folder:
        for name, raw in files.items():
            if name in OTHERS:
                continue
            path = Path(folder) / name
            path.write_bytes(raw)
            try:
                if name in kinds:
                    kinds[name](path.parent)
                else:
                    events.read_events(path)
            except (ValueError, KeyError, TypeError) as error:
                if name in kinds:
                    raise ValueError(f"{name} cannot be read: {error}") from error
                found.append(name)
    return found


def lacks_password(save_dir: Path, packed: Packed) -> bool:
    """Whether the server has a password and the zip was made without it."""
    raw = packed.files.get(server_config.FILE_NAME)
    if raw is None or not (save_dir / server_config.FILE_NAME).is_file():
        return False
    try:
        now = server_config.ServerConfig(save_dir).net.get("password")
    except (OSError, ValueError):
        return False
    return bool(now) and not _config(raw).net.get("password")


def _config(raw: bytes) -> server_config.ServerConfig:
    with TemporaryDirectory() as folder:
        (Path(folder) / server_config.FILE_NAME).write_bytes(raw)
        return server_config.ServerConfig(Path(folder))


def bring_back(save_dir: Path, packed: Packed, is_running: Callable[[], bool]) -> list[str]:
    """Replace the server's files, which become backups first. Returns the names of the new ones.

    A password that the zip lacks stays, or the server would be open. If one file cannot be
    written, all are as before. Raises SaveRefused, OSError or ValueError.
    """
    if is_running():
        raise SaveRefused("The server is running. Stop it first.")
    files = dict(packed.files)
    if lacks_password(save_dir, packed):
        config = _config(files[server_config.FILE_NAME])
        config.net["password"] = server_config.ServerConfig(save_dir).net["password"]
        files[server_config.FILE_NAME] = config.encoded()
    paths = {save_dir / name: raw for name, raw in files.items()}
    old = {path: path.read_bytes() if path.is_file() else None for path in paths}
    changed = {path: raw for path, raw in paths.items() if raw != old[path]}
    done: list[Path] = []
    try:
        for path, raw in changed.items():
            path.parent.mkdir(exist_ok=True)
            if old[path] is not None:
                back_up(path)
            done.append(path)
            write_atomic(path, raw)
        if packed.presets is not None:
            presets.add(packed.presets)
    except (OSError, ValueError):
        for path in done:
            with suppress(OSError):
                before = old[path]
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    write_atomic(path, before)
        raise
    return [path.name for path in changed]
