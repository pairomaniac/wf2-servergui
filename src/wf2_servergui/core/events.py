"""Event loops (.becl)."""

import re
import struct
from dataclasses import dataclass
from pathlib import Path

from .files import ListFile
from .tracks import Track, unpack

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


@dataclass
class Event:
    """One race for showing. A value that is missing or not known is empty."""

    track: str
    mode: str
    laps: str
    minutes: str
    bots: str


class EventLoop(ListFile):
    """A custom event loop."""

    LIST = "events"
    NOUN = "race"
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

    def set_track(self, index: int, track: Track, old: Track | None) -> None:
        """Also changes the race type, unless it was not the usual one for the old track."""
        if old is None or self.get(index, "mode") in ("", usual_mode(old)):
            self.set(index, "mode", usual_mode(track))
        self.set(index, "track", track.id)
        # The tested build picks a weather by itself, but the file should name an allowed one.
        self.set(index, "weather", track.weathers[0] if track.weathers else "")

    def add(self, track: Track) -> int:
        """Add a race with the last one's rules. Returns its index."""
        index = self.append()
        self.set_track(index, track, None)
        return index

    def problems(self) -> list[str]:
        too_many = [f"at most {MAX_EVENTS} races"] if len(self.items) > MAX_EVENTS else []
        return too_many + super().problems()

    def rows(self) -> list[Event]:
        fields = ("track", "mode", "laps", "minutes", "bots")
        return [
            Event(*(self.text(index, field) for field in fields))
            for index in range(len(self.items))
        ]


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


def read_events(path: Path) -> list[Event]:
    """Read a JSON event loop or a shipped binary one. Raises OSError or ValueError."""
    with path.open("rb") as file:
        binary = file.read(4) == BINARY
    return _binary_events(unpack(path)) if binary else EventLoop(path).rows()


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
