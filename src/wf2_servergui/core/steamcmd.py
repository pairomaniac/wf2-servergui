"""Valve's SteamCMD: the newest build of the server, and on Windows also the server itself.

It needs no Steam and no account.
"""

import re
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from threading import Lock, Timer
from urllib.request import urlopen

from . import platform, steam
from .control import ControlError
from .process import EXECUTABLE, find_server

AVAILABLE = sys.platform == "win32"  # to install with: on Linux the server needs Steam's Proton
FOLDER = "Wreckfest 2 Dedicated Server"
ATTEMPTS = 3  # one can go to updating SteamCMD itself, one to "Missing configuration"
CHECK_SECONDS = 120  # the first run also updates SteamCMD itself
one_at_a_time = Lock()


class Cancelled(ControlError):
    """The user ended the download."""

    def __init__(self) -> None:
        super().__init__("Cancelled. What was downloaded so far is kept.")


class Download:
    """A download that another thread can end."""

    def __init__(self) -> None:
        self.cancelled = False
        self._process: subprocess.Popen | None = None
        self._lock = Lock()

    def cancel(self) -> None:
        with self._lock:
            self.cancelled = True
            if self._process:
                platform.end_hidden(self._process)

    def follow(self, process: subprocess.Popen | None) -> None:
        """The program that downloads now, or None when it has ended."""
        with self._lock:
            self._process = process
            if process and self.cancelled:  # meanwhile
                platform.end_hidden(process)

    def check(self) -> None:
        """Raises Cancelled."""
        if self.cancelled:
            raise Cancelled


def program(server_dir: Path) -> Path:
    """Where SteamCMD is for a server that it installed."""
    return server_dir.parent / "steamcmd/steamcmd.exe"


def checker(server_dir: Path | None) -> Path:
    """The SteamCMD to ask for the newest build with. It may not be there yet."""
    if AVAILABLE and server_dir and program(server_dir).is_file():
        return program(server_dir)
    return platform.cache_dir() / "steamcmd" / platform.STEAMCMD[1]


def newest_build(steamcmd: Path) -> str:
    """Steam's id for the newest public version of the server. Raises ControlError."""
    query = ("+app_info_update", "1", "+app_info_print", steam.SERVER_APP)
    command = [str(steamcmd), "+login", "anonymous", *query, "+quit"]
    with one_at_a_time:
        prepare(steamcmd)
        for _ in range(ATTEMPTS):
            _, output = run(command, limit=CHECK_SECONDS)
            if found := public_build(output):
                return found
    raise ControlError(f"Steam did not say what the newest build is. {see_log(steamcmd)}")


def public_build(output: str) -> str:
    """From the answer to app_info_print. Empty if it is not there."""
    match = re.search(r'"branches"\s*\{\s*"public"\s*\{[^{}]*?"buildid"\s+"(\d+)"', output)
    return match[1] if match else ""


def is_newer(newest: str, installed: str) -> bool:
    return newest.isdigit() and installed.isdigit() and int(newest) > int(installed)


def install(
    server_dir: Path,
    progress: Callable[[str], None] = lambda _: None,
    download: Download | None = None,
) -> Path:
    """Download the server or its update. Takes minutes. Returns the folder.

    `progress` gets the percentage as text, if SteamCMD says it. `download` can end it.
    Raises ControlError.
    """
    download = download or Download()
    steamcmd = program(server_dir)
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
    with one_at_a_time:
        try:
            running = server_dir.exists() and find_server(server_dir)
        except OSError as error:
            raise ControlError(str(error)) from error
        if running:
            raise ControlError("Stop the server first.")
        download.check()
        prepare(steamcmd)
        for _ in range(ATTEMPTS):
            download.check()
            code, _output = run(command, progress, download=download)
            if code == 0 and (server_dir / EXECUTABLE).is_file():
                return server_dir
        download.check()
    raise ControlError(
        f"SteamCMD did not finish. {see_log(steamcmd)} Try again."
    )


def see_log(steamcmd: Path) -> str:
    return f"Its log is in {steamcmd.parent / 'logs'}."


def prepare(steamcmd: Path) -> None:
    """Download SteamCMD if it is not there. Raises ControlError."""
    if not str(steamcmd).isascii():
        raise ControlError("SteamCMD needs a folder whose path has no letters such as ä or é.")
    if steamcmd.is_file():
        return
    url, _ = platform.STEAMCMD
    try:
        with urlopen(url, timeout=30) as answer:
            data = BytesIO(answer.read())
        steamcmd.parent.mkdir(parents=True, exist_ok=True)
        if url.endswith(".zip"):
            zipfile.ZipFile(data).extract(steamcmd.name, steamcmd.parent)
        else:
            with tarfile.open(fileobj=data) as archive:
                # The program last: if it is there, the rest is too.
                files = sorted(archive, key=lambda file: Path(file.name).name == steamcmd.name)
                archive.extractall(steamcmd.parent, files, filter="data")
    except (OSError, KeyError, zipfile.BadZipFile, tarfile.TarError) as error:
        steamcmd.unlink(missing_ok=True)  # half of it would count as there
        raise ControlError(f"SteamCMD could not be downloaded: {error}") from error


def run(
    command: list[str],
    progress: Callable[[str], None] = lambda _: None,
    limit: int = 0,
    download: Download | None = None,
) -> tuple[int, str]:
    """Returns the exit code and what it printed. Raises ControlError."""
    try:
        process = platform.start_hidden(command, Path(command[0]).parent / "home")
    except OSError as error:
        raise ControlError(f"SteamCMD could not be used: {error}") from error
    timer = Timer(limit, platform.end_hidden, (process,)) if limit else None
    if timer:
        timer.start()
    if download:
        download.follow(process)
    lines = []
    try:
        with process:
            for raw in process.stdout or ():
                lines.append(raw.decode("utf-8", "replace"))
                if match := re.search(r"downloading, progress: (\d+)", lines[-1]):
                    progress(match[1])
    finally:
        if download:
            download.follow(None)
        if timer:
            timer.cancel()
    return process.returncode, "".join(lines)
