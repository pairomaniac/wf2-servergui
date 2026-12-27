"""server_cup_config.ccnl: the cups."""

import re
from pathlib import Path

from .events import SHIPPED
from .files import ListFile, backup_path, drop_count

FILE_NAME = "server_cup_config.ccnl"
MAX_CUPS = 9
START_ORDERS = ("random", "points", "points reversed", "last race", "last race reversed")
FLAGS = ("no points for bots",)
POINTS = "30;27;25;20;19;18;17;16;15;14;13;12;11;10;9;8;7;6;5;4;3;2;1;0"
POINTS_FORMAT = r"\d+(;\d+)*"
POSITIONS = 24
ALL, ONLY, EXCEPT = "all", "only", "except"
BANNED = "reverse rule"


class CupFile(ListFile):
    LIST = "cups"
    NOUN = "cup"
    FIELDS = {
        "points": ("race settings", "point distribution", POINTS),
        "flags": ("race settings", "flags", ""),
        "start_order": ("race settings", "start order", "random"),
        "best_lap": ("race settings", "points for best lap time", 0),
        "high_score": ("race settings", "points for highest score", 0),
        "multiplier": ("race settings", "last race multiplier", 1),
        "loop": ("", "event loop", ""),
        "name": ("", "cup name", "New cup"),
        "description": ("", "cup description", ""),
    }
    LIMITS = {"best_lap": (0, 1000), "high_score": (0, 1000), "multiplier": (1, 4)}

    def __init__(self, save_dir: Path) -> None:
        super().__init__(save_dir / FILE_NAME, {"cups": []})

    def cars(self, index: int) -> tuple[str, set[str]] | None:
        """(ALL, ONLY or EXCEPT, car ids), or None for a rule this program does not know."""
        entries = self.items[index].get("car restriction", [])
        if not entries:
            return ALL, set()
        try:
            rules = {entry["flags"].strip() for entry in entries}
            ids = {entry["allowed car type"] for entry in entries}
        except (TypeError, KeyError, AttributeError):
            return None
        if rules == {""}:
            return ONLY, ids
        return (EXCEPT, ids) if rules == {BANNED} else None

    def set_cars(self, index: int, rule: str, cars: set[str]) -> None:
        """Entries that stay are kept as they are."""
        entries = self.items[index].get("car restriction", [])
        kept = {e["allowed car type"]: e for e in entries} if self.cars(index) else {}
        result = []
        if rule != ALL:
            for car in [*(c for c in kept if c in cars), *sorted(cars - kept.keys())]:
                flags = BANNED if rule == EXCEPT else ""
                result.append({**kept.get(car, {"allowed car type": car}), "flags": flags})
        drop_count(result)
        self.items[index]["car restriction"] = result

    def points(self, index: int) -> list[int]:
        """Points for each position. Empty if the text in the file is not valid."""
        text = self.get(index, "points")
        return parse_points(text) if re.fullmatch(POINTS_FORMAT, text) else []

    def set_points(self, index: int, points: list[int]) -> None:
        if points != self.points(index):
            self.set(index, "points", ";".join(map(str, points)))

    @property
    def full(self) -> bool:
        return self.strict and len(self.items) >= MAX_CUPS

    def outside_limits(self) -> list[str]:
        too_many = [f"at most {MAX_CUPS} cups"] if len(self.items) > MAX_CUPS else []
        return too_many + super().outside_limits()

    def errors(self) -> list[str]:
        found = []
        for index in range(len(self.items)):
            if not self.get(index, "loop"):
                found.append(f"cup {index + 1}: no event loop")
            if not re.fullmatch(POINTS_FORMAT, self.get(index, "points")):
                found.append(f"cup {index + 1}: points must be numbers separated by ;")
        return found


def parse_points(text: str) -> list[int]:
    """The last number also counts for the positions after it."""
    points = [int(number) for number in text.split(";")]
    return points + points[-1:] * (POSITIONS - len(points))


def trimmed(points: list[int]) -> list[int]:
    """Without the zeros at the end."""
    length = max((place for place, value in enumerate(points, 1) if value), default=0)
    return points[:length]


def reset_cups(save_dir: Path) -> Path:
    """Rename the file to a backup. The server makes one with its own cups when it starts."""
    path = save_dir / FILE_NAME
    return path.rename(backup_path(path))


def cup_loops(save_dir: Path, server_dir: Path | None) -> dict[str, str]:
    """Names of the event loops a cup can use, by the text the file wants."""
    loops = {path.name: path.stem for path in sorted(save_dir.glob("*.becl"))}
    if server_dir:
        for path in sorted((server_dir / SHIPPED).glob("*.becl")):
            loops[f"{SHIPPED}/{path.name}"] = f"Built-in: {path.stem}"
    return loops


def cup_loop_path(loop: str, save_dir: Path, server_dir: Path | None) -> Path:
    """Shipped loops are under the server's data/, custom ones in the save folder."""
    return (server_dir if loop.startswith("data/") and server_dir else save_dir) / loop
