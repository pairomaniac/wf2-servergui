"""Start the server, type into its console, end it."""

import re
import subprocess
import threading
from pathlib import Path

from . import platform, steam
from .process import EXECUTABLE, find_server
from .settings import Settings, parse_extra_arguments

HELPER = Path(__file__).parent / "console" / "console.exe"
one_at_a_time = threading.Lock()  # commands sent together would mix their answers
VISIBLE = (
    "The server's console window is open, so its answers cannot be read here. "
    "Type the commands there."
)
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
            HELPER,
            server / EXECUTABLE,
            arguments(settings),
            steam.SERVER_APP,
            steam.GAME_APP,
            settings.proton_dir,
        )
    except (OSError, ValueError) as error:
        raise ControlError(str(error)) from error


def send(server_dir: Path, command: str) -> str | None:
    """Type a command into the server's console and return the answer. Can take seconds.

    None means that the console is visible, as when Steam started the server: the answer is there.
    """
    command = command.strip()
    if not command or not command.isprintable():
        raise ControlError("The command is empty or has characters that cannot be typed.")
    try:
        with one_at_a_time:
            code, output = platform.run_helper(
                HELPER, [server_dir.name, command], server_dir, steam.SERVER_APP
            )
    except (OSError, subprocess.SubprocessError) as error:
        raise ControlError(f"The command was not sent: {error}") from error
    if code == 3:
        raise ControlError("The command was not sent: no running server was found.")
    if code not in (0, 1):
        raise ControlError(f"The command was not sent: its console did not open (code {code}).")
    return answer(command, output) if code == 0 else None


def answer(command: str, output: str) -> str:
    """The console's text without the typed command, the prompts and the server's password."""
    lines = [line.rstrip() for line in output.strip().splitlines()]
    typed = [number for number, line in enumerate(lines) if line.lstrip("> ").startswith(command)]
    if typed:
        del lines[: typed[0] + 1]
    elif lines and lines[0].endswith(command):  # after a prompt that is not the server's
        del lines[0]
    if lines and lines[-1].endswith(">"):
        del lines[-1]
    text = re.sub(r'("password": )".+"', r'\1"•••••"', "\n".join(lines).strip("\n"))
    return re.sub(r"(Password set to )'.*'", r"\1'•••••'", text)  # after `password TEXT`


def cup_refused(answer: str) -> str:
    """Why the server did not start a cup, for showing. Empty if it did."""
    if "Failed to start a new cup" not in answer:
        return ""
    reason = re.search(r"Server Error: (.+)", answer)
    if reason and "old cup is active" in reason[1]:
        return "Another cup is running. Press End cup first, then start this one."
    return reason[1] if reason else "The server gave no reason."


def kill(server_dir: Path) -> None:
    """End the server at once."""
    try:
        server = find_server(server_dir)
        if server:
            platform.kill(server.pid)
    except OSError as error:
        raise ControlError(str(error)) from error
