"""server_cup_config.ccnl: the cups."""

import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cars import CarRules
from .events import SHIPPED, check_new_name, loop_path
from .files import SaveRefused, back_up, stays_inside, write_atomic
from .server_config import ServerConfig, flags_meaning

FILE_NAME = "server_cup_config.ccnl"
MAX_CUPS = 9
SAFE_RACES = 44  # with 46 to 48 different ones the server took the cup only sometimes
START_ORDERS = ("random", "points", "points reversed", "last race", "last race reversed")
FLAGS = ("no points for bots",)
POINTS = "30;27;25;20;19;18;17;16;15;14;13;12;11;10;9;8;7;6;5;4;3;2;1;0"
POINTS_FORMAT = r"\d+(;\d+)*"
POSITIONS = 24


class CupFile(CarRules):
    """The server's list of cups."""

    live = True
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

    def __init__(self, folder: Path, name: str = FILE_NAME) -> None:
        super().__init__(folder / name, {"cups": []})

    def value_meaning(self, field: str, value: Any) -> Any:
        if field == "flags" and isinstance(value, str):
            return flags_meaning(value, FLAGS)
        if field == "points" and isinstance(value, str) and re.fullmatch(POINTS_FORMAT, value):
            return parse_points(value)
        return value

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

    prefix = ""  # the cup's name is enough

    def label(self, index: int) -> str:
        return self.get(index, "name").strip() or f"Cup {index + 1} (no name)"

    def outside_limits(self) -> list[str]:
        too_many = [f"at most {MAX_CUPS} cups"] if len(self.items) > MAX_CUPS else []
        return too_many + super().outside_limits()

    def errors(self) -> list[str]:
        found = []
        for index in range(len(self.items)):
            if not self.get(index, "loop"):
                found.append(
                    f"{self.label(index)} has no races yet. Choose an event loop under Races from"
                )
            if not re.fullmatch(POINTS_FORMAT, self.get(index, "points")):
                found.append(f"{self.label(index)}: points must be numbers separated by ;")
        return found


def race_warning(count: int) -> str:
    """For a cup with so many races. Empty if the server takes them."""
    if not count:
        return "This cup has no races, so no cup can be started."
    if count <= SAFE_RACES:
        return ""
    return (
        f"{count} races may be too many, and then no cup can be started. "
                f"Up to {SAFE_RACES} work."
    )


def refusal(name: str, loop: str, reason: str, count: int | None) -> str:
    """Why the server refused the cups because of this one, for showing."""
    if "too many events" in reason:
        races = f"{count} races" if count else "too many races"
        why = f"{loop} has {races}, and that is too many. Up to {SAFE_RACES} work."
    elif "no valid events" in reason:
        why = f"{loop} has no races that the server can use."
    else:
        why = f"{loop} {reason}"
    return f"The server refused the cups because of {name or '(no name)'}. {why}"


def parse_points(text: str) -> list[int]:
    """The last number also counts for the positions after it."""
    points = [int(number) for number in text.split(";")]
    return points + points[-1:] * (POSITIONS - len(points))


def trimmed(points: list[int]) -> list[int]:
    """Without the zeros at the end."""
    length = max((place for place, value in enumerate(points, 1) if value), default=0)
    return points[:length]


def reset_cups(save_dir: Path) -> Path:
    """Move the file to the backups. The server makes one with its own cups when it starts."""
    path = save_dir / FILE_NAME
    return back_up(path, move=True)


def uses(cups: CupFile | None, name: str) -> list[int]:
    """The cups that take their races from the event loop."""
    file = f"{name}.becl".lower()
    return [
        cup for cup in range(len(cups.items) if cups else 0)
        if cups and cups.get(cup, "loop").lower() == file
    ]


def rename_loop(
    save_dir: Path,
    old: str,
    new: str,
    cups: CupFile | None,
    config: ServerConfig,
    is_running: Callable[[], bool],
) -> None:
    """Rename the file, and save its new name in the cups and the settings that use it.

    The old file goes last, so an error on the way leaves no cup without its races. The cups and
    the name in `config` are then as before. Raises SaveRefused, OSError or ValueError.
    """
    check_new_name(save_dir, new, old)
    source, target = loop_path(save_dir, old), loop_path(save_dir, new)
    in_use = config.game.get("event loop name") == old
    if in_use and is_running():  # it writes the settings itself
        raise SaveRefused("The server uses this event loop. Stop it first.")
    same = target.exists()  # only the case of the letters differs, on Windows
    if not same:
        shutil.copy2(source, target)
    saved = None  # the cups as they were, once the new ones are written
    try:
        if cups and (used := uses(cups, old)):
            before = b"" if cups.new else cups.path.read_bytes()
            for cup in used:
                cups.set(cup, "loop", target.name)
            cups.save(is_running)
            saved = before
        if in_use:
            config.game["event loop name"] = new
            config.save(is_running)
    except BaseException:
        if in_use:
            config.game["event loop name"] = old
        # If this fails too, the new event loop stays: the cups need it.
        if cups and saved:
            write_atomic(cups.path, saved)
        elif cups and saved is not None:
            cups.path.unlink()
        if not same:
            target.unlink()
        raise
    if same:
        source.rename(target)
    else:
        source.unlink()


def cup_loops(save_dir: Path, server_dir: Path | None) -> dict[str, str]:
    """Names of the event loops a cup can use, by the text the file wants."""
    loops = {path.name: path.stem for path in sorted(save_dir.glob("*.becl"))}
    if server_dir:
        for path in sorted((server_dir / SHIPPED).glob("*.becl")):
            loops[f"{SHIPPED}/{path.name}"] = f"Built-in: {path.stem}"
    return loops


def cup_loop_path(loop: str, save_dir: Path, server_dir: Path | None) -> Path | None:
    """Shipped loops are under the server's data/, custom ones in the save folder.

    None if there is no name, or if it leads out of these folders.
    """
    if not stays_inside(loop):
        return None
    return (server_dir if loop.startswith("data/") and server_dir else save_dir) / loop
