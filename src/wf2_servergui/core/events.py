"""Event loops (.becl) and cups. Read only for now."""

import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .files import JsonFile
from .tracks import unpack

CUP_FILE = "server_cup_config.ccnl"
BINARY = b"\x07\0\0\0"  # first bytes of a shipped property file


@dataclass
class Event:
    """A value that is missing or not known is empty."""

    track: str
    mode: str
    weather: str
    laps: str
    minutes: str
    bots: str


@dataclass
class Cup:
    name: str
    description: str
    loop: str


def event_loops(save_dir: Path) -> list[str]:
    """Names of the event loops in the save folder, as `event loop name` wants them."""
    return sorted(path.stem for path in save_dir.glob("*.becl"))


def read_cups(save_dir: Path) -> list[Cup]:
    """Raises OSError or ValueError."""
    cups = JsonFile(save_dir / CUP_FILE).data.get("cups")
    if not isinstance(cups, list):
        raise ValueError("no list of cups")
    return [
        Cup(
            name=str(cup.get("cup name", "")),
            description=str(cup.get("cup description", "")),
            loop=str(cup.get("event loop", "")),
        )
        for cup in cups
        if isinstance(cup, dict)
    ]


def cup_loop_path(cup: Cup, save_dir: Path, server_dir: Path | None) -> Path:
    """Shipped loops are under the server's data/, custom ones in the save folder."""
    if cup.loop.startswith("data/") and server_dir:
        return server_dir / cup.loop
    return save_dir / cup.loop


def read_events(path: Path) -> list[Event]:
    """Read a JSON event loop or a shipped binary one. Raises OSError or ValueError."""
    with path.open("rb") as file:
        binary = file.read(4) == BINARY
    if binary:
        return _binary_events(unpack(path))
    events = JsonFile(path).data.get("events")
    if not isinstance(events, list):
        raise ValueError("no list of events")
    return [_event(event if isinstance(event, dict) else {}) for event in events]


def _event(event: dict) -> Event:
    def part(key: str) -> dict:
        value = event.get(key)
        return value[0] if isinstance(value, list) and value and isinstance(value[0], dict) else {}

    level, rules = part("level"), part("rules")
    return Event(
        track=str(level.get("level id", "")),
        mode=str(level.get("game mode id", "")),
        weather=PurePosixPath(str(level.get("weather path", ""))).stem,
        laps=str(rules.get("laps", "")),
        minutes=str(rules.get("time limit", "")),
        bots=str(event.get("bot count", "")),
    )


def _binary_events(data: bytes) -> list[Event]:
    """Each event has a level part (five texts) and a rules part that starts with laps and minutes.

    Bots come after the rules and are not read.
    """
    events = []
    position = data.find(b"lvlm")
    try:
        while position >= 0:
            position += 12
            texts = []
            for _ in range(5):
                length = struct.unpack_from("<I", data, position)[0]
                text = data[position + 4 : position + 4 + length]
                texts.append(text.rstrip(b"\0").decode("utf-8"))
                position += 4 + length
            if data[position : position + 4] != b"urve":
                raise ValueError("unknown event loop format")
            laps, minutes = struct.unpack_from("<II", data, position + 12)
            track, weather, _, _, mode = texts
            stem = PurePosixPath(weather).stem
            events.append(Event(track, mode, stem, str(laps), str(minutes), ""))
            position = data.find(b"lvlm", position)
    except struct.error as error:
        raise ValueError("event loop ends too early") from error
    return events
