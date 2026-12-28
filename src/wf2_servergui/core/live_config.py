"""Change the settings of a running server with console commands. The server writes the file."""

import shutil
import time
from collections.abc import Callable
from pathlib import Path

from . import control, live
from .files import backup_path
from .server_config import ServerConfig, section, spaces_between_flags, split_flags

NET, GAME = "net server config", "game server config"
TEXTS = {  # key in the net section: the command
    "name": "name",
    "description": "description",
    "password": "password",
    "public address": "public_address",
}
CLEAR = "disabled"  # what empties the last two. The others cannot be emptied.
CAN_CLEAR = ("password", "public address")
COUNTDOWN = "countdown time"
FLAGS = {  # flag in the file: the command, and its value when the flag is set
    "leader enabled": ("race_director", 1),
    "idle kicker disabled": ("idle_kick", 0),
    "race end timer disabled": ("race_end_timer", 0),
    "cup auto rotate": ("cup_auto_rotate", 1),
}
KEYS = (*TEXTS, COUNTDOWN)
WRITE_SECONDS = 3


def changes(config: ServerConfig) -> dict[str, object]:
    """The new values by key, and flags with whether they are set."""
    old = {name: section(config.loaded, name) for name in (NET, GAME)}
    new = {NET: config.net, GAME: config.game}
    found = {
        key: values.get(key)
        for name, values in new.items()
        for key in {**old[name], **values}
        if key != "flags" and values.get(key) != old[name].get(key)
    }
    before, after = (split_flags(part.get("flags") or "")[0] for part in (old[GAME], config.game))
    return found | {
        flag: flag in after for flag in (*before, *after) if (flag in before) != (flag in after)
    }


def problems(config: ServerConfig) -> list[str]:
    """Why the changes cannot be made while the server runs."""
    found = []
    changed = changes(config)
    for key, value in changed.items():
        if key not in KEYS and key not in FLAGS:
            found.append(f"{key}: stop the server to change it")
        elif key == COUNTDOWN and value % 1000:
            found.append("countdown: whole seconds only while the server runs")
        elif key in TEXTS and (reason := text_problem(key, value)):
            found.append(f"{key}: {reason} while the server runs")
    old = section(config.loaded, GAME).get("flags") or ""
    if spaces_between_flags(old) and any(key in FLAGS for key in changed):
        found.append("flags: they are separated by spaces. Stop the server to correct that")
    return found


def text_problem(key: str, value: str) -> str:
    """Why the console cannot set this text, or nothing."""
    if not value:
        return "" if key in CAN_CLEAR else "cannot be emptied"
    if key in CAN_CLEAR and value == CLEAR:
        return f"cannot be the word {CLEAR}"
    if not value.isprintable():
        return "one line without special characters only"
    if value != value.strip():
        return "cannot start or end with a space"
    limit = control.LINE - len(f"{TEXTS[key]} ")
    return f"at most {limit} characters" if control.length(value) > limit else ""


def commands(changed: dict[str, object]) -> list[str]:
    """The console commands that make these changes."""
    typed = []
    for key, value in changed.items():
        if key in TEXTS:
            typed.append(f"{TEXTS[key]} {value or CLEAR}")
        elif key == COUNTDOWN:
            typed.append(f"countdown {value // 1000}")
        else:
            command, when_set = FLAGS[key]
            typed.append(f"{command} {when_set if value else 1 - when_set}")
    return typed


def apply(
    server_dir: Path,
    path: Path,
    changed: dict[str, object],
    answered: Callable[[str, str | None], None],
) -> None:
    """Back up the file, type the commands and check that the server has written the values.

    `answered` gets each command and its answer. Raises ControlError.
    """
    try:
        shutil.copy2(path, backup_path(path))
    except OSError as error:
        raise control.ControlError(f"No backup could be made: {error}") from error
    for command in commands(changed):
        answer = control.send(server_dir, command)
        answered(command, answer)
        if answer and (reason := live.refused(answer)):
            raise control.ControlError(reason)
    end = time.monotonic() + WRITE_SECONDS
    while left := not_taken(path, changed):
        if time.monotonic() > end:
            raise control.ControlError(f"The server did not take: {', '.join(left)}")
        time.sleep(0.1)


def not_taken(path: Path, changed: dict[str, object]) -> list[str]:
    """The keys that have another value in the file. All of them if it cannot be read."""
    try:
        config = ServerConfig(path.parent)
    except (OSError, ValueError):  # it is being written
        return list(changed)
    flags = split_flags(config.game.get("flags") or "")[0]
    values = {**config.game, **config.net, **{flag: flag in flags for flag in FLAGS}}
    return [key for key, value in changed.items() if values.get(key) != value]
