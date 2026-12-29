"""Take over event loops and cups from files that are somewhere else."""

import copy
import json
import re
from pathlib import Path

from .cups import CupFile
from .events import check_new_name, create_loop, event_loops, loop_path, read_events
from .files import drop_count


def usual_name(path: Path) -> str:
    """The file's own name, with only the characters that the app allows."""
    return clean_name(path.stem) or "imported"


def clean_name(text: str) -> str:
    """Can be empty."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")[:60]


def free_name(save_dir: Path, name: str, taken: set[str]) -> str:
    """The name, or the first one with a number that no event loop has. `taken` is in lower case."""
    taken = taken | {loop.lower() for loop in event_loops(save_dir)}
    result, number = name, 2
    while not is_free(save_dir, result, taken):
        result, number = f"{name}_{number}", number + 1
    return result


def is_free(save_dir: Path, name: str, taken: set[str]) -> bool:
    try:
        check_new_name(save_dir, name)
    except ValueError:
        return False
    return name.lower() not in taken


def import_loop(save_dir: Path, source: Path, name: str) -> list[str]:
    """Copy an event loop into the save folder at once. Returns the ids of its tracks.

    Raises OSError or ValueError if it cannot be read or the name cannot be used.
    """
    tracks = [event.track for event in read_events(source)]
    create_loop(save_dir, name, source)
    return tracks


def has_cups(path: Path) -> bool:
    """Whether it is a cup file. By its contents: a download can have any name."""
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
        return isinstance(data, dict) and "cups" in data
    except (OSError, ValueError):
        return path.suffix.lower() == ".ccnl"


def read_cups(source: Path) -> CupFile:
    """Raises OSError or ValueError."""
    if not source.is_file():
        raise FileNotFoundError(f"{source.name} does not exist")
    return CupFile(source.parent, source.name)


def bring_loops(
    save_dir: Path, found: CupFile, taken: set[str], renamed: dict[str, str]
) -> tuple[list[str], list[str]]:
    """Copy the event loops of the cups, if they are beside the cup file.

    One that is in the save folder with the same contents is used as it is. One with other
    contents gets a new name, and the cups are pointed at it. `renamed` has the event loops that
    were imported before, by their old file name in lower case. Returns the names of the new event
    loops, and of those that were not found or cannot be read.
    """
    folder = found.path.parent
    beside = {path.name.lower(): path for path in folder.glob("*.becl")}
    here = {f"{name}.becl".lower(): name for name in event_loops(save_dir)}
    renamed, new, missing = dict(renamed), [], []
    for cup in range(len(found.items)):
        file = found.get(cup, "loop")
        key = file.lower()
        if not file or "/" in file or "\\" in file:  # the server's own
            continue
        if key not in renamed:
            source = beside.get(key)
            if source is None:
                if key not in here and file not in missing:
                    missing.append(file)
                continue
            name = here.get(key)
            if name is None or loop_path(save_dir, name).read_bytes() != source.read_bytes():
                name = free_name(save_dir, usual_name(source), taken)
                try:
                    import_loop(save_dir, source, name)
                except (OSError, ValueError):
                    if file not in missing:
                        missing.append(file)
                    continue
                new.append(name)
            renamed[key] = name
        found.set(cup, "loop", f"{renamed[key]}.becl")
    return new, missing


def put_cups(cups: CupFile, found: CupFile, replace: bool) -> int:
    """Add the cups at the end, or replace the old ones. Nothing is saved.

    Returns the index of the first new one.
    """
    if replace:
        cups.items.clear()
    first = len(cups.items)
    cups.items.extend(copy.deepcopy(found.items))
    drop_count(cups.items)
    return first
