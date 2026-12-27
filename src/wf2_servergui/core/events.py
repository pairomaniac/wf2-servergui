"""Event loops (.becl) and cups."""

import copy
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .files import JsonFile, SaveRefused
from .tracks import Track, unpack

CUP_FILE = "server_cup_config.ccnl"
BINARY = b"\x07\0\0\0"  # first bytes of a shipped property file
MAX_EVENTS = 1024
FLAGS = (
    "disable car resets",
    "disable wrong way limiter",
    "disable upgrades",
    "disable tuning",
    "disable special vehicles",
    "disable off-board camera",
    "disable class a",
    "disable class b",
    "disable class c",
    "disable class d",
)
# name: (section, key, default)
FIELDS = {
    "track": ("level", "level id", ""),
    "mode": ("level", "game mode id", ""),
    "weather": ("level", "weather path", ""),
    "ai_set": ("level", "ai set path", ""),
    "laps": ("rules", "laps", 3),
    "minutes": ("rules", "time limit", 5),
    "cars": ("rules", "max number of participants", 24),
    "reset_delay": ("rules", "car reset delay (seconds)", 2),
    "flags": ("rules", "flags", ""),
    "damage": ("rules", "vehicle damage id", ""),
    "bots": ("", "bot count", 0),
}
LIMITS = {
    "laps": (1, 500),
    "minutes": (1, 1440),
    "cars": (1, 24),
    "bots": (0, 24),
    "reset_delay": (0, 20),
}


@dataclass
class Event:
    """One race for showing. A value that is missing or not known is empty."""

    track: str
    mode: str
    laps: str
    minutes: str
    bots: str


@dataclass
class Cup:
    name: str
    description: str
    loop: str


class EventLoop(JsonFile):
    """A custom event loop. Races are counted from 0."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.events = self.data.get("events")
        if not isinstance(self.events, list) or not all(isinstance(e, dict) for e in self.events):
            raise ValueError("no list of events")

    def get(self, index: int, field: str) -> str | int:
        """The default stands in for a value that is missing or has the wrong type."""
        section, key, default = FIELDS[field]
        value = _section(self.events[index], section).get(key)
        return value if type(value) is type(default) else default

    def set(self, index: int, field: str, value: str | int) -> None:
        section, key, _ = FIELDS[field]
        event = self.events[index]
        values = _section(event, section)
        if section and values is not _raw_section(event, section):
            event[section] = [values]
        values[key] = value

    def set_track(self, index: int, track: Track, old: Track | None) -> None:
        """Also changes the race type, unless it was not the usual one for the old track."""
        if old is None or self.get(index, "mode") in ("", usual_mode(old)):
            self.set(index, "mode", usual_mode(track))
        self.set(index, "track", track.id)
        # The tested build picks a weather by itself, but the file should name an allowed one.
        self.set(index, "weather", track.weathers[0] if track.weathers else "")

    def add(self, track: Track) -> int:
        """Add a race with the last one's rules. Returns its index."""
        self.events.append(copy.deepcopy(self.events[-1]) if self.events else {})
        index = len(self.events) - 1
        if index == 0:
            for field, (_, _, default) in FIELDS.items():
                self.set(index, field, default)
        self.set_track(index, track, None)
        self._drop_count()
        return index

    def duplicate(self, index: int) -> int:
        self.events.insert(index + 1, copy.deepcopy(self.events[index]))
        self._drop_count()
        return index + 1

    def remove(self, index: int) -> None:
        del self.events[index]
        self._drop_count()

    def move(self, index: int, target: int) -> None:
        self.events.insert(target, self.events.pop(index))
        self._drop_count()

    def _drop_count(self) -> None:
        """The first event's tag ends in the number of events. The server saves files without it."""
        for event in self.events:
            event.pop("bbmeta", None)

    def problems(self) -> list[str]:
        found = []
        if len(self.events) > MAX_EVENTS:
            found.append(f"at most {MAX_EVENTS} races")
        for index in range(len(self.events)):
            for field, (low, high) in LIMITS.items():
                if not low <= self.get(index, field) <= high:
                    key = FIELDS[field][1]
                    found.append(f"race {index + 1}: {key} must be {low}-{high}")
        return found

    def save(self, is_running: Callable[[], bool]) -> Path:
        problems = self.problems()
        if problems:
            raise SaveRefused("\n".join(problems))
        return super().save(is_running)

    def rows(self) -> list[Event]:
        return [_event(event) for event in self.events]


def usual_mode(track: Track) -> str:
    """A guess from the layout's name. The game data does not say."""
    for words, mode in (
        (("Waypoint",), "waypointrace"),
        (("Derby", "Demolition"), "deathmatch"),
        (("Suicide",), "suiciderace"),
    ):
        if any(word in track.layout for word in words):
            return mode
    return "bangerrace"


def event_loops(save_dir: Path) -> list[str]:
    """Names of the event loops in the save folder, as `event loop name` wants them."""
    return sorted(path.stem for path in save_dir.glob("*.becl"))


def loop_path(save_dir: Path, name: str) -> Path:
    return save_dir / f"{name}.becl"


def copy_loop(save_dir: Path, source: str, name: str) -> None:
    """Raises ValueError for a bad or used name, or OSError."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("Use only the letters a-z, digits, _ and -.")
    if name.lower() in (loop.lower() for loop in event_loops(save_dir)):
        raise ValueError(f"{name} exists already.")
    data = loop_path(save_dir, source).read_bytes()
    with loop_path(save_dir, name).open("xb") as file:
        file.write(data)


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
    return _binary_events(unpack(path)) if binary else EventLoop(path).rows()


def _raw_section(event: dict, section: str) -> dict | None:
    value = event.get(section)
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return None


def _section(event: dict, section: str) -> dict:
    if not section:
        return event
    found = _raw_section(event, section)
    return {} if found is None else found


def _event(event: dict) -> Event:
    def text(field: str) -> str:
        section, key, _ = FIELDS[field]
        return str(_section(event, section).get(key, ""))

    return Event(text("track"), text("mode"), text("laps"), text("minutes"), text("bots"))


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
            events.append(Event(texts[0], texts[4], str(laps), str(minutes), ""))
            position = data.find(b"lvlm", position)
    except struct.error as error:
        raise ValueError("event loop ends too early") from error
    return events
