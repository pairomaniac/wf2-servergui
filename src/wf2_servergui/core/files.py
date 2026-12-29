"""Load and save the server's JSON files without losing anything."""

import copy
import json
import os
import re
import shutil
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any

BOM = b"\xef\xbb\xbf"
STAMP = "%Y%m%d-%H%M%S-%f"
BACKUP = re.compile(r"(.+)\.(\d{8}-\d{6}-\d{6})\.bak")  # the file's name and the time
BACKUPS = "backups"  # their folder, in the save folder
KEEP = 20  # backups of one file
UNTESTED_LIMIT = 99999  # how far a number can go when the server's build is not the tested one


class SaveRefused(Exception):
    """Nothing was written."""


def stays_inside(path: str) -> bool:
    """Whether a path from a file stays in the folder that it is put after.

    Event loops and cups can come from others. On Windows a look at `//host/share` alone tells
    that host who the user is.
    """
    parts = PureWindowsPath(path)  # takes / and \ on every system
    return bool(parts.parts) and not parts.anchor and ".." not in parts.parts and (
        ":" not in path and "\0" not in path
    )


def back_up(path: Path, move: bool = False) -> Path:
    """Copy or move the file to the folder with backups. Returns its path there. Raises OSError.

    Only the newest KEEP backups of the file stay.
    """
    folder = path.parent / BACKUPS
    folder.mkdir(exist_ok=True)
    backup = folder / f"{path.name}.{datetime.now().strftime(STAMP)}.bak"
    if move:
        path.rename(backup)
    else:
        try:
            shutil.copy2(path, backup)
        except OSError:  # a full disk: half a backup is none
            backup.unlink(missing_ok=True)
            raise
    try:
        others = [
            other
            for other in folder.iterdir()
            if other != backup and (match := BACKUP.fullmatch(other.name)) and match[1] == path.name
        ]
        for old in sorted(others, reverse=True)[KEEP - 1 :]:
            old.unlink()
    except OSError:  # one too many does no harm
        pass
    return backup


def write_atomic(path: Path, raw: bytes) -> None:
    """Write a temp file in the same folder, then swap it in. Keeps the old file's permissions."""
    handle, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        if path.exists():
            shutil.copymode(path, temp)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


class JsonFile:
    """Edit `data` in place, then save. Unknown keys and key order stay as they were."""

    live = False  # True: the server leaves the file alone, so it can be saved while it runs
    strict = True  # False: values outside the tested build's limits can be saved

    def __init__(self, path: Path, default: dict | None = None) -> None:
        """Raises OSError, or ValueError if the file is not a JSON object in UTF-8.

        With a default the file may be missing. Saving then creates it.
        """
        self.path = path.resolve()
        if default is not None and not self.path.exists():
            self._raw = b""
            self.data = copy.deepcopy(default)
        else:
            self._raw = self.path.read_bytes()
            self.data = json.loads(self._raw.decode("utf-8-sig"))
        if not isinstance(self.data, dict):
            raise ValueError("not a JSON object")
        self.bind()
        self._loaded = copy.deepcopy(self.data)

    def bind(self) -> None:
        """Point the attributes that are parts of `data` at it. Raises ValueError if one is bad."""

    def restore(self, data: dict) -> None:
        """Replace everything, as when a change is undone."""
        self.data = data
        self.bind()

    @property
    def new(self) -> bool:
        """Whether there is no file yet."""
        return not self._raw

    @property
    def changed(self) -> bool:
        return not self.same(self.data, self._loaded)

    def same(self, one: dict, other: dict) -> bool:
        """Whether both mean the same to the server. Their text can differ."""
        return one == other or self.meaning(one) == self.meaning(other)

    def meaning(self, data: dict) -> Any:
        return data

    @property
    def loaded(self) -> dict:
        """The data as it is on disk. Not for editing."""
        return self._loaded

    @property
    def prefix(self) -> str:
        """Where a problem is, in front of its text for the user."""
        return f"{self.path.name}: "

    def problems(self) -> list[str]:
        """Reasons why the data may not be saved."""
        return self.errors() + (self.outside_limits() if self.strict else [])

    def warnings(self) -> list[str]:
        """What the tested build does not accept, when this may be another build."""
        return [] if self.strict else self.outside_limits()

    def errors(self) -> list[str]:
        """What no build can be expected to accept."""
        return []

    def outside_limits(self) -> list[str]:
        """What the tested build does not accept. Another build might."""
        return []

    def encoded(self) -> bytes:
        """Follow the loaded file's indent, line endings, BOM and final newline."""
        if not self._raw:
            return (json.dumps(self.data, ensure_ascii=False, indent=4) + "\n").encode("utf-8")
        body = self._raw.removeprefix(BOM)
        indent = re.match(rb"\s*\{\r?\n([ \t]+)", body)
        text = json.dumps(
            self.data,
            ensure_ascii=False,
            allow_nan=False,
            indent=indent.group(1).decode() if indent else None,
        )
        if body.endswith(b"\n"):
            text += "\n"
        if b"\r\n" in body:
            text = text.replace("\n", "\r\n")
        return (BOM if self._raw.startswith(BOM) else b"") + text.encode("utf-8")

    def save(self, is_running: Callable[[], bool]) -> Path | None:
        """Back up the old file, write the new one and return the backup's path.

        Raises SaveRefused if there are problems, the file has changed since it was loaded, or the
        server runs and may write over it.
        """
        problems = self.problems()
        if problems:
            raise SaveRefused("\n".join(problems))
        raw = self.encoded()
        if not self.live and is_running():
            raise SaveRefused("The server is running and can overwrite the file.")
        exists = self.path.exists()
        if exists != bool(self._raw) or (exists and self.path.read_bytes() != self._raw):
            raise SaveRefused(f"{self.path.name} has changed on disk since it was loaded.")
        backup = None
        if exists:
            backup = back_up(self.path)
        write_atomic(self.path, raw)
        self._raw = raw
        self._loaded = copy.deepcopy(self.data)
        return backup


