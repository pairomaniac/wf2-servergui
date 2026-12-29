"""Event loops (.becl)."""

import copy
import json
import random
import re
import struct
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .cars import ALL, CarRules
from .files import back_up, drop_count
from .server_config import flags_meaning
from .tracks import ALL_CARS, BUILT_IN_AI_SETS, Track, unpack

BINARY = b"\x07\0\0\0"  # first bytes of a shipped property file
MAX_EVENTS = 1024
SHIPPED = "data/property/settings/cup"  # the event loops of the shipped cups
DEFAULT_LOOP = "default_loop"  # the server makes it again when it is missing
SHIPPED_FLAGS = {0: "", 2: "disable wrong way limiter"}  # by the number in the shipped files
SEQUENTIAL = "Collecting Sequential"
ORDERS = (SEQUENTIAL, "Collecting Random", "Collecting Free", "Collecting None")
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
    flags: str = ""
    cars: tuple[str, AbstractSet[str]] | None = (ALL, frozenset())  # as CarRules.cars()
    rules: dict[str, Any] | None = None  # as EventLoop.rules(), of a race that has them


NEW_MINUTES = 5  # of a new race. The server's own is 3


class EventLoop(CarRules):
    """A custom event loop."""

    live = True
    LIST = "events"
    NOUN = "race"
    FIELDS = {
        "track": ("level", "level id", ""),
        "mode": ("level", "game mode id", ""),
        "weather": ("level", "weather path", ""),
        "ai_set": ("level", "ai set path", ""),
        "laps": ("rules", "laps", 3),
        "minutes": ("rules", "time limit", 3),
        "cars": ("rules", "max number of participants", 24),
        "reset_delay": ("rules", "car reset delay (seconds)", 2),
        "runners": ("rules", "team split (%)", 0),
        "order": ("rules", "collecting order", SEQUENTIAL),
        "flags": ("rules", "flags", ""),
        "damage": ("rules", "vehicle damage id", ""),
        "bots": ("", "bot count", 0),
    }
    LIMITS = {
        "laps": (1, 250),
        "minutes": (1, 1440),
        "cars": (1, 24),
        "bots": (0, 24),
        "reset_delay": (0, 20),
        "runners": (0, 100),  # 0 is the race type's own split
    }

    def append_default(self) -> int:
        index = super().append_default()
        self.set(index, "minutes", NEW_MINUTES)
        return index

    def value_meaning(self, field: str, value: Any) -> Any:
        """The server has a value of its own for an empty one."""
        if field == "flags" and isinstance(value, str):
            return flags_meaning(value, FLAGS)
        return value or {"damage": "normal", "ai_set": ALL_CARS}.get(field, value)

    def set_track(self, index: int, track: Track, old: Track | None) -> None:
        """Also changes the race type if it was the old track's usual one, or the new lacks it."""
        mode = self.get(index, "mode")
        if old is None or mode in ("", *old.modes[:1]) or mode not in track.modes:
            self.set(index, "mode", track.modes[0] if track.modes else "")
        self.set(index, "track", track.id)
        self.set(index, "weather", "")  # the server picks one itself

    def add(self, track: Track, mode: str = "") -> int:
        """Add a race with the last one's rules. Without a race type it gets the track's usual one.

        Returns its index.
        """
        index = self.append()
        self.set_track(index, track, None)
        if mode:
            self.set(index, "mode", mode)
        return index

    def add_from(self, source: "EventLoop", races: list[int]) -> int:
        """Add copies of these races at the end. Returns the index of the first."""
        first = len(self.items)
        self.items.extend(copy.deepcopy(source.items[race]) for race in races)
        drop_count(self.items)
        return first

    def shuffle(self) -> None:
        random.shuffle(self.items)
        drop_count(self.items)

    @property
    def prefix(self) -> str:
        return f"{self.path.stem}, "

    def outside_limits(self) -> list[str]:
        too_many = [f"at most {MAX_EVENTS} races"] if len(self.items) > MAX_EVENTS else []
        orders = [
            f"{self.label(index)}: unknown waypoint order {self.order(index)}. "
                    "The server refuses the file"
            for index in range(len(self.items))
            if self.order(index) not in ORDERS
        ]
        return too_many + super().outside_limits() + orders

    def order(self, index: int) -> str:
        """The waypoint order as it is in the file, also a bad one."""
        key = self.FIELDS["order"][1]
        return str((self._part(index, "rules") or {}).get(key, SEQUENTIAL))

    def rows(self) -> list[Event]:
        fields = ("track", "mode", "laps", "minutes", "bots", "flags")
        return [
            Event(
                **{field: self.text(index, field) for field in fields},
                cars=self.cars(index),
                rules=self.rules(index),
            )
            for index in range(len(self.items))
        ]

    def rules(self, index: int) -> dict[str, Any]:
        """Everything but the track, the race type and the weather."""
        names = self.FIELDS.keys() - {"track", "mode", "weather"}
        cars = self.cars(index)
        return {name: self.get(index, name) for name in names} | (
            {"cars_allowed": cars} if cars else {}
        )


