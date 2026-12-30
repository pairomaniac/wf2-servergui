"""Linux: Steam's folders, Proton, processes and starting the server."""

import os
import shlex
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path, PureWindowsPath

STEAMCMD = "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz", "steamcmd.sh"
COMMAND = "wf2-servergui"  # also the window's id, which must be the name of the shortcut
SHORTCUT = """[Desktop Entry]
Type=Application
Version=1.0
Name={name}
Comment=Set up and run a Wreckfest 2 dedicated server
Exec="{command}"
TryExec={command}
Icon={icon}
Terminal=false
Categories=Game;
Keywords=wreckfest;wf2;server;
"""


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "wf2-servergui"


def cache_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "wf2-servergui"


def _data_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def _picture() -> Path:
    return _data_dir() / f"icons/hicolor/256x256/apps/{COMMAND}.png"


def shortcut() -> Path | None:
    """Where the app's shortcut in the application menu is, or would be.

    None if this copy should have none. pipx installs only the command.
    """
    command = Path(sys.argv[0]).absolute()
    if (
        not (Path(sys.prefix) / "pipx_metadata.json").is_file()
        or command.name != COMMAND
        or command.is_relative_to(sys.prefix)  # `pipx run` deletes it later
        or any(letter in f"{command}{_picture()}" for letter in '"`$\\%\n')  # special in the file
    ):
        return None
    return _data_dir() / f"applications/{COMMAND}.desktop"


def add_shortcut(name: str, icon: Path) -> None:
    """Raises OSError."""
    if not (path := shortcut()):
        return
    picture = _picture()
    for file in (picture, path):
        file.parent.mkdir(parents=True, exist_ok=True)
    ico = icon.read_bytes()
    picture.write_bytes(ico[ico.rfind(b"\x89PNG") :])  # the last and largest one in it
    command = Path(sys.argv[0]).absolute()
    path.write_text(SHORTCUT.format(name=name, command=command, icon=picture), "utf-8")


def remove_shortcut() -> None:
    """Raises OSError."""
    if path := shortcut():
        path.unlink(missing_ok=True)
        _picture().unlink(missing_ok=True)


def set_app_id() -> None:
    """Only Windows needs it."""


def steam_roots() -> list[Path]:
    home = Path.home()
    return [
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / "snap/steam/common/.local/share/Steam",
    ]


def compat_dir(server_dir: Path, app_id: str) -> Path | None:
    """Steam's folder for the server's Proton prefix. None outside a Steam library."""
    if server_dir.parent.name != "common":
        return None
    return server_dir.parent.parent / "compatdata" / app_id


def local_appdata(server_dir: Path, app_id: str) -> Path | None:
    """The AppData/Local folder in the server's Proton prefix. None outside a Steam library."""
    compat = compat_dir(server_dir, app_id)
    return compat / "pfx/drive_c/users/steamuser/AppData/Local" if compat else None


def processes(program: str = "", proc: str = "/proc") -> Iterator[tuple[int, list[str]]]:
    """The id and command line of the processes that name the program, or of all.

    Under Proton argv[0] is a Windows path. This runs every second, so it uses no Path.
    """
    wanted = program.lower().encode()
    for pid in os.listdir(proc):
        if not pid.isdigit():
            continue
        try:
            with open(f"{proc}/{pid}/cmdline", "rb", buffering=0) as file:
                command = file.readall()
        except OSError:  # the process ended, or is not ours to read
            continue
        if command and wanted in command.lower():
            yield int(pid), command.decode("utf-8", "replace").split("\0")


def process_arguments(pid: int) -> list[str]:
    """processes() has them already."""
    return []


def split_arguments(text: str) -> list[str]:
    return shlex.split(text)


def windows_path(path: Path) -> str:
    return "Z:" + str(path).replace("/", "\\")


def real_folder(program: str, server_dir: Path, app_id: str) -> Path | None:
    """The folder of a running Windows program. None if its drive is not known.

    Steam starts the server from S:, this app from Z:. The prefix has a link for each drive.
    """
    path = PureWindowsPath(program)
    if not path.drive:
        return Path(program).parent if program.startswith("/") else None
    compat = compat_dir(server_dir, app_id)
    if path.drive.upper() == "Z:":
        root = Path("/")
    elif compat:
        root = compat / "pfx/dosdevices" / path.drive.lower()
    else:
        return None
    return root.joinpath(*path.parts[1:-1])


def last_proton(server_dir: Path, app_id: str) -> Path | None:
    """The Proton that last used the server's prefix, whoever started it."""
    compat = compat_dir(server_dir, app_id)
    if compat is None:
        return None
    try:
        lines = (compat / "config_info").read_text("utf-8", "replace").splitlines()
    except OSError:
        return None
    # The second line is a folder inside that Proton.
    for folder in Path(lines[1]).parents if len(lines) > 1 else []:
        if (folder / "proton").is_file():
            return folder
    return None


def _proton_command(proton: Path, verb: str, server_dir: Path, app_id: str) -> tuple[list, dict]:
    """The command and environment that run a program in the server's prefix."""
    compat = compat_dir(server_dir, app_id)
    if compat is None:
        raise OSError("The server is not in a Steam library, so its Proton prefix is not known.")
    compat.mkdir(parents=True, exist_ok=True)
    steam = next((root for root in steam_roots() if root.is_dir()), Path())
    environment = {
        **os.environ,
        "STEAM_COMPAT_DATA_PATH": str(compat),
        "STEAM_COMPAT_CLIENT_INSTALL_PATH": str(steam),
    }
    return [str(proton / "proton"), verb], environment


def start(
    helper: Path,
    executable: Path,
    arguments: list[str],
    app_id: str,
    steam_app_id: str,
    proton_dir: str,
) -> subprocess.Popen:
    """Start the server in a session of its own, so that it outlives the GUI.

    The helper hides the console window that the server makes, and ends when the server does.
    """
    folder = executable.parent
    proton = Path(proton_dir) if proton_dir else last_proton(folder, app_id)
    if proton is None:
        raise OSError("Proton was not found. Start the server once in Steam, or choose the folder.")
    command, environment = _proton_command(proton, "run", folder, app_id)
    return subprocess.Popen(
        [*command, str(helper), "--start", windows_path(executable), *arguments],
        cwd=folder,
        env={**environment, "SteamAppId": steam_app_id},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run_helper(
    helper: Path, arguments: list[str], server_dir: Path, app_id: str
) -> tuple[int, str]:
    """Run a Windows program in the server's prefix, with the Proton that the server uses.

    Returns its exit code and what it printed.
    """
    proton = last_proton(server_dir, app_id)
    if proton is None:
        raise OSError("The server's Proton was not found.")
    command, environment = _proton_command(proton, "runinprefix", server_dir, app_id)
    result = subprocess.run(
        [*command, str(helper), *arguments],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=20,
    )
    return result.returncode, result.stdout.decode("utf-8", "replace")


def start_hidden(command: list[str], home: Path) -> subprocess.Popen:
    """Run a console program and read what it prints. It keeps its own files in `home`."""
    home.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        command,
        env={**os.environ, "HOME": str(home)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def end_hidden(process: subprocess.Popen) -> None:
    """End what start_hidden() started, with the programs that it started itself."""
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def kill(pid: int) -> None:
    os.kill(pid, signal.SIGKILL)
