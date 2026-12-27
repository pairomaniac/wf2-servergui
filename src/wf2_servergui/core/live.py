"""The race that the server is on, read and changed through its console."""

import re
from dataclasses import dataclass, fields
from pathlib import Path, PurePosixPath

from .control import ControlError, send


@dataclass
class Race:
    track: str
    weather: str
    damage: str
    laps: int
    cars: int
    bots: int


COMMANDS = {
    "weather": "weather",
    "damage": "damage",
    "laps": "laps",
    "cars": "grid_size",
    "bots": "bots",
}


def read_race(server_dir: Path) -> Race:
    """Takes a few seconds. Raises ControlError."""
    answers = [send(server_dir, command) for command in ("event", "rules", "bots")]
    if None in answers:
        raise ControlError(
            "The server's console window is open, so its answers cannot be read here. "
            "Type the commands there."
        )
    try:
        return parse_race(*answers)
    except ValueError as error:
        raise ControlError(f"The server's answer was not understood: {error}") from error


def parse_race(event: str, rules: str, bots: str) -> Race:
    """From the answers to the commands of the same names. Raises ValueError."""

    def find(pattern: str, text: str) -> str:
        match = re.search(pattern, text)
        if not match:
            raise ValueError(f"no {pattern.split(':')[0]}")
        return match[1]

    weather = PurePosixPath(find(r'"weather ref": "(.*)"', event)).stem
    if weather in ("", "default"):  # then the server has picked one
        weather = PurePosixPath(find(r'"resolved weather ref": "(.*)"', event)).stem
    return Race(
        track=find(r'"eventId": "(.*)"', event),
        weather=weather,
        damage=find(r'"vehicle damage id": "(.*)"', rules),
        laps=int(find(r'"laps": (\d+)', rules)),
        cars=int(find(r'"max number of participants": (\d+)', rules)),
        bots=int(find(r"bot count: (\d+)", bots)),
    )


def commands(old: Race, new: Race) -> list[str]:
    """What to type to get from one to the other. The track is not changed."""
    return [
        f"{COMMANDS[field.name]} {getattr(new, field.name)}"
        for field in fields(Race)
        if field.name in COMMANDS and getattr(new, field.name) != getattr(old, field.name)
    ]