def current_ai_set(path: str) -> str:
    """Older servers wrote career/ai-class-all.aist. The server uses all cars for unknown paths."""
    path = f"runtime/{path}"
    return path if path in BUILT_IN_AI_SETS else ALL_CARS


def event_loops(save_dir: Path) -> list[str]:
    """Names of the event loops in the save folder, as `event loop name` wants them."""
    return sorted(path.stem for path in save_dir.glob("*.becl"))


def loop_path(save_dir: Path, name: str) -> Path:
    return save_dir / f"{name}.becl"


def replaces_default(save_dir: Path, name: str) -> bool:
    """Whether the next start costs the user default_loop.

    When the event loop in use does not exist, the server writes its own default_loop.becl, also
    over one that is there.
    """
    return (
        bool(name) and not loop_path(save_dir, name).exists()
        and loop_path(save_dir, DEFAULT_LOOP).exists()
    )


def check_new_name(save_dir: Path, name: str, old: str = "") -> None:
    """Raises ValueError if an event loop cannot get the name. `old` is the one it has now."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("Use only the letters a-z, digits, _ and -.")
    if re.fullmatch(r"con|prn|aux|nul|(com|lpt)\d", name.lower()):
        raise ValueError(f"Windows does not allow a file named {name}.")
    taken = {loop.lower() for loop in event_loops(save_dir)} - {old.lower()}
    if name == old or name.lower() in taken:
        raise ValueError(f"{name} exists already.")


def create_loop(save_dir: Path, name: str, source: Path | None = None) -> None:
    """An empty event loop, or a copy. Raises ValueError for a bad or used name, or OSError."""
    check_new_name(save_dir, name)
    data = source.read_bytes() if source else b""
    if source and data.startswith(BINARY):
        data = json.dumps({"events": shipped_events(source)}, indent=4).encode() + b"\n"
    data = data or b'{\n    "events": []\n}\n'
    with loop_path(save_dir, name).open("xb") as file:
        file.write(data)


def delete_loop(save_dir: Path, name: str) -> Path:
    """Move the file to the backups. Returns its path there. Raises OSError."""
    path = loop_path(save_dir, name)
    return back_up(path, move=True)


def read_events(path: Path) -> list[Event]:
    """Read a JSON event loop or a shipped binary one. Raises OSError or ValueError."""
    with path.open("rb") as file:
        binary = file.read(4) == BINARY
    return _binary_events(unpack(path)) if binary else EventLoop(path).rows()


def shipped_events(path: Path) -> list[dict]:
    """A shipped event loop as the server writes its own. Raises OSError or ValueError.

    Anything that has not been seen in the tested build is refused, so that no rule is lost.
    """
    data = unpack(path)
    keys = ("level id", "weather path", "weather intent path", "ai set path", "game mode id")
    events = []
    for texts, start in _binary_parts(data):
        try:
            version, _, *numbers = struct.unpack_from("<11I", data, start)
            tag, *restrictions, bots = struct.unpack_from("<4s3I", data, start + 44)
        except struct.error as error:
            raise ValueError("event loop ends too early") from error
        laps, minutes, teams, cars, flags, order, delay, split, damage = numbers
        known = version == 6 and flags in SHIPPED_FLAGS and order == 1 and not split + damage
        if not known or tag != b"ercc" or restrictions != [0, 0]:
            raise ValueError("it has rules that this program does not know")
        rules = {
            "laps": laps,
            "time limit": minutes,
            "number of teams": teams,
            "max number of participants": cars,
            "flags": SHIPPED_FLAGS[flags],
            "collecting order": SEQUENTIAL,
            "car reset delay (seconds)": delay,
            "team split (%)": split,
            "vehicle damage id": "",
        }
        events.append(
            {
                "level": [dict(zip(keys, texts, strict=True))],
                "rules": [rules],
                "car restriction": [],
                "bot count": bots,
            }
        )
    return events


def shipped_ai_sets(server_dir: Path) -> dict[str, str]:
    """Bot cars of the shipped cups, by path. The server knows them but has no files for them."""
    sets = {}
    for path in sorted((server_dir / SHIPPED).glob("*.becl")):
        try:
            for texts, _ in _binary_parts(unpack(path)):
                if texts[3]:
                    name = PurePosixPath(texts[3]).stem.removeprefix("qc_")  # quick challenge
                    sets[texts[3]] = f"{name.replace('_', ' ').title()} Cars"
        except (OSError, ValueError):
            continue
    return sets


def _binary_events(data: bytes) -> list[Event]:
    """Bots come after the rules and are not read."""
    events = []
    for texts, start in _binary_parts(data):
        laps, minutes = struct.unpack_from("<II", data, start + 8)
        events.append(Event(texts[0], texts[4], str(laps), str(minutes), ""))
    return events


def _binary_parts(data: bytes) -> Iterator[tuple[list[str], int]]:
    """Each event has five texts and a rules part, which starts with two numbers, laps, minutes."""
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
            struct.unpack_from("<4I", data, position + 4)
            yield texts, position + 4
            position = data.find(b"lvlm", position)
    except struct.error as error:
        raise ValueError("event loop ends too early") from error
