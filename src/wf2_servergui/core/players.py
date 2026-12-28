"""The players, their roles and bans, read and changed through the server's console."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import control

# Player id, name, Steam ID, role, status. Of several long numbers the last is the Steam ID: the
# others are in the name.
ROW = re.compile(r"\s*(\d+) +(.*) +(\d{5,}) +(\S+) *(.*)")
NO_ROLE = "default"  # the server's word for it
LOG_LINE = re.compile(r"[\d:]+\.\d+: ")
BAN_COMMANDS = {"suspended": "ban", "silenced": "silence", "censored": "censor"}
LEAVE_TRIES = 4
LEAVE_PAUSE = 0.5

Answered = Callable[[str, str | None], None]


@dataclass(frozen=True)
class Player:
    """One row of the answer to `users`."""

    number: int  # the server gives it to someone else later
    name: str
    steam_id: int
    role: str
    status: str


def parse(answer: str) -> list[Player]:
    """Raises ValueError for a row that is not understood."""
    players = []
    for line in answer.splitlines():
        text = line.strip()
        if not text or text.startswith(("player-id", "No clients")) or LOG_LINE.match(text):
            continue
        match = ROW.fullmatch(line)
        if not match:
            raise ValueError(text)
        number, name, steam_id, role, status = match.groups()
        players.append(Player(int(number), name.strip(), int(steam_id), role, status.strip()))
    return players


def read(server_dir: Path) -> list[Player]:
    """Without the bots. Raises ControlError."""
    answer = control.send(server_dir, "users")
    if answer is None:
        raise control.ControlError(control.VISIBLE)
    try:
        return parse(answer)
    except ValueError as error:
        raise control.ControlError(f"The server's answer was not understood: {error}") from error


def kick(server_dir: Path, player: Player, answered: Answered) -> list[Player]:
    """Returns who is left. Raises ControlError."""
    players = read(server_dir)
    if not is_on(player, players):
        if any(other.steam_id == player.steam_id for other in players):
            raise control.ControlError("The player has joined again meanwhile. Try once more.")
        return players
    command = f"kick {player.number}"
    answered(command, control.send(server_dir, command))
    for _ in range(LEAVE_TRIES):
        players = read(server_dir)
        if not is_on(player, players):
            return players
        time.sleep(LEAVE_PAUSE)
    raise control.ControlError("The server was told to kick the player, who is still on it.")


def ban(
    server_dir: Path, player: Player, kind: str, minutes: int | None, answered: Answered
) -> list[Player]:
    """As set_ban(). Returns who is left: the server kicks a suspended player itself."""
    set_ban(server_dir, player.steam_id, kind, minutes, answered)
    return read(server_dir)


def set_ban(
    server_dir: Path, steam_id: int, kind: str, minutes: int | None, answered: Answered
) -> None:
    """Without minutes it is permanent. Raises ControlError."""
    command = f"{BAN_COMMANDS[kind]} {steam_id}"
    if minutes is not None:
        command += f",{minutes}"  # without the comma it would be permanent
    answer = control.send(server_dir, command)
    answered(command, answer)
    if "Ban ignored" in (answer or ""):
        raise control.ControlError(
            "The player already has a stricter ban. Unban them first, under Roles & Bans."
        )


def set_role(server_dir: Path, steam_id: int, role: str, answered: Answered) -> None:
    """NO_ROLE takes it away. Raises ControlError."""
    command = f"role {steam_id},{role}"
    answer = control.send(server_dir, command)
    answered(command, answer)
    if answer is not None and "role set to" not in answer:
        raise control.ControlError(f"The role was not changed. {answer}".strip())


def change_role(
    server_dir: Path, player: Player, role: str, answered: Answered
) -> list[Player]:
    """As set_role(). Returns who is on the server."""
    set_role(server_dir, player.steam_id, role, answered)
    return read(server_dir)


def unban(server_dir: Path, steam_id: int, answered: Answered) -> None:
    """Raises ControlError."""
    command = f"pardon {steam_id}"
    answer = control.send(server_dir, command)
    answered(command, answer)
    if answer is not None and "unbanned" not in answer:
        raise control.ControlError(f"The server did not unban {steam_id}. {answer}".strip())


def is_on(player: Player, players: list[Player]) -> bool:
    return any((p.number, p.steam_id) == (player.number, player.steam_id) for p in players)
