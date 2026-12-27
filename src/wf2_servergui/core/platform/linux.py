import os
import shlex
from collections.abc import Iterator
from pathlib import Path


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "wf2-servergui"


def steam_roots() -> list[Path]:
    home = Path.home()
    return [
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / "snap/steam/common/.local/share/Steam",
    ]


def local_appdata(server_dir: Path, app_id: str) -> Path | None:
    """The AppData/Local folder in the server's Proton prefix. None outside a Steam library."""
    if server_dir.parent.name != "common":
        return None
    prefix = server_dir.parent.parent / "compatdata" / app_id / "pfx"
    return prefix / "drive_c/users/steamuser/AppData/Local"


def processes(proc: Path = Path("/proc")) -> Iterator[list[str]]:
    """The command line of every process. Under Proton argv[0] is a Windows path."""
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes()
        except OSError:  # the process ended, or is not ours to read
            continue
        if command:
            yield command.decode("utf-8", "replace").split("\0")


def split_arguments(text: str) -> list[str]:
    return shlex.split(text)