class ListFile(JsonFile):
    """A file that is mainly a list of objects. Items are counted from 0."""

    LIST = ""  # the list's key
    NOUN = ""  # what an item is called in problems
    # name: (section or empty, key, default). A section is a list holding one object.
    FIELDS: dict[str, tuple[str, str, str | int]] = {}
    LIMITS: dict[str, tuple[int, int]] = {}

    def bind(self) -> None:
        items = self.data.get(self.LIST)
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise ValueError(f"no list of {self.LIST}")
        self.items: list[dict] = items

    def get(self, index: int, field: str) -> Any:
        """The text or number. The default stands in for one that is missing or of another type."""
        section, key, default = self.FIELDS[field]
        value = (self._part(index, section) or {}).get(key)
        return value if type(value) is type(default) else default

    def text(self, index: int, field: str) -> str:
        """The value for showing. Empty if it is missing."""
        section, key, _ = self.FIELDS[field]
        return str((self._part(index, section) or {}).get(key, ""))

    def set(self, index: int, field: str, value: Any) -> None:
        section, key, _ = self.FIELDS[field]
        values = self._part(index, section)
        if values is None:
            values = {}
            self.items[index][section] = [values]
        values[key] = value

    def same(self, one: dict, other: dict) -> bool:
        """Looks only at the items that differ, because a list can be long."""
        items, others = one[self.LIST], other[self.LIST]
        return one == other or (
            len(items) == len(others)
            and {**one, self.LIST: []} == {**other, self.LIST: []}
            and all(
                a == b or self.item_meaning(a) == self.item_meaning(b)
                for a, b in zip(items, others, strict=True)
            )
        )

    def item_meaning(self, item: dict) -> tuple[dict, dict]:
        """The fields, with the default for a missing one, and what else is in the item."""
        rest, fields = copy.deepcopy(item), {}
        rest.pop("bbmeta", None)  # the number of items
        for field, (section, key, default) in self.FIELDS.items():
            values = self._section(rest, section)
            value = default if values is None else values.pop(key, default)
            fields[field] = self.value_meaning(field, value)
        for section in {section for section, _, _ in self.FIELDS.values()} - {""}:
            if rest.get(section) in ([], [{}]):
                del rest[section]
        return fields, rest

    def value_meaning(self, field: str, value: Any) -> Any:
        return value

    def _part(self, index: int, section: str) -> dict | None:
        return self._section(self.items[index], section)

    @staticmethod
    def _section(item: dict, section: str) -> dict | None:
        if not section:
            return item
        value = item.get(section)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value[0]
        return None

    def append(self) -> int:
        """Add a copy of the last item, or one with the defaults. Returns its index."""
        if self.items:
            return self.duplicate(len(self.items) - 1)
        return self.append_default()

    def append_default(self) -> int:
        self.items.append({})
        index = len(self.items) - 1
        for field, (_, _, default) in self.FIELDS.items():
            self.set(index, field, default)
        drop_count(self.items)
        return index

    def duplicate(self, index: int) -> int:
        self.items.insert(index + 1, copy.deepcopy(self.items[index]))
        drop_count(self.items)
        return index + 1

    def remove(self, index: int) -> None:
        del self.items[index]
        drop_count(self.items)

    def move(self, index: int, target: int) -> None:
        self.items.insert(target, self.items.pop(index))
        drop_count(self.items)

    def gather(self, indexes: list[int], gap: int) -> int:
        """Put these items together, in front of the item `gap`. Returns where the first is now."""
        chosen = [self.items[index] for index in indexes]
        first = gap - sum(index < gap for index in indexes)
        rest = [item for index, item in enumerate(self.items) if index not in indexes]
        self.items[:] = rest[:first] + chosen + rest[first:]
        drop_count(self.items)
        return first

    def limits(self, field: str) -> tuple[int, int]:
        low, high = self.LIMITS[field]
        return low, high if self.strict else UNTESTED_LIMIT

    def outside_limits(self) -> list[str]:
        found = []
        for index in range(len(self.items)):
            for field, (low, high) in self.LIMITS.items():
                if not low <= self.get(index, field) <= high:
                    key = self.FIELDS[field][1]
                    found.append(f"{self.label(index)}: {key} must be {low}-{high}")
        return found

    def label(self, index: int) -> str:
        """An item's name in the text of a problem."""
        return f"{self.NOUN} {index + 1}"


def drop_count(items: list[dict]) -> None:
    """The first item's tag ends in the number of items.

    The server loads event loops and cups without it, but not roles and bans.
    """
    for item in items:
        item.pop("bbmeta", None)
