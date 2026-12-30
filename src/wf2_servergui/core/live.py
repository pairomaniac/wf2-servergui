"""The race that the server is on, read and changed through its console."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from . import control
from .events import read_events

# Why the server cannot do it. The window then offers to end the cup first.
CUP_RUNS = "A cup is being played."
END_CUP = "cup abandon"
LOADING = re.compile("Level change (?:not currently|currently not) allowed")
PAUSE = 0.3
LOAD_SECONDS = 30  # for a track to load after a cup or a start, also on a slow computer


@dataclass
class Race:
    """The race that the server runs now, as its console tells it."""

    track: str
    weather: str
    damage: str
    laps: int
    cars: int
    bots: int
    mode: str
    runners: int  # percent, 0 is the race type's own split


# The command that changes a value. It takes the value.
COMMANDS = {
    "weather": "weather",
    "damage": "damage",
    "laps": "laps",
    "cars": "grid_size",
    "bots": "bots",
    "runners": "team_split",
}
# The command that prints a value, and where it is in the answer.
ANSWERS = {
    "track": ("event", r'"eventId": "(.*)"'),
    "weather": ("event", r'"weather ref": "(.*)"'),
    "damage": ("rules", r'"vehicle damage id": "(.*)"'),
    "laps": ("rules", r'"laps": (\d+)'),
    "cars": ("rules", r'"max number of participants": (\d+)'),
    "bots": ("bots", r"bot count: (\d+)"),
    "mode": ("event", r'"game mode ref": ".*/(\w+)\.gmde"'),
    "runners": ("rules", r'"team split \(%\)": (\d+)'),
}
NUMBERS = ("laps", "cars", "bots", "runners")


def read_values(server_dir: Path, fields: list[str]) -> dict[str, Any] | None:
    """The current race's values. Takes about half a second.

    None if the server's console is visible: then the answers are only there. Raises ControlError.
    """
    questions = list(dict.fromkeys(ANSWERS[field][0] for field in fields))
    found = control.send_all(server_dir, questions) if questions else []
    if found is None:
        return None
    answers = dict(zip(questions, found, strict=True))
    try:
        return {field: parse(field, answers[ANSWERS[field][0]]) for field in fields}
    except ValueError as error:
        raise control.ControlError(f"The server's answer was not understood: {error}") from error


def read_race(server_dir: Path) -> Race:
    """Raises ControlError."""
    values = read_values(server_dir, list(ANSWERS))
    if values is None:
        raise control.ControlError(control.VISIBLE)
    return Race(**values)


def parse(field: str, answer: str) -> str | int:
    """Raises ValueError."""
    match = re.search(ANSWERS[field][1], answer)
    if not match:
        raise ValueError(f"no {field}")
    if field in NUMBERS:
        return int(match[1])
    if field != "weather":
        return match[1]
    weather = PurePosixPath(match[1]).stem
    if weather in ("", "default"):  # then the server has picked one
        match = re.search(r'"resolved weather ref": "(.*)"', answer)
        weather = PurePosixPath(match[1]).stem if match else ""
    return weather


def changes(old: Race, new: Race) -> dict[str, str | int]:
    """The values that differ. The track and race type are not among them."""
    return {
        field: getattr(new, field)
        for field in COMMANDS
        if getattr(new, field) != getattr(old, field)
    }


def commands(wanted: dict[str, str | int]) -> list[str]:
    return [f"{COMMANDS[field]} {value}" for field, value in wanted.items()]


def change(
    server_dir: Path,
    typed: list[str],
    wanted: dict[str, str | int],
    answered: Callable[[str, str | None], None],
    until: float = 0.0,
) -> dict[str, str | int] | None:
    """Type the commands, then read back the values in `wanted`. None as in read_values().

    `answered` gets each command and its answer. A track that is refused is tried again `until`
    this time.monotonic(), because another one may still load. Raises ControlError.
    """
    in_the_way = any(command.startswith(("eventloop ", "cup reload")) for command in typed)
    if in_the_way and END_CUP not in typed:
        # During a cup the server takes the cup's own list of races, and no edited cups.
        if "Cup is active" in (control.send(server_dir, "cup") or ""):
            raise control.ControlError(CUP_RUNS)
    answer: str | None = ""
    for command in typed:
        answer = control.send(server_dir, command)
        # The end of a cup and a start load a track. No other can be chosen until that is done.
        while answer and LOADING.search(answer) and time.monotonic() < until:
            time.sleep(PAUSE)
            answer = control.send(server_dir, command)
        answered(command, answer)
        if command == END_CUP and answer is not None:
            until = time.monotonic() + LOAD_SECONDS
            wait_for_the_end(server_dir, until)
        if answer is not None and (reason := refused(answer)):
            raise control.ControlError(reason)
        if answer is None:
            wanted = {}
    return read_values(server_dir, list(wanted)) if wanted or answer is not None else None


def wait_for_the_end(server_dir: Path, until: float) -> None:
    """A cup whose track is still loading ends after that. Raises ControlError."""
    while "Cup is active" in (control.send(server_dir, "cup") or ""):
        if time.monotonic() > until:
            raise control.ControlError("The cup has not ended yet. Try again in a moment.")
        time.sleep(PAUSE)


def apply(loop: Path | None, cups: bool) -> tuple[list[str], dict[str, str | int]]:
    """The commands that make the server read saved files again, and the race it should then have.

    `loop` is the event loop in use, if that was saved. The server starts it again from race 1.
    Raises OSError or ValueError.
    """
    typed = ["cup reload"] if cups else []
    if loop is None:
        return typed, {}
    return [*typed, "eventloop reload"], first_race(loop)


def first_race(loop: Path) -> dict[str, str | int]:
    """What the server should have after it has loaded the event loop."""
    events = read_events(loop)
    if not events or not events[0].track:
        return {}
    laps = events[0].laps
    return {"track": events[0].track} | ({"laps": int(laps)} if laps.isdigit() else {})


def refused(answer: str) -> str:
    """Why the server did not do it. Empty if it did, or gave no reason."""
    if reason := cup_refused(answer):
        return reason
    if "Failed to load cup config" in answer:
        return cups_unread(answer)
    match = re.search(
        r".*(?:can't be executed|not (?:currently )?allowed|Invalid index).*", answer
    )
    return match[0].strip() if match else ""


BAD_CUP = r"Server Error: .*?Cup (\d+), event loop '(?:.*[\\/])?(.+?)' (.+)"


def bad_cup(answer: str) -> re.Match | None:
    """The line with the reason. A race on an unknown track is only left out, if there is more."""
    found = list(re.finditer(BAD_CUP, answer))
    serious = [line for line in found if "invalid level" not in line[3]]
    return next(iter(serious or found), None)


def refused_cup(answer: str) -> tuple[int, str, str] | None:
    """The number in the server's reason for refusing the cups, the event loop and the reason.

    The number is the cup's index, but for an unknown track it is that of the race.
    """
    found = bad_cup(answer) if "Failed to load cup config" in answer else None
    return (int(found[1]) - 1, found[2], found[3].strip()) if found else None


def cups_unread(answer: str) -> str:
    """Why the server did not take the cup file, for showing."""
    found = bad_cup(answer)
    where = f"Cup {found[1]}, {found[2]}, {found[3].strip()}" if found else ""
    reason = where or "The Log tab may say why."
    then = "No cup can be started until that is corrected."
    return f"The server refused the cups. {reason}\n\n{then}"


def cup_refused(answer: str) -> str:
    """Why the server did not start a cup, for showing. Empty if it did."""
    if "Failed to start a new cup" not in answer:
        return ""
    reason = re.search(r"Server Error: (.+)", answer)
    if reason and "old cup is active" in reason[1]:
        return CUP_RUNS
    return reason[1] if reason else "The server gave no reason."
