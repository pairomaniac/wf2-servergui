"""Start the server, type into its console, end it."""

import re
import subprocess
import threading
from pathlib import Path

from . import platform, steam
from .process import EXECUTABLE, find_server
from .settings import Settings, parse_extra_arguments

HELPER = Path(__file__).parent / "console" / "console.exe"
LINE = 511  # characters in a typed line, in UTF-16. The server drops the rest without a word.
one_at_a_time = threading.Lock()  # commands sent together would mix their answers
VISIBLE = (
    "The server's console window is open, so its answers cannot be read here. "
    "Type the commands there."
)
# A message has at most 128 characters, so it is one row. Rows of players begin with their id.
CHAT = re.compile(r">?\d\d:\d\d:\d\d\.\d+: Chat: ")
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
    """Start the server hidden. Raises ControlError if it cannot be started."""
    server = settings.find_server()
    if not server:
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
    output = _type(server_dir, [command])
    return None if output is None else answer(command, output)


def send_all(server_dir: Path, commands: list[str]) -> list[str] | None:
    """Like send(), for questions. All at once takes as long as one."""
    output = _type(server_dir, commands)
    if output is None:
        return None
    parts = split(commands, output)
    if parts is None:  # the server wrote something in between
        answers = [send(server_dir, command) for command in commands]
        heard = [text for text in answers if text is not None]
        return heard if len(heard) == len(answers) else None
    return [answer(command, part) for command, part in zip(commands, parts, strict=True)]


def split(commands: list[str], output: str) -> list[str] | None:
    """The part of each command, which starts where it was typed. None if one is not found."""
    lines = output.splitlines()
    starts: list[int] = []
    for command in commands:
        first = starts[-1] + 1 if starts else 0
        found = (
            n for n in range(first, len(lines))
            if (line := lines[n].strip()) == command or line.endswith(f">{command}")
        )
        if (start := next(found, None)) is None:
            return None
        starts.append(start)
    ends = [*starts[1:], len(lines)]
    return ["\n".join(lines[start:end]) for start, end in zip(starts, ends, strict=True)]


def _type(server_dir: Path, commands: list[str]) -> str | None:
    """What the console then has, without the players' chat. None if it is visible."""
    for command in commands:
        if not command or not command.isprintable():
            raise ControlError("The command is empty or has characters that cannot be typed.")
        if (over := length(command) - LINE) > 0:
            raise ControlError(
                f"The command is {over} characters too long for the server's console."
            )
    try:
        with one_at_a_time:
            code, output = platform.run_helper(
                HELPER, [platform.windows_path(server_dir), *commands], server_dir, steam.SERVER_APP
            )
    except subprocess.SubprocessError:  # its text has the command, perhaps with a password
        raise ControlError("The server's console did not answer in time.") from None
    except OSError as error:
        raise ControlError(f"The command was not sent: {error}") from error
    if code == 3:
        raise ControlError("The command was not sent: no running server was found.")
    if code not in (0, 1):
        raise ControlError(f"The command was not sent: its console did not open (code {code}).")
    if code != 0:
        return None
    # Not splitlines(): a message can have other line ends in it.
    return "\n".join(row for row in output.split("\n") if not CHAT.match(row))


def length(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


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


def stopping(answer: str) -> bool:
    """Whether the server took the `shutdown` command."""
    return bool(re.search("requesting shutdown|shutdown requested|before shutdown", answer, re.I))


def kill(server_dir: Path) -> None:
    """End the server at once."""
    try:
        server = find_server(server_dir)
        if server:
            platform.kill(server.pid)
    except OSError as error:
        raise ControlError(str(error)) from error
