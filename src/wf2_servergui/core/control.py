"""Start the server, type into its console, end it."""

import subprocess
from pathlib import Path

from . import platform, steam
from .process import EXECUTABLE, find_server
from .settings import Settings, parse_extra_arguments

HELPER = Path(__file__).parent / "console" / "console.exe"
MODE_ARGUMENTS = {"local": "--local-server", "online": "--server"}


class ControlError(Exception):
    """The text can be shown to the user."""


def arguments(settings: Settings) -> list[str]:
    """The server's arguments. Raises ValueError if the extra ones are not allowed."""
    result = [MODE_ARGUMENTS.get(settings.mode, "--local-server")]
    if settings.save_dir:
        server = settings.find_server()
        save = Path(settings.save_dir)
        if not server or save != steam.default_save_dir(server):
            result.append(f"--save-dir={platform.windows_path(save)}")
    return result + parse_extra_arguments(settings.extra_arguments)


def command_line(settings: Settings) -> str:
    """The command as text, for showing. Raises ValueError like arguments()."""
    return subprocess.list2cmdline([EXECUTABLE, *arguments(settings)])


def start(settings: Settings) -> subprocess.Popen:
    server = settings.find_server()
    if not server or not (server / EXECUTABLE).is_file():
        raise ControlError("The server was not found. Choose its folder in Settings.")
    try:
        if find_server(server):
            raise ControlError("The server is already running.")
        return platform.start(
            server / EXECUTABLE,
            arguments(settings),
            steam.SERVER_APP,
            steam.GAME_APP,
            settings.proton_dir,
        )
    except (OSError, ValueError) as error:
        raise ControlError(str(error)) from error


def send(server_dir: Path, command: str) -> None:
    """Type a command into the server's console. Replies are shown only there. Can take seconds."""
    command = command.strip()
    if not command or not command.isprintable():
        raise ControlError("The command is empty or has characters that cannot be typed.")
    try:
        code = platform.run_helper(HELPER, [server_dir.name, command], server_dir, steam.SERVER_APP)
    except (OSError, subprocess.SubprocessError) as error:
        raise ControlError(f"The command was not sent: {error}") from error
    if code == 3:
        raise ControlError("The command was not sent: no running server was found.")
    if code:
        raise ControlError(f"The command was not sent: its console did not open (code {code}).")


def kill(server_dir: Path) -> None:
    """End the server at once. It does not write its files."""
    try:
        server = find_server(server_dir)
        if server:
            platform.kill(server.pid)
    except OSError as error:
        raise ControlError(str(error)) from error
